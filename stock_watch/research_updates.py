"""Bounded, durable research intake. No network or notification side effects."""
from __future__ import annotations

import hashlib
import json
import re
import uuid
import time
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from urllib.parse import urlsplit

from .research import ResearchStore, SECTIONS, _validate, _time, _keys
from .research_daily import DAILY_CONTRACT, DailyInputError, daily_item, daily_key
from .research_delta import brief, merge_delta
from .research_progress import check_plan, covered_through

REPORT_PATHS = {'gigadevice':'/stocks/603986.SH', 'alibaba':'/stocks/9988.HK', 'smic':'/stocks/688981.SH'}

_VALIDATION_CODES = {
    'invalid research fields': 'invalid_research_fields',
    'unsupported research schema': 'unsupported_research_schema',
    'future baseline': 'future_baseline',
    'timestamp required': 'timestamp_required',
    'invalid timestamp': 'invalid_timestamp',
    'timezone required': 'timezone_required',
    'nonempty bounded text required': 'invalid_text',
    'securities required': 'securities_required',
    'invalid stable security symbol': 'invalid_security_symbol',
    'invalid market': 'invalid_market',
    'invalid currency': 'invalid_currency',
    'sources must be a list': 'invalid_sources',
    'public source URL required': 'invalid_source_url',
    'duplicate evidence ID': 'duplicate_evidence_id',
    'source time ordering or cutoff violated': 'source_time_ordering',
    'unknown evidence reference': 'unknown_evidence_reference',
    'statements must be a list': 'invalid_statements',
    'invalid statement kind': 'invalid_statement_kind',
    'facts require evidence': 'fact_evidence_required',
    'metrics must be a list': 'invalid_metrics',
    'metrics require integer or exact decimal string': 'metric_requires_exact_number',
    'invalid decimal metric': 'invalid_decimal_metric',
    'nonfinite metric': 'nonfinite_metric',
    'metric evidence required': 'metric_evidence_required',
    'research tables must be lists': 'invalid_research_tables',
    'invalid financial review': 'invalid_financial_review',
    'unsupported prediction capability': 'unsupported_prediction_capability',
    'empty research delta': 'empty_delta',
    'duplicate source URL': 'duplicate_source_url',
    'delta source not checked': 'delta_source_not_checked',
    'delta source not cited by fact': 'delta_source_not_cited_by_fact',
    'delta fact requires new evidence': 'delta_fact_requires_new_evidence',
    'delta metric requires new evidence': 'delta_metric_requires_new_evidence',
    'expanded document too large': 'expanded_document_too_large',
}
_READINESS_REASONS = {
    'missing_evidenced_monitor_mapping', 'latest_financial_period_not_reconciled',
    'missing_evidenced_core_assumption',
    *('missing_section_statement:' + name for name in SECTIONS),
    *('unverified_core_section:' + name for name in SECTIONS),
}


def _validation_details(document, *, error=None, readiness=None):
    details = {}
    if error is not None:
        details['validation_code'] = _VALIDATION_CODES.get(str(error), 'invalid_document')
    if readiness is not None:
        details['readiness_reasons'] = [reason for reason in readiness['reasons']
                                       if reason in _READINESS_REASONS]
    if not isinstance(document, dict):
        return details
    review = document.get('financial_review')
    if not isinstance(review, dict):
        review = {}
    sections = document.get('sections')
    financial = sections.get('financial_quality') if isinstance(sections, dict) else None
    if not isinstance(financial, dict):
        financial = {}
    sources = document.get('sources')
    sources = sources if isinstance(sources, list) else []
    facts = financial.get('statements')
    facts = facts if isinstance(facts, list) else []
    metrics = financial.get('metrics')
    metrics = metrics if isinstance(metrics, list) else []
    source_id, period = review.get('source_id'), review.get('period')
    def references(item):
        return (isinstance(item, dict) and isinstance(item.get('evidence_ids'), list)
                and isinstance(source_id, str) and source_id in item['evidence_ids'])
    details['financial_review_links'] = {
        'review_present': bool(review),
        'latest_available_checked': review.get('latest_available_checked') is True,
        'source_exists': any(isinstance(source, dict) and source.get('id') == source_id
                             for source in sources) if isinstance(source_id, str) else False,
        'fact_references_source': any(references(fact) and fact.get('kind') == 'fact' for fact in facts),
        'metric_references_source': any(references(metric) for metric in metrics),
        'metric_matches_period': any(references(metric) and metric.get('period') == period for metric in metrics),
    }
    return details

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS research_update_runs (
 principal TEXT NOT NULL, run_id TEXT NOT NULL, payload_hash TEXT NOT NULL,
 as_of TEXT NOT NULL, dry_run INTEGER NOT NULL, created_at TEXT NOT NULL,
 PRIMARY KEY(principal,run_id));
CREATE TABLE IF NOT EXISTS research_update_items (
 id INTEGER PRIMARY KEY, principal TEXT NOT NULL, run_id TEXT NOT NULL,
 company_id TEXT NOT NULL, payload_json TEXT NOT NULL, status TEXT NOT NULL,
 error_code TEXT, lease_token TEXT, lease_until TEXT, receipt_json TEXT,
 UNIQUE(principal,run_id,company_id));
CREATE TABLE IF NOT EXISTS research_update_checks (
 company_id TEXT PRIMARY KEY, last_checked TEXT, last_updated TEXT,
 covered_through TEXT, gaps_json TEXT NOT NULL DEFAULT '[]');
"""


class ResearchUpdateError(ValueError):
    def __init__(self, code, status=400):
        self.code, self.status = code, status
        super().__init__(code)


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _hash(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def semantic_hash(document):
    """Version one: set ordering and collection timestamps carry no meaning."""
    def normalize(value, root=False):
        if isinstance(value, dict):
            return {k: normalize(v) for k, v in value.items()
                    if k != 'ingested_at' and not (root and k == 'as_of')}
        if isinstance(value, list):
            return sorted((normalize(v) for v in value), key=_json)
        return value
    return _hash({'normalization_version': 1, 'document': normalize(document, True)})


def _now(value):
    return value or datetime.now(timezone.utc).isoformat()


def _identity(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,99}', value):
        raise ResearchUpdateError('invalid_identifier')


def _bounded(value, depth=0, count=None):
    if count is None:
        count = [0]
    count[0] += 1
    if depth > 40 or count[0] > 150000:
        raise ValueError('structure_limit')
    if isinstance(value, dict):
        for key, child in value.items():
            if not isinstance(key,str):
                raise ValueError('invalid_key')
            _bounded(child,depth+1,count)
    elif isinstance(value,list):
        for child in value:
            _bounded(child,depth+1,count)


class ResearchUpdates:
    def __init__(self, conn, allowed_companies=('gigadevice', 'alibaba', 'smic')):
        if (not isinstance(allowed_companies,(list,tuple)) or not allowed_companies
                or any(not isinstance(c,str) or c not in REPORT_PATHS for c in allowed_companies)
                or len(set(allowed_companies)) != len(allowed_companies)):
            raise ResearchUpdateError('company_not_allowed')
        self.conn = conn
        self.allowed_companies = tuple(allowed_companies)
        self.store = ResearchStore(conn)

    @contextmanager
    def _transaction(self, write=True):
        if self.conn.in_transaction:
            raise ResearchUpdateError('transaction_in_progress', 409)
        self.conn.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        try:
            yield
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise

    def _coverage_anchor(self, company_id, base, water):
        if water:
            return water
        previous = self.conn.execute("""SELECT json_extract(receipt_json,'$.coverage_anchor')
            FROM research_update_items WHERE company_id=?
            AND status IN ('completed','committed_export_pending','no_change','incomplete')
            AND json_type(receipt_json,'$.coverage_anchor')='text'
            ORDER BY id DESC LIMIT 1""", (company_id,)).fetchone()
        if previous:
            return previous[0]
        return base['as_of'] if base else None

    def snapshot(self, company_ids=None, full=False, now=None, *, principal=None):
        now = _now(now)
        ids = self.allowed_companies if company_ids is None else company_ids
        if (type(full) is not bool or not isinstance(ids,(list,tuple))
                or any(not isinstance(cid,str) or cid not in self.allowed_companies for cid in ids)
                or len(set(ids)) != len(ids)):
            raise ResearchUpdateError('company_not_allowed')
        with self._transaction(False):
            companies = []
            for cid in ids:
                base = self.store.get_baseline(cid)
                check = self.conn.execute('SELECT last_checked,last_updated,covered_through,gaps_json FROM research_update_checks WHERE company_id=?', (cid,)).fetchone()
                item = dict(company_id=cid, report_path=REPORT_PATHS[cid], version=base['version'] if base else None,
                            hash=base['content_hash'] if base else None,
                            semantic_hash=semantic_hash(base['document']) if base else None,
                            as_of=base['as_of'] if base else None,
                            last_checked=check[0] if check else None,
                            last_updated=(check[1] if check else None) or (base['created_at'] if base else None),
                            verified_through=check[2] if check else None,
                            gaps=json.loads(check[3]) if check else [])
                if full:
                    item['document'] = base['document'] if base else None
                elif base:
                    item['brief'] = brief(base['document'])
                if base:
                    item['daily_key'] = daily_key(cid, base['version'], now)
                item['verified_from'] = self._coverage_anchor(cid, base, item['verified_through'])
                item['covered_through'] = covered_through(self.conn, cid, item['verified_through'])
                item['window_from'] = item['covered_through'] or item['verified_from']
                item['lookback_start'] = (_time(item['window_from'])-timedelta(days=7)).isoformat() if item['window_from'] else None
                attempt = self.conn.execute("""SELECT i.status,i.error_code,r.as_of,r.created_at,
                    json_extract(i.payload_json,'$.result'),i.receipt_json,i.principal,i.run_id
                    FROM research_update_items i JOIN research_update_runs r USING(principal,run_id)
                    WHERE i.company_id=? ORDER BY i.id DESC LIMIT 1""", (cid,)).fetchone()
                item['last_attempt'] = None
                if attempt:
                    item['last_attempt'] = dict(status=attempt[0],error_code=attempt[1],as_of=attempt[2],
                                                created_at=attempt[3],result=attempt[4])
                    if principal is not None and principal == attempt[6]:
                        item['last_attempt']['run_id'] = attempt[7]
                    receipt = json.loads(attempt[5]) if attempt[5] else {}
                    item['last_attempt']['success'] = attempt[0] in ('completed', 'no_change')
                    for key in ('committed','exported','coverage_complete','daily_kind','check_recorded','outcome','validation_code',
                                'readiness_reasons','financial_review_links'):
                        if key in receipt:
                            item['last_attempt'][key] = receipt[key]
                companies.append(item)
        return dict(contract_version=1, server_time=now, allowed_companies=list(self.allowed_companies), companies=companies,
                    research_standard={'document_schema_version':1,'sections':list(SECTIONS),'prediction_supported':False},
                    update_contract={
                        'daily_shortcut': DAILY_CONTRACT,
                        'required':['contract_version','run_id','as_of','items'],
                        'item_required':['company_id','expected_base_hash','result','coverage','summary'],
                        'results':['UPDATE','NO_CHANGE','MISSING','INCOMPLETE'],
                        'coverage_required':['from','through','complete','sources','gaps'],
                        'coverage_sources':'List of {url,status} for URLs actually read or tried. status is ok or failed. Keep unresolved gaps in a list of strings.',
                        'expected_base_hash':'snapshot.hash; null only for absent baseline',
                        'document':'UPDATE requires exactly one of document (full schema 1) or delta (additions to an existing hash). Omit both for other results.',
                        'delta':'Use sources and sections only, optionally financial_review for a new report. Each new source URL must be new and listed as ok in coverage.sources. Each new source id must support a new fact. Each added fact or metric must cite new evidence. sections maps section names to statements and/or metrics lists. Statements: kind, text, evidence_ids. No removals or identity edits. Server merges and validates the complete baseline.',
                        'partial_update':'Verified changes can be published with gaps. A recorded NO_CHANGE or MISSING succeeds without a version. Use MISSING with a concrete gap or failed source. INCOMPLETE is for unfinished work.',
                        'progress':'Use window_from for daily work and lookback_start for late filings. covered_through advances on contiguous attempted checks. verified_through advances only on an explicit complete, gap-free review starting at or before verified_from. Optional coverage.resolved_gaps lists exact snapshot gaps fully resolved with successful evidence. Unresolved history remains independent of daily success.',
                        'success':'Require status=completed and success=true. outcome is checked, missing or updated. Only committed AND exported mean a published revision. coverage_complete describes historical verification, not run success.',
                        'source_requirements':'Each document source requires id,url,title,published_at,available_at,ingested_at,locator. Times must be timezone-aware; published_at may be null; published_at<=available_at<=ingested_at<=server time and available_at<=document.as_of.',
                        'metric_requirements':'Each metric requires name,value (integer or exact decimal string),period,unit,currency,basis and existing evidence_ids.',
                        'financial_review_requirements':'To preserve fundamental readiness, financial_review.source_id must exist and be cited by a financial_quality fact and a metric with period equal to financial_review.period; latest_available_checked must be true. Existing fundamental readiness cannot regress.',
                    })

    def _prepare_daily(self, principal, request, request_hash, now):
        key = request['daily']
        if not isinstance(key, str) or len(key) > 64:
            raise ResearchUpdateError('invalid_daily_key')
        cid = key.partition('.')[0]
        if cid not in self.allowed_companies:
            raise ResearchUpdateError('company_not_allowed')
        run_id = f'daily-{cid}-{request_hash[:32]}'
        with self._transaction(False):
            # Resolve retries before checking date or version. Both can change
            # between a successful write and a client retrying a lost response.
            existing = self.conn.execute(
                'SELECT payload_hash FROM research_update_runs WHERE principal=? AND run_id=?',
                (principal, run_id)).fetchone()
            if existing:
                if existing[0] != request_hash:
                    raise ResearchUpdateError('run_id_conflict', 409)
                return None, self._get_status(principal, run_id)
            base = self.store.get_baseline(cid)
            if not base or key != daily_key(cid, base['version'], now):
                raise ResearchUpdateError('stale_daily_key', 409)
            check = self.conn.execute(
                'SELECT covered_through FROM research_update_checks WHERE company_id=?', (cid,)).fetchone()
            verified = check[0] if check else None
            anchor = covered_through(self.conn, cid, verified) or self._coverage_anchor(cid, base, verified)
        try:
            kind, item = daily_item(request, cid, base, anchor, now)
        except DailyInputError as exc:
            raise ResearchUpdateError(str(exc)) from None
        except (ValueError, TypeError, KeyError):
            raise ResearchUpdateError('invalid_daily_fields') from None
        return kind, dict(contract_version=1, run_id=run_id, as_of=now, items=[item])

    def submit(self, principal, payload, *, apply_enabled=False, now=None):
        now = _now(now)
        _identity(principal)
        daily_kind = request_hash = None
        try:
            _bounded(payload)
            if isinstance(payload, dict) and 'daily' in payload:
                if len(_json(payload).encode()) > 4194304:
                    raise ValueError()
                request_hash = _hash(payload)
                daily_kind, payload = self._prepare_daily(principal, payload, request_hash, now)
                if daily_kind is None:
                    return payload
            _keys(payload, ('contract_version','run_id','as_of','items'), ('contract_version','run_id','as_of','items'))
            if type(payload['contract_version']) is not int or payload['contract_version'] != 1:
                raise ValueError()
            _identity(payload['run_id'])
            if _time(payload['as_of']) > _time(now):
                raise ValueError()
            items = payload['items']
            if not isinstance(items, list) or not 1 <= len(items) <= len(self.allowed_companies):
                raise ValueError()
            seen = set()
            for item in items:
                required = ('company_id','expected_base_hash','result','coverage','summary')
                _keys(item, (*required,'document','delta'), required)
                cid = item['company_id']
                if cid not in self.allowed_companies or cid in seen:
                    raise ValueError()
                seen.add(cid)
                if (item['result'] not in ('UPDATE','NO_CHANGE','MISSING','INCOMPLETE')
                        or len({'document','delta'}.intersection(item)) != int(item['result'] == 'UPDATE')):
                    raise ValueError()
                digest = item['expected_base_hash']
                if 'delta' in item and (not isinstance(item['delta'], dict) or digest is None):
                    raise ValueError()
                if digest is not None and (not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest)):
                    raise ValueError()
                if not isinstance(item['summary'], str) or len(item['summary']) > 20000:
                    raise ValueError()
                coverage = item['coverage']
                required_coverage = ('from','through','complete','sources','gaps')
                _keys(coverage, (*required_coverage, 'resolved_gaps'), required_coverage)
                if not _time(coverage['from']) <= _time(coverage['through']) <= _time(payload['as_of']):
                    raise ValueError()
                if type(coverage['complete']) is not bool or not isinstance(coverage['sources'], list) or len(coverage['sources']) > 1000:
                    raise ValueError()
                if not isinstance(coverage['gaps'], list) or len(coverage['gaps']) > 1000 or any(not isinstance(g,str) or not g.strip() or len(g)>20000 for g in coverage['gaps']):
                    raise ValueError()
                for source in coverage['sources']:
                    _keys(source, ('url','status'), ('url','status'))
                    if not isinstance(source['url'],str) or len(source['url']) > 4096:
                        raise ValueError()
                    url = urlsplit(source['url'])
                    if url.scheme not in ('http','https') or not url.hostname or url.username or url.password or source['status'] not in ('ok','failed'):
                        raise ValueError()
                failed = any(s['status'] == 'failed' for s in coverage['sources'])
                if item['result'] == 'MISSING' and (coverage['complete'] or not (coverage['gaps'] or failed)):
                    raise ValueError()
                if 'resolved_gaps' in coverage:
                    resolved = coverage['resolved_gaps']
                    if (item['result'] not in ('UPDATE','NO_CHANGE') or not coverage['sources'] or failed
                            or not item['summary'].strip() or not isinstance(resolved, list)
                            or not 1 <= len(resolved) <= 1000
                            or any(not isinstance(g, str) or not g.strip() or len(g)>20000 for g in resolved)
                            or len(set(resolved)) != len(resolved) or set(resolved).intersection(coverage['gaps'])):
                        raise ValueError()
            encoded = _json(payload)
            if len(encoded.encode()) > 4194304:
                raise ValueError()
        except ResearchUpdateError as exc:
            if exc.code == 'invalid_identifier':
                raise ResearchUpdateError('invalid_payload') from None
            raise
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
            raise ResearchUpdateError('invalid_payload') from None
        if daily_kind:
            # Internal marker only. The standard contract rejects it from clients.
            items[0]['_daily_kind'] = daily_kind
        else:
            request_hash = _hash(payload)
        with self._transaction():
            old = self.conn.execute('SELECT payload_hash FROM research_update_runs WHERE principal=? AND run_id=?', (principal,payload['run_id'])).fetchone()
            if old:
                if old[0] != request_hash:
                    raise ResearchUpdateError('run_id_conflict',409)
            else:
                self.conn.execute('INSERT INTO research_update_runs VALUES (?,?,?,?,?,?)', (principal,payload['run_id'],request_hash,payload['as_of'],int(not apply_enabled),now))
                for item in items:
                    if item['coverage']['complete']:
                        # A full review may clear pending gaps. Fence out changes
                        # queued concurrently, even when the base hash is stable.
                        state = self.conn.execute(
                            'SELECT gaps_json FROM research_update_checks WHERE company_id=?',
                            (item['company_id'],)).fetchone()
                        item = dict(item, _prior_gaps_hash=_hash(json.loads(state[0]) if state else []))
                    self.conn.execute("INSERT INTO research_update_items(principal,run_id,company_id,payload_json,status) VALUES (?,?,?,?,'queued')", (principal,payload['run_id'],item['company_id'],_json(item)))
        return self.get_status(principal,payload['run_id'])

    def get_status(self, principal, run_id):
        with self._transaction(False):
            return self._get_status(principal,run_id)

    def _get_status(self, principal, run_id):
        _identity(principal)
        _identity(run_id)
        run = self.conn.execute('SELECT as_of,dry_run FROM research_update_runs WHERE principal=? AND run_id=?', (principal,run_id)).fetchone()
        if not run:
            raise ResearchUpdateError('run_not_found',404)
        items = []
        for row in self.conn.execute('SELECT company_id,status,error_code,receipt_json FROM research_update_items WHERE principal=? AND run_id=? ORDER BY id', (principal,run_id)):
            items.append(dict(company_id=row[0],report_path=REPORT_PATHS[row[0]],status=row[1],error_code=row[2],
                              success=row[1] in ('completed', 'no_change'), **(json.loads(row[3]) if row[3] else {})))
        statuses = {i['status'] for i in items}
        state = 'queued' if statuses == {'queued'} else ('running' if statuses & {'queued','running'} else ('committed_export_pending' if 'committed_export_pending' in statuses else ('partial_success' if len(statuses)>1 else next(iter(statuses)))))
        success = all(i['success'] for i in items)
        return dict(contract_version=1,run_id=run_id,as_of=run[0],dry_run=bool(run[1]),status=state,
                    success=success, items=items)

    def process_one(self, *, now=None, apply_enabled=False, before_apply=None, exporter=None):
        now = _now(now)
        started = time.monotonic()
        token = uuid.uuid4().hex
        until = (_time(now) + timedelta(minutes=5)).isoformat()
        with self._transaction():
            rows = self.conn.execute("SELECT i.id,i.principal,i.run_id,i.company_id,i.payload_json,i.status,r.as_of,r.dry_run,i.lease_until FROM research_update_items i JOIN research_update_runs r USING(principal,run_id) WHERE i.status IN ('queued','running','committed_export_pending') ORDER BY CASE WHEN i.status='committed_export_pending' THEN 1 ELSE 0 END,i.id").fetchall()
            row = next((r for r in rows if not r[8] or _time(r[8]) <= _time(now)), None)
            if row is None:
                return False
            self.conn.execute('UPDATE research_update_items SET lease_token=?,lease_until=?,status=? WHERE id=?', (token,until,'committed_export_pending' if row[5]=='committed_export_pending' else 'running',row[0]))
        if row[5] == 'committed_export_pending':
            self._export(row[0],row[3],token,exporter,now,started)
            return True
        item = json.loads(row[4])
        cid = row[3]
        status, error = None, None
        details, readiness, changed = {}, None, False
        base = None
        try:
            base = self.store.get_baseline(cid)
        except Exception:
            status, error = 'failed', 'baseline_read_failed'
        matches = (base['content_hash'] if base else None) == item['expected_base_hash']
        if status is None and 'delta' in item:
            if not matches or not base:
                status, error = 'conflict', 'base_hash_conflict'
            else:
                try:
                    document = merge_delta(base['document'], item['delta'], row[6], item['coverage'])
                    _bounded(document)
                    if len(_json(document).encode()) > 4194304:
                        raise ValueError('expanded document too large')
                    item['document'] = document
                except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
                    status, error = 'failed', 'document_validation_failed'
                    details = _validation_details(None, error=exc)
        if status is None and item['result'] == 'UPDATE':
            try:
                readiness = _validate(item['document'],now)
            except Exception as exc:
                status, error = 'failed', 'document_validation_failed'
                details = _validation_details(item['document'], error=exc)
            if status is None and item['document']['company']['company_id'] != cid:
                status, error = 'failed', 'document_identity_mismatch'
            if status is None and _time(item['document']['as_of']) != _time(row[6]):
                status, error = 'failed', 'document_cutoff_mismatch'
        if status is None:
            try:
                changed = item['result']=='UPDATE' and (not base or semantic_hash(base['document']) != semantic_hash(item['document']))
            except Exception:
                status, error = 'failed', 'baseline_read_failed'
        stale = False
        if status is None and item['result']=='UPDATE' and base:
            stale = _time(item['document']['as_of']) < _time(base['as_of'])
        if (status is None and matches and item['result']=='UPDATE' and base
                and ((base['readiness']['fundamental'] and not readiness['fundamental'])
                     or ('financial_review' in item.get('delta', {})
                         and 'latest_financial_period_not_reconciled' in readiness['reasons']))):
            status, error = 'failed', 'research_readiness_regression'
            details = _validation_details(item['document'], readiness=readiness)
        if status is None and matches and not stale and changed and not row[7] and apply_enabled and before_apply:
            try:
                before_apply(cid)
            except Exception:
                status, error = 'failed', 'backup_failed'
        with self._transaction():
            lease = self.conn.execute('SELECT lease_token,lease_until FROM research_update_items WHERE id=?',(row[0],)).fetchone()
            effective_now = _time(now) + timedelta(seconds=time.monotonic() - started)
            if lease[0] != token or _time(lease[1]) <= effective_now:
                return True
            try:
                base = self.store.get_baseline(cid)
            except Exception:
                base = None
                status, error = 'failed', 'baseline_read_failed'
            old_hash = base['content_hash'] if base else None
            coverage = item['coverage']
            previous = self.conn.execute('SELECT covered_through,gaps_json FROM research_update_checks WHERE company_id=?',(cid,)).fetchone()
            verified = previous[0] if previous else None
            pending = json.loads(previous[1]) if previous else []
            anchor = self._coverage_anchor(cid, base, verified) or coverage['from']
            processed = covered_through(self.conn, cid, verified)
            gaps_unchanged = not pending or item.get('_prior_gaps_hash') == _hash(pending)
            plan = check_plan(item, anchor=anchor, verified=verified, processed=processed,
                              pending=pending, gaps_unchanged=gaps_unchanged)
            receipt = dict(old_version=base['version'] if base else None, old_hash=old_hash,
                           new_version=base['version'] if base else None, new_hash=old_hash,
                           committed=False, exported=False, check_recorded=False, coverage_complete=False,
                           coverage_anchor=anchor, covered_through=processed, verified_through=verified,
                           gaps=pending, **details)
            if '_daily_kind' in item:
                receipt['daily_kind'] = item['_daily_kind']
            if status is None:
                if old_hash != item['expected_base_hash']:
                    status, error = 'conflict', 'base_hash_conflict'
                elif item['result']=='UPDATE' and base and _time(item['document']['as_of']) < _time(base['as_of']):
                    status, error = 'failed', 'stale_document'
                elif item['result'] != 'UPDATE' and base is None:
                    status, error = 'incomplete', 'missing_baseline'
                elif not set(coverage.get('resolved_gaps', [])).issubset(pending):
                    status, error = 'conflict', 'gap_conflict'
                elif len(plan['gaps']) > 1000:
                    status, error = 'failed', 'gap_limit'
                elif row[7] or not apply_enabled:
                    status = 'validated'
                else:
                    status = 'completed' if plan['recorded'] else 'incomplete'
                    if changed:
                        try:
                            old_job = self.conn.execute('SELECT status FROM research_jobs WHERE company_id=?',(cid,)).fetchone()
                            base = self.store.append_baseline(item['document'],now)
                            if old_job and old_job[0] in ('needs_update','review_requested'):
                                self.conn.execute('UPDATE research_jobs SET status=? WHERE company_id=?',(old_job[0],cid))
                        except (ValueError, TypeError):
                            status, error = 'failed', 'invalid_document'
                        else:
                            status = 'committed_export_pending'
                            receipt.update(new_version=base['version'], new_hash=base['content_hash'], committed=True)
                    if status == 'incomplete':
                        receipt['gaps'] = plan['gaps']
                    elif status != 'failed':
                        updated = now if receipt['committed'] else None
                        # Keep the v7 column strict. The same transaction saves the
                        # rolling cursor in this check's immutable receipt.
                        self.conn.execute("""INSERT INTO research_update_checks VALUES (?,?,?,?,?)
                            ON CONFLICT(company_id) DO UPDATE SET last_checked=excluded.last_checked,
                            last_updated=COALESCE(excluded.last_updated,research_update_checks.last_updated),
                            covered_through=excluded.covered_through,gaps_json=excluded.gaps_json""",
                            (cid, now, updated, plan['verified'], _json(plan['gaps'])))
                        receipt.update(covered_through=plan['processed'], verified_through=plan['verified'],
                                       gaps=plan['gaps'], coverage_complete=plan['complete'],
                                       check_recorded=plan['recorded'])
                        if changed:
                            receipt['outcome'] = 'updated'
                        elif plan['recorded']:
                            receipt['outcome'] = 'missing' if plan['missing'] else 'checked'
            self.conn.execute('UPDATE research_update_items SET status=?,error_code=?,receipt_json=?,lease_until=? WHERE id=? AND lease_token=?',(status,error,_json(receipt),until if status=='committed_export_pending' else None,row[0],token))
        if status == 'committed_export_pending':
            self._export(row[0],cid,token,exporter,now,started)
        return True

    def _export(self, item_id, cid, token, exporter, now, started):
        effective_now = _time(now) + timedelta(seconds=time.monotonic()-started)
        with self._transaction(False):
            lease = self.conn.execute('SELECT lease_token,lease_until FROM research_update_items WHERE id=?',(item_id,)).fetchone()
            if not lease or lease[0] != token or not lease[1] or _time(lease[1]) <= effective_now:
                return
        if exporter is None:
            with self._transaction():
                retry_at = (effective_now + timedelta(seconds=60)).isoformat()
                self.conn.execute('UPDATE research_update_items SET lease_until=? WHERE id=? AND lease_token=?',(retry_at,item_id,token))
            return
        try:
            exporter(cid)
        except Exception:
            with self._transaction():
                retry_at = (_time(now) + timedelta(seconds=60)).isoformat()
                self.conn.execute("UPDATE research_update_items SET error_code='export_failed',lease_until=? WHERE id=? AND lease_token=?",(retry_at,item_id,token))
            return
        with self._transaction():
            row = self.conn.execute('SELECT receipt_json FROM research_update_items WHERE id=? AND lease_token=?',(item_id,token)).fetchone()
            if row:
                receipt = json.loads(row[0])
                receipt['exported'] = True
                self.conn.execute("UPDATE research_update_items SET status='completed',error_code=NULL,receipt_json=?,lease_until=NULL WHERE id=? AND lease_token=?",(_json(receipt),item_id,token))
