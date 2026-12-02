from contextlib import closing
import gzip
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

import stock_watch.backups as module


def database(tmp_path):
    conn = sqlite3.connect(tmp_path / 'source.sqlite', isolation_level=None)
    conn.execute('PRAGMA user_version=6')
    conn.execute('CREATE TABLE evidence(value TEXT)')
    conn.execute("INSERT INTO evidence VALUES ('before')")
    return conn


def restore(archive, path):
    path.write_bytes(gzip.decompress(archive.read_bytes()))
    with closing(sqlite3.connect(path)) as saved:
        assert saved.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        return saved.execute('SELECT value FROM evidence').fetchone()[0]


def test_global_policy_restores_latest_and_preserves_unmanaged_files(tmp_path):
    from stock_watch.research_update_worker import compressed_research_backup
    conn = database(tmp_path)
    unknown = tmp_path / 'backups' / 'explicit-user-copy.db'
    unknown.parent.mkdir()
    unknown.write_bytes(b'user managed')
    first = module.latest_database_backup(conn, tmp_path)
    assert restore(first, tmp_path / 'first.sqlite') == 'before'
    conn.execute("UPDATE evidence SET value='after'")
    second = compressed_research_backup(conn, tmp_path / 'research' / 'backups')
    assert second.parent == tmp_path / 'backups'
    assert not first.exists() and restore(second, tmp_path / 'second.sqlite') == 'after'
    assert len(list(second.parent.glob('managed-*.sqlite.gz'))) == 1
    assert not (tmp_path / 'research' / 'backups').exists()
    assert unknown.read_bytes() == b'user managed'
    manifest = module.inspect_latest_backup(tmp_path)
    assert manifest['database_schema'] == 6
    assert manifest['archive'] == second.name
    assert manifest['archive_sha256'] == hashlib.sha256(second.read_bytes()).hexdigest()
    assert manifest['sqlite_sha256'] == hashlib.sha256(gzip.decompress(second.read_bytes())).hexdigest()
    conn.close()


@pytest.mark.parametrize('stage', ['compression', 'archive_publish', 'manifest_publish'])
def test_any_prepublication_failure_preserves_previous_restore_point(tmp_path, monkeypatch, stage):
    conn = database(tmp_path)
    first = module.latest_database_backup(conn, tmp_path)
    old_manifest = (first.parent / 'latest.json').read_bytes()
    old_archive = first.read_bytes()
    conn.execute("UPDATE evidence SET value='after'")
    if stage == 'compression':
        original_gzip = module.gzip.GzipFile
        def fail(*args, **kwargs):
            if kwargs.get('mode') == 'wb':
                raise OSError('simulated compression failure')
            return original_gzip(*args, **kwargs)
        monkeypatch.setattr(module.gzip, 'GzipFile', fail)
    else:
        replace = module.os.replace
        def fail(source, destination):
            wanted = str(destination).endswith('.sqlite.gz') if stage == 'archive_publish' else Path(destination).name == 'latest.json'
            if wanted:
                raise OSError('simulated atomic publication failure')
            return replace(source, destination)
        monkeypatch.setattr(module.os, 'replace', fail)
    with pytest.raises(OSError):
        module.latest_database_backup(conn, tmp_path)
    assert first.read_bytes() == old_archive
    assert (first.parent / 'latest.json').read_bytes() == old_manifest
    assert list(first.parent.glob('managed-*.sqlite.gz')) == [first]
    assert not list(first.parent.glob('.managed-*'))
    conn.close()


def test_published_pointer_is_durable_before_old_archive_is_removed(tmp_path, monkeypatch):
    conn = database(tmp_path)
    first = module.latest_database_backup(conn, tmp_path)
    original = Path.unlink
    persisted = []
    sync = module._sync_directory
    def observe_sync(directory):
        pointer = directory / 'latest.json'
        persisted.append(json.loads(pointer.read_text())['archive'] if pointer.exists() else None)
        sync(directory)
    def observe_delete(path, *args, **kwargs):
        if path == first:
            manifest = json.loads((first.parent / 'latest.json').read_text())
            assert manifest['archive'] != first.name
            assert (first.parent / manifest['archive']).is_file()
            assert manifest['archive'] in persisted
        return original(path, *args, **kwargs)
    monkeypatch.setattr(module, '_sync_directory', observe_sync)
    monkeypatch.setattr(Path, 'unlink', observe_delete)
    second = module.latest_database_backup(conn, tmp_path)
    assert second.exists() and not first.exists()
    conn.close()


def test_failed_retirement_keeps_new_valid_point_and_retry_converges_to_one(tmp_path, monkeypatch):
    conn = database(tmp_path)
    first = module.latest_database_backup(conn, tmp_path)
    original = Path.unlink
    def fail(path, *args, **kwargs):
        if path == first:
            raise OSError('simulated retirement failure')
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'unlink', fail)
    with pytest.raises(OSError):
        module.latest_database_backup(conn, tmp_path)
    manifest = module.inspect_latest_backup(tmp_path)
    assert manifest['archive'] != first.name and first.exists()
    monkeypatch.setattr(Path, 'unlink', original)
    latest = module.latest_database_backup(conn, tmp_path)
    assert list(latest.parent.glob('managed-*.sqlite.gz')) == [latest]
    conn.close()


def test_global_lock_prevents_another_process_from_creating_backup(tmp_path):
    conn = database(tmp_path)
    directory = module._safe_directory(tmp_path / 'backups')
    code = "import sqlite3,sys;from stock_watch.backups import latest_database_backup;c=sqlite3.connect(':memory:',isolation_level=None);latest_database_backup(c,sys.argv[1])"
    with module._backup_lock(directory):
        result = subprocess.run([sys.executable, '-c', code, str(tmp_path)], capture_output=True, text=True, timeout=10)
        assert result.returncode != 0 and 'database backup busy' in result.stderr
        assert not list(directory.glob('managed-*.sqlite.gz'))
    conn.close()


def test_corrupt_pointer_never_selects_arbitrary_file_for_deletion(tmp_path):
    conn = database(tmp_path)
    first = module.latest_database_backup(conn, tmp_path)
    manifest_path = first.parent / 'latest.json'
    manifest = json.loads(manifest_path.read_text())
    manifest['archive'] = '../outside.sqlite.gz'
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='invalid backup manifest'):
        module.latest_database_backup(conn, tmp_path)
    assert first.exists()
    conn.close()


def test_corrupt_orphan_is_retained_instead_of_blindly_removed(tmp_path):
    conn = database(tmp_path)
    first = module.latest_database_backup(conn, tmp_path)
    orphan = first.parent / ('managed-' + 'f' * 32 + '.sqlite.gz')
    orphan.write_bytes(b'not gzip')
    if os.name == 'posix':
        orphan.chmod(0o600)
    with pytest.raises((ValueError, OSError)):
        module.latest_database_backup(conn, tmp_path)
    assert first.exists() and orphan.exists()
    conn.close()


def test_rejects_symlink_directory_or_current_manifest(tmp_path):
    conn = database(tmp_path)
    outside = tmp_path / 'outside'
    outside.mkdir()
    link = tmp_path / 'linked'
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        conn.close()
        pytest.skip('host does not permit symlinks')
    with pytest.raises(ValueError, match='links'):
        module.latest_database_backup(conn, link)
    assert not list(outside.iterdir())
    conn.close()


def test_target_collision_never_removes_existing_archive(tmp_path, monkeypatch):
    from types import SimpleNamespace
    conn = database(tmp_path)
    first = module.latest_database_backup(conn, tmp_path)
    orphan = first.parent / ('managed-' + 'f' * 32 + '.sqlite.gz')
    orphan.write_bytes(first.read_bytes())
    if os.name == 'posix':
        orphan.chmod(0o600)
    monkeypatch.setattr(module.uuid, 'uuid4', lambda: SimpleNamespace(hex='f' * 32))
    with pytest.raises(ValueError, match='already exists'):
        module.latest_database_backup(conn, tmp_path)
    assert orphan.exists() and first.exists()
    conn.close()


def test_interrupted_pointer_rename_keeps_referenced_new_and_old_restore_points(tmp_path, monkeypatch):
    conn = database(tmp_path)
    first = module.latest_database_backup(conn, tmp_path)
    replace = module.os.replace
    def interrupted(source, target):
        replace(source, target)
        if Path(target).name == 'latest.json':
            raise KeyboardInterrupt('simulated interruption after pointer rename')
    monkeypatch.setattr(module.os, 'replace', interrupted)
    with pytest.raises(KeyboardInterrupt):
        module.latest_database_backup(conn, tmp_path)
    manifest = module.inspect_latest_backup(tmp_path)
    assert first.exists() and manifest['archive'] != first.name
    assert (first.parent / manifest['archive']).exists()
    monkeypatch.setattr(module.os, 'replace', replace)
    latest = module.latest_database_backup(conn, tmp_path)
    assert list(latest.parent.glob('managed-*.sqlite.gz')) == [latest]
    conn.close()


def test_hardlinked_manifest_is_rejected_without_changing_backup(tmp_path):
    conn = database(tmp_path)
    first = module.latest_database_backup(conn, tmp_path)
    try:
        os.link(first.parent / 'latest.json', tmp_path / 'manifest-copy')
    except OSError:
        conn.close()
        pytest.skip('host does not permit hardlinks')
    with pytest.raises(ValueError, match='single-link'):
        module.latest_database_backup(conn, tmp_path)
    assert first.exists()
    conn.close()
