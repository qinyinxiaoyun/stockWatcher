"""Escaped, dependency-free HTML views for the read-only portal."""
from datetime import datetime, timedelta, timezone
from html import escape
from urllib.parse import quote, urlsplit

CSS = '''
:root{color-scheme:light;--ink:#203c3b;--muted:#6a7b78;--teal:#1e655a;--line:#e1e6df;--paper:#f5f6f2;--amber:#91601e}
*{box-sizing:border-box}html{scroll-padding-top:24px}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.65 "Segoe UI","Microsoft YaHei",system-ui,sans-serif;-webkit-font-smoothing:antialiased}a{color:var(--teal);text-decoration:none}a:hover{text-decoration:underline}a,button,input,summary{-webkit-tap-highlight-color:transparent}a:focus-visible,button:focus-visible,input:focus-visible,summary:focus-visible{outline:3px solid #b87520;outline-offset:4px}button,input{font:inherit}button,a,summary{touch-action:manipulation}button{cursor:pointer}p{overflow-wrap:anywhere}h1,h2,h3,p{margin-top:0}h1{font-size:32px;font-weight:650;letter-spacing:-.8px;line-height:1.35;margin-bottom:12px}h2{font-size:22px;line-height:1.4;font-weight:650;letter-spacing:-.3px;margin:34px 0 16px}h3{font-size:19px;line-height:1.45;margin-bottom:10px}small{font-size:.65em;font-weight:500}.muted{color:var(--muted);font-size:13px}.skip{position:absolute;left:-9999px;z-index:5}.skip:focus{left:16px;top:12px;background:white;padding:12px;border-radius:8px}.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
.sidebar{position:fixed;inset:0 auto 0 0;width:236px;display:flex;flex-direction:column;background:#143c3b;color:#edf5f0;padding:37px 22px 24px;z-index:1;overflow-y:auto}.brand{display:flex;align-items:center;gap:12px;padding:0 8px;color:#fff}.brand:hover{text-decoration:none}.brand-mark{display:grid;place-items:center;flex:none;width:39px;height:42px;border:1px solid #789e8b;border-radius:11px;color:#d1e6cd;font-size:21px;font-weight:600}.brand-name{display:block;font-size:19px;font-weight:650;letter-spacing:-.4px}.brand-caption{display:block;color:#a9c3bb;font-size:11px;letter-spacing:2px;margin-top:1px}.nav-label{font-size:10px;letter-spacing:2px;color:#8aaba2;padding:0 15px;margin:53px 0 13px}.main-nav{display:grid;gap:8px}.main-nav a{display:flex;align-items:center;gap:17px;color:#c1d4cd;padding:12px 15px;border:1px solid transparent;border-radius:9px;font-size:14px}.main-nav a:hover{background:#224b46;text-decoration:none}.main-nav a[aria-current]{background:#2a534b;border-color:#3f655a;color:#fff}.nav-index{font-size:10px;letter-spacing:1px;color:#88a99b;font-variant-numeric:tabular-nums}.main-nav a[aria-current] .nav-index{color:#cee0b9}.sidebar-bottom{margin-top:auto;padding-top:58px}.sidebar-note{border-top:1px solid #345650;padding:21px 13px 0;font-size:12px;color:#b9cec4;margin-bottom:25px}.sidebar-note span{display:block;margin-top:6px;font-size:10px;letter-spacing:1px;color:#89aaa0}.logout button{width:100%;border:1px solid #45675d;border-radius:8px;background:transparent;color:#cbdcd3;padding:9px 12px;font-size:12px}.logout button:hover{background:#224b46}
main{margin-left:236px;padding:40px clamp(24px,4vw,66px) 36px;max-width:1740px;min-width:0}header{display:flex;align-items:center;justify-content:space-between;gap:24px}.overview-header{align-items:flex-start;margin-bottom:29px}.eyebrow{font-size:10px;font-weight:650;letter-spacing:2px;text-transform:uppercase;color:#75867b;margin-bottom:9px}.intro{color:var(--muted);font-size:13px;margin-bottom:0;max-width:600px}.snapshot{text-align:right;flex:none;margin-top:5px}.snapshot-label{display:block;color:#7c8980;font-size:10px;letter-spacing:1px}.snapshot time{display:block;color:#526b61;font-size:12px;font-variant-numeric:tabular-nums;margin-top:3px}.refresh{display:inline-flex;align-items:center;gap:6px;font-size:12px;margin-top:8px}.refresh span{font-size:16px;line-height:1}
.search-panel{display:flex;align-items:center;gap:26px;padding:19px 22px;background:#fff;border:1px solid var(--line);border-radius:12px;margin-bottom:23px}.search-panel label{margin:0;font-size:12px;font-weight:600;white-space:nowrap}.search-controls{display:flex;align-items:center;gap:10px;flex:1;min-width:0}.search-input{position:relative;display:flex;flex:1;min-width:0}.search-input::before{content:"";position:absolute;top:14px;left:15px;width:11px;height:11px;border:1.6px solid #7f9487;border-radius:50%;pointer-events:none}.search-input::after{content:"";position:absolute;top:26px;left:25px;width:6px;height:1.5px;background:#7f9487;transform:rotate(45deg);pointer-events:none}.search-input input{width:100%;min-width:0;padding-left:39px;background:#f8faf7}.search-panel button{padding-inline:23px;white-space:nowrap}.clear-search{font-size:12px;color:#63786c;white-space:nowrap;padding:9px 2px}.search-feedback{font-size:12px;color:var(--muted);margin:-10px 1px 22px}.search-feedback strong{color:var(--ink);font-weight:600}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:18px;min-width:0}.card{background:#fff;border:1px solid var(--line);border-radius:15px;padding:24px;margin:12px 0;min-width:0}.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin-bottom:35px}.metric{position:relative;background:#fff;border:1px solid var(--line);border-radius:12px;padding:20px 22px 17px;min-width:0}.metric:first-child{border-top:2px solid #487363;padding-top:19px}.metric-label{font-size:12px;color:#62766b}.metric-value{display:flex;align-items:baseline;gap:8px;margin:8px 0 9px}.stat{font-size:35px;line-height:1.2;font-weight:600;letter-spacing:-1px;font-variant-numeric:tabular-nums}.metric-unit{font-size:11px;color:#7e8f82}.metric-note{font-size:10px;color:#7a897d;line-height:1.6;margin:0}.metric-note strong{font-weight:500;color:#476c59}.section-heading{display:flex;align-items:flex-end;justify-content:space-between;gap:24px;margin:0 0 18px}.section-heading h2{margin:0 0 5px}.section-heading .eyebrow{margin-bottom:7px}.section-description{font-size:12px;color:var(--muted);margin:0}.section-count{font-size:11px;color:#77877c;white-space:nowrap;padding-bottom:3px}.stock-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:19px}.stock-card{display:flex;flex-direction:column;background:#fff;border:1px solid var(--line);border-radius:15px;min-width:0;padding:23px 25px 19px;box-shadow:0 3px 10px #233d3210;transition:border-color .18s,box-shadow .18s}.stock-card:hover{border-color:#a2b8a5;box-shadow:0 6px 20px #233d3215}.stock-top{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:16px}.badge{display:inline-flex;align-items:center;gap:6px;border-radius:5px;padding:3px 8px;font-size:10px;font-weight:500;line-height:1.65;max-width:100%;overflow-wrap:anywhere}.badge::before{content:"";height:5px;width:5px;border-radius:50%;background:currentColor;flex:none}.badge-good{color:#40735b;background:#edf4ed}.badge-warn{color:#946728;background:#faf2e5}.badge-neutral{color:#758277;background:#eff2ed}.version{font-size:11px;color:#76877a;white-space:nowrap;font-variant-numeric:tabular-nums}.stock-name{font-size:23px;font-weight:650;letter-spacing:-.4px;margin:0 0 4px;overflow-wrap:anywhere}.stock-name a{color:#21483e}.stock-symbol{font:11px/1.6 Consolas,monospace;letter-spacing:.5px;color:#7b8b7e}.watcher-count{margin:12px 0 17px;font-size:11px;color:#6a7e6d}.watcher-count strong{color:#41634d;font-weight:600}.stock-meta{display:grid;grid-template-columns:1fr 1fr;gap:15px;margin:0 0 18px;padding-top:16px;border-top:1px solid #edf0e9}.stock-meta div{min-width:0}.stock-meta dt{font-size:10px;letter-spacing:.5px;color:#7c8b7e;margin-bottom:5px}.stock-meta dd{font-size:12px;line-height:1.75;color:#445f4d;overflow-wrap:anywhere;margin:0}.coverage{padding:12px 13px;border-radius:8px;margin-top:auto;background:#f6f7f3;color:#617163}.coverage-warn{background:#faf6ed;color:#866b3c}.coverage-good{background:#f0f5ef;color:#56765b}.coverage-title{display:flex;align-items:center;gap:6px;font-size:11px;font-weight:600}.coverage-dot{display:block;width:5px;height:5px;background:currentColor;border-radius:50%;flex:none}.coverage-note{margin:4px 0 0;font-size:10px;line-height:1.7}.coverage details{margin-top:5px;font-size:11px}.coverage summary{cursor:pointer;width:fit-content;max-width:100%;font-size:10px}.coverage ul{padding-left:17px;margin:8px 0 0;overflow-wrap:anywhere}.coverage li+li{margin-top:7px}.stock-footer{display:flex;align-items:center;justify-content:space-between;gap:12px;border-top:1px solid #edf0e9;padding-top:16px;margin-top:18px}.source-count{font-size:10px;color:#7d8b7d}.read-link{display:inline-flex;align-items:center;justify-content:center;gap:15px;padding:7px 11px;border:1px solid #cbd8c9;border-radius:6px;font-size:11px;font-weight:600;white-space:nowrap;color:#34624c}.read-link:hover{background:#f1f6ee;text-decoration:none}.read-link span{font-size:14px;line-height:1}
.members-section{margin-top:39px}.members-panel{background:#fff;border:1px solid var(--line);border-radius:12px;overflow:hidden}.members-panel>summary{display:flex;align-items:center;justify-content:space-between;gap:18px;padding:18px 22px;cursor:pointer;list-style:none;color:#526d5b;font-size:12px}.members-panel>summary::-webkit-details-marker{display:none}.members-panel>summary::after{content:"+";font-size:20px;font-weight:300;color:#719077;line-height:1}.members-panel[open]>summary::after{content:"−"}.members-panel[open]>summary{border-bottom:1px solid var(--line)}.member-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;padding:20px}.member-card{min-width:0;border:1px solid #e5ebe2;border-radius:10px;padding:20px}.member-top{display:flex;align-items:flex-start;justify-content:space-between;gap:10px}.member-top h3{font-size:15px;overflow-wrap:anywhere;margin-bottom:4px}.member-role{font-size:10px;color:#7b8a7c;margin-bottom:13px}.subscription{padding:13px 0;border-top:1px solid #edf0e9}.subscription-heading{display:flex;align-items:flex-start;justify-content:space-between;gap:10px;font-size:12px}.subscription-heading a{font-weight:600;overflow-wrap:anywhere}.subscription-code{display:block;font:10px/1.8 Consolas,monospace;font-weight:400;color:#7e8b7e}.subscription-meta{font-size:10px;color:#778777;margin:6px 0 0}.subscription-focus{font-size:11px;color:#526e57;line-height:1.7;margin:5px 0 0}.theme-title{font-size:12px;font-weight:600;margin:0 0 4px}.subscription-record{font-size:10px;color:#7d8b7e;border-top:1px solid #edf0e9;padding-top:11px;margin-top:4px}.subscription-record summary{cursor:pointer;width:fit-content}.subscription-record p{margin:8px 0 0}.empty-state{border:1px dashed #cdd8ca;border-radius:12px;padding:34px 24px;text-align:center;background:#fafbf7}.empty-state h3{font-size:15px;margin-bottom:7px}.empty-state p{font-size:12px;color:var(--muted);margin:0}.empty-members{padding:22px;color:var(--muted);font-size:12px;margin:0}.overview-footer{display:flex;justify-content:space-between;gap:20px;border-top:1px solid #dde5d8;margin-top:34px;padding-top:17px;color:#85917f;font-size:10px;letter-spacing:.3px}.overview-footer p{margin:0}
.chip{display:inline-block;background:#edf3eb;padding:3px 10px;border-radius:6px;margin:4px;font-size:12px;overflow-wrap:anywhere}.warn{background:#fbf0dc;color:#875e23}.table-wrap{overflow-x:auto;max-width:100%}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:12px;border-bottom:1px solid #e3e8e2;vertical-align:top}input,button{border:1px solid #c4d1c2;border-radius:7px;padding:9px 13px}button{background:#28614e;color:#fff}button:hover{background:#204e3f}input{max-width:100%;background:#fff;color:var(--ink)}input::placeholder{color:#9aa69b;font-size:12px}label{display:block;margin:16px 0 6px}.section-nav{border-block:1px solid var(--line);padding:12px 0;margin-top:25px}.section-nav a{display:inline-block;margin:5px 14px 5px 0;font-size:12px}.login{margin:9vh auto;max-width:460px;padding:36px;background:#fff;border:1px solid var(--line);border-radius:16px;box-shadow:0 12px 44px #233d3209}.login h1{font-size:27px}.login input{width:100%}.login button{margin-top:24px;width:100%}.login .remember{display:flex;align-items:center;gap:10px;cursor:pointer;font-size:13px}.login .remember input{width:auto;flex:none;margin:0;accent-color:#28614e}
@media(min-width:1680px){.stock-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:1180px){.sidebar{width:208px;padding-inline:17px}.brand-name{font-size:17px}.brand-mark{width:34px;height:37px}.brand{gap:9px;padding-inline:5px}main{margin-left:208px;padding-inline:28px}.search-panel{gap:15px}.metrics{gap:11px}.metric{padding-inline:16px}.snapshot time{max-width:170px}.stock-card{padding-inline:20px}}
@media(max-width:980px) and (min-width:761px){.overview-header{display:block}.snapshot{text-align:left;display:flex;align-items:center;gap:9px;margin-top:16px}.snapshot time{max-width:none;margin:0}.refresh{margin:0 0 0 7px}.search-panel{display:block}.search-panel label{margin-bottom:9px}.metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.stock-grid,.member-grid{grid-template-columns:minmax(0,1fr)}}
@media(max-width:760px){html{scroll-padding-top:16px}.sidebar{position:static;width:auto;height:auto;padding:18px 22px 13px;display:block;overflow:visible}.brand{padding:0}.brand-mark{height:34px;width:33px;border-radius:8px;font-size:18px}.brand-name{font-size:17px}.brand-caption{font-size:9px;letter-spacing:1.5px}.nav-label,.sidebar-note{display:none}.main-nav{display:flex;gap:6px;margin-top:18px}.main-nav a{font-size:12px;padding:8px 11px;gap:7px;min-width:0;white-space:nowrap}.nav-index{font-size:8px}.sidebar-bottom{position:absolute;right:22px;top:24px;padding:0}.logout button{width:auto;padding:5px 10px;font-size:10px}.sidebar-bottom form{margin:0}main{margin:0;padding:27px 22px 26px;max-width:none}h1{font-size:27px;letter-spacing:-.6px}h2{font-size:20px}.overview-header{display:block;margin-bottom:23px}.eyebrow{font-size:9px;margin-bottom:7px}.intro{font-size:12px}.snapshot{display:flex;align-items:center;flex-wrap:wrap;gap:4px 8px;text-align:left;margin-top:16px}.snapshot-label{font-size:9px}.snapshot time{font-size:10px;margin:0;max-width:none}.refresh{font-size:10px;margin:0 0 0 auto}.search-panel{display:block;padding:15px;margin-bottom:18px}.search-panel label{font-size:11px;margin-bottom:9px}.search-controls{flex-wrap:wrap;gap:8px}.search-input{flex-basis:100%}.search-input input{font-size:14px;padding-block:9px}.search-panel button{font-size:12px;padding:7px 21px}.clear-search{font-size:11px;padding:7px 4px}.search-feedback{font-size:11px;margin:-4px 0 19px}.metrics{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-bottom:28px}.metric{padding:16px 15px 13px}.metric:first-child{padding-top:15px}.metric-label{font-size:11px}.stat{font-size:30px}.metric-value{margin:8px 0 6px}.metric-note{font-size:9px}.section-heading{gap:12px;margin-bottom:15px;align-items:center}.section-description{font-size:11px}.section-count{font-size:10px;white-space:normal;text-align:right;flex:none;max-width:78px}.stock-grid,.member-grid,.grid{grid-template-columns:minmax(0,1fr)}.stock-grid{gap:14px}.stock-card{padding:20px 19px 17px;border-radius:12px}.stock-name{font-size:22px}.stock-top{margin-bottom:14px}.stock-meta{gap:12px}.stock-meta dd{font-size:11px}.members-section{margin-top:31px}.members-panel>summary{font-size:11px;padding:16px}.member-grid{padding:13px;gap:12px}.member-card{padding:16px}.overview-footer{display:block;font-size:9px;padding-top:13px;margin-top:26px}.overview-footer p+p{margin-top:4px}.login{margin:6vh 20px;max-width:none;padding:27px 23px}.login h1{font-size:24px}.card{padding:20px}header{align-items:flex-start;flex-wrap:wrap}}
.metric-note,.coverage-note,.coverage summary,.source-count,.subscription-meta,.member-role{font-size:11px}h1,h2,h3{overflow-wrap:anywhere}
@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto!important;transition:none!important}}
'''
DASHBOARD_CSS = CSS


def e(value):
    return escape(str(value if value is not None else '—'), quote=True)


def local_time(value):
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00')).astimezone(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M 北京时间')
    except (ValueError, TypeError):
        return '—'


def period_label(research):
    review = (research.get('baseline') or {}).get('document', {}).get('financial_review', {})
    period = research.get('financial_period') or review.get('period')
    if not period:
        return '报告期尚待核对'
    if not review.get('latest_available_checked', research.get('financial_verified', False)):
        return e(period) + ' 待核；已核历史数据见正文'
    return '已核报告期 ' + e(period)


def evidence_links(values):
    return ' '.join('<a class="chip" href="#source-' + e(quote(str(value), safe='')) + '">来源 ' + e(value) + '</a>' for value in values)


def stock_url(symbol):
    return '/stocks/' + quote(str(symbol), safe='')


def safe_url(value):
    value = str(value or '')
    if any(ord(c) <= 32 or ord(c) == 127 for c in value) or '\\' in value:
        return None
    try:
        p = urlsplit(value)
        if p.scheme in ('http', 'https') and p.hostname and not p.username and not p.password:
            return value
    except ValueError:
        pass
    return None


def _page(title, body, csrf_token='', login=False):
    nav = ''
    if not login:
        overview = title == '订阅概览'
        nav = '<aside class="sidebar"><a class="brand" href="/" aria-label="Stock Watch 研讯观察首页"><span class="brand-mark" aria-hidden="true">研</span><span><span class="brand-name">Stock Watch</span><span class="brand-caption">研讯观察</span></span></a><p class="nav-label">WORKSPACE</p><nav class="main-nav" aria-label="主导航">'
        for index, href, label, current in [('01', '/', '工作台总览', overview), ('02', '/#stocks', '股票研究', not overview and title == '股票研究'), ('03', '/#members', '成员订阅', False)]:
            nav += '<a href="' + href + '"' + (' aria-current="page"' if current else '') + '><span class="nav-index" aria-hidden="true">' + index + '</span>' + label + '</a>'
        nav += '</nav><div class="sidebar-bottom"><p class="sidebar-note">让每条信息回到研究。<span>订阅 · 证据 · 持续跟踪</span></p><form class="logout" action="/logout" method="post"><input type="hidden" name="csrf" value="' + e(csrf_token) + '"><button>退出登录</button></form></div></aside>'
    return '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + e(title) + ' · Stock Watch</title><link rel="stylesheet" href="/assets/dashboard.css"></head><body><a class="skip" href="#main">跳到内容</a>' + nav + ('<main id="main" class="login">' if login else '<main id="main">') + body + '</main></body></html>'


def _status(research):
    return {'usable':'研究可用','partial':'部分可用 · 待核','needs_update':'需要更新','queued':'等待研究','running':'研究整理中','failed':'研究待核','not_started':'尚无研究'}.get(research.get('status'), '研究待核')


_CHECK_OUTCOMES = {'checked': '核查成功 · 无新增', 'missing': '核查成功 · 已记录资料缺失',
                   'updated': '核查成功 · 已发布新版'}


def _overview_coverage(research):
    """Coverage describes the latest check, independently of baseline readiness."""
    update = research.get('current_update') or {}
    gaps = update.get('gaps') or []
    if update.get('outcome') in _CHECK_OUTCOMES:
        title, tone = _CHECK_OUTCOMES[update['outcome']], 'good'
        note = '日常覆盖至 ' + e(local_time(update.get('covered_through')))
        if not update.get('coverage_complete') or gaps:
            note += '<br>完整核验至 ' + e(local_time(update.get('verified_through')))
    elif gaps or update.get('coverage_complete') is False:
        title, tone = '资料仍待补核', 'warn'
        note = '已核内容可独立参考，完整资料窗口仍待补齐。' if research.get('status') == 'usable' else '完整资料窗口仍待补齐，请结合研究状态阅读。'
    elif update.get('coverage_complete') is True:
        title, tone = '本次窗口已核验', 'good'
        note = '覆盖状态仅对应最近一次检查范围。'
    else:
        title, tone = '资料覆盖待确认', 'neutral'
        note = '尚无完整资料窗口的核验记录。'
    body = '<div class="coverage coverage-' + tone + '"><div class="coverage-title"><span class="coverage-dot" aria-hidden="true"></span>' + title + '</div><p class="coverage-note">' + note + '</p>'
    if gaps:
        body += '<details><summary>查看 ' + e(len(gaps)) + ' 项待核事项</summary><ul>' + ''.join('<li>' + e(gap) + '</li>' for gap in gaps) + '</ul></details>'
    return body + '</div>'


def _overview_stock(stock):
    research = stock.get('research') or {}
    status, tone = {
        'usable': ('基本面可参考', 'good'), 'partial': ('基础资料待补核', 'warn'),
        'needs_update': ('研究需要更新', 'warn'), 'queued': ('等待研究', 'neutral'),
        'running': ('研究整理中', 'neutral'), 'failed': ('研究待复核', 'warn'),
        'not_started': ('研究尚待建立', 'neutral'),
    }.get(research.get('status'), ('研究待复核', 'warn'))
    baseline = research.get('baseline') or {}
    version = baseline.get('version') or research.get('latest_version')
    watchers = stock.get('watchers') or []
    active = sum(bool(w.get('active')) and bool(w.get('enabled')) and not w.get('paused') for w in watchers)
    url = e(stock_url(stock.get('symbol')))
    body = '<article class="stock-card"><div class="stock-top"><span class="badge badge-' + tone + '">' + status + '</span><span class="version">' + ('版本 v' + e(version) if version is not None else '尚无研究版本') + '</span></div>'
    body += '<h3 class="stock-name"><a href="' + url + '">' + e(stock.get('name')) + '</a></h3><div class="stock-symbol">' + e(stock.get('symbol')) + '</div><p class="watcher-count"><strong>' + e(active) + ' 人</strong>启用关注<span aria-hidden="true"> · </span>共 ' + e(len(watchers)) + ' 人订阅</p>'
    body += '<dl class="stock-meta"><div><dt>财务期间</dt><dd>' + period_label(research) + '</dd></div><div><dt>材料截止</dt><dd>' + e(local_time(research.get('as_of'))) + '</dd></div></dl>'
    body += _overview_coverage(research)
    body += '<div class="stock-footer"><span class="source-count">研究来源 ' + e(research.get('source_count', 0)) + ' 份</span><a class="read-link" href="' + url + '" aria-label="阅读' + e(stock.get('name')) + '研究档案">阅读研究档案<span aria-hidden="true">→</span></a></div></article>'
    return body


def _overview_member(member):
    active = bool(member.get('active'))
    role = {'admin': '管理员', 'member': '成员', 'legacy': '共享订阅'}.get(member.get('role'), '成员')
    body = '<article class="member-card"><div class="member-top"><div><h3>' + e(member.get('user_id')) + '</h3><p class="member-role">' + role + '</p></div><span class="badge badge-' + ('good' if active else 'neutral') + '">' + ('已启用' if active else '成员已停用') + '</span></div>'
    for stock in member.get('stocks', []):
        enabled = active and stock.get('enabled') and not stock.get('paused')
        state = '关注中' if enabled else '成员已停用' if not active else '已暂停' if stock.get('paused') else '未启用'
        direction = {'both': '双向', 'positive': '利好', 'negative': '利空'}.get(stock.get('direction'), '未设置')
        level = {'important': '重要及以上', 'all': '全部', 'none': '不推送'}.get(stock.get('push_level'), '未设置')
        body += '<div class="subscription"><div class="subscription-heading"><a href="' + e(stock_url(stock.get('symbol'))) + '">' + e(stock.get('name')) + '<span class="subscription-code">' + e(stock.get('symbol')) + '</span></a><span class="badge badge-' + ('good' if enabled else 'neutral') + '">' + state + '</span></div><p class="subscription-meta">关注方向 ' + direction + '<span aria-hidden="true"> · </span>推送等级 ' + level + '</p><p class="subscription-focus">关注点：' + e(stock.get('focus') or '尚未设置') + '</p></div>'
    for theme in member.get('themes', []):
        enabled = active and theme.get('enabled')
        body += '<div class="subscription"><div class="subscription-heading"><p class="theme-title">主题 · ' + e(theme.get('name')) + '</p><span class="badge badge-' + ('good' if enabled else 'neutral') + '">' + ('已启用' if enabled else '成员已停用' if not active else '未启用') + '</span></div><p class="subscription-meta">关键词：' + e('、'.join(theme.get('keywords', [])) or '尚未设置') + '</p></div>'
    if not member.get('stocks') and not member.get('themes'):
        body += '<p class="muted">暂无股票或主题订阅。</p>'
    body += '<details class="subscription-record"><summary>订阅记录</summary><p>配置版本 ' + e(member.get('config_version')) + '<br>更新于 ' + e(local_time(member.get('updated_at'))) + '</p></details></article>'
    return body


def render_overview(view, csrf_token=''):
    members, stocks = view.get('members', []), view.get('stocks', [])
    counts, query = view.get('counts', {}), str(view.get('query') or '')
    usable = counts.get('usable_research', sum(s.get('research', {}).get('status') == 'usable' for s in stocks))
    enabled = counts.get('active_stocks', sum(any(w.get('active') and w.get('enabled') and not w.get('paused') for w in s.get('watchers', [])) for s in stocks))
    body = '<header class="overview-header"><div><p class="eyebrow">Research workspace / 研究工作台</p><h1>订阅与研究总览</h1><p class="intro">把关注清单与公司研究放在一起，持续核对事实、假设与待补材料。</p></div><div class="snapshot"><span class="snapshot-label">页面快照</span><time>' + e(local_time(view.get('snapshot_at'))) + '</time><a class="refresh" href="/"><span aria-hidden="true">↻</span>刷新概览</a></div></header>'
    body += '<form class="search-panel" method="get" action="/" role="search"><label for="q">搜索成员、股票或主题</label><div class="search-controls"><div class="search-input"><input id="q" name="q" type="search" value="' + e(query) + '" placeholder="公司名称、证券代码或成员" maxlength="128"></div><button>搜索</button><a class="clear-search" href="/">清空搜索</a></div></form>'
    if query:
        body += '<p class="search-feedback" role="status">“' + e(query) + '”的搜索结果：<strong>' + e(len(stocks)) + ' 只股票</strong>、<strong>' + e(len(members)) + ' 位成员</strong>。下方概览数字为全部订阅。</p>'
    else:
        body += '<p class="search-feedback">当前展示全部订阅。研究可参考程度与资料覆盖情况分别标注。</p>'
    body += '<div class="metrics" aria-label="全部订阅概览">'
    metrics = [
        ('关注股票', counts.get('stocks', len(stocks)), '只', '其中 <strong>' + e(enabled) + ' 只</strong>启用关注'),
        ('基本面可参考', usable, '只', '满足基本参考门槛，仍可有资料待核'),
        ('基础研究待完善', counts.get('pending_research', sum(s.get('research', {}).get('status') != 'usable' for s in stocks)), '只', '未列入“基本面可参考”的股票'),
        ('订阅成员', counts.get('members', len(members)), '位', '股票与主题的个人关注清单'),
    ]
    for label, count, unit, note in metrics:
        body += '<div class="metric"><div class="metric-label">' + label + '</div><div class="metric-value"><span class="stat">' + e(count) + '</span><span class="metric-unit">' + unit + '</span></div><p class="metric-note">' + note + '</p></div>'
    body += '</div><section id="stocks" aria-labelledby="stocks-heading"><div class="section-heading"><div><p class="eyebrow">Research library</p><h2 id="stocks-heading">股票研究</h2><p class="section-description">先读研究，再看仍需补核的证据。</p></div><span class="section-count">' + e(len(stocks)) + ' 只' + ('匹配股票' if query else '关注股票') + '</span></div>'
    if stocks:
        body += '<div class="stock-grid">' + ''.join(_overview_stock(s) for s in stocks) + '</div>'
    else:
        body += '<div class="empty-state"><h3>暂无匹配的股票研究</h3><p>' + ('可清空搜索后查看全部股票；成员或主题的匹配结果见下方成员订阅。' if query else '关注清单中的股票将在此展示研究与核验状态。') + '</p></div>'
    body += '</section><section id="members" class="members-section" aria-labelledby="members-heading"><div class="section-heading"><div><p class="eyebrow">Subscriptions</p><h2 id="members-heading">成员订阅</h2><p class="section-description">按成员查看关注方向、推送等级与主题。</p></div><span class="section-count">' + e(len(members)) + ' 位' + ('匹配成员' if query else '订阅成员') + '</span></div><details class="members-panel"' + (' open' if query else '') + '><summary>查看成员的股票与主题订阅明细</summary>'
    body += ('<div class="member-grid">' + ''.join(_overview_member(m) for m in members) + '</div>') if members else '<p class="empty-members">暂无匹配的成员订阅。可清空搜索后查看全部内容。</p>'
    body += '</details></section><footer class="overview-footer"><p>STOCK WATCH · 研讯观察</p><p>研究状态与资料缺口均以已保存记录为准。</p></footer>'
    return _page('订阅概览', body, csrf_token)


SECTIONS = [('business_model','商业模式'),('industry_cycle','行业周期'),('competitive_advantage','竞争优势'),('earnings_drivers','盈利驱动'),('financial_quality','财务质量'),('governance','公司治理'),('scenarios_expectations','情景与预期'),('valuation','估值'),('risks','风险'),('catalysts','催化因素')]


def _table(rows, fields):
    if not rows:
        return '<p class="muted">暂无已核材料</p>'
    return '<div class="table-wrap"><table><thead><tr>'+''.join('<th scope="col">'+e(label)+'</th>' for _,label in fields)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+(evidence_links(row.get(key,[])) if key == 'evidence_ids' else e(row.get(key)))+'</td>' for key,_ in fields)+'</tr>' for row in rows)+'</tbody></table></div>'


def render_stock(view, csrf_token=''):
    r = view.get('research',{})
    body = '<a href="/#stocks">← 返回股票研究</a><header><h1>'+e(view.get('name'))+' <small>'+e(view.get('symbol'))+'</small></h1><span class="chip">'+_status(r)+'</span></header>'
    body += _table(r.get('securities',[]), [('symbol','证券'),('market','市场'),('currency','币种')])
    update = r.get('current_update', {})
    if update:
        body += '<section class="card"><h2>当前检查与导出状态</h2>'
        if r.get('historical'):
            body += '<p class="muted">以下为当前运行状态，不代表所选历史版本当时的检查结果。</p>'
        for key, label in [('last_submitted','最近收到提交'),('last_checked','最近检查'),
                           ('last_updated','最近实质更新'),('covered_through','日常覆盖至'),
                           ('verified_through','完整核验至')]:
            body += '<p>'+label+'：'+e(local_time(update.get(key)))+'</p>'
        statuses = {'queued':'等待处理','running':'处理中','completed':'已完成','validated':'仅校验',
                    'no_change':'无实质变化','incomplete':'材料不完整','conflict':'版本冲突','failed':'处理失败',
                    'committed_export_pending':'已入库，等待导出'}
        statuses['completed'] = _CHECK_OUTCOMES.get(update.get('outcome'), '已完成')
        if update.get('daily_kind') == 'checked':
            statuses['incomplete'] = '已记录本次核查，所查材料未发现实质变化'
        elif update.get('daily_kind') == 'missing':
            statuses['incomplete'] = '已记录缺失链接，原文待核'
        body += '<p>最近任务状态：'+e(statuses.get(update.get('task_status'), '暂无任务'))+'</p>'
        body += '<p>导出状态：'+e({'exported':'已导出','pending':'待恢复导出','not_required':'本次无需导出'}.get(update.get('export_status'),'暂无记录'))+'</p>'
        if update.get('coverage_complete') is False:
            body += '<p>覆盖核验：仍有资料待补核，已核实的研究变化可独立保存。</p>'
        elif update.get('coverage_complete') is True:
            body += '<p>覆盖核验：本次窗口已核验完成。</p>'
        gaps = update.get('gaps', [])
        body += '<p>覆盖缺口：'+(e('；'.join(str(gap) for gap in gaps)) if gaps else '暂无已记录缺口')+'</p></section>'
    baseline = r.get('baseline')
    if not baseline:
        return _page('股票研究',body+'<section class="card"><h2>研究尚待建立</h2><p>该股票已进入关注清单。研究材料完成整理与核验后，将在此展示。</p></section>',csrf_token)
    doc = baseline.get('document',{})
    body += '<p class="muted">材料截止 '+e(local_time(r.get('as_of')))+' · '+period_label(r)+' · 版本 '+e(baseline.get('version'))+'</p>'
    if r.get('historical'):
        body += '<p class="chip warn">当前查看历史版本</p>'
    body += '<div class="grid">'
    for key,label in [('trackable','事件可追踪'),('fundamental','基本面可参考'),('expectation_comparison','预期比较已验证'),('validated_prediction','预测能力已验证')]:
        body += '<div class="card">'+label+'<p>'+('已具备' if r.get('readiness',{}).get(key) else '尚未具备')+'</p></div>'
    reasons = r.get('readiness',{}).get('reasons',[])
    if reasons:
        labels = {'latest_financial_period_not_reconciled':'最新财报尚未完成核对','missing_financial_review':'缺少财务期间核验','missing_financial_metrics':'财务指标证据不足','missing_evidenced_monitor_mapping':'监控路径缺少可追溯证据','missing_evidenced_core_assumption':'核心假设缺少可追溯证据'}
        body += '</div><section class="card"><h2>研究待核事项</h2>' + ''.join('<p>'+e(labels.get(reason, '研究章节尚待补全或核验' if ':' in reason else '研究证据尚未满足完整核验要求'))+'</p>' for reason in reasons) + '</section>'
    body += ('' if reasons else '</div>') + '<nav class="section-nav"   aria-label="研究章节">'+''.join('<a href="#'+key+'">'+label+'</a>' for key,label in SECTIONS)+'</nav>'
    for key,label in SECTIONS:
        section = doc.get('sections',{}).get(key,{})
        body += '<section class="card" id="'+key+'"><h2>'+label+'</h2>'
        for statement in section.get('statements',[]):
            body += '<p><span class="chip">'+e({'fact':'事实','inference':'推断','assumption':'假设','unknown':'未知'}.get(statement.get('kind'),'待核'))+'</span>'+e(statement.get('text'))+' '+evidence_links(statement.get('evidence_ids',[]))+'</p>'
        if not section.get('statements'):
            body += '<p class="muted">本节暂无已核内容</p>'
        body += _table(section.get('metrics',[]), [('name','指标'),('value','数值'),('period','期间'),('unit','单位'),('currency','币种'),('basis','口径'),('evidence_ids','证据')]) if section.get('metrics') else ''
        body += '</section>'
    body += '<section class="card"><h2>假设与反证</h2>'+_table(doc.get('assumptions',[]), [('hypothesis','假设'),('counter_evidence','反证'),('review_condition','复核条件')])+'</section><section class="card"><h2>监控观察路径</h2>'+_table(doc.get('monitor_mappings',[]), [('event','事件'),('business','业务'),('metric','指标'),('transmission','影响路径'),('verify','验证方法')])+'</section><section class="card"><h2>原始来源</h2>'
    for source in doc.get('sources',[]):
        url = safe_url(source.get('url'))
        title = e(source.get('title'))
        body += '<p id="source-'+e(quote(str(source.get('id')),safe=''))+'">'+('<a rel="noopener noreferrer" href="'+e(url)+'">'+title+'</a>' if url else title)+'<br><span class="muted">'+e(source.get('locator'))+' · '+e(source.get('published_at'))+'</span></p>'
    body += '</section><section class="card"><h2>历史版本</h2>'
    for version in r.get('versions',[]):
        body += '<p><a href="'+e(stock_url(view.get('symbol'))+'?version='+quote(str(version.get('version')),safe=''))+'">版本 '+e(version.get('version'))+' · '+e(version.get('as_of'))+'</a></p>'
    return _page('股票研究',body+'</section>',csrf_token)


def render_login(message='', csrf_token='', next_path='/', username=''):
    body = '<p class="muted">STOCK WATCH · 研讯观察</p><h1>登录研究工作台</h1><p>查看成员订阅与股票研究基线。</p>'
    if message:
        body += '<p role="alert">'+e(message)+'</p>'
    body += '<form action="/login" method="post"><input type="hidden" name="csrf" value="'+e(csrf_token)+'"><input type="hidden" name="next" value="'+e(next_path)+'"><label for="username">用户名</label><input id="username" name="username" autocomplete="username" required value="'+e(username)+'"><label for="password">密码</label><input id="password" name="password" type="password" autocomplete="current-password" required><label class="remember" for="remember"><input id="remember" name="remember" type="checkbox" value="1" aria-describedby="remember-hint">在此设备保持登录30天</label><p id="remember-hint" class="muted">不勾选时登录有效期为8小时。仅在自己的设备上勾选。</p><button>登录</button></form>'
    return _page('登录',body,login=True)


def render_error(message, status=503):
    return _page('暂时无法显示','<h1>暂时无法显示</h1><p>'+e(message)+'</p><a href="/">返回概览</a>')
