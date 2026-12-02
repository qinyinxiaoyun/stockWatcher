"""Offline safety checks for the narrowly scoped host cache policy."""
import importlib.util
import json
import os
from pathlib import Path

import pytest


SPEC=importlib.util.spec_from_file_location('vscode_retention',Path(__file__).parents[1]/'deploy/maintenance/vscode-retention.py')
policy=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(policy)
OLD='Stable-'+'a'*40
CURRENT='Stable-'+'b'*40


@pytest.fixture
def cache(tmp_path):
    root=tmp_path/'vscode'
    directory=root/'cli/servers';directory.mkdir(parents=True)
    for name,version in ((OLD,'1.147.0'),(CURRENT,'1.148.0')):
        server=directory/name/'server';(server/'bin').mkdir(parents=True)
        (server/'product.json').write_text(json.dumps({'commit':name[7:],'version':version,'quality':'stable'}))
        (server/'package.json').write_text(json.dumps({'version':version}))
        entry=server/'bin/code-server';entry.write_text('#!/bin/sh\nexit 0\n');entry.chmod(0o755)
        (server/'body').write_bytes(b'public server payload')
    (directory/'lru.json').write_text(json.dumps([CURRENT,OLD]))
    (root/'code-launcher').write_text('launcher retained')
    (root/'data').mkdir();(root/'data/settings.json').write_text('user settings retained')
    return directory


def idle():
    return set(),{(123,'/root/.vscode-server/code-'+'c'*40)}


def test_inventory_selects_real_lru_head_and_never_deletes(cache):
    result=policy.maintain(cache,activity_reader=idle)
    assert result['retained']==CURRENT and result['version']=='1.148.0'
    assert result['candidates']==[OLD] and result['deleted']==[]
    assert (cache/OLD/'server/body').is_file()


@pytest.mark.skipif(os.name!='posix',reason='descriptor-safe host deletion is validated on Linux')
def test_retains_only_current_and_preserves_launcher_settings_and_native_lru(cache):
    before=(cache/'lru.json').read_bytes()
    result=policy.maintain(cache,apply=True,activity_reader=idle)
    assert result['deleted']==[OLD] and result['remaining']==[CURRENT]
    assert result['released_bytes']>0 and not (cache/OLD).exists()
    assert (cache/'lru.json').read_bytes()==before
    root=cache.parent.parent
    assert (root/'code-launcher').read_text()=='launcher retained'
    assert (root/'data/settings.json').read_text()=='user settings retained'
    repeated=policy.maintain(cache,apply=True,activity_reader=idle)
    assert repeated['deleted']==[] and repeated['remaining']==[CURRENT]


@pytest.mark.parametrize('name',['unexpected-folder',CURRENT+'.staging',CURRENT+'.staging-new'])
def test_unknown_and_in_progress_downloads_defer_everything(cache,name):
    (cache/name).mkdir()
    with pytest.raises(policy.Deferred):policy.maintain(cache,apply=True,activity_reader=idle)
    assert (cache/OLD).is_dir()


@pytest.mark.parametrize('entries',[[],[CURRENT,'../outside'],[CURRENT,CURRENT],{'current':CURRENT}])
def test_invalid_native_lru_is_never_rewritten_or_used_for_deletion(cache,entries):
    (cache/'lru.json').write_text(json.dumps(entries));before=(cache/'lru.json').read_bytes()
    with pytest.raises(policy.Deferred):policy.maintain(cache,apply=True,activity_reader=idle)
    assert (cache/OLD).is_dir() and (cache/'lru.json').read_bytes()==before


def test_active_old_version_defers_instead_of_breaking_existing_editor(cache):
    with pytest.raises(policy.Deferred,match='older_version_still_active'):
        policy.maintain(cache,apply=True,activity_reader=lambda:({OLD},set()))
    assert (cache/OLD).is_dir()


def test_multiple_active_versions_defer_instead_of_forcing_single_version(cache):
    with pytest.raises(policy.Deferred,match='multiple_active'):
        policy.maintain(cache,apply=True,activity_reader=lambda:({OLD,CURRENT},set()))
    assert (cache/OLD).is_dir()


def test_new_controller_race_is_detected_before_deletion(cache):
    calls=[]
    def activity():
        calls.append(True)
        return set(),set() if len(calls)==1 else {(456,'new CLI')}
    with pytest.raises(policy.Deferred,match='activity_changed'):
        policy.maintain(cache,apply=True,activity_reader=activity)
    assert (cache/OLD).is_dir()


def test_lru_rewrite_race_is_detected_before_deletion(cache):
    calls=[]
    def activity():
        calls.append(True)
        if len(calls)==2:(cache/'lru.json').write_text(json.dumps([OLD,CURRENT]))
        return set(),set()
    with pytest.raises(policy.Deferred,match='final_reference_check'):
        policy.maintain(cache,apply=True,activity_reader=activity)
    assert (cache/OLD).is_dir()


def test_metadata_change_race_is_detected_before_deletion(cache):
    def activity():
        path=cache/OLD/'server/product.json'
        value=json.loads(path.read_text());value['date']='new metadata';path.write_text(json.dumps(value))
        return set(),set()
    with pytest.raises(policy.Deferred,match='cache_changed'):
        policy.maintain(cache,apply=True,activity_reader=activity)
    assert (cache/OLD).is_dir()


def test_wrong_product_commit_fails_closed(cache):
    path=cache/OLD/'server/product.json';value=json.loads(path.read_text());value['commit']='c'*40;path.write_text(json.dumps(value))
    with pytest.raises(policy.Deferred,match='invalid_server_metadata'):
        policy.maintain(cache,apply=True,activity_reader=idle)
    assert (cache/OLD).is_dir()


@pytest.mark.parametrize('metadata',[[],{'commit':'a'*40,'version':'1.147.0','quality':'insider'}])
def test_malformed_or_mismatched_product_metadata_fails_closed(cache,metadata):
    (cache/OLD/'server/product.json').write_text(json.dumps(metadata))
    with pytest.raises(policy.Deferred,match='invalid_server_metadata'):
        policy.maintain(cache,apply=True,activity_reader=idle)
    assert (cache/OLD).is_dir()


@pytest.mark.skipif(os.name!='posix',reason='Linux symlink semantics exercised in CI')
def test_linked_version_cannot_redirect_recursive_removal_outside_cache(cache,tmp_path):
    outside=tmp_path/'outside';outside.mkdir();(outside/'keep').write_text('keep')
    (cache/('Stable-'+'d'*40)).symlink_to(outside,target_is_directory=True)
    with pytest.raises(policy.Deferred):policy.maintain(cache,apply=True,activity_reader=idle)
    assert (outside/'keep').read_text()=='keep' and (cache/OLD).is_dir()


def retirement_row(cache,source=OLD,destination=None,retained=CURRENT):
    info=(cache/source).stat()
    return dict(source=source,destination=destination or '.stockwatcher-retired-'+source+'-'+'c'*16,
                retained=retained,device=info.st_dev,inode=info.st_ino,owner=info.st_uid,mode=info.st_mode&0o777,
                metadata_hash=policy.snapshot(cache)['servers'][source]['metadata_hash'],state='prepared')


def test_retired_process_is_distinct_from_current_copy_of_same_version(cache,tmp_path,monkeypatch):
    from pathlib import PurePosixPath
    reported_cache=PurePosixPath('/root/.vscode-server/cli/servers')
    proc=tmp_path/'proc';process=proc/'123';process.mkdir(parents=True);(process/'fd').mkdir()
    retired=reported_cache/('.stockwatcher-retired-'+CURRENT+'-'+'c'*16)/'server/node'
    (process/'cmdline').write_bytes(str(reported_cache/CURRENT/'server/node').encode()+b'\0')
    (process/'maps').write_text(str(retired))
    def readlink(path):
        return str(reported_cache/CURRENT/'server/node') if path.name=='exe' else '/'
    monkeypatch.setattr(policy.os,'readlink',readlink)
    active,controllers=policy.activity(reported_cache,proc)
    assert active=={CURRENT,'retired:'+CURRENT} and controllers==set()
    with pytest.raises(policy.Deferred,match='unknown_or_multiple'):
        policy.maintain(cache,apply=True,activity_reader=lambda:(active,controllers))
    assert (cache/OLD).is_dir() and (cache/CURRENT).is_dir()


@pytest.mark.parametrize('kind',['outside','current_destination','retiring_current'])
def test_forged_retirement_ledger_cannot_target_outside_or_current(cache,kind):
    row=retirement_row(cache)
    if kind=='outside':row['destination']='../outside'
    if kind=='current_destination':row['destination']=CURRENT
    if kind=='retiring_current':
        row['source']=CURRENT;row['destination']='.stockwatcher-retired-'+CURRENT+'-'+'c'*16
    ledger=cache/policy.LEDGER;ledger.write_text(json.dumps([row]));ledger.chmod(0o600)
    with pytest.raises(policy.Deferred,match='retirement_ledger'):
        policy.maintain(cache,apply=True,activity_reader=idle)
    assert (cache/CURRENT/'server/body').is_file() and (cache/OLD).is_dir()


@pytest.mark.skipif(os.name!='posix',reason='Linux rename and descriptor-safe removal recovery')
@pytest.mark.parametrize('failure_phase',['before_rename','after_rename','partial_delete','after_delete'])
def test_interruption_and_fresh_process_recover_registered_retirement(cache,monkeypatch,failure_phase):
    original_remove=policy.shutil.rmtree;original_rename=policy.os.rename;original_save=policy.save_retirements
    if failure_phase=='before_rename':
        def interrupted(*args,**kwargs):raise OSError('simulated rename interruption')
        monkeypatch.setattr(policy.os,'rename',interrupted)
    elif failure_phase=='partial_delete':
        def interrupted(path):
            (path/'server/product.json').unlink()
            raise OSError('simulated partial recursive removal')
        interrupted.avoids_symlink_attacks=True
        monkeypatch.setattr(policy.shutil,'rmtree',interrupted)
    else:
        def interrupted(cache,rows,expected):
            if ((failure_phase=='after_rename' and rows and rows[0]['state']=='quarantined')
                    or (failure_phase=='after_delete' and not rows and expected)):
                raise OSError('simulated state write interruption')
            return original_save(cache,rows,expected)
        monkeypatch.setattr(policy,'save_retirements',interrupted)
    with pytest.raises(OSError):policy.maintain(cache,apply=True,activity_reader=idle)
    assert (cache/CURRENT/'server/body').read_bytes()==b'public server payload'
    assert len(json.loads((cache/policy.LEDGER).read_text()))==1
    monkeypatch.setattr(policy.shutil,'rmtree',original_remove)
    monkeypatch.setattr(policy.os,'rename',original_rename)
    monkeypatch.setattr(policy,'save_retirements',original_save)
    fresh_spec=importlib.util.spec_from_file_location('fresh_vscode_policy',SPEC.origin)
    fresh=importlib.util.module_from_spec(fresh_spec);fresh_spec.loader.exec_module(fresh)
    result=fresh.maintain(cache,apply=True,activity_reader=idle)
    assert result['recovered_retirements']==[OLD] and result['remaining']==[CURRENT]
    assert json.loads((cache/policy.LEDGER).read_text())==[]
    assert not any(child.name.startswith('.stockwatcher-retired-') for child in cache.iterdir())


@pytest.mark.skipif(os.name!='posix',reason='Linux symlink semantics exercised in CI')
def test_registered_quarantine_symlink_cannot_redirect_removal(cache,tmp_path):
    outside=tmp_path/'protected';outside.mkdir();(outside/'keep').write_text('keep')
    row=retirement_row(cache);(cache/row['destination']).symlink_to(outside,target_is_directory=True)
    ledger=cache/policy.LEDGER;ledger.write_text(json.dumps([row]));ledger.chmod(0o600)
    with pytest.raises(policy.Deferred):policy.maintain(cache,apply=True,activity_reader=idle)
    assert (outside/'keep').read_text()=='keep' and (cache/CURRENT).is_dir()
