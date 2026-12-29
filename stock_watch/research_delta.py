"""Evidence-only additions to a pinned research document, never arbitrary patches."""
from copy import deepcopy
from urllib.parse import urldefrag

from .research import SECTIONS, _keys


def brief(document):
    """Bound the daily read, keeping the source identities needed for comparison."""
    sources = document['sources']
    return {
        'financial_review': document.get('financial_review'),
        'source_count': len(sources),
        'recent_sources': [
            {'id': src['id'][:120], 'title': src['title'][:150],
             'available_at': src['available_at'], 'url': src['url'] if len(src['url']) <= 600 else None}
            for src in sources[-6:]
        ],
        'recent_facts': {
            name: next((s['text'][:240] for s in reversed(document['sections'][name]['statements'])
                        if s['kind'] == 'fact'), None)
            for name in ('governance', 'earnings_drivers', 'industry_cycle', 'financial_quality')
        },
    }


def merge_delta(base_document, delta, as_of, coverage):
    """Build a new, complete schema-1 candidate. Caller must run full validation."""
    _keys(delta, ('sources', 'sections', 'financial_review'), ('sources', 'sections'))
    sources, sections = delta['sources'], delta['sections']
    _keys(sections, SECTIONS)
    if not isinstance(sources, list) or not sources or not sections:
        raise ValueError('empty research delta')
    checked = {s['url'] for s in coverage['sources'] if s['status'] == 'ok'}
    old_urls = {urldefrag(s['url']).url for s in base_document['sources']}
    added = set()
    for src in sources:
        if not isinstance(src, dict) or not isinstance(src.get('id'), str):
            raise ValueError('invalid research fields')
        if not isinstance(src.get('url'), str) or src['url'] not in checked:
            raise ValueError('delta source not checked')
        url = urldefrag(src['url']).url
        if url in old_urls:
            raise ValueError('duplicate source URL')
        old_urls.add(url)
        added.add(src['id'])
    document = deepcopy(base_document)
    document['as_of'] = as_of
    document['sources'].extend(sources)
    cited = set()
    for name, part in sections.items():
        _keys(part, ('statements', 'metrics'))
        target = document['sections'][name]
        for key, entries in part.items():
            if not isinstance(entries, list) or not entries:
                raise ValueError('invalid research fields')
            for entry in entries:
                if not isinstance(entry, dict) or not isinstance(entry.get('evidence_ids'), list):
                    raise ValueError('invalid research fields')
                refs = entry['evidence_ids']
                if any(not isinstance(ref, str) for ref in refs):
                    raise ValueError('unknown evidence reference')
                if key == 'statements' and entry.get('kind') == 'fact':
                    if not added.intersection(refs):
                        raise ValueError('delta fact requires new evidence')
                    cited.update(refs)
                if key == 'metrics' and not added.intersection(refs):
                    raise ValueError('delta metric requires new evidence')
            target.setdefault(key, []).extend(entries)
    if not added <= cited:
        raise ValueError('delta source not cited by fact')
    if 'financial_review' in delta:
        review = delta['financial_review']
        if (not isinstance(review, dict) or not isinstance(review.get('source_id'), str)
                or review['source_id'] not in added or review.get('latest_available_checked') is not True):
            raise ValueError('invalid financial review')
        document['financial_review'] = review
    return document
