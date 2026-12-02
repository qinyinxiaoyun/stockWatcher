"""One verified current SQLite backup, shared by deployment and research."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import tempfile
import uuid


_ARCHIVE = re.compile(r"managed-[0-9a-f]{32}\.sqlite\.gz\Z")
_TEMPORARY = re.compile(r"\.managed-(?:snapshot-[a-z0-9_]{8}\.sqlite|archive-[a-z0-9_]{8}\.gz|manifest-[a-z0-9_]{8}\.json)\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")


def _safe_directory(path):
    path = Path(path).absolute()
    for parent in (*reversed(path.parents), path):
        if parent.is_symlink() or (parent.exists() and getattr(parent, 'is_junction', lambda: False)()):
            raise ValueError('backup directories must not contain links')
    path.mkdir(parents=True, exist_ok=True)
    return path


def _sync_directory(directory):
    if os.name == 'posix':
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _private_regular(path):
    info = path.lstat()
    if path.is_symlink() or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError('backup state must be a single-link regular file')
    if os.name == 'posix' and (info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600):
        raise ValueError('backup state must be private and owned by the current user')
    return info


@contextmanager
def _backup_lock(directory):
    path = directory / '.latest.lock'
    if path.exists() or path.is_symlink():
        _private_regular(path)
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    locked = False
    try:
        info = _private_regular(path)
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
            raise ValueError('backup lock changed while opening')
        if os.name == 'nt':
            import msvcrt
            if info.st_size == 0:
                os.write(descriptor, b'0')
            os.lseek(descriptor, 0, os.SEEK_SET)
            try:
                msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
            except OSError:
                raise RuntimeError('database backup busy') from None
        else:
            import fcntl
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise RuntimeError('database backup busy') from None
        locked = True
        yield
    finally:
        if locked:
            if os.name == 'nt':
                import msvcrt
                os.lseek(descriptor, 0, os.SEEK_SET)
                msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


def _digest_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _read_manifest(directory):
    path = directory / 'latest.json'
    if not path.exists() and not path.is_symlink():
        return None
    info = _private_regular(path)
    if info.st_size > 16384:
        raise ValueError('oversized backup manifest')
    value = json.loads(path.read_text(encoding='utf-8'))
    if (not isinstance(value, dict) or value.get('manifest_version') != 1
            or not isinstance(value.get('archive'), str) or not _ARCHIVE.fullmatch(value['archive'])
            or not isinstance(value.get('archive_sha256'), str) or not _DIGEST.fullmatch(value['archive_sha256'])):
        raise ValueError('invalid backup manifest')
    archive = directory / value['archive']
    _private_regular(archive)
    if _digest_file(archive) != value['archive_sha256']:
        raise ValueError('current backup does not match its manifest')
    return value


def inspect_latest_backup(data_directory):
    """Verify the current archive identity; callers can decompress for a restore drill."""
    directory = _safe_directory(Path(data_directory) / 'backups')
    with _backup_lock(directory):
        value = _read_manifest(directory)
        return dict(value) if value is not None else None


def _archive_is_sqlite(path):
    # A managed orphan may remain after a hard process interruption. Validate
    # its complete gzip stream before retiring it behind a fresh verified copy.
    with gzip.open(path, 'rb') as stream:
        if stream.read(16) != b'SQLite format 3\x00':
            raise ValueError('managed backup is not a SQLite archive')
        while stream.read(1024 * 1024):
            pass


def _same_file(path, expected):
    current = _private_regular(path)
    if (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns) != (
            expected.st_dev, expected.st_ino, expected.st_size, expected.st_mtime_ns):
        raise ValueError('backup changed during rotation')


def latest_database_backup(conn, data_directory):
    """Publish a consistent verified backup, then retain only this managed copy.

    ``latest.json`` is the atomic authority; mtime is never used for selection.
    Unknown files and pre-policy legacy backups are deliberately not removed.
    """
    if conn.in_transaction:
        raise RuntimeError('backup must run outside a write transaction')
    directory = _safe_directory(Path(data_directory) / 'backups')
    with _backup_lock(directory):
        _read_manifest(directory)
        retired = []
        for path in directory.iterdir():
            if _ARCHIVE.fullmatch(path.name) or _TEMPORARY.fullmatch(path.name):
                info = _private_regular(path)
                if _ARCHIVE.fullmatch(path.name):
                    _archive_is_sqlite(path)
                retired.append((path, info))
        raw = archive_temporary = manifest_temporary = target = None
        published = False
        archive_published = False
        try:
            fd, name = tempfile.mkstemp(prefix='.managed-snapshot-', suffix='.sqlite', dir=directory)
            os.close(fd)
            raw = Path(name)
            destination = sqlite3.connect(raw)
            try:
                conn.backup(destination)
                if destination.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise ValueError('database backup integrity check failed')
                schema = destination.execute('PRAGMA user_version').fetchone()[0]
            finally:
                destination.close()
            fd, name = tempfile.mkstemp(prefix='.managed-archive-', suffix='.gz', dir=directory)
            archive_temporary = Path(name)
            raw_hash = hashlib.sha256()
            with os.fdopen(fd, 'wb') as output, raw.open('rb') as source:
                with gzip.GzipFile(filename='', mode='wb', fileobj=output, compresslevel=6, mtime=0) as archive:
                    while chunk := source.read(1024 * 1024):
                        raw_hash.update(chunk)
                        archive.write(chunk)
                output.flush()
                os.fsync(output.fileno())
            restored_hash = hashlib.sha256()
            with gzip.open(archive_temporary, 'rb') as restored:
                while chunk := restored.read(1024 * 1024):
                    restored_hash.update(chunk)
            if restored_hash.digest() != raw_hash.digest():
                raise ValueError('database backup archive verification failed')
            target = directory / ('managed-' + uuid.uuid4().hex + '.sqlite.gz')
            if target.exists() or target.is_symlink():
                raise ValueError('backup target already exists')
            value = dict(manifest_version=1, archive=target.name, archive_sha256=_digest_file(archive_temporary),
                         sqlite_sha256=raw_hash.hexdigest(), sqlite_bytes=raw.stat().st_size,
                         archive_bytes=archive_temporary.stat().st_size, database_schema=schema,
                         created_at=datetime.now(timezone.utc).isoformat(),
                         build_sha=os.environ.get('BUILD_SHA') if re.fullmatch(r'[0-9a-f]{40}', os.environ.get('BUILD_SHA', '')) else None)
            fd, name = tempfile.mkstemp(prefix='.managed-manifest-', suffix='.json', dir=directory)
            manifest_temporary = Path(name)
            with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as stream:
                json.dump(value, stream, sort_keys=True)
                stream.write('\n')
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(archive_temporary, target)
            archive_published = True
            _sync_directory(directory)
            os.replace(manifest_temporary, directory / 'latest.json')
            published = True
            _sync_directory(directory)
            # No old copy is removed before the new pointer and archive persist.
            for path, info in retired:
                _same_file(path, info)
                path.unlink()
            _sync_directory(directory)
            return target
        finally:
            for path in (raw, archive_temporary, manifest_temporary):
                if path is not None:
                    path.unlink(missing_ok=True)
            if not published and archive_published and target is not None:
                # Also cover an interruption immediately after pointer rename
                # but before the in-memory flag assignment.
                manifest = directory / 'latest.json'
                try:
                    referenced = manifest.exists() and json.loads(manifest.read_text(encoding='utf-8')).get('archive') == target.name
                except (OSError, ValueError, AttributeError):
                    referenced = True  # retain evidence rather than risk deleting the current point
                if not referenced:
                    target.unlink(missing_ok=True)
            _sync_directory(directory)
