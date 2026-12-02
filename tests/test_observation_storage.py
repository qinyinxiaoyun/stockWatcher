"""Offline storage migration, exact originals and bounded-memory regressions."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import sqlite3

import pytest

from stock_watch.db import SCHEMA_VERSION, connect, init_db
from stock_watch.news import NewsArticle, SHANGHAI
from stock_watch.quality import QualityStore, canonicalize_article, prune_observations, revision_key


NOW = datetime(2026, 12, 2, 15, tzinfo=SHANGHAI)
LEGACY_SQL = '''CREATE TABLE quality_article_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_id TEXT NOT NULL REFERENCES quality_articles(canonical_id),
    revision_key TEXT NOT NULL, observed_at TEXT NOT NULL, source_published_at TEXT,
    raw_key TEXT NOT NULL, raw_id TEXT, url TEXT NOT NULL, title TEXT NOT NULL,
    summary TEXT NOT NULL, source TEXT NOT NULL, time_status TEXT NOT NULL,
    rule_version TEXT NOT NULL);
CREATE INDEX ix_quality_observations_article ON quality_article_observations(canonical_id,id);'''


def article(**changes):
    values = dict(key='raw', raw_id='synthetic-id', title='示例公司公布经营情况',
                  summary='公司披露经营介绍。', url='https://example.invalid/news/1',
                  source='synthetic', published_at=NOW - timedelta(minutes=10))
    values.update(changes)
    return NewsArticle(**values)


def legacy_shape(conn, rows):
    conn.executescript('DROP VIEW quality_article_observations; DROP TABLE quality_observation_records; '
                       'DROP TABLE quality_article_contents; ' + LEGACY_SQL)
    conn.executemany('INSERT INTO quality_article_observations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)', rows)
    conn.execute('PRAGMA user_version=6')
    conn.execute("UPDATE app_meta SET value='6' WHERE key='schema_version'")


def test_identical_original_is_shared_but_every_capture_survives_restart(tmp_path):
    path = tmp_path / 'shared.sqlite'
    conn = connect(path)
    init_db(conn)
    original = article(summary='可核原始正文。' * 1000)
    for index in range(40):
        QualityStore(conn).observe(replace(original, key='capture-' + str(index), source='source-' + str(index)),
                                   NOW + timedelta(minutes=index))
    assert conn.execute('SELECT count(*) FROM quality_article_contents').fetchone()[0] == 1
    assert conn.execute('SELECT count(*) FROM quality_observation_records').fetchone()[0] == 40
    assert conn.execute('SELECT count(*) FROM quality_article_observations').fetchone()[0] == 40
    assert conn.execute('SELECT sum(length(summary)) FROM quality_article_contents').fetchone()[0] == len(original.summary)
    conn.close()
    conn = connect(path)
    init_db(conn)
    QualityStore(conn).observe(original, NOW + timedelta(minutes=41))
    assert conn.execute('SELECT count(*) FROM quality_article_contents').fetchone()[0] == 1
    captures = conn.execute('SELECT raw_key,source,observed_at,summary FROM quality_article_observations ORDER BY id').fetchall()
    assert len(captures) == 41
    assert captures[0]['raw_key'] == 'capture-0' and captures[39]['source'] == 'source-39'
    assert captures[0]['observed_at'] != captures[39]['observed_at']
    assert all(row['summary'] == original.summary for row in captures)
    assert not conn.execute('PRAGMA foreign_key_check').fetchall()
    conn.close()


def test_same_revision_different_excerpts_and_real_corrections_keep_exact_originals():
    conn = connect(':memory:')
    init_db(conn)
    one, two = article(summary='公司介绍业务第一段。'), article(summary='公司介绍业务另一段。')
    assert revision_key(one) == revision_key(two)
    inputs = [one, two, article(summary='公告更正订单金额为8亿元。'), one]
    for index, raw in enumerate(inputs):
        QualityStore(conn).observe(raw, NOW + timedelta(minutes=index))
    assert conn.execute('SELECT count(*) FROM quality_article_contents').fetchone()[0] == 3
    assert [r[0] for r in conn.execute('SELECT summary FROM quality_article_observations ORDER BY id')] == [a.summary for a in inputs]
    conn.close()


def test_content_hash_collision_fails_closed_without_losing_accepted_observation(monkeypatch):
    import stock_watch.quality as module
    conn = connect(':memory:')
    init_db(conn)
    monkeypatch.setattr(module, '_observation_content_hash', lambda *args: 'synthetic-digest')
    QualityStore(conn).observe(article(), NOW)
    with pytest.raises(ValueError, match='^observation content hash collision$'):
        QualityStore(conn).observe(article(summary='distinct original'), NOW + timedelta(minutes=1))
    assert conn.execute('SELECT count(*) FROM quality_observation_records').fetchone()[0] == 1
    assert conn.execute('SELECT summary FROM quality_article_contents').fetchone()[0] == article().summary
    assert not conn.in_transaction
    conn.close()


class BoundedLegacyCursor:
    def __init__(self, cursor, sizes):
        self.cursor, self.sizes = cursor, sizes

    def fetchall(self):
        rows = self.cursor.fetchall()
        assert len(rows) <= 128
        self.sizes.append(len(rows))
        return rows


class BoundedMigrationConnection:
    def __init__(self, conn):
        self.conn, self.batch_sizes = conn, []

    def __getattr__(self, name):
        return getattr(self.conn, name)

    def execute(self, sql, *args):
        cursor = self.conn.execute(sql, *args)
        if sql.startswith('SELECT * FROM quality_article_observations WHERE id>'):
            assert sql.endswith('LIMIT 128')
            return BoundedLegacyCursor(cursor, self.batch_sizes)
        return cursor


def test_real_schema6_table_migrates_in_bounded_batches_preserving_all_rows(tmp_path):
    path = tmp_path / 'legacy.sqlite'
    conn = connect(path)
    init_db(conn)
    QualityStore(conn).observe(article(), NOW)
    template = tuple(conn.execute('SELECT * FROM quality_article_observations').fetchone())
    rows = []
    for index in range(520):
        row = list(template)
        row[0] = 10 + index * 2  # preserve sparse IDs and the AUTOINCREMENT high-water mark
        row[3] = (NOW - timedelta(days=index % 3)).isoformat()
        row[5] = 'raw-' + str(index)
        row[9] = ('distinct original' if index % 3 == 0 else 'same original') * 500
        rows.append(tuple(row))
    legacy_shape(conn, rows)
    # Expired/deleted rows can leave the original high-water mark above MAX(id).
    conn.execute("UPDATE sqlite_sequence SET seq=3000 WHERE name='quality_article_observations'")
    conn.execute("INSERT INTO outbox(event_key,payload_json,status,available_at,created_at) VALUES('preserve','{}','sent',?,?)",
                 (NOW.isoformat(), NOW.isoformat()))
    protected = {table:[tuple(r) for r in conn.execute('SELECT * FROM ' + table)]
                 for table in ('config_state','stocks','outbox','quality_articles','quality_article_revisions')}
    bounded = BoundedMigrationConnection(conn)
    init_db(bounded)
    assert max(bounded.batch_sizes) == 128 and len(bounded.batch_sizes) >= 5
    assert conn.execute('PRAGMA user_version').fetchone()[0] == SCHEMA_VERSION == 7
    assert conn.execute("SELECT type FROM sqlite_master WHERE name='quality_article_observations'").fetchone()[0] == 'view'
    assert [tuple(r) for r in conn.execute('SELECT * FROM quality_article_observations ORDER BY id')] == rows
    assert conn.execute('SELECT count(*) FROM quality_article_contents').fetchone()[0] == 2
    assert protected == {table:[tuple(r) for r in conn.execute('SELECT * FROM ' + table)] for table in protected}
    assert not conn.execute('PRAGMA foreign_key_check').fetchall()
    conn.close()
    conn = connect(path)
    init_db(conn)
    assert [tuple(r) for r in conn.execute('SELECT * FROM quality_article_observations ORDER BY id')] == rows
    QualityStore(conn).observe(article(), NOW + timedelta(minutes=1))
    assert conn.execute('SELECT max(id) FROM quality_observation_records').fetchone()[0] == 3001
    assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    conn.close()


def test_failed_normalization_rolls_back_to_usable_schema6_then_retries(monkeypatch):
    import stock_watch.quality as module
    conn = connect(':memory:')
    init_db(conn)
    QualityStore(conn).observe(article(), NOW)
    QualityStore(conn).observe(article(summary='another original'), NOW)
    rows = [tuple(r) for r in conn.execute('SELECT * FROM quality_article_observations ORDER BY id')]
    legacy_shape(conn, rows)
    with monkeypatch.context() as changed:
        changed.setattr(module, '_observation_content_hash', lambda *args: 'forced-collision')
        with pytest.raises(ValueError, match='hash collision'):
            init_db(conn)
    assert conn.execute('PRAGMA user_version').fetchone()[0] == 6
    assert [tuple(r) for r in conn.execute('SELECT * FROM quality_article_observations ORDER BY id')] == rows
    assert conn.execute('SELECT count(*) FROM quality_observation_records').fetchone()[0] == 0
    assert not conn.in_transaction
    init_db(conn)
    assert conn.execute('PRAGMA user_version').fetchone()[0] == 7
    assert [tuple(r) for r in conn.execute('SELECT * FROM quality_article_observations ORDER BY id')] == rows
    conn.close()


def test_migrated_originals_still_recover_a_missing_accepted_representative():
    conn = connect(':memory:')
    init_db(conn)
    initial = article(summary='披露订单金额为10亿元。')
    corrected = replace(initial, summary='公告更正：订单金额为8亿元。')
    QualityStore(conn).observe(initial, NOW)
    accepted = QualityStore(conn).observe(corrected, NOW + timedelta(minutes=1))
    rows = [tuple(r) for r in conn.execute('SELECT * FROM quality_article_observations ORDER BY id')]
    legacy_shape(conn, rows)
    conn.execute('DELETE FROM quality_article_revisions')
    init_db(conn)
    recovered = QualityStore(conn).observe(initial, NOW + timedelta(minutes=2))
    assert recovered.summary == corrected.summary  # the raw fallback remains byte-for-byte intact
    assert canonicalize_article(recovered).summary == accepted.summary
    assert revision_key(recovered) == revision_key(accepted)
    assert conn.execute('SELECT count(*) FROM quality_article_contents').fetchone()[0] == 2
    conn.close()


def test_expiry_uses_real_instant_and_keeps_shared_text_until_last_reference():
    conn = connect(':memory:')
    init_db(conn)
    original = article()
    QualityStore(conn).observe(original, NOW - timedelta(days=30, hours=6))
    QualityStore(conn).observe(article(summary='orphan after purge'), NOW - timedelta(days=31))
    QualityStore(conn).observe(original, NOW - timedelta(days=29))
    QualityStore(conn).observe(article(summary='exact boundary'), NOW - timedelta(days=30))
    cutoff = (NOW - timedelta(days=30)).astimezone(timezone.utc).isoformat()
    conn.execute('BEGIN IMMEDIATE')
    prune_observations(conn, cutoff)
    conn.commit()
    assert conn.execute('SELECT count(*) FROM quality_observation_records').fetchone()[0] == 2
    assert {r[0] for r in conn.execute('SELECT summary FROM quality_article_contents')} == {original.summary,'exact boundary'}
    assert not conn.execute('PRAGMA foreign_key_check').fetchall()
    conn.execute('BEGIN IMMEDIATE')
    prune_observations(conn, (NOW + timedelta(days=1)).isoformat())
    conn.commit()
    assert conn.execute('SELECT count(*) FROM quality_article_contents').fetchone()[0] == 0
    conn.close()


def test_scan_expiry_fixes_mixed_timezone_decisions_without_removing_research(tmp_path):
    from stock_watch.analyzer import FakeAnalyzer
    from stock_watch.research import ResearchStore
    from stock_watch.subscription_monitor import SubscriptionMonitorService
    from stock_watch.subscriptions import MemberRegistry
    from test_research import document

    path = tmp_path / 'expiry.sqlite'
    conn = connect(path)
    init_db(conn)
    registry = MemberRegistry(conn, 'synthetic-expiry')
    member = registry.add('synthetic-owner')
    registry.assign_legacy_owner(member.user_id)
    doc = document()
    stored = ResearchStore(conn).append_baseline(doc, doc['as_of'])
    times = (NOW - timedelta(days=30, hours=6), NOW - timedelta(days=30), NOW - timedelta(days=29))
    for stamp in times:
        observed = QualityStore(conn).observe(article(), stamp)
        conn.execute('''INSERT INTO quality_decisions(canonical_id,revision_key,rule_version,kind,reason,mode,decided_at)
                        VALUES(?,?,'2','unknown','synthetic','expired',?)''',
                     (observed.key,revision_key(observed),stamp.isoformat()))
    class Empty:
        def fetch_target(self, target, **kwargs):
            return []
    analyzer = FakeAnalyzer()
    service = SubscriptionMonitorService(path, Empty(), analyzer, corp_id='synthetic-expiry', environ={'MONITOR_ENABLED':'false'})
    assert service.run_once(now=NOW, force=True).status == 'succeeded'
    assert conn.execute('SELECT count(*) FROM quality_decisions').fetchone()[0] == 2
    assert conn.execute('SELECT count(*) FROM quality_observation_records').fetchone()[0] == 2
    assert ResearchStore(conn).get_baseline('example') == stored
    assert not analyzer.calls
    conn.close()
