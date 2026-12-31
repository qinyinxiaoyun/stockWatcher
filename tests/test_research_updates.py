import copy
import pytest
from stock_watch.db import connect, init_db
from stock_watch.research import SECTIONS, ResearchStore
from stock_watch.research_updates import ResearchUpdates, ResearchUpdateError

OLD='2026-11-04T10:00:00Z'
NOW='2026-11-05T10:00:00Z'

@pytest.fixture
def queue(tmp_path):
    conn=connect(tmp_path/'test.sqlite')
    init_db(conn)
    doc=dict(schema_version=1,company=dict(company_id='gigadevice',name='GigaDevice'),securities=[dict(symbol='603986.SH',market='SH',currency='CNY')],as_of=OLD,sections={s:dict(statements=[dict(kind='unknown',text='Unknown',evidence_ids=[])]) for s in SECTIONS},sources=[],assumptions=[],monitor_mappings=[])
    ResearchStore(conn).append_baseline(doc,OLD)
    return ResearchUpdates(conn)

def payload(q,run='r1',result='UPDATE'):
    base=q.store.get_baseline('gigadevice')
    i=dict(company_id='gigadevice',expected_base_hash=base['content_hash'],result=result,coverage={'from':OLD,'through':NOW,'complete':True,'sources':[dict(url='https://example.com',status='ok')],'gaps':[]},summary='Review')
    if result=='UPDATE':
        i['document']=copy.deepcopy(base['document'])
        i['document']['as_of']=NOW
        i['document']['sections']['risks']['statements'][0]['text']='New risk'
    return dict(contract_version=1,run_id=run,as_of=NOW,items=[i])

def test_idempotence_and_principal(queue):
    p=payload(queue)
    queue.submit('svc',p,now=NOW)
    assert queue.submit('svc',p,now=NOW)['status']=='queued'
    p['items'][0]['summary']='Changed'
    with pytest.raises(ResearchUpdateError) as exc: queue.submit('svc',p,now=NOW)
    assert exc.value.status==409
    with pytest.raises(ResearchUpdateError) as exc: queue.get_status('other','r1')
    assert exc.value.status==404
    queue.submit('other',p,now=NOW)

def test_cas_across_connections(queue):
    p=payload(queue)
    queue.submit('svc',p,now=NOW,apply_enabled=True)
    other=ResearchUpdates(connect(queue.conn.execute('PRAGMA database_list').fetchone()[2]))
    p['run_id']='r2'
    other.submit('svc',p,now=NOW,apply_enabled=True)
    queue.process_one(now=NOW,apply_enabled=True,exporter=lambda c:None)
    other.process_one(now=NOW,apply_enabled=True)
    assert other.get_status('svc','r2')['status']=='conflict'
    assert len(queue.store.list_baselines())==2

def test_export_recovery(queue):
    queue.submit('svc',payload(queue),now=NOW,apply_enabled=True)
    calls=[]
    def fail(c): raise RuntimeError('sensitive error')
    queue.process_one(now=NOW,apply_enabled=True,before_apply=lambda c:calls.append(c),exporter=fail)
    assert queue.get_status('svc','r1')['status']=='committed_export_pending'
    queue.process_one(now='2026-11-05T10:01:01Z',apply_enabled=True,exporter=lambda c:None)
    assert queue.get_status('svc','r1')['status']=='completed'
    assert len(queue.store.list_baselines())==2
    assert calls==['gigadevice']

@pytest.mark.parametrize('submit_on,worker_on',[(False,True),(True,False)])
def test_dryrun(queue,submit_on,worker_on):
    queue.submit('svc',payload(queue),now=NOW,apply_enabled=submit_on)
    queue.process_one(now=NOW,apply_enabled=worker_on)
    assert queue.get_status('svc','r1')['status']=='validated'
    assert len(queue.store.list_baselines())==1

def test_failed_source_and_repair_watermark(queue):
    p=payload(queue,result='NO_CHANGE')
    p['items'][0]['coverage']['sources'][0]['status']='failed'
    queue.submit('svc',p,now=NOW,apply_enabled=True)
    queue.process_one(now=NOW,apply_enabled=True)
    snap = queue.snapshot(['gigadevice'])['companies'][0]
    assert snap['verified_through'] is None and snap['covered_through'] == NOW
    assert snap['last_attempt']['success'] and snap['last_attempt']['outcome'] == 'missing'
    assert snap['gaps'] == ['缺失链接 · https://example.com']
    queue.submit('svc',payload(queue,'r2','NO_CHANGE'),now=NOW,apply_enabled=True)
    queue.process_one(now=NOW,apply_enabled=True)
    repaired = queue.snapshot(['gigadevice'])['companies'][0]
    assert repaired['covered_through'] == repaired['verified_through'] == NOW
    assert repaired['gaps'] == []
    assert len(queue.store.list_baselines())==1

def test_time_only_and_expired_lease(queue):
    p=payload(queue)
    p['items'][0]['document']=copy.deepcopy(queue.store.get_baseline('gigadevice')['document'])
    p['items'][0]['document']['as_of']=NOW
    queue.submit('svc',p,now=NOW,apply_enabled=True)
    queue.conn.execute("UPDATE research_update_items SET status='running',lease_token='dead',lease_until=?",(OLD,))
    queue.process_one(now=NOW,apply_enabled=True)
    assert queue.get_status('svc','r1')['status']=='completed'
    assert queue.get_status('svc','r1')['items'][0]['outcome']=='checked'
    assert len(queue.store.list_baselines())==1

def test_bad_document(queue):
    p=payload(queue)
    p['items'][0]['document']['shell']='unsafe'
    queue.submit('svc',p,now=NOW,apply_enabled=True)
    queue.process_one(now=NOW,apply_enabled=True)
    assert queue.get_status('svc','r1')['status']=='failed'

def test_export_failure_does_not_starve_queued(queue):
    queue.submit('svc',payload(queue),now=NOW,apply_enabled=True)
    def fail(c): raise OSError('private error')
    queue.process_one(now=NOW,apply_enabled=True,exporter=fail)
    queue.submit('other',payload(queue,'r2','NO_CHANGE'),now=NOW,apply_enabled=True)
    queue.process_one(now=NOW,apply_enabled=True,exporter=fail)
    assert queue.get_status('other','r2')['status']=='completed'
    assert not queue.process_one(now=NOW,apply_enabled=True,exporter=fail)

def test_slow_backup_loses_fence(queue,monkeypatch):
    clock=[0]
    monkeypatch.setattr('stock_watch.research_updates.time.monotonic',lambda:clock[0])
    queue.submit('svc',payload(queue),now=NOW,apply_enabled=True)
    def slow(c):
        assert not queue.conn.in_transaction
        clock[0]=301
    queue.process_one(now=NOW,apply_enabled=True,before_apply=slow)
    assert len(queue.store.list_baselines())==1
    assert queue.get_status('svc','r1')['status']=='running'
    queue.process_one(now='2026-11-05T10:06:00Z',apply_enabled=True,exporter=lambda c:None)
    assert len(queue.store.list_baselines())==2

def test_review_requested_survives_append(queue):
    queue.conn.execute("UPDATE research_jobs SET status='needs_update' WHERE company_id='gigadevice'")
    queue.submit('svc',payload(queue),now=NOW,apply_enabled=True)
    queue.process_one(now=NOW,apply_enabled=True)
    assert queue.store.list_jobs()[0]['status']=='needs_update'

def test_partial_company_failure(queue):
    p=payload(queue)
    p['items'][0]['document']['shell']='unsafe'
    other=copy.deepcopy(p['items'][0])
    other['company_id']='alibaba'
    other['expected_base_hash']=None
    other['document'].pop('shell')
    other['document']['company']=dict(company_id='alibaba',name='Alibaba')
    other['document']['securities']=[dict(symbol='9988.HK',market='HK',currency='HKD')]
    p['items'].append(other)
    queue.submit('svc',p,now=NOW,apply_enabled=True)
    queue.process_one(now=NOW,apply_enabled=True)
    queue.process_one(now=NOW,apply_enabled=True,exporter=lambda c:None)
    assert queue.get_status('svc','r1')['status']=='partial_success'
    assert queue.store.get_baseline('alibaba')

def test_export_keeps_lease_during_callback(queue):
    queue.submit('svc',payload(queue),now=NOW,apply_enabled=True)
    other=ResearchUpdates(connect(queue.conn.execute('PRAGMA database_list').fetchone()[2]))
    def export(cid):
        assert not queue.conn.in_transaction
        assert not other.process_one(now=NOW,apply_enabled=True,exporter=lambda c:None)
    queue.process_one(now=NOW,apply_enabled=True,exporter=export)
    assert queue.get_status('svc','r1')['status']=='completed'

def test_schema_five_upgrade_keeps_history_and_configuration(tmp_path):
    from stock_watch.research import SCHEMA_SQL
    conn=connect(tmp_path/'old.sqlite')
    init_db(conn)
    # Remove only v6 tables to reproduce the actual v5 schema, retain all v5 data.
    for table in ('research_update_items','research_update_runs','research_update_checks'):
        conn.execute('DROP TABLE '+table)
    conn.execute('PRAGMA user_version=5')
    conn.execute("UPDATE app_meta SET value='5' WHERE key='schema_version'")
    conn.execute("INSERT INTO research_companies VALUES ('gigadevice','Original')")
    conn.execute("INSERT INTO research_baselines(company_id,version,as_of,created_at,content_hash,document_json,readiness_json) VALUES ('gigadevice',1,?,?,?,'{}','{}')",(OLD,OLD,'a'*64))
    config=tuple(conn.execute('SELECT * FROM config_state').fetchone())
    history=tuple(conn.execute('SELECT * FROM research_baselines').fetchone())
    init_db(conn)
    assert conn.execute('PRAGMA user_version').fetchone()[0]==7
    assert tuple(conn.execute('SELECT * FROM config_state').fetchone())==config
    assert tuple(conn.execute('SELECT * FROM research_baselines').fetchone())==history
    assert conn.execute('SELECT COUNT(*) FROM research_update_items').fetchone()[0]==0

def test_mcp_payload_depth_and_url_bounds(queue):
    p=payload(queue)
    deep={}
    for _ in range(45): deep={'nested':deep}
    p['items'][0]['document']=deep
    with pytest.raises(ResearchUpdateError): queue.submit('svc',p,now=NOW)
    p=payload(queue)
    p['items'][0]['coverage']['sources'][0]['url']='https://example.com/'+('x'*4096)
    with pytest.raises(ResearchUpdateError): queue.submit('svc',p,now=NOW)

def test_report_paths_and_snapshot_types(queue):
    assert queue.snapshot(['gigadevice'])['companies'][0]['report_path']=='/stocks/603986.SH'
    result=queue.submit('svc',payload(queue),now=NOW)
    assert result['items'][0]['report_path']=='/stocks/603986.SH'
    for ids in ('gigadevice', 7, {}, ['gigadevice','gigadevice'], [None], [['gigadevice']]):
        with pytest.raises(ResearchUpdateError): queue.snapshot(ids)
    for full in (None,1,'true'):
        with pytest.raises(ResearchUpdateError): queue.snapshot(full=full)
    with pytest.raises(ResearchUpdateError): ResearchUpdates(queue.conn,['gigadevice','gigadevice'])


@pytest.fixture
def fundamental_queue(queue):
    document = copy.deepcopy(queue.store.get_baseline('gigadevice')['document'])
    source_id = 'synthetic-financial-report'
    document['sources'] = [dict(id=source_id, url='https://example.com/research',
        title='Synthetic offline financial report', published_at=OLD,
        available_at=OLD, ingested_at=OLD, locator='Synthetic fixture')]
    for name in ('business_model', 'earnings_drivers', 'financial_quality', 'risks'):
        document['sections'][name]['statements'] = [dict(
            kind='fact', text='Synthetic evidenced statement', evidence_ids=[source_id])]
    document['financial_review'] = dict(period='2026H1', source_id=source_id, latest_available_checked=True)
    document['sections']['financial_quality']['metrics'] = [dict(name='Synthetic revenue',
        value='100', period='2026H1', unit='元', currency='CNY', basis='Synthetic consolidated data',
        evidence_ids=[source_id])]
    document['assumptions'] = [dict(hypothesis='Synthetic hypothesis',
        support_evidence_ids=[source_id], counter_evidence='Synthetic counter evidence',
        review_condition='Synthetic review condition')]
    document['monitor_mappings'] = [dict(event='Synthetic event', business='Synthetic business',
        metric='Synthetic revenue', transmission='Synthetic mechanism', verify='Synthetic evidence',
        evidence_ids=[source_id])]
    record = queue.store.append_baseline(document, OLD)
    assert record['readiness']['fundamental']
    return queue


def delta_payload(q, run='increment'):
    p = payload(q, run)
    item = p['items'][0]
    del item['document']
    source = dict(id='event', title='Synthetic filing', url='https://example.com/new-filing',
                  published_at=NOW, available_at=NOW, ingested_at=NOW, locator='Table 2')
    item['coverage'].update(complete=False, gaps=['Peer releases pending'],
                            sources=[dict(url=source['url'], status='ok')])
    fact = dict(kind='fact', text='New filing fact', evidence_ids=['event'])
    item['delta'] = dict(sources=[source], sections=dict(governance=dict(statements=[fact])))
    return p


def test_delta_round_trip_preserves_history_and_principal_scope(fundamental_queue):
    q = fundamental_queue
    old = q.store.get_baseline('gigadevice')
    p = delta_payload(q)
    q.submit('svc', p, apply_enabled=True, now=NOW)
    assert 'run_id' not in q.snapshot(principal='other')['companies'][0]['last_attempt']
    own = q.snapshot(principal='svc')['companies'][0]['last_attempt']
    assert own['run_id'] == 'increment' and own['status'] == 'queued'
    backups, exported = [], []
    q.process_one(now=NOW, apply_enabled=True, before_apply=backups.append,
                  exporter=lambda cid: exported.append(q.store.get_baseline(cid)['document']))
    receipt = q.submit('svc', p, apply_enabled=True, now=NOW)['items'][0]
    assert receipt['committed'] and receipt['exported'] and not receipt['coverage_complete']
    assert receipt['coverage_anchor'] == OLD and receipt['verified_through'] is None
    assert receipt['covered_through'] == NOW
    assert receipt['new_version'] == old['version'] + 1 and backups == ['gigadevice']
    expected = copy.deepcopy(old['document'])
    expected['as_of'] = NOW
    expected['sources'].append(p['items'][0]['delta']['sources'][0])
    expected['sections']['governance']['statements'].append(
        dict(kind='fact', text='New filing fact', evidence_ids=['event']))
    assert exported == [expected]
    assert not q.process_one(now=NOW, apply_enabled=True)
    snapshot = q.snapshot(['gigadevice'], now=NOW)
    assert snapshot['server_time'] == NOW
    summary = snapshot['companies'][0]
    assert 'document' not in summary and 'run_id' not in summary['last_attempt']
    assert summary['brief']['financial_review'] == old['document']['financial_review']
    assert summary['brief']['recent_facts']['governance'] == 'New filing fact'
    assert summary['brief']['source_count'] == 2
    assert q.snapshot(['gigadevice'], full=True)['companies'][0]['document'] == expected


@pytest.mark.parametrize('mutation,code', [
    ('extra', 'invalid_research_fields'), ('bad_section', 'invalid_research_fields'),
    ('old_url', 'duplicate_source_url'), ('unread', 'delta_source_not_checked'),
    ('uncited', 'delta_source_not_cited_by_fact'), ('unknown', 'unknown_evidence_reference'),
    ('future', 'source_time_ordering'), ('duplicate_id', 'duplicate_evidence_id'),
    ('invalid_metric', 'metric_requires_exact_number'),
])
def test_delta_failure_keeps_prior_baseline(fundamental_queue, mutation, code):
    q = fundamental_queue
    old = q.store.get_baseline('gigadevice')
    p = delta_payload(q)
    item = p['items'][0]
    delta = item['delta']
    source = delta['sources'][0]
    fact = delta['sections']['governance']['statements'][0]
    if mutation == 'extra':
        delta['company'] = {'company_id': 'smic'}
    elif mutation == 'bad_section':
        delta['sections']['other'] = {}
    elif mutation == 'old_url':
        source['url'] = item['coverage']['sources'][0]['url'] = old['document']['sources'][0]['url'] + '#p2'
    elif mutation == 'unread':
        item['coverage']['sources'][0]['status'] = 'failed'
    elif mutation == 'uncited':
        fact['kind'] = 'inference'
    elif mutation == 'unknown':
        fact['evidence_ids'].append('made-up')
    elif mutation == 'future':
        source['available_at'] = '2027-01-01T00:00:00Z'
    elif mutation == 'duplicate_id':
        source['id'] = fact['evidence_ids'][0] = 'synthetic-financial-report'
    elif mutation == 'invalid_metric':
        delta['sections']['governance']['metrics'] = [dict(
            old['document']['sections']['financial_quality']['metrics'][0],
            value=1.23, evidence_ids=['event'])]
    q.submit('svc', p, apply_enabled=True, now=NOW)
    q.process_one(now=NOW, apply_enabled=True, before_apply=lambda cid: pytest.fail('backup called'))
    receipt = q.get_status('svc', p['run_id'])['items'][0]
    assert receipt['error_code'] == 'document_validation_failed' and receipt['validation_code'] == code
    assert not receipt['committed'] and q.store.get_baseline('gigadevice') == old


def test_delta_cas_and_financial_period_guard(fundamental_queue):
    q = fundamental_queue
    p = delta_payload(q)
    delta = p['items'][0]['delta']
    delta['financial_review'] = dict(period='2026Q3', source_id='event', latest_available_checked=True)
    q.submit('svc', p, apply_enabled=True, now=NOW)
    q.process_one(now=NOW, apply_enabled=True)
    assert q.get_status('svc', p['run_id'])['items'][0]['error_code'] == 'research_readiness_regression'
    delta['sections']['financial_quality'] = dict(
        statements=[dict(kind='fact', text='Revenue for Q3', evidence_ids=['event'])],
        metrics=[dict(name='Revenue', value='125.10', period='2026Q3', unit='元',
                      currency='CNY', basis='Consolidated', evidence_ids=['event'])])
    for run in ('corrected', 'concurrent'):
        q.submit('svc', dict(p, run_id=run), apply_enabled=True, now=NOW)
    q.process_one(now=NOW, apply_enabled=True, exporter=lambda cid: None)
    q.process_one(now=NOW, apply_enabled=True, before_apply=lambda cid: pytest.fail('stale backup'))
    assert q.get_status('svc', 'corrected')['status'] == 'completed'
    assert q.get_status('svc', 'concurrent')['status'] == 'conflict'
    doc = q.store.get_baseline('gigadevice')['document']
    assert doc['financial_review']['period'] == '2026Q3'
    assert len(doc['sections']['financial_quality']['metrics']) == 2


def test_delta_cannot_set_unverified_financial_review_on_unready_base(queue):
    p = delta_payload(queue)
    delta = p['items'][0]['delta']
    delta['financial_review'] = dict(period='2026Q3', source_id='event', latest_available_checked=True)
    queue.submit('svc', p, apply_enabled=True, now=NOW)
    queue.process_one(now=NOW, apply_enabled=True, before_apply=lambda cid: pytest.fail('backup called'))
    item = queue.get_status('svc', p['run_id'])['items'][0]
    assert item['error_code'] == 'research_readiness_regression'
    assert not item['committed'] and not item['financial_review_links']['metric_matches_period']


def test_delta_envelope_and_dry_run(queue):
    p = delta_payload(queue)
    item = p['items'][0]
    for invalid in (dict(item, result='INCOMPLETE'), dict(item, result='NO_CHANGE'),
                    dict(item, document={}), dict(item, delta=None), dict(item, expected_base_hash=None)):
        with pytest.raises(ResearchUpdateError):
            queue.submit('svc', dict(p, items=[invalid]), now=NOW)
    queue.submit('svc', p, now=NOW)
    queue.process_one(now=NOW, apply_enabled=True)
    assert queue.get_status('svc', p['run_id'])['status'] == 'validated'
    assert len(queue.store.list_baselines()) == 1


def test_incomplete_cannot_advertise_complete_coverage(queue):
    p = payload(queue, result='INCOMPLETE')
    queue.submit('svc', p, now=NOW, apply_enabled=True)
    queue.process_one(now=NOW, apply_enabled=True)
    result = queue.get_status('svc', p['run_id'])['items'][0]
    assert not result['coverage_complete'] and result['covered_through'] is None
    assert result['gaps'] == ['coverage_incomplete']


def test_partial_update_saves_document_and_preserves_coverage_anchor(queue):
    original = queue.store.get_baseline('gigadevice')
    p = payload(queue)
    p['items'][0]['coverage'].update(complete=False, gaps=['Official source link remains unverified'])
    backups = []
    queue.submit('svc', p, now=NOW, apply_enabled=True)
    queue.process_one(now=NOW, apply_enabled=True, before_apply=backups.append, exporter=lambda cid: None)
    result = queue.get_status('svc', 'r1')['items'][0]
    assert result['status'] == 'completed' and result['committed'] and result['exported']
    assert result['coverage_complete'] is False
    assert result['coverage_anchor'] == OLD and result['verified_through'] is None
    assert result['covered_through'] == NOW
    assert result['gaps'] == ['Official source link remains unverified']
    assert result['new_version'] == original['version'] + 1
    assert backups == ['gigadevice']
    snapshot = queue.snapshot(['gigadevice'])['companies'][0]
    assert snapshot['as_of'] == NOW
    assert snapshot['window_from'] == snapshot['covered_through'] == NOW
    assert snapshot['verified_from'] == OLD and snapshot['verified_through'] is None
    assert snapshot['gaps'] == result['gaps']


def test_consecutive_partial_updates_advance_daily_but_preserve_verification_history(queue):
    p = payload(queue, 'partial1')
    p['items'][0]['coverage'].update(complete=False, gaps=['First missing source'])
    queue.submit('svc', p, now=NOW, apply_enabled=True)
    queue.process_one(now=NOW, apply_enabled=True, exporter=lambda cid: None)

    later = '2026-11-06T10:00:00Z'
    second = payload(queue, 'partial2')
    second['as_of'] = later
    second['items'][0]['document']['as_of'] = later
    second['items'][0]['document']['sections']['risks']['statements'][0]['text'] = 'Second new risk'
    second['items'][0]['coverage'].update({'from': NOW, 'through': later, 'complete': False,
                                         'gaps': ['Original coverage is still incomplete']})
    queue.submit('svc', second, now=later, apply_enabled=True)
    queue.process_one(now=later, apply_enabled=True, exporter=lambda cid: None)
    result = queue.get_status('svc', 'partial2')['items'][0]
    assert result['status'] == 'completed' and result['committed']
    assert result['coverage_anchor'] == OLD and result['verified_through'] is None
    assert result['covered_through'] == later
    assert queue.snapshot(['gigadevice'])['companies'][0]['window_from'] == later

    short = payload(queue, 'short-review', 'NO_CHANGE')
    short['as_of'] = later
    short['items'][0]['coverage'].update({'from': NOW, 'through': later})
    queue.submit('svc', short, now=later, apply_enabled=True)
    queue.process_one(now=later, apply_enabled=True)
    short_review = queue.get_status('svc', 'short-review')['items'][0]
    assert short_review['status'] == 'completed' and not short_review['coverage_complete']
    assert short_review['gaps'] == ['First missing source', 'Original coverage is still incomplete']
    assert queue.snapshot(['gigadevice'])['companies'][0]['verified_from'] == OLD

    full = payload(queue, 'full-review', 'NO_CHANGE')
    full['as_of'] = later
    full['items'][0]['coverage']['through'] = later
    count = len(queue.store.list_baselines())
    queue.submit('svc', full, now=later, apply_enabled=True)
    queue.process_one(now=later, apply_enabled=True)
    complete = queue.get_status('svc', 'full-review')['items'][0]
    assert complete['status'] == 'completed' and complete['coverage_complete']
    assert complete['covered_through'] == complete['verified_through'] == later
    assert len(queue.store.list_baselines()) == count
    snapshot = queue.snapshot(['gigadevice'])['companies'][0]
    assert snapshot['window_from'] == later and snapshot['gaps'] == []


def test_partial_update_keeps_existing_successful_watermark(queue):
    queue.submit('svc', payload(queue, 'checked', 'NO_CHANGE'), now=NOW, apply_enabled=True)
    queue.process_one(now=NOW, apply_enabled=True)
    later = '2026-11-06T10:00:00Z'
    p = payload(queue, 'partial')
    p['as_of'] = later
    p['items'][0]['document']['as_of'] = later
    p['items'][0]['coverage'].update({'from': NOW, 'through': later, 'complete': False,
                                    'gaps': ['A filing is unavailable']})
    queue.submit('svc', p, now=later, apply_enabled=True)
    queue.process_one(now=later, apply_enabled=True, exporter=lambda cid: None)
    result = queue.get_status('svc', 'partial')['items'][0]
    assert result['committed'] and result['verified_through'] == NOW
    assert queue.snapshot(['gigadevice'])['companies'][0]['window_from'] == later


def test_partial_export_retry_preserves_window_and_does_not_append_again(queue):
    p = payload(queue)
    p['items'][0]['coverage'].update(complete=False, gaps=['Source review pending'])
    def failed_export(cid):
        raise OSError('Synthetic private filesystem detail')
    queue.submit('svc', p, now=NOW, apply_enabled=True)
    queue.process_one(now=NOW, apply_enabled=True, exporter=failed_export)
    result = queue.get_status('svc', 'r1')['items'][0]
    assert result['status'] == 'committed_export_pending' and result['committed']
    assert result['coverage_complete'] is False and result['exported'] is False
    assert not result['success'] and result['verified_through'] is None
    assert queue.snapshot(['gigadevice'])['companies'][0]['window_from'] == NOW
    count = len(queue.store.list_baselines())
    queue.process_one(now='2026-11-05T10:01:01Z', apply_enabled=True, exporter=lambda cid: None)
    result = queue.get_status('svc', 'r1')['items'][0]
    assert result['status'] == 'completed' and result['exported']
    assert len(queue.store.list_baselines()) == count
    assert queue.snapshot(['gigadevice'])['companies'][0]['window_from'] == NOW
    assert queue.snapshot(['gigadevice'])['companies'][0]['verified_from'] == OLD


def test_partial_conflict_and_stale_update_skip_backup_and_preserve_window(queue):
    backups = []
    p = payload(queue, 'conflict')
    p['items'][0]['expected_base_hash'] = 'a' * 64
    p['items'][0]['coverage'].update(complete=False, gaps=['Source pending'])
    queue.submit('svc', p, now=NOW, apply_enabled=True)
    queue.process_one(now=NOW, apply_enabled=True, before_apply=backups.append)
    assert queue.get_status('svc', 'conflict')['items'][0]['status'] == 'conflict'

    stale = payload(queue, 'stale')
    cutoff = '2026-11-03T10:00:00Z'
    stale['as_of'] = cutoff
    stale['items'][0]['document']['as_of'] = cutoff
    stale['items'][0]['coverage'].update({'from': cutoff, 'through': cutoff})
    queue.submit('svc', stale, now=NOW, apply_enabled=True)
    queue.process_one(now=NOW, apply_enabled=True, before_apply=backups.append)
    assert queue.get_status('svc', 'stale')['items'][0]['error_code'] == 'stale_document'
    assert backups == [] and len(queue.store.list_baselines()) == 1
    snapshot = queue.snapshot(['gigadevice'])['companies'][0]
    assert snapshot['window_from'] == OLD and snapshot['covered_through'] is None


def test_incomplete_result_records_gaps_without_saving_content(queue):
    p = payload(queue, result='INCOMPLETE')
    p['items'][0]['coverage'].update(complete=False, sources=[], gaps=['Missing official document'])
    backups = []
    queue.submit('svc', p, now=NOW, apply_enabled=True)
    queue.process_one(now=NOW, apply_enabled=True, before_apply=backups.append)
    result = queue.get_status('svc', 'r1')['items'][0]
    assert result['status'] == 'completed' and result['committed'] is False
    assert result['success'] and result['outcome'] == 'missing'
    assert result['coverage_complete'] is False and result['covered_through'] is None
    assert backups == [] and len(queue.store.list_baselines()) == 1
    assert queue.snapshot(['gigadevice'])['companies'][0]['gaps'] == ['Missing official document']


@pytest.mark.parametrize('mutation,code', [
    ('extra_field', 'document_validation_failed'),
    ('identity', 'document_identity_mismatch'),
    ('cutoff', 'document_cutoff_mismatch'),
    ('float_metric', 'document_validation_failed'),
])
def test_document_failures_have_safe_stage_codes(queue, mutation, code):
    p = payload(queue)
    document = p['items'][0]['document']
    if mutation == 'extra_field':
        document['private_material'] = 'sensitive-detail-must-not-leak'
    elif mutation == 'identity':
        document['company']['company_id'] = 'alibaba'
    elif mutation == 'cutoff':
        document['as_of'] = OLD
    else:
        document['sections']['financial_quality']['metrics'] = [dict(name='Synthetic metric', value=1.25,
            period='2026H1', unit='元', currency='CNY', basis='Synthetic data', evidence_ids=[])]
    backups = []
    queue.submit('svc', p, now=NOW, apply_enabled=True)
    queue.process_one(now=NOW, apply_enabled=True, before_apply=backups.append)
    result = queue.get_status('svc', 'r1')['items'][0]
    assert result['status'] == 'failed' and result['error_code'] == code
    if mutation == 'extra_field':
        assert result['validation_code'] == 'invalid_research_fields'
    if mutation == 'float_metric':
        assert result['validation_code'] == 'metric_requires_exact_number'
    assert 'sensitive-detail' not in str(result)
    assert backups == [] and len(queue.store.list_baselines()) == 1


@pytest.mark.parametrize('broken_link', ['fact', 'metric_period', 'checked'])
def test_partial_update_cannot_break_verified_financial_review(fundamental_queue, broken_link):
    queue = fundamental_queue
    p = payload(queue)
    p['items'][0]['coverage'].update(complete=False, gaps=['Unverified new report'])
    document = p['items'][0]['document']
    if broken_link == 'fact':
        document['sources'].append(dict(id='synthetic-new-report', url='https://example.com/new-report',
            title='Synthetic new report', published_at=NOW, available_at=NOW,
            ingested_at=NOW, locator='Synthetic fixture'))
        document['financial_review'].update(source_id='synthetic-new-report', period='2026Q3')
        document['sections']['financial_quality']['metrics'].append(dict(name='Synthetic new revenue',
            value='150', period='2026Q3', unit='元', currency='CNY', basis='Synthetic data',
            evidence_ids=['synthetic-new-report']))
    elif broken_link == 'metric_period':
        document['financial_review']['period'] = '2026Q3'
    else:
        document['financial_review']['latest_available_checked'] = False
    count = len(queue.store.list_baselines())
    backups = []
    queue.submit('svc', p, now=NOW, apply_enabled=True)
    queue.process_one(now=NOW, apply_enabled=True, before_apply=backups.append)
    result = queue.get_status('svc', 'r1')['items'][0]
    assert result['status'] == 'failed' and result['error_code'] == 'research_readiness_regression'
    assert 'latest_financial_period_not_reconciled' in result['readiness_reasons']
    links = result['financial_review_links']
    assert links['review_present'] and links['source_exists'] and links['metric_references_source']
    assert links[{'fact': 'fact_references_source', 'metric_period': 'metric_matches_period',
                  'checked': 'latest_available_checked'}[broken_link]] is False
    assert backups == [] and len(queue.store.list_baselines()) == count


def test_partial_update_preserving_verified_financial_links_is_saved(fundamental_queue):
    queue = fundamental_queue
    p = payload(queue)
    p['items'][0]['coverage'].update(complete=False, gaps=['New official document link pending'])
    p['items'][0]['document']['sections']['risks']['statements'].append(dict(
        kind='unknown', text='The new report has not been independently verified', evidence_ids=[]))
    queue.submit('svc', p, now=NOW, apply_enabled=True)
    queue.process_one(now=NOW, apply_enabled=True, exporter=lambda cid: None)
    result = queue.get_status('svc', 'r1')['items'][0]
    assert result['status'] == 'completed' and result['committed'] and result['coverage_complete'] is False
    assert queue.store.get_baseline('gigadevice')['readiness']['fundamental']


def test_backup_failure_is_distinct_and_snapshot_attempt_is_private(queue):
    p = payload(queue, 'private-run')
    p['items'][0]['summary'] = 'private-research-description'
    def failed_backup(cid):
        raise OSError('sensitive-credential-or-filesystem-detail')
    queue.submit('private-principal', p, now=NOW, apply_enabled=True)
    queue.process_one(now=NOW, apply_enabled=True, before_apply=failed_backup)
    result = queue.get_status('private-principal', 'private-run')['items'][0]
    assert result['status'] == 'failed' and result['error_code'] == 'backup_failed'
    attempt = queue.snapshot(['gigadevice'])['companies'][0]['last_attempt']
    assert attempt['status'] == 'failed' and attempt['error_code'] == 'backup_failed'
    assert attempt['as_of'] == NOW and attempt['result'] == 'UPDATE'
    assert attempt['committed'] is False
    assert not any(text in str(attempt) for text in (
        'private-run', 'private-principal', 'private-research-description', 'sensitive-credential'))
    with pytest.raises(ResearchUpdateError) as error:
        queue.get_status('other-principal', 'private-run')
    assert error.value.status == 404


def test_unexpected_baseline_read_failure_has_a_safe_code(queue, monkeypatch):
    queue.submit('svc', payload(queue), now=NOW, apply_enabled=True)
    def failed_read(cid):
        raise ValueError('sensitive-database-detail')
    monkeypatch.setattr(queue.store, 'get_baseline', failed_read)
    queue.process_one(now=NOW, apply_enabled=True)
    result = queue.get_status('svc', 'r1')['items'][0]
    assert result['status'] == 'failed' and result['error_code'] == 'baseline_read_failed'
    assert 'sensitive-database' not in str(result)


def daily_request(q, **changes):
    key = q.snapshot(['gigadevice'], now=NOW)['companies'][0]['daily_key']
    request = dict(daily=key, url='https://example.org/filing', title='Company filing',
                   locator='Table 3', section='governance', fact='Approval was granted.',
                   analysis='Check implementation before revising the share count.')
    return {**request, **changes}


def test_daily_verified_finding_pinned_and_replayable_after_rollover(queue):
    request = daily_request(queue, published_at=OLD, also=[
        dict(url='https://example.org/independent', title='Independent opinion', locator='p. 4')])
    assert request['daily'] == 'gigadevice.1.20261105'
    accepted = queue.submit('svc', request, now=NOW, apply_enabled=True)
    assert accepted['status'] == 'queued' and request == daily_request(
        queue, published_at=OLD, also=request['also'])
    assert queue.submit('svc', dict(reversed(list(request.items()))),
                        now='2026-11-05T11:00:00Z', apply_enabled=True) == accepted
    calls = []
    assert queue.process_one(now=NOW, apply_enabled=True,
                             before_apply=lambda c: calls.append('backup'),
                             exporter=lambda c: calls.append('export'))
    assert calls == ['backup', 'export']
    result = queue.get_status('svc', accepted['run_id'])
    item = result['items'][0]
    assert result['status'] == 'completed' and item['committed'] and item['exported']
    assert item['check_recorded'] and item['daily_kind'] == 'update'
    assert item['new_version'] == 2 and not item['coverage_complete']
    tomorrow = '2026-11-05T16:00:00Z'
    assert queue.submit('svc', request, now=tomorrow, apply_enabled=True) == result
    snap = queue.snapshot(['gigadevice'], now=tomorrow, full=True, principal='svc')['companies'][0]
    assert snap['daily_key'] == 'gigadevice.2.20261106'
    assert snap['window_from'] == snap['covered_through'] == NOW
    assert snap['verified_from'] == OLD and snap['verified_through'] is None
    assert snap['last_attempt']['run_id'] == accepted['run_id']
    assert snap['last_attempt']['check_recorded'] and snap['last_attempt']['daily_kind'] == 'update'
    assert 'run_id' not in queue.snapshot(['gigadevice'], principal='other')['companies'][0]['last_attempt']
    doc = snap['document']
    assert doc['as_of'] == NOW and len(doc['sources']) == 2
    assert [s['published_at'] for s in doc['sources']] == [OLD, None]
    assert all(s['available_at'] == s['ingested_at'] == NOW for s in doc['sources'])
    statements = doc['sections']['governance']['statements']
    assert [s['kind'] for s in statements] == ['unknown', 'fact', 'inference']
    assert statements[1]['evidence_ids'] == statements[2]['evidence_ids'] == [
        s['id'] for s in doc['sources']]
    assert not queue.process_one(now=tomorrow, apply_enabled=True)
    for principal, changed in [('other', request), ('svc', dict(request, analysis='Revised'))]:
        with pytest.raises(ResearchUpdateError, match='stale_daily_key'):
            queue.submit(principal, changed, now=NOW, apply_enabled=True)


def test_daily_gaps_merged_at_commit_and_no_duplicate_version(queue):
    previous = payload(queue, result='NO_CHANGE')
    queue.submit('svc', previous, now=NOW, apply_enabled=True)
    assert queue.process_one(now=NOW, apply_enabled=True)
    incoming = daily_request(queue)
    key = incoming['daily']
    missing = dict(daily=key, url='https://example.org/unavailable', missing='Appendix unavailable')
    checked = dict(daily=key, url='https://example.org/dir', checked='Same filing in both markets')
    checks = [missing, checked, incoming]
    ids = [queue.submit('svc', p, now=NOW, apply_enabled=True)['run_id'] for p in checks]
    for n, expected in enumerate(('missing', 'checked', 'update')):
        assert queue.process_one(now=NOW, apply_enabled=True, exporter=lambda c: None)
        item = queue.get_status('svc', ids[n])['items'][0]
        assert item['daily_kind'] == expected and item['check_recorded']
        assert item['status'] == 'completed' and item['success']
        assert item['outcome'] == ('updated' if n == 2 else expected)
        assert item['committed'] == item['exported'] == (n == 2)
        assert not item['coverage_complete'] and item['covered_through'] == NOW
        assert len(item['gaps']) == 1 and missing['url'] in item['gaps'][0]
        assert '缺失链接' in item['gaps'][0] and missing['missing'] in item['gaps'][0]
    assert len(queue.store.list_baselines()) == 2
    mirror = daily_request(queue, url='https://example.org/another-market', fact='Approval  was granted.')
    with pytest.raises(ResearchUpdateError, match='daily_fact_already_saved'):
        queue.submit('svc', mirror, now=NOW, apply_enabled=True)
    duplicate = daily_request(queue, url=incoming['url'] + '#page=7', fact='An additional resolution.')
    run_id = queue.submit('svc', duplicate, now=NOW, apply_enabled=True)['run_id']
    assert queue.process_one(now=NOW, apply_enabled=True)
    item = queue.get_status('svc', run_id)['items'][0]
    assert not item['check_recorded'] and item['validation_code'] == 'duplicate_source_url'
    assert len(queue.store.list_baselines()) == 2


@pytest.mark.parametrize('changes', [
    {'daily': 'unknown.1.20261105'}, {'daily': 'gigadevice.2.20261105'},
    {'daily': 'gigadevice.1.20261104'}, {'daily': []}, {'daily': 'smic.1.20261105'},
    {'section': 'other'}, {'fact': ''}, {'analysis': 'Approval was granted.'},
    {'locator': []}, {'published_at': '2026-12-01T00:00:00Z'}, {'published_at': '2026-11-04'},
    {'url': 'https://user@example.org/test'}, {'url': 'file:///tmp'},
    {'url': 'https://example.org/a b'}, {'also': [{}]}, {'also': None}, {'gaps': []},
    {'also': [{}] * 8},
    {'checked': 'Already read'}, {'missing': 'Unavailable'}, {'complete': True},
    {'contract_version': 1}, {'_daily_kind': 'checked'}, {'financial_review': {}},
])
def test_invalid_daily_never_queued(queue, changes):
    with pytest.raises(ResearchUpdateError):
        queue.submit('svc', daily_request(queue, **changes), now=NOW, apply_enabled=True)
    assert queue.conn.execute('SELECT COUNT(*) FROM research_update_runs').fetchone()[0] == 0


def test_daily_rechecks_at_write_and_preserves_dryrun(queue):
    first = daily_request(queue)
    dry = queue.submit('svc', first, now=NOW)
    assert queue.process_one(now=NOW, apply_enabled=True)
    validated = queue.get_status('svc', dry['run_id'])['items'][0]
    assert validated['status'] == 'validated' and not validated['check_recorded']
    assert queue.submit('svc', first, now=NOW, apply_enabled=True)['dry_run']
    queue.submit('svc', payload(queue), now=NOW, apply_enabled=True)
    pending = queue.submit('svc', daily_request(queue, fact='Additional event'), now=NOW,
                           apply_enabled=True)
    assert queue.process_one(now=NOW, apply_enabled=True, exporter=lambda c: None)
    assert queue.process_one(now=NOW, apply_enabled=True)
    conflict = queue.get_status('svc', pending['run_id'])['items'][0]
    assert conflict['status'] == 'conflict' and not conflict['check_recorded']
    assert len(queue.store.list_baselines()) == 2


def finish_check(q, request, now=NOW):
    queued = q.submit('svc', request, apply_enabled=True, now=now)
    assert queued['status'] == 'queued' and not queued['success']
    assert q.process_one(now=now, apply_enabled=True, before_apply=lambda c: pytest.fail('backup'),
                         exporter=lambda c: pytest.fail('export'))
    result = q.get_status('svc', queued['run_id'])
    assert result == q.submit('svc', request, apply_enabled=True, now=now)
    assert result['success'] and result['status'] == 'completed'
    item = result['items'][0]
    assert item['status'] == 'completed' and item['success'] and item['check_recorded']
    assert not item['committed'] and not item['exported']
    assert item['new_version'] == item['old_version'] and item['new_hash'] == item['old_hash']
    return item


def test_daily_success_rolls_through_weekend_missing_then_checked_and_backfill(queue):
    import json
    friday, monday = '2026-11-06T10:00:00Z', '2026-11-09T10:00:00Z'
    finish_check(queue, payload(queue, 'first', 'NO_CHANGE'))
    snapshot = lambda stamp: queue.snapshot(['gigadevice'], now=stamp)['companies'][0]
    before = snapshot(friday)
    missing = dict(daily=before['daily_key'], url='https://example.org/a', missing='Issuer appendix unavailable')
    first = finish_check(queue, missing, friday)
    assert first['outcome'] == 'missing' and first['covered_through'] == friday
    assert not first['coverage_complete'] and first['verified_through'] == NOW
    prior = snapshot(monday)
    assert prior['window_from'] == friday and prior['lookback_start'] == '2026-10-30T10:00:00+00:00'
    checked = dict(daily=prior['daily_key'], url='https://example.org/b', checked='Filing unchanged')
    second = finish_check(queue, checked, monday)
    assert second['outcome'] == 'checked' and second['gaps'] == first['gaps']
    assert second['covered_through'] == monday and second['verified_through'] == NOW
    last = snapshot(monday)
    assert last['last_attempt']['result'] == 'NO_CHANGE' and last['last_attempt']['success']
    assert last['last_attempt']['outcome'] == 'checked' and last['last_attempt']['check_recorded']
    assert last['as_of'] == OLD and last['last_updated'] == before['last_updated']
    windows = [json.loads(r[0])['coverage']['from'] for r in queue.conn.execute(
        'SELECT payload_json FROM research_update_items ORDER BY id')]
    assert windows == [OLD, NOW, friday]
    # A contiguous historical slice advances only verification and keeps later work.
    backfill = payload(queue, 'backfill', 'NO_CHANGE')
    backfill['as_of'] = monday
    backfill['items'][0]['coverage'].update({'from': NOW, 'through': friday})
    partial = finish_check(queue, backfill, monday)
    assert partial['verified_through'] == friday and partial['covered_through'] == monday
    assert partial['gaps'] == first['gaps'] and not partial['coverage_complete']
    backfill['run_id'] = 'finish'
    backfill['items'][0]['coverage'].update({'from': friday, 'through': monday})
    full = finish_check(queue, backfill, monday)
    assert full['verified_through'] == full['covered_through'] == monday
    assert full['coverage_complete'] and full['gaps'] == []
    assert len(queue.store.list_baselines()) == 1


def test_recorded_legacy_daily_cutoff_is_recovered_without_mutating_audit(queue):
    import json
    finish_check(queue, payload(queue, 'verified', 'NO_CHANGE'))
    later = '2026-11-06T10:00:00Z'
    legacy = dict(daily_kind='checked', check_recorded=True, covered_through=NOW,
                  coverage_anchor=NOW, coverage_complete=False, committed=False, exported=False)
    queue.conn.execute("INSERT INTO research_update_runs VALUES ('svc','legacy','hash',?,0,?)", (later,later))
    queue.conn.execute("""INSERT INTO research_update_items
        (principal,run_id,company_id,payload_json,status,receipt_json)
        VALUES ('svc','legacy','gigadevice',?,'incomplete',?)""",
        (json.dumps(dict(result='INCOMPLETE')), json.dumps(legacy)))
    queue.conn.commit()
    snapshot = queue.snapshot(['gigadevice'])['companies'][0]
    assert snapshot['covered_through'] == snapshot['window_from'] == later
    assert snapshot['verified_through'] == snapshot['verified_from'] == NOW
    original = queue.get_status('svc','legacy')['items'][0]
    assert original['status'] == 'incomplete' and original['covered_through'] == NOW
    assert json.loads(queue.conn.execute("SELECT receipt_json FROM research_update_items WHERE run_id='legacy'").fetchone()[0]) == legacy


def test_explicit_gap_repair_is_exact_and_never_promotes_full_coverage(queue):
    start = payload(queue, 'missing', 'MISSING')
    start['items'][0]['coverage'].update(complete=False, gaps=['Appendix', 'Financial bridge'])
    original = finish_check(queue, start)
    assert original['outcome'] == 'missing' and original['gaps'] == ['Appendix', 'Financial bridge']
    fix = dict(daily=daily_request(queue)['daily'], url='https://example.org/a',
               checked='Matched p. 3 to the original', resolved_gaps=['Appendix'])
    result = finish_check(queue, fix)
    assert result['gaps'] == ['Financial bridge'] and result['verified_through'] is None
    assert not result['coverage_complete']
    other = queue.submit('svc', dict(fix, checked='Stale resolution'), now=NOW, apply_enabled=True)
    queue.process_one(now=NOW, apply_enabled=True)
    conflict = queue.get_status('svc', other['run_id'])
    assert not conflict['success'] and conflict['items'][0]['error_code'] == 'gap_conflict'
    assert queue.snapshot(['gigadevice'])['companies'][0]['gaps'] == ['Financial bridge']


@pytest.mark.parametrize('changes', [
    {'missing':'Not available', 'resolved_gaps':['Gap']},
    {'checked':'Read', 'resolved_gaps':'Gap'}, {'checked':'Read', 'resolved_gaps':[]},
    {'checked':'Read', 'resolved_gaps':['Gap','Gap']}, {'checked':'Read', 'resolved_gaps':[' ']},
])
def test_daily_gap_removal_requires_checked_evidence_and_distinct_labels(queue, changes):
    with pytest.raises(ResearchUpdateError):
        queue.submit('svc', dict(daily=daily_request(queue)['daily'], url='https://example.org/a', **changes),
                     now=NOW, apply_enabled=True)


def test_disconnected_interval_cannot_skip_days_and_empty_work_cannot_succeed(queue):
    short = payload(queue, 'late', 'NO_CHANGE')
    short['items'][0]['coverage']['from'] = NOW
    result = finish_check(queue, short)
    assert result['verified_through'] is result['covered_through'] is None
    assert queue.snapshot(['gigadevice'])['companies'][0]['window_from'] == OLD
    empty = payload(queue, 'empty', 'NO_CHANGE')
    empty['items'][0]['coverage'].update(complete=False, sources=[])
    queue.submit('svc', empty, apply_enabled=True, now=NOW)
    assert queue.process_one(now=NOW, apply_enabled=True)
    failed = queue.get_status('svc','empty')
    assert failed['status'] == 'incomplete' and not failed['success']
    assert not failed['items'][0]['check_recorded'] and failed['items'][0]['covered_through'] is None


def test_mixed_checked_and_missing_companies_are_successful_together(queue):
    other = copy.deepcopy(queue.store.get_baseline('gigadevice')['document'])
    other['company'] = dict(company_id='alibaba', name='Alibaba')
    other['securities'] = [dict(symbol='9988.HK', market='HK', currency='HKD')]
    base = queue.store.append_baseline(other, OLD)
    request = payload(queue, 'pair', 'NO_CHANGE')
    missing = copy.deepcopy(request['items'][0])
    missing.update(company_id='alibaba', expected_base_hash=base['content_hash'], result='MISSING')
    missing['coverage'].update(complete=False, gaps=['Unavailable'])
    missing['coverage']['sources'][0]['status'] = 'failed'
    request['items'].append(missing)
    queue.submit('svc', request, apply_enabled=True, now=NOW)
    queue.process_one(now=NOW, apply_enabled=True)
    assert not queue.get_status('svc','pair')['success']
    queue.process_one(now=NOW, apply_enabled=True)
    result = queue.get_status('svc','pair')
    assert result['status'] == 'completed' and result['success']
    assert [x['outcome'] for x in result['items']] == ['checked','missing']
    assert [x['verified_through'] for x in result['items']] == [NOW,None]
    assert all(x['covered_through'] == NOW for x in result['items'])


def test_full_check_cannot_remove_unseen_concurrent_missing_entry(queue):
    missing = dict(daily=daily_request(queue)['daily'], url='https://example.org/a', missing='Lost appendix')
    queue.submit('svc', missing, now=NOW, apply_enabled=True)
    full = payload(queue, 'concurrent', 'NO_CHANGE')
    original = copy.deepcopy(full)
    queue.submit('svc', full, now=NOW, apply_enabled=True)
    assert full == original
    queue.process_one(now=NOW, apply_enabled=True)
    queue.process_one(now=NOW, apply_enabled=True)
    status = queue.get_status('svc','concurrent')
    item = status['items'][0]
    assert status['success'] and item['covered_through'] == NOW
    assert not item['coverage_complete'] and item['verified_through'] is None
    assert len(item['gaps']) == 1 and 'Lost appendix' in item['gaps'][0]
    full['run_id'] = 'recheck'
    result = finish_check(queue, full)
    assert result['coverage_complete'] and not result['gaps']


def test_newer_attempt_and_empty_or_dry_work_do_not_lie_about_latest_success(queue):
    first = finish_check(queue, payload(queue, 'good', 'NO_CHANGE'))
    assert first['covered_through'] == NOW
    later = '2026-11-07T08:00:00Z'
    empty = payload(queue, 'empty', 'NO_CHANGE')
    empty['as_of'] = later
    empty['items'][0]['coverage'].update(through=later, sources=[], complete=False)
    queue.submit('svc', empty, now=later, apply_enabled=True)
    queue.process_one(now=later, apply_enabled=True)
    for dry in (False, True):
        if dry:
            request = dict(daily=queue.snapshot(now=later)['companies'][0]['daily_key'],
                           url='https://example.org/a', missing='Missing')
            queue.submit('svc', request, now=later, apply_enabled=False)
            queue.process_one(now=later, apply_enabled=True)
        snap = queue.snapshot(['gigadevice'])['companies'][0]
        assert not snap['last_attempt']['success'] and not snap['last_attempt']['check_recorded']
        assert snap['covered_through'] == snap['verified_through'] == snap['last_checked'] == NOW
        assert snap['gaps'] == []


@pytest.mark.parametrize('complete,gaps',[(True,['Gap']), (False,[])])
def test_missing_rejects_all_clear_or_absent_reason(queue, complete, gaps):
    request = payload(queue, 'invalid', 'MISSING')
    request['items'][0]['coverage'].update(complete=complete, gaps=gaps)
    with pytest.raises(ResearchUpdateError, match='invalid_payload'):
        queue.submit('svc', request, now=NOW, apply_enabled=True)


def test_older_check_and_timezone_offsets_never_roll_daily_coverage_back(queue):
    later = '2026-11-05T11:01:00Z'
    first = payload(queue, 'later', 'NO_CHANGE')
    first['as_of'] = later
    first['items'][0]['coverage'].update(through=later, complete=False)
    finish_check(queue, first, later)
    earlier = payload(queue, 'earlier', 'NO_CHANGE')
    earlier['items'][0]['coverage'].update(through='2026-11-05T18:00:00+08:00', complete=False)
    second = finish_check(queue, earlier, later)
    assert second['covered_through'] == later
    assert queue.snapshot(['gigadevice'])['companies'][0]['covered_through'] == later
