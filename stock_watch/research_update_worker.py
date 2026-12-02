"""Worker-only research queue composition and consistent pre-apply backups."""
from __future__ import annotations

from pathlib import Path
from datetime import datetime, timezone

from .backups import latest_database_backup, _sync_directory
from .db import connect
from .research import ResearchStore
from .research_cli import _export


def compressed_research_backup(conn, directory):
    """Compatibility entry point; both former managed directories share one slot."""
    directory = Path(directory).absolute()
    if directory.name != 'backups':
        raise ValueError('expected a managed backups directory')
    root = directory.parent.parent if directory.parent.name == 'research' else directory.parent
    return latest_database_backup(conn, root)


class ResearchUpdateService:
    def __init__(self, settings):
        self.settings = settings

    def _backup(self, conn, *args, **kwargs):
        return latest_database_backup(conn, Path(self.settings.database_path).parent)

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
