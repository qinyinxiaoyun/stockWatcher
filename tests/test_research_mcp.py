"""Real SDK transport and locally signed synthetic OAuth tokens, fully offline."""
import json
import time
from dataclasses import replace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from starlette.testclient import TestClient

from stock_watch.db import connect, init_db
from stock_watch.settings import Settings
from stock_watch.research_mcp import MCPSettings, ResearchTokenVerifier, create_mcp_app


@pytest.fixture
def oauth(tmp_path):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(key.public_key())) | {'kid': 'test-key', 'alg': 'RS256'}
    jwks = tmp_path / 'jwks.json'
    policy = tmp_path / 'policy.json'
    jwks.write_text(json.dumps({'keys': [jwk]}))
    policy.write_text(json.dumps({'subjects': ['researcher']}))
    settings = Settings(data_dir=tmp_path, database_path=tmp_path/'test.db', research_api_enabled=True)
    conn = connect(settings.database_path)
    init_db(conn)
    conn.close()
    config = MCPSettings('https://id.example', 'https://stock.example/mcp/research', jwks, policy)
    def sign(**overrides):
        now = int(time.time())
        return jwt.encode({'iss': config.issuer, 'aud': config.resource, 'sub': 'researcher',
                           'iat': now, 'exp': now+300, 'scope': 'research:read research:write',
                           'jti': 'test-token', **overrides}, key, algorithm='RS256', headers={'kid': 'test-key'})
    return settings, config, sign


def rpc(client, token, method, params=None, rpc_id=1):
    headers = {'Accept': 'application/json, text/event-stream', 'MCP-Protocol-Version': '2025-11-25'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    return client.post('/mcp/research', headers=headers,
                       json={'jsonrpc': '2.0', 'id': rpc_id, 'method': method, 'params': params or {}})


def test_real_sdk_auth_discovery_tools_and_call(oauth):
    settings, config, sign = oauth
    with TestClient(create_mcp_app(settings, config), base_url='https://stock.example') as client:
        denied = rpc(client, None, 'tools/list')
        assert denied.status_code == 401
        assert 'resource_metadata=' in denied.headers['www-authenticate']
        metadata = client.get('/.well-known/oauth-protected-resource/mcp/research').json()
        assert metadata['resource'] == config.resource
        assert metadata['authorization_servers'] == [config.issuer]
        assert metadata['scopes_supported'] == ['research:read', 'research:write']
        assert metadata['bearer_methods_supported'] == ['header']
        initialized = rpc(client, sign(), 'initialize', {'protocolVersion': '2025-11-25',
                          'capabilities': {}, 'clientInfo': {'name': 'offline', 'version': '1'}})
        assert initialized.status_code == 200
        tools = rpc(client, sign(), 'tools/list').json()['result']['tools']
        assert {t['name'] for t in tools} == {'research_get_snapshot', 'research_submit_update', 'research_get_run_status'}
        assert next(t for t in tools if t['name'] == 'research_submit_update')['annotations']['readOnlyHint'] is False
        response = rpc(client, sign(), 'tools/call', {'name': 'research_get_snapshot', 'arguments': {}})
        assert response.status_code == 200
        result = response.json()['result']
        payload = result.get('structuredContent') or json.loads(result['content'][0]['text'])
        assert len(payload['companies']) == 3
        assert 'document' not in payload['companies'][0]


@pytest.mark.parametrize('claims', [
    {'aud': 'wrong'}, {'iss': 'https://wrong.example'}, {'sub': 'outsider'},
    {'exp': 1}, {'iat': 1}, {'scope': 'research:write'},
])
def test_invalid_identity_audience_expiry_scope_rejected(oauth, claims):
    settings, config, sign = oauth
    with TestClient(create_mcp_app(settings, config), base_url='https://stock.example') as client:
        assert rpc(client, sign(**claims), 'tools/list').status_code in (401, 403)


def test_read_token_cannot_submit_and_revocation_reloads(oauth):
    settings, config, sign = oauth
    with TestClient(create_mcp_app(settings, config), base_url='https://stock.example') as client:
        response = rpc(client, sign(scope='research:read'), 'tools/call',
                       {'name': 'research_submit_update', 'arguments': {'payload': {}}})
        assert response.status_code == 200
        result = response.json()['result']
        assert result['isError'] is True
        challenge = result['_meta']['mcp/www_authenticate'][0]
        for value in ('insufficient_scope', 'error_description=', 'resource_metadata=', 'research:read research:write'):
            assert value in challenge
        tools = rpc(client, sign(scope='research:read'), 'tools/list').json()['result']['tools']
        for tool in tools:
            scopes = tool['_meta']['securitySchemes'][0]['scopes']
            assert scopes == (['research:read', 'research:write'] if tool['name'] == 'research_submit_update' else ['research:read'])
        read = rpc(client, sign(scope='research:read'), 'tools/call',
                   {'name': 'research_get_snapshot', 'arguments': {}})
        assert read.status_code == 200 and not read.json()['result'].get('isError')
        assert rpc(client, 'invalid-token', 'tools/list').status_code == 401
        conn = connect(settings.database_path)
        assert conn.execute('SELECT COUNT(*) FROM research_update_runs').fetchone()[0] == 0
        conn.close()
        config.policy_file.write_text(json.dumps({'subjects': ['researcher'], 'revoked_jtis': ['test-token']}))
        assert rpc(client, sign(), 'tools/list').status_code == 401


def test_bearer_rest_secret_is_not_accepted_for_mcp(oauth):
    settings, config, _ = oauth
    settings = replace(settings, research_api_token='offline-synthetic-rest-secret-32-bytes')
    with TestClient(create_mcp_app(settings, config), base_url='https://stock.example') as client:
        assert rpc(client, settings.research_api_token, 'tools/list').status_code == 401
        assert rpc(client, 'malformed.secret', 'tools/list').status_code == 401


def test_mcp_configuration_fail_closed(oauth):
    settings, config, _ = oauth
    with pytest.raises(ValueError, match='disabled'):
        create_mcp_app(replace(settings, research_api_enabled=False), config)
    with pytest.raises(ValueError):
        replace(config, resource='http://stock.example/mcp/research')
    with pytest.raises(ValueError):
        replace(config, resource='https://stock.example/arbitrary')


def tool_payload(response):
    assert response.status_code == 200, response.text
    result=response.json()['result']
    return result.get('structuredContent') or json.loads(result['content'][0]['text'])


def test_real_mcp_update_roundtrip(oauth):
    from stock_watch.research import SECTIONS
    from stock_watch.research_updates import ResearchUpdates
    settings, config, sign=oauth
    settings=replace(settings,research_apply_enabled=True)
    stamp='2026-11-01T00:00:00+00:00'
    document={'schema_version':1,'company':{'company_id':'gigadevice','name':'GigaDevice'},'securities':[{'symbol':'SH:603986','market':'SH','currency':'CNY'}],'as_of':stamp,'sections':{name:{'statements':[{'kind':'unknown','text':'Not verified','evidence_ids':[]}]} for name in SECTIONS},'sources':[],'assumptions':[],'monitor_mappings':[]}
    payload={'contract_version':1,'run_id':'mcp-roundtrip','as_of':stamp,'items':[{'company_id':'gigadevice','expected_base_hash':None,'result':'UPDATE','coverage':{'from':stamp,'through':stamp,'complete':True,'sources':[{'url':'https://example.org/research','status':'ok'}],'gaps':[]},'summary':'synthetic offline research','document':document}]}
    with TestClient(create_mcp_app(settings,config),base_url='https://stock.example') as client:
        accepted=tool_payload(rpc(client,sign(),'tools/call',{'name':'research_submit_update','arguments':{'payload':payload}}))
        assert accepted['status']=='queued'
        conn=connect(settings.database_path)
        assert ResearchUpdates(conn).process_one(apply_enabled=True,exporter=lambda cid:None)
        conn.close()
        receipt=tool_payload(rpc(client,sign(),'tools/call',{'name':'research_get_run_status','arguments':{'run_id':'mcp-roundtrip'}}))
        assert receipt['items'][0]['status']=='completed'
        assert receipt['items'][0]['committed'] is True
        snap=tool_payload(rpc(client,sign(),'tools/call',{'name':'research_get_snapshot','arguments':{'company_ids':['gigadevice'],'full':True}}))
        assert snap['companies'][0]['document']==document

        # Daily clients need only the brief, a new source, and a fact. Test the
        # actual SDK boundary, including caller-scoped recovery of a lost run ID.
        def invoke_tool(name, **arguments):
            return tool_payload(rpc(client, sign(), 'tools/call', dict(name=name, arguments=arguments)))

        brief = invoke_tool('research_get_snapshot', company_ids=['gigadevice'])['companies'][0]
        assert brief['last_attempt']['run_id'] == 'mcp-roundtrip'
        assert 'document' not in brief and brief['brief']['source_count'] == 0
        source = dict(id='repurchase', title='Repurchase return', url='https://example.org/return',
                      published_at=None, available_at=stamp, ingested_at=stamp, locator='p.1')
        fact = dict(kind='fact', text='Repurchase disclosed', evidence_ids=['repurchase'])
        delta = dict(sources=[source], sections={'governance': {'statements': [fact]}})
        coverage = {'from': stamp, 'through': stamp, 'complete': False, 'gaps': ['Issuer IR pending'],
                    'sources': [{'url': source['url'], 'status': 'ok'}]}
        update = dict(company_id='gigadevice', expected_base_hash=brief['hash'], result='UPDATE',
                      coverage=coverage, summary='New filing', delta=delta)
        incremental = dict(contract_version=1, run_id='mcp-delta', as_of=stamp, items=[update])
        assert invoke_tool('research_submit_update', payload=incremental)['status'] == 'queued'
        conn = connect(settings.database_path)
        try:
            assert ResearchUpdates(conn).process_one(apply_enabled=True, exporter=lambda cid: None)
        finally:
            conn.close()
        latest = invoke_tool('research_get_snapshot', company_ids=['gigadevice'])['companies'][0]
        assert latest['brief']['recent_facts']['governance'] == fact['text']
        assert latest['last_attempt']['run_id'] == 'mcp-delta'
        saved = invoke_tool('research_get_run_status', run_id=latest['last_attempt']['run_id'])['items'][0]
        assert saved['committed'] and saved['exported'] and not saved['coverage_complete']
        assert latest['version'] == 2 and latest['hash'] == saved['new_hash']

        # Exercise the abbreviated form through the same authenticated write scope.
        daily = dict(daily=latest['daily_key'], url='https://example.org/resolution',
                     title='Resolution', locator='Table 1', section='governance',
                     fact='Authorization was renewed.', analysis='Execution still requires confirmation.')
        accepted = invoke_tool('research_submit_update', payload=daily)
        assert accepted['status'] == 'queued'
        conn = connect(settings.database_path)
        try:
            assert ResearchUpdates(conn).process_one(apply_enabled=True, exporter=lambda cid: None)
        finally:
            conn.close()
        receipt = invoke_tool('research_get_run_status', run_id=accepted['run_id'])
        assert receipt == invoke_tool('research_submit_update', payload=daily)
        assert receipt['items'][0]['check_recorded'] and receipt['items'][0]['new_version'] == 3
        assert receipt['items'][0]['gaps'] == ['Issuer IR pending']
        assert not receipt['items'][0]['coverage_complete']

        for kind in ('missing', 'checked'):
            before = invoke_tool('research_get_snapshot', company_ids=['gigadevice'])['companies'][0]
            request = dict(daily=before['daily_key'], url='https://example.org/list', **{kind:'Issuer list review'})
            pending = invoke_tool('research_submit_update', payload=request)
            assert not pending['success']
            conn = connect(settings.database_path)
            try:
                assert ResearchUpdates(conn).process_one(apply_enabled=True)
            finally:
                conn.close()
            status = invoke_tool('research_get_run_status', run_id=pending['run_id'])
            check = status['items'][0]
            assert status['status'] == 'completed' and status['success']
            assert check['outcome'] == kind and check['success'] and check['check_recorded']
            assert not check['committed'] and not check['exported'] and not check['coverage_complete']
            after = invoke_tool('research_get_snapshot', company_ids=['gigadevice'])['companies'][0]
            assert after['window_from'] == check['covered_through'] == status['as_of']
            assert after['verified_through'] == before['verified_through']
            assert after['last_attempt']['outcome'] == kind and after['last_attempt']['success']
            assert after['version'] == before['version'] and after['hash'] == before['hash']
            assert len(after['gaps']) == 2


def test_mcp_partial_update_exports_missing_link_and_later_repairs_coverage(oauth, tmp_path):
    """A missing original must not discard verified changes or skip its old window."""
    import copy
    from stock_watch.research import SECTIONS, ResearchStore
    from stock_watch.research_cli import _export
    from stock_watch.research_updates import ResearchUpdates

    settings, config, sign = oauth
    settings = replace(settings, research_apply_enabled=True)
    old, cutoff = '2026-11-01T00:00:00Z', '2026-11-02T00:00:00Z'
    original = dict(schema_version=1, company=dict(company_id='gigadevice', name='GigaDevice'),
                    securities=[dict(symbol='603986.SH', market='SH', currency='CNY')], as_of=old,
                    sections={name:dict(statements=[dict(kind='unknown', text='Not verified', evidence_ids=[])]) for name in SECTIONS},
                    sources=[], assumptions=[], monitor_mappings=[])
    conn = connect(settings.database_path)
    base = ResearchStore(conn).append_baseline(original, old)
    conn.close()
    document = copy.deepcopy(original)
    document['as_of'] = cutoff
    missing = '缺失链接：原始股份变动文件暂未取得，保持待核。'
    document['sections']['governance']['statements'][0]['text'] = missing
    item = dict(company_id='gigadevice', expected_base_hash=base['content_hash'], result='UPDATE',
                document=document, summary='Save reviewed changes with a missing original',
                coverage=dict(**{'from':old, 'through':cutoff}, complete=False,
                              sources=[dict(url='https://example.org/original', status='failed')], gaps=[missing]))
    payload = dict(contract_version=1, run_id='mcp-partial', as_of=cutoff, items=[item])
    backups = []
    with TestClient(create_mcp_app(settings, config), base_url='https://stock.example') as client:
        assert tool_payload(rpc(client, sign(), 'tools/call', dict(name='research_submit_update', arguments=dict(payload=payload))))['status']=='queued'
        conn = connect(settings.database_path)
        updates = ResearchUpdates(conn)
        assert updates.process_one(now=cutoff, apply_enabled=True, before_apply=lambda cid:backups.append(cid),
                                   exporter=lambda cid:_export(ResearchStore(conn), tmp_path/'reports'))
        conn.close()
        receipt = tool_payload(rpc(client, sign(), 'tools/call', dict(name='research_get_run_status', arguments=dict(run_id='mcp-partial'))))['items'][0]
        assert receipt['status']=='completed' and receipt['committed'] and receipt['exported']
        assert receipt['coverage_complete'] is False and receipt['verified_through'] is None
        assert receipt['covered_through'] == cutoff
        snap = tool_payload(rpc(client, sign(), 'tools/call', dict(name='research_get_snapshot', arguments=dict(company_ids=['gigadevice'], full=True))))['companies'][0]
        assert snap['version']==2 and snap['as_of']==cutoff
        assert snap['window_from']==cutoff and snap['verified_from']==old and snap['gaps']==[missing]
        assert snap['document']['sections']['governance']['statements'][0]['text']==missing
        assert any(missing in p.read_text(encoding='utf-8') for p in (tmp_path/'reports').rglob('*.md'))
        repaired = dict(company_id='gigadevice', expected_base_hash=snap['hash'], result='NO_CHANGE', summary='Original coverage now checked',
                        coverage=dict(**{'from':old, 'through':cutoff}, complete=True,
                                      sources=[dict(url='https://example.org/original', status='ok')], gaps=[]))
        followup = dict(contract_version=1, run_id='mcp-coverage-repaired', as_of=cutoff, items=[repaired])
        tool_payload(rpc(client, sign(), 'tools/call', dict(name='research_submit_update', arguments=dict(payload=followup))))
        conn = connect(settings.database_path)
        assert ResearchUpdates(conn).process_one(now=cutoff, apply_enabled=True)
        conn.close()
        snap = tool_payload(rpc(client, sign(), 'tools/call', dict(name='research_get_snapshot', arguments=dict(company_ids=['gigadevice']))))['companies'][0]
        assert snap['version']==2 and snap['covered_through']==snap['verified_through']==cutoff and snap['gaps']==[]
    assert backups==['gigadevice']


@pytest.mark.parametrize('raw',[b'{',b'{"jsonrpc":"2.0","jsonrpc":"2.0"}',b'{"x":NaN}',b'{"x":Infinity}',b'{"x":'+b'['*40+b'0'+b']'*40+b'}'])
def test_mcp_strict_json_body(oauth,raw):
    settings,config,sign=oauth
    with TestClient(create_mcp_app(settings,config),base_url='https://stock.example') as client:
        response=client.post('/mcp/research',content=raw,headers={'Authorization':'Bearer '+sign(),'Content-Type':'application/json','Accept':'application/json, text/event-stream'})
        assert response.status_code==400


@pytest.mark.parametrize('claims',[{'exp':float('inf')},{'exp':int(time.time())+7200},{'iat':float('nan')}])
def test_signed_malformed_lifetime_failclosed(oauth,claims):
    settings,config,sign=oauth
    with TestClient(create_mcp_app(settings,config),base_url='https://stock.example') as client:
        assert rpc(client,sign(**claims),'tools/list').status_code==401


@pytest.mark.parametrize('ops',['verify',[],['sign'],None])
def test_bad_jwks_key_ops_failclosed_and_reload(oauth,ops):
    settings,config,sign=oauth
    with TestClient(create_mcp_app(settings,config),base_url='https://stock.example') as client:
        assert rpc(client,sign(),'tools/list').status_code==200
        original=json.loads(config.jwks_file.read_text())
        changed=json.loads(config.jwks_file.read_text())
        changed['keys'][0]['key_ops']=ops
        config.jwks_file.write_text(json.dumps(changed))
        assert rpc(client,sign(),'tools/list').status_code==401
        config.jwks_file.write_text(json.dumps(original))
        assert rpc(client,sign(),'tools/list').status_code==200
