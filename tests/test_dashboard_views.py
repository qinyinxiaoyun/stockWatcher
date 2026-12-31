import pytest

from stock_watch.dashboard_views import render_login, render_overview, render_stock, safe_url


def test_login_escapes_and_uses_external_stylesheet():
    html = render_login('<script>x</script>', '"bad', username='<x>')
    assert '<script>' not in html
    assert '&lt;script&gt;' in html
    assert 'name="csrf"' in html
    assert '/assets/dashboard.css' in html
    assert '<style' not in html and 'style=' not in html


def test_source_urls_and_research_escape():
    view = {'symbol':'X/evil', 'name':'<img>', 'research':{'status':'needs_update','baseline':{'document':{'sections':{'business_model':{'statements':[{'kind':'fact','text':'<script>bad</script>'}]}},'sources':[{'title':'bad','url':'javascript:alert(1)'}]}}}}
    html = render_stock(view)
    assert '<script>' not in html and '<img>' not in html
    assert 'javascript:' not in html
    assert '需要更新' in html and '商业模式' in html


def test_url_policy():
    for url in ['javascript:x','https://user:pass@host/a','https://host/\nfoo','//host/a','https://host/\\foo']:
        assert safe_url(url) is None
    assert safe_url('https://example.com/a?q=1')


def test_overview_empty_and_stock_link():
    assert '暂无匹配' in render_overview({})
    html = render_overview({'stocks':[{'symbol':'X/Y','name':'<hello>','research':{}}]})
    assert '/stocks/X%2FY' in html
    assert '&lt;hello&gt;' in html
    assert 'name="csrf"' in html


def test_overview_separates_readiness_from_incomplete_coverage():
    research = {'status': 'usable', 'baseline': {'version': 5, 'document': {
        'financial_review': {'period': '2026Q3', 'latest_available_checked': True}}},
        'financial_period': '2026Q3', 'as_of': '2026-12-02T12:00:00+08:00',
        'current_update': {'gaps': ['待补 <原始公告>']}}
    html = render_overview({'stocks': [{'symbol': 'X/Y', 'name': '示例公司',
        'research': research, 'watchers': [
            {'active': True, 'enabled': True, 'paused': False},
            {'active': False, 'enabled': True, 'paused': False},
            {'active': True, 'enabled': True, 'paused': True}]}]})
    assert '基本面可参考' in html and '资料仍待补核' in html
    assert '本次窗口已核验' not in html
    assert '待补 &lt;原始公告&gt;' in html
    assert '版本 v5' in html and '已核报告期 2026Q3' in html
    assert '<strong>1 人</strong>启用关注' in html and '共 3 人订阅' in html
    assert html.index('id="stocks"') < html.index('id="members"')


def test_overview_coverage_does_not_infer_completion_from_empty_gaps():
    unknown = render_overview({'stocks': [{'research': {'status': 'usable',
        'current_update': {'gaps': []}}}]})
    assert '资料覆盖待确认' in unknown and '本次窗口已核验' not in unknown
    incomplete = render_overview({'stocks': [{'research': {'status': 'usable',
        'current_update': {'gaps': [], 'coverage_complete': False}}}]})
    assert '资料仍待补核' in incomplete and '本次窗口已核验' not in incomplete
    complete = render_overview({'stocks': [{'research': {'status': 'usable',
        'current_update': {'gaps': [], 'coverage_complete': True}}}]})
    assert '本次窗口已核验' in complete


def test_overview_search_feedback_preserves_totals_and_disabled_member_state():
    view = {'query': '<现金流>', 'counts': {'members': 8, 'stocks': 5,
        'active_stocks': 4, 'usable_research': 3, 'pending_research': 2},
        'members': [{'user_id': '<member>', 'active': False, 'stocks': [{
            'symbol': 'X', 'name': '<公司>', 'enabled': True, 'paused': False,
            'focus': '<重点>', 'push_level': 'none'}]}], 'stocks': []}
    html = render_overview(view)
    assert '“&lt;现金流&gt;”的搜索结果' in html
    assert '<strong>0 只股票</strong>、<strong>1 位成员</strong>' in html
    assert '下方概览数字为全部订阅' in html
    assert '<span class="stat">8</span>' in html and '<span class="stat">5</span>' in html
    assert 'href="/">清空搜索</a>' in html
    assert 'class="members-panel" open' in html
    assert '成员已停用' in html and '关注中' not in html
    assert '推送等级 不推送' in html
    assert '&lt;member&gt;' in html and '&lt;公司&gt;' in html and '&lt;重点&gt;' in html
    assert '<style' not in html and 'style=' not in html and '<script' not in html


@pytest.mark.parametrize('direction,level,direction_text,level_text', [
    ('both', 'all', '双向', '全部'),
    ('positive', 'important', '利好', '重要及以上'),
    ('negative', 'none', '利空', '不推送'),
])
def test_overview_displays_subscription_enum_values(direction, level, direction_text, level_text):
    html = render_overview({'members': [{'active': True, 'stocks': [{
        'direction': direction, 'push_level': level}]}]})
    assert '关注方向 ' + direction_text in html
    assert '推送等级 ' + level_text in html


def test_unverified_period_and_readiness_provenance():
    from stock_watch.dashboard_views import local_time
    r = {'financial_period':'2026Q3','status':'needs_update','as_of':'2026-11-03T00:00:00+00:00','readiness':{'reasons':['latest_financial_period_not_reconciled']},'baseline':{'document':{'financial_review':{'period':'2026Q3','latest_available_checked':False},'sections':{'business_model':{'statements':[{'kind':'fact','text':'<&','evidence_ids':['a"b']}]}},'sources':[{'id':'a"b','title':'原始材料','url':'https://example.com/a'}]}}}
    html = render_stock({'symbol':'X','research':r})
    assert '2026Q3 待核；已核历史数据见正文' in html
    assert '已核报告期 2026Q3' not in html
    assert '最新财报尚未完成核对' in html
    assert 'href="#source-a%22b"' in html and 'id="source-a%22b"' in html
    assert '&lt;&amp;' in html
    assert local_time(r['as_of']) == '2026-11-03 08:00 北京时间'


def test_current_update_historical_label_and_escape():
    from stock_watch.dashboard_views import render_stock
    page = render_stock(dict(name='Example',symbol='US:EX',research=dict(historical=True,
        current_update=dict(last_checked=None,last_updated=None,covered_through=None,
            gaps=['<script>attack</script>'],task_status='committed_export_pending',export_status='pending'))))
    assert '不代表所选历史版本当时的检查结果' in page
    assert '待恢复导出' in page
    assert '&lt;script&gt;attack&lt;/script&gt;' in page
    assert '<script>attack</script>' not in page


def test_daily_check_is_distinct_from_baseline_publication():
    from stock_watch.dashboard_views import render_stock
    for kind, explanation in [('missing', '已记录缺失链接'), ('checked', '所查材料未发现实质变化')]:
        state = dict(task_status='incomplete', last_submitted='2026-11-03T00:00:00Z',
                     daily_kind=kind, coverage_complete=False, export_status='not_required')
        page = render_stock(dict(name='Example', symbol='US:EX', research=dict(current_update=state)))
        assert '最近收到提交：2026-11-03 08:00 北京时间' in page
        assert explanation in page and '本次无需导出' in page
        assert '仍有资料待补核' in page and '已导出' not in page


def test_success_and_history_are_separate_on_overview_and_stock_pages():
    from stock_watch.dashboard_views import render_overview, render_stock
    for outcome, title in [('checked', '核查成功 · 无新增'), ('missing', '核查成功 · 已记录资料缺失')]:
        update = dict(task_status='completed', outcome=outcome, coverage_complete=False,
                      covered_through='2026-12-31T01:00:00Z', verified_through='2026-11-11T01:00:00Z',
                      gaps=['Original <unknown>'], export_status='not_required')
        stock = dict(symbol='US:EX', name='Example', research=dict(status='usable', current_update=update))
        for page in (render_stock(stock), render_overview({'stocks':[stock]})):
            assert title in page and '已发布新版' not in page
            assert '日常覆盖至' in page and '2026-12-31 09:00 北京时间' in page
            assert '完整核验至' in page and '2026-11-11 09:00 北京时间' in page
            assert 'Original &lt;unknown&gt;' in page
