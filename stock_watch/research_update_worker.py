"""Worker-only research queue composition and consistent pre-apply backups."""
from __future__ import annotations

import os
import gzip
import hashlib
import sqlite3
import tempfile
from pathlib import Path
from datetime import datetime, timezone

from .db import connect
from .research import ResearchStore
from .research_cli import _export, _safe_directory


def _sync_directory(directory):
    if os.name == 'posix':
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def compressed_research_backup(conn, directory):
    """Create a verified private SQLite snapshot and retain it as lossless gzip."""
    if conn.in_transaction:
        raise RuntimeError('backup must run outside a write transaction')
    directory = _safe_directory(directory)
    fd, temporary = tempfile.mkstemp(prefix='.backup-', suffix='.sqlite', dir=directory)
    os.close(fd)
    temporary = Path(temporary)
    archive_temporary = None
    target = directory / (temporary.stem.removeprefix('.backup-') + '.sqlite.gz')
    try:
        destination = sqlite3.connect(temporary)
        try:
            conn.backup(destination)
            if destination.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('research backup integrity check failed')
        finally:
            destination.close()
        fd, name = tempfile.mkstemp(prefix='.backup-', suffix='.gz', dir=directory)
        archive_temporary = Path(name)
        original_hash = hashlib.sha256()
        with os.fdopen(fd, 'wb') as output, temporary.open('rb') as source:
            with gzip.GzipFile(filename='', mode='wb', fileobj=output, compresslevel=6, mtime=0) as archive:
                while chunk := source.read(1024 * 1024):
                    original_hash.update(chunk)
                    archive.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        restored_hash = hashlib.sha256()
        with gzip.open(archive_temporary, 'rb') as restored:
            while chunk := restored.read(1024 * 1024):
                restored_hash.update(chunk)
        if restored_hash.digest() != original_hash.digest():
            raise ValueError('research backup archive verification failed')
        if target.exists() or target.is_symlink():
            raise ValueError('backup target already exists')
        os.replace(archive_temporary, target)
        _sync_directory(directory)
        return target
    finally:
        temporary.unlink(missing_ok=True)
        if archive_temporary is not None:
            archive_temporary.unlink(missing_ok=True)
        _sync_directory(directory)


class ResearchUpdateService:
    def __init__(self, settings):
        self.settings = settings

    def _backup(self, conn, *args, **kwargs):
        return compressed_research_backup(conn, Path(self.settings.database_path).parent / 'research' / 'backups')

    def run_one(self, now=None):
        if not getattr(self.settings, 'research_api_enabled', False):
            return False
        from .research_updates import ResearchUpdates
        conn = connect(self.settings.database_path)
        try:
            updates = ResearchUpdates(conn, allowed_companies=self.settings.research_allowed_companies)
            return updates.process_one(
                now=now.isoformat() if isinstance(now, datetime) else (now or datetime.now(timezone.utc).isoformat()),
                apply_enabled=self.settings.research_apply_enabled,
                before_apply=lambda *args, **kwargs: self._backup(conn),
                exporter=lambda company_id: _export(ResearchStore(conn), self.settings.research_report_dir),
            )
        finally:
            conn.close()
