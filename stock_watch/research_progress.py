"""Daily processing and fully verified research history have separate cutoffs."""
from __future__ import annotations

from itertools import chain

from .research import _time


def covered_through(conn, company_id, verified):
    """Recover the daily cursor from durable receipts, including pre-split daily checks.

    The v7 checks table retains its strict meaning for older readers and rollback.
    Receipt and check are committed together. A late lease can finish out of ID
    order, and clients may use different timezone offsets.
    """
    rows = conn.execute("""
        SELECT CASE WHEN json_type(i.receipt_json,'$.verified_through') IS NOT NULL
                    THEN json_extract(i.receipt_json,'$.covered_through')
                    WHEN json_extract(i.receipt_json,'$.daily_kind') IN ('checked','missing','update')
                    THEN r.as_of END
        FROM research_update_items i JOIN research_update_runs r USING(principal,run_id)
        WHERE i.company_id=? AND r.dry_run=0
          AND i.status IN ('completed','committed_export_pending','no_change','incomplete')
          AND json_extract(i.receipt_json,'$.check_recorded')=1
          AND (i.error_code IS NULL OR i.status='committed_export_pending')
        """, (company_id,))
    candidates = chain([verified], (r[0] for r in rows))
    return max(filter(None, candidates), key=_time, default=None)


def check_plan(item, *, anchor, verified, processed, pending, gaps_unchanged):
    """Plan an atomic check. A shorter review cannot erase unresolved history."""
    coverage = item['coverage']
    start, end = map(_time, (coverage['from'], coverage['through']))
    sources = coverage['sources']
    failures = [s['url'] for s in sources if s['status'] == 'failed']
    gaps = coverage['gaps'] or [f'缺失链接 · {url}' for url in failures]
    result = item['result']
    # In-flight checks accepted by the pre-split gateway used INCOMPLETE.
    if item.get('_daily_kind') == 'checked':
        result = 'NO_CHANGE'
    missing = (result == 'MISSING' or bool(failures)
               or (bool(gaps) and (result == 'INCOMPLETE' or not sources)))
    recorded = missing or (result != 'INCOMPLETE' and bool(sources))
    # A reason alone can be recorded, but does not evidence a source attempt.
    if (recorded and sources and start <= _time(processed or anchor) <= end
            and (not processed or end > _time(processed))):
        processed = coverage['through']
    # With a concurrent new gap, retain the finding and defer the all-clear.
    verified_range = (gaps_unchanged and result in ('NO_CHANGE', 'UPDATE') and coverage['complete']
                      and bool(sources) and not gaps and not failures and start <= _time(anchor) <= end)
    if verified_range and (not verified or end > _time(verified)):
        verified = coverage['through']
    complete = bool(verified_range and end >= _time(processed))
    if not recorded and not gaps:
        gaps = ['coverage_incomplete']
    resolved = set(coverage.get('resolved_gaps', []))
    if not complete:
        gaps = list(dict.fromkeys([g for g in pending if g not in resolved] + gaps))
    return dict(recorded=recorded, missing=missing, complete=complete,
                processed=processed, verified=verified, gaps=gaps)
