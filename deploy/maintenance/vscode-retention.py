#!/usr/bin/env python3
"""Keep the most recently used VS Code server; never touch user data or the CLI.

The installed CLI's native LRU has only an in-process mutex. This utility never
writes that file: stale tail entries are harmless cache misses. A host timer
retries if downloads, new clients, active old versions or metadata races appear.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import uuid


CACHE = Path('/root/.vscode-server/cli/servers')
RUNTIME = Path('/run/stockwatcher-vscode-retention')
VERSION = re.compile(r'(?:Stable|Insiders)-[0-9a-f]{40}(?:-web)?\Z')
LEDGER = '.stockwatcher-retired.json'
RETIRED = re.compile(r'\.stockwatcher-retired-((?:Stable|Insiders)-[0-9a-f]{40}(?:-web)?)-[0-9a-f]{16}\Z')


class Deferred(RuntimeError):
    pass


def file_stamp(path):
    value = path.lstat()
    return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns,
            value.st_ctime_ns, stat.S_IMODE(value.st_mode), value.st_uid)


def checked_directory(path):
    path = Path(path).absolute()
    if path.resolve(strict=True) != path or path.is_symlink() or not path.is_dir():
        raise Deferred('unsafe_directory')
    for parent in (path, *path.parents):
        value = parent.lstat()
        if stat.S_ISLNK(value.st_mode):
            raise Deferred('linked_parent')
    value = path.stat()
    if os.name=='posix' and (value.st_uid != os.getuid() or value.st_mode & 0o022):
        raise Deferred('untrusted_directory_owner_or_mode')
    return path


def sync_directory(path):
    descriptor=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(descriptor)
    finally:os.close(descriptor)


def retirements(cache):
    path=cache/LEDGER
    if not path.exists():
        if path.is_symlink():raise Deferred('linked_retirement_ledger')
        return []
    if path.is_symlink() or not path.is_file() or path.stat().st_size>65536:
        raise Deferred('invalid_retirement_ledger')
    info=path.stat()
    if os.name=='posix' and (info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)!=0o600 or info.st_nlink!=1):
        raise Deferred('untrusted_retirement_ledger')
    rows=json.loads(path.read_text())
    fields={'source','destination','retained','device','inode','owner','mode','metadata_hash','state'}
    if not isinstance(rows,list) or len(rows)>50:raise Deferred('invalid_retirement_ledger')
    names=set()
    for row in rows:
        if not isinstance(row,dict) or set(row)!=fields:raise Deferred('invalid_retirement_ledger')
        match=RETIRED.fullmatch(str(row['destination']))
        if (not VERSION.fullmatch(str(row['source'])) or not VERSION.fullmatch(str(row['retained']))
                or row['source']==row['retained'] or not match or match.group(1)!=row['source']
                or row['destination'] in names or row['state'] not in ('prepared','quarantined')
                or any(type(row[key]) is not int or row[key]<0 for key in ('device','inode','owner','mode'))
                or not re.fullmatch('[0-9a-f]{64}',str(row['metadata_hash']))):
            raise Deferred('invalid_retirement_ledger')
        names.add(row['destination'])
    return rows


def save_retirements(cache,rows,expected):
    if retirements(cache)!=expected:raise Deferred('retirement_ledger_changed')
    fd,temporary=tempfile.mkstemp(prefix='.stockwatcher-retirement-state-',suffix='.tmp',dir=cache)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:
            json.dump(rows,stream,separators=(',',':'));stream.flush();os.fsync(stream.fileno())
        os.replace(temporary,cache/LEDGER);sync_directory(cache)
    finally:
        if os.path.exists(temporary):os.unlink(temporary)


def retired_directory(cache,row):
    path=checked_directory(cache/row['destination'])
    info=path.stat()
    if (path.parent!=cache or (info.st_dev,info.st_ino,info.st_uid,stat.S_IMODE(info.st_mode))
            !=(row['device'],row['inode'],row['owner'],row['mode'])):
        raise Deferred('retired_directory_identity_changed')
    return path


def snapshot(cache):
    cache = checked_directory(cache)
    lru = cache / 'lru.json'
    if lru.is_symlink() or not lru.is_file():
        raise Deferred('missing_or_linked_lru')
    if os.name=='posix' and (lru.stat().st_uid!=os.getuid() or lru.stat().st_mode&0o022):
        raise Deferred('untrusted_lru_owner_or_mode')
    raw = lru.read_bytes()
    entries = json.loads(raw)
    if (not isinstance(entries, list) or not entries or len(entries) > 200
            or any(not isinstance(name, str) or not VERSION.fullmatch(name) for name in entries)
            or len(set(entries)) != len(entries)):
        raise Deferred('invalid_lru')
    servers = {}
    registered={row['destination']:row for row in retirements(cache)}
    for path in cache.iterdir():
        if path.name == 'lru.json':
            continue
        if path.name==LEDGER:
            continue
        if re.fullmatch(r'\.stockwatcher-retirement-state-[a-z0-9_]+\.tmp',path.name) and path.is_file() and not path.is_symlink():
            continue
        if path.name in registered:
            retired_directory(cache,registered[path.name])
            continue
        if path.name == '.locks' and path.is_dir() and not path.is_symlink():
            continue
        if '.staging' in path.name:
            raise Deferred('download_in_progress')
        if not VERSION.fullmatch(path.name) or path.is_symlink() or not path.is_dir():
            raise Deferred('unknown_cache_entry')
        checked_directory(path)
        checked_directory(path / 'server')
        product = path / 'server/product.json'
        package = path / 'server/package.json'
        for source in (product, package):
            if source.is_symlink() or not source.is_file():
                raise Deferred('missing_or_linked_server_metadata')
        product_raw, package_raw = product.read_bytes(), package.read_bytes()
        public, manifest = json.loads(product_raw), json.loads(package_raw)
        if not isinstance(public,dict) or not isinstance(manifest,dict):
            raise Deferred('invalid_server_metadata')
        commit = path.name.split('-', 1)[1].split('-', 1)[0]
        if (public.get('commit') != commit or public.get('version') != manifest.get('version')
                or not re.fullmatch(r'\d+\.\d+\.\d+', str(public.get('version', '')))
                or public.get('quality') != ('stable' if path.name.startswith('Stable-') else 'insider')):
            raise Deferred('invalid_server_metadata')
        entrypoint = path / 'server/bin/code-server'
        checked_directory(entrypoint.parent)
        if entrypoint.is_symlink() or not entrypoint.is_file() or not os.access(entrypoint, os.X_OK):
            raise Deferred('server_not_executable')
        servers[path.name] = dict(stamp=file_stamp(path), version=public['version'],
                                  metadata_hash=hashlib.sha256(product_raw + b'\0' + package_raw).hexdigest())
    current = next((name for name in entries if name in servers), None)
    if current is None or any(name not in entries for name in servers):
        raise Deferred('server_not_tracked_in_lru')
    return dict(current=current, lru_stamp=file_stamp(lru), lru_hash=hashlib.sha256(raw).hexdigest(),
                servers=servers)


def activity(cache, proc=Path('/proc')):
    base = str(cache)
    matcher = re.compile(re.escape(base) + r'/(?P<retired>\.stockwatcher-retired-)?(?P<version>(?:Stable|Insiders)-[0-9a-f]{40}(?:-web)?)(?:-[0-9a-f]{16})?(?:/|$)')
    active, controllers = set(), set()
    cli_prefix = str(cache.parent.parent) + '/code-'
    for folder in proc.iterdir():
        if not folder.name.isdigit():
            continue
        try:
            executable = os.readlink(folder / 'exe')
            cwd = os.readlink(folder / 'cwd')
            command = (folder / 'cmdline').read_bytes().decode(errors='replace')
            values = [executable, cwd, *command.split('\0')]
            if executable.startswith(cli_prefix):
                controllers.add((int(folder.name), executable))
            values.append((folder / 'maps').read_text(errors='replace'))
            for fd in (folder / 'fd').iterdir():
                try:
                    values.append(os.readlink(fd))
                except FileNotFoundError:
                    pass
            for value in values:
                for match in matcher.finditer(value):
                    # A newly installed current directory can share a commit
                    # with an interrupted retired copy. Never confuse their
                    # process references and delete a still-open retired tree.
                    active.add(('retired:' if match.group('retired') else '') + match.group('version'))
        except (FileNotFoundError, ProcessLookupError):
            continue
        except PermissionError:
            raise Deferred('process_reference_scan_denied') from None
    return active, controllers


def allocated_tree(path, device):
    total = 0
    for directory, directories, files in os.walk(path, followlinks=False):
        for child in (Path(directory), *(Path(directory) / name for name in files)):
            value = child.lstat()
            if value.st_dev != device:
                raise Deferred('nested_mount')
            total += getattr(value,'st_blocks',(value.st_size+511)//512) * 512
        for name in directories:
            child = Path(directory) / name
            value = child.lstat()
            if value.st_dev != device or child.is_mount():
                raise Deferred('nested_mount')
    return total


def finish_retirement(cache,row,read_activity,retained,controllers):
    source=cache/row['source'];destination=cache/row['destination']
    rows=retirements(cache)
    if row not in rows:raise Deferred('retirement_record_missing')
    if not destination.exists():
        if destination.is_symlink():raise Deferred('linked_retired_directory')
        if row['state']=='prepared':
            current=snapshot(cache)
            if (row['source']==current['current'] or row['source'] not in current['servers']
                    or current['servers'][row['source']]['metadata_hash']!=row['metadata_hash']):
                raise Deferred('prepared_source_is_current_or_changed')
            info=checked_directory(source).stat()
            if (info.st_dev,info.st_ino)!=(row['device'],row['inode']):raise Deferred('prepared_source_identity_changed')
            active,clients=read_activity()
            if active-{retained} or clients!=controllers:raise Deferred('prepared_source_became_active')
            os.rename(source,destination);sync_directory(cache)
        else:
            save_retirements(cache,[value for value in rows if value!=row],rows)
            return 0
    path=retired_directory(cache,row)
    current=snapshot(cache)
    active,clients=read_activity()
    if active-{retained} or clients!=controllers or current['current']!=retained:
        # If deletion has not begun, putting the original name back avoids
        # breaking a client which raced the retirement. Never overwrite a
        # newly downloaded replacement or restore an incomplete old tree.
        if row['state']=='prepared' and not source.exists():
            product=path/'server/product.json';package=path/'server/package.json'
            if product.is_file() and package.is_file() and hashlib.sha256(product.read_bytes()+b'\0'+package.read_bytes()).hexdigest()==row['metadata_hash']:
                os.rename(path,source);sync_directory(cache)
                save_retirements(cache,[value for value in rows if value!=row],rows)
        raise Deferred('client_or_version_activity_changed_after_retirement')
    if row['state']=='prepared':
        new=dict(row,state='quarantined')
        save_retirements(cache,[new if value==row else value for value in rows],rows)
        row=new
    size=allocated_tree(path,row['device'])
    before=snapshot(cache)
    active,clients=read_activity()
    if (before['current']!=retained or active-{retained} or clients!=controllers
            or snapshot(cache)!=before):raise Deferred('retirement_became_active_or_changed')
    if not shutil.rmtree.avoids_symlink_attacks:raise Deferred('descriptor_safe_rmtree_unavailable')
    shutil.rmtree(path);sync_directory(cache)
    rows=retirements(cache)
    save_retirements(cache,[value for value in rows if value!=row],rows)
    return size


def maintain(cache=CACHE, apply=False, activity_reader=None):
    cache = checked_directory(cache)
    read_activity = activity_reader or (lambda: activity(cache))
    original = snapshot(cache)
    active, controllers = read_activity()
    if active - set(original['servers']) or len(active) > 1:
        raise Deferred('unknown_or_multiple_active_versions')
    if active and active != {original['current']}:
        raise Deferred('older_version_still_active')
    recovered=[];released=0
    if apply:
        for row in retirements(cache):
            released+=finish_retirement(cache,row,read_activity,original['current'],controllers)
            recovered.append(row['source'])
        if recovered:original=snapshot(cache)
    candidates = sorted(set(original['servers']) - {original['current']})
    deleted=[]
    for name in candidates:
        current = snapshot(cache)
        expected = dict(original['servers'])
        for done in deleted:
            expected.pop(done)
        if (current['lru_stamp'] != original['lru_stamp'] or current['lru_hash'] != original['lru_hash']
                or current['servers'] != expected or current['current'] != original['current']):
            raise Deferred('cache_changed_during_cleanup')
        references, current_controllers = read_activity()
        if references - {original['current']} or current_controllers != controllers:
            raise Deferred('client_or_version_activity_changed')
        path = cache / name
        # Both absolute resolution and metadata identity are checked again
        # immediately before a recursive operation on the named version only.
        checked_directory(path)
        if path.parent != cache or file_stamp(path) != original['servers'][name]['stamp']:
            raise Deferred('target_changed')
        size = allocated_tree(path, path.stat().st_dev)
        if snapshot(cache) != current or read_activity() != (references, controllers):
            raise Deferred('cache_changed_during_final_reference_check')
        if apply:
            if not shutil.rmtree.avoids_symlink_attacks:
                raise Deferred('descriptor_safe_rmtree_unavailable')
            info=path.stat()
            row=dict(source=name,destination='.stockwatcher-retired-'+name+'-'+uuid.uuid4().hex[:16],
                     retained=original['current'],device=info.st_dev,inode=info.st_ino,owner=info.st_uid,
                     mode=stat.S_IMODE(info.st_mode),metadata_hash=original['servers'][name]['metadata_hash'],state='prepared')
            rows=retirements(cache);save_retirements(cache,rows+[row],rows)
            released+=finish_retirement(cache,row,read_activity,original['current'],controllers)
            deleted.append(name)
    final = snapshot(cache)
    if final['lru_stamp']!=original['lru_stamp'] or final['lru_hash']!=original['lru_hash']:
        raise Deferred('cache_changed_after_cleanup')
    return dict(ok=True,applied=apply,retained=original['current'],version=original['servers'][original['current']]['version'],
                candidates=candidates,deleted=deleted,released_bytes=released,remaining=sorted(final['servers']),
                recovered_retirements=recovered,
                native_lru_untouched=final['lru_hash']==original['lru_hash'])


def main():
    import fcntl
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    options=parser.parse_args()
    if os.geteuid()!=0 or not RUNTIME.is_dir() or RUNTIME.is_symlink():
        raise Deferred('root_runtime_directory_required')
    checked_directory(RUNTIME)
    lock=os.open(RUNTIME/'lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(json.dumps(maintain(apply=options.apply)))
    finally:
        os.close(lock)


if __name__=='__main__':
    try:
        main()
    except (Deferred,BlockingIOError) as error:
        print(json.dumps({'ok':True,'deferred':True,'reason':str(error) if isinstance(error,Deferred) else 'maintenance_already_running'}))
    except (OSError,ValueError,KeyError,TypeError):
        print(json.dumps({'ok':False,'deferred':True,'reason':'invalid_or_changed_metadata'}))
        sys.exit(1)
