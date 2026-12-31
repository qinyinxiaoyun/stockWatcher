"""Translate a single, verified daily finding into an ordinary queued v1 item."""
from __future__ import annotations

from datetime import timedelta, timezone
from hashlib import sha256
from urllib.parse import urldefrag, urlsplit

from .research import SECTIONS, _keys, _text, _time


BEIJING = timezone(timedelta(hours=8))
DAILY_CONTRACT = {
    'daily': 'Copy the company daily_key. Submit ONE company immediately after checking its source.',
    'update': ['daily', 'url', 'title', 'locator', 'section', 'fact', 'analysis'],
    'checked': ['daily', 'url', 'checked'],
    'missing': ['daily', 'url', 'missing'],
    'rules': ('Use a public HTTPS URL. For new evidence, use an original document, the exact '
              'location, one section name and a distinct inference. Optional also is a list of '
              'up to 7 other {url,title,locator} originals supporting the same fact. Optional published_at '
              'must be timezone-aware. Otherwise give the concrete checked finding, or missing '
              'link reason and alternate sources tried. Checked and missing finish successfully '
              'without publishing a version. These advance daily coverage, not full verification. '
              'For checked or update only, optional resolved_gaps lists exact snapshot gaps fully '
              'resolved by this evidence. Omit it for partial progress. No other envelope. '
              'Retry the exact request for its original run_id. Use the full contract for corrections, '
              'financial review or completed verification.'),
}


class DailyInputError(ValueError):
    """Only fixed diagnostic codes, never caller-provided values."""


def daily_key(company_id, version, now):
    day = _time(now).astimezone(BEIJING).strftime('%Y%m%d')
    return f'{company_id}.{version}.{day}'


def _url(value):
    try:
        _text(value)
        parts = urlsplit(value)
        if (len(value) > 4096 or parts.scheme != 'https' or not parts.hostname
                or parts.username is not None or parts.password is not None
                or any(ch.isspace() or ord(ch) < 32 for ch in value)):
            raise ValueError()
    except ValueError:
        raise DailyInputError('invalid_daily_url') from None
    return value


def _source(entry, now):
    _keys(entry, ('url', 'title', 'locator', 'published_at'), ('url', 'title', 'locator'))
    url = _url(entry['url'])
    _text(entry['title'])
    _text(entry['locator'])
    published = entry.get('published_at')
    try:
        if published is not None and _time(published) > _time(now):
            raise ValueError()
    except ValueError:
        raise DailyInputError('invalid_daily_published_at') from None
    # The server can attest to the time of intake, not an earlier observation.
    source_id = 'D' + sha256(urldefrag(url).url.encode()).hexdigest()[:16]
    return dict(id=source_id, url=url, title=entry['title'], locator=entry['locator'],
                published_at=published, available_at=now, ingested_at=now)


def daily_item(request, company_id, base, anchor, now):
    """No fetches, new financial periods or complete-coverage claims."""
    url = _url(request.get('url'))
    coverage = {'from': anchor, 'through': now, 'complete': False,
                'sources': [{'url': url, 'status': 'ok'}], 'gaps': []}
    item = dict(company_id=company_id, expected_base_hash=base['content_hash'], coverage=coverage)
    if 'resolved_gaps' in request:
        coverage['resolved_gaps'] = request['resolved_gaps']
    for mode in ('checked', 'missing'):
        if mode in request:
            required = DAILY_CONTRACT[mode]
            _keys(request, (*required, 'resolved_gaps') if mode == 'checked' else required, required)
            _text(request[mode])
            if mode == 'missing':
                coverage['sources'][0]['status'] = 'failed'
                coverage['gaps'] = [f"缺失链接 · {request[mode]} ({url})"]
            return mode, dict(item, result='MISSING' if mode == 'missing' else 'NO_CHANGE',
                              summary=request[mode])

    required = DAILY_CONTRACT['update']
    _keys(request, (*required, 'also', 'published_at', 'resolved_gaps'), required)
    name = request['section']
    fact, analysis = request['fact'], request['analysis']
    _text(fact)
    _text(analysis)
    also = request.get('also', [])
    if name not in SECTIONS:
        raise DailyInputError('invalid_daily_section')
    if fact.strip() == analysis.strip():
        raise DailyInputError('daily_analysis_repeats_fact')
    if not isinstance(also, list) or len(also) > 7:
        raise DailyInputError('invalid_daily_also')
    # Different mirrors of an already recorded fact must not create versions.
    normalized = ''.join(fact.split())
    if any(s['kind'] == 'fact' and ''.join(s['text'].split()) == normalized
           for section in base['document']['sections'].values() for s in section['statements']):
        raise DailyInputError('daily_fact_already_saved')
    main = {k: request[k] for k in ('url', 'title', 'locator', 'published_at') if k in request}
    sources = [_source(entry, now) for entry in (main, *also)]
    refs = [source['id'] for source in sources]
    coverage['sources'] = [dict(url=s['url'], status='ok') for s in sources]
    statements = [dict(kind='fact', text=fact, evidence_ids=refs),
                  dict(kind='inference', text=analysis, evidence_ids=refs)]
    delta = dict(sources=sources, sections={name: dict(statements=statements)})
    return 'update', dict(item, result='UPDATE', summary=fact, delta=delta)
