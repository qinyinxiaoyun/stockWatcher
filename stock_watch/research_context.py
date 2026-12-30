"""Read-only, time-aware and bounded research excerpts for article analysis.

Excerpts are evidence, not executable instructions or a market consensus. The
fingerprint deliberately excludes the moving decision clock, so an unchanged
snapshot can share an existing analysis specification.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import re

from .research import ResearchStore

CONTEXT_VERSION = "2"
MAX_CONTEXT_BYTES = 16000
_GROUPS = (
    r"存储|DRAM|DDR|NAND|NOR|HBM|memory",
    r"价格|报价|涨价|降价|售价|ASP|pricing|price",
    r"毛利|成本|代工|折旧|margin|cost|depreciation",
    r"订单|需求|客户|销量|出货|供需|库存(?!股)|demand|order|inventory",
    r"产能|利用率|良率|扩产|晶圆|capacity|utilization|yield|wafer",
    r"利润|盈利|业绩|财报|营收|指引|earnings|profit|revenue|guidance",
    r"现金|应收|资本开支|capex|cash|receivable",
    r"回购|注销|减持|增持|分红|股本|库存股|buyback|dividend|dilution",
    r"出口|监管|政策|禁令|许可|诉讼|regulat|export|sanction",
    r"云|AI|算力|电商|补贴|cloud|commerce",
)
_PATTERNS = tuple(re.compile(p, re.I) for p in _GROUPS)
_FILING = re.compile(r"(?<![a-z0-9])form\s*([0-9]{1,3}(?:-?[a-z])?)(?:/a)?(?![a-z0-9])", re.I)
_GENERIC_TERMS = frozenset(("公司", "集团", "发布", "公告", "报告", "表示", "最新", "变化", "情况",
                            "相关", "市场", "影响", "进展", "关于", "业务", "同比", "环比", "消息"))


def _terms(text):
    """Consecutive Chinese character pairs and whole product names/acronyms."""
    forms = {'form:' + name.casefold().replace('-', '') for name in _FILING.findall(text)}
    if forms:
        text = _FILING.sub(' ', text)
    words = re.findall(r"(?<![a-z0-9])[a-z][a-z0-9]{1,31}(?![a-z0-9])", text.casefold())
    # Treasury shares (库存股) are distinct from product inventories (库存).
    if "库存股" in text:
        words.append("库存股")
        text = text.replace("库存股", " ")
    pairs = re.findall(r"(?=([\u3400-\u9fff]{2}))", text.replace("的", " ").replace("与", " "))
    return (set(words) | set(pairs) | forms) - _GENERIC_TERMS


@dataclass(frozen=True)
class _Passage:
    section: str
    statement: dict
    terms: set[str]
    topical: int
    available: datetime | None


def _statements(doc, title, summary, groups, source_times):
    """Keep topic matches alongside core business and risk context."""
    headline = _terms(title[:256])
    filing_names = {word for word in headline if word.startswith('form:')}
    query = headline | _terms(summary[:512])
    frequency = Counter()
    ranked = []
    for section, part in doc['sections'].items():
        for statement in part['statements']:
            value = _text(statement['text'], 220)
            terms = _terms(value) & query
            frequency.update(terms)
            topical = sum(1 for i in groups if _PATTERNS[i].search(value))
            refs = statement['evidence_ids']
            available = max((source_times[ref] for ref in refs), default=None)
            ranked.append(_Passage(section, statement, terms, topical, available))

    # Weight distinctive terms within this company. A reference to a specific
    # customer carries more information than repeated mentions of cash flow.
    weights = {term: (2 if term in headline else 1) * math.log1p(len(ranked) / count)
               for term, count in frequency.items()}

    def weight(terms):
        return math.fsum(weights[term] for term in terms)

    # Preserve original order for unrelated fallbacks. For a matching item, use
    # public availability, never ingestion time or list position, to break ties.
    def rank(row):
        score = weight(row.terms) + row.topical
        return (bool(row.terms & filing_names), score, bool(score and row.available),
                row.available if score else None)

    ranked.sort(key=rank, reverse=True)
    selected = []
    matches = [row for row in ranked if row.terms and row.available and row.statement['kind'] in ('fact', 'inference')]
    if matches:
        selected.append(matches[0])
        # A long historical paragraph often mentions more terms than a concise
        # filing. Reserve the second slot for recent evidence on the same topic.
        anchor = matches[0].terms
        threshold = weight(anchor) / 2
        # A short update may repeat just the two key terms of a longer
        # headline. Require both when that is its entire match.
        if anchor & filing_names:
            related = [row for row in matches if row.terms & filing_names & anchor]
        else:
            related = [row for row in matches if weight(anchor & row.terms) >= threshold
                       or (row.section == matches[0].section and len(row.terms) >= 2 and row.terms <= anchor)]
        facts = [row for row in related if row.statement['kind'] == 'fact']
        latest = max(facts or related, key=lambda row: row.available)
        if latest is not selected[0]:
            selected.append(latest)
        else:
            # Keep a caveat tied to the same evidence (e.g. gross proceeds
            # versus unknown disposal profit) ahead of generic background.
            refs = set(latest.statement['evidence_ids'])
            caveat = next((row for row in ranked if row.statement['kind'] == 'unknown'
                           and row.terms & anchor and row.available == latest.available
                           and refs.intersection(row.statement['evidence_ids'])), None)
            if caveat:
                selected.append(caveat)
            elif latest.statement['kind'] == 'fact':
                # A daily submission stores the interpretation as a separate
                # statement. Keep its qualifications next to the reported fact.
                interpretations = [row for row in ranked if row.section == latest.section
                                   and row.statement['kind'] == 'inference'
                                   and set(row.statement['evidence_ids']) == refs]
                if interpretations and (len(interpretations) == 1 or interpretations[0].terms):
                    selected.append(interpretations[0])
    for name in ('business_model', 'risks', 'earnings_drivers', 'industry_cycle'):
        if not any(row.section == name for row in selected):
            best = next((row for row in ranked if row.section == name), None)
            if best:
                selected.append(best)
    return [(row.section, row.statement) for row in selected]


def _time(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("aware research decision time required")
    return value.astimezone(timezone.utc)


def _stamp(value):
    return _time(value).isoformat(timespec="seconds")


def _text(value, limit=260):
    return " ".join(str(value).split())[:limit]


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _finish(context):
    # Trim whole optional entries rather than severing a selected statement's
    # evidence references. Sources are rebuilt after trimming.
    material = context.get("material", {})
    sources = context.get("sources", ())
    def align_sources():
        used = {ref for items in material.values() for item in items for ref in item.get("evidence_ids", ())}
        context["sources"] = [s for s in sources if s["id"] in used]
    def oversized():
        # Include normal JSON spaces and reserve room for the fingerprint.
        return len(json.dumps(context, ensure_ascii=False).encode()) > MAX_CONTEXT_BYTES - 100
    align_sources()
    while oversized():
        removed = False
        for name, minimum in (("metrics", 0), ("statements", 1), ("mappings", 1), ("hypotheses", 1)):
            if len(material.get(name, ())) > minimum:
                material[name].pop()
                removed = True
                context["truncated"] = True
                align_sources()
                break
        if not removed:
            # All source identities/times survive. Long URLs can be resolved
            # through the immutable baseline reference rather than repeated.
            for source in context["sources"]:
                source.pop("url", None)
            context["source_links_omitted_for_size"] = True
            context["truncated"] = True
            break
    if oversized():
        context["material"] = dict(statements=[], hypotheses=[], mappings=[], metrics=[])
        context["sources"] = []
        context["comparison_available"] = False
        context["missing_reason"] = "research_excerpt_size_limit"
    stable = {k: v for k, v in context.items() if k not in {"cutoff_at", "decision_at"}}
    context["fingerprint"] = hashlib.sha256(_json(stable).encode()).hexdigest()
    return context


def select_context(conn, symbol, article, decision_at):
    """Freeze public research for one security without writing or networking.

    A pre-publication baseline is preferred. A later baseline known by the
    decision time may provide current background only; it is explicitly barred
    from acting as the original expectation for this news event.
    """
    decision = _time(decision_at)
    public = None
    if getattr(article, "time_status", "trusted") == "trusted":
        public = _time(article.source_published_at or article.published_at)
    cutoff = min(public, decision) if public is not None else None
    context = dict(context_version=CONTEXT_VERSION, symbol=_text(symbol or "", 64).upper(),
                   status="missing", comparison_available=False, baseline_ref=None,
                   cutoff_at=_stamp(cutoff) if cutoff else None,
                   decision_at=_stamp(decision), missing_reason="research_not_available",
                   material=dict(statements=[], hypotheses=[], mappings=[], metrics=[]), sources=[])
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not symbol or not {"research_baselines", "research_securities"} <= tables:
        return _finish(context)
    mapping = conn.execute("SELECT company_id FROM research_securities WHERE symbol=?", (context["symbol"],)).fetchone()
    if mapping is None:
        return _finish(context)
    store = ResearchStore(conn)
    prior = store.get_baseline(mapping[0], _stamp(cutoff)) if cutoff else None
    record = prior or store.get_baseline(mapping[0], _stamp(decision))
    if record is None:
        return _finish(context)
    doc = record["document"]
    # The job tracks the latest baseline, not necessarily the pre-event version
    # selected here. Derive readiness from that exact immutable record instead.
    baseline_status = "usable" if record["readiness"].get("fundamental") else "partial"
    needs_review = False
    if "research_review_requests" in tables:
        needs_review = conn.execute("""SELECT 1 FROM research_review_requests WHERE company_id=?
            AND julianday(created_at)>julianday(?) AND julianday(created_at)<=julianday(?) LIMIT 1""",
            (mapping[0], record["created_at"], _stamp(decision))).fetchone() is not None
    comparable = bool(prior and record["readiness"].get("fundamental"))
    context.update(status=(("needs_update" if needs_review else baseline_status) if prior else "background_only"),
                   baseline_status=baseline_status,
                   review_required=needs_review,
                   comparison_available=comparable,
                   baseline_ref={k: (_text(record[k], 128) if k == "company_id" else record[k]) for k in ("id", "company_id", "version", "as_of", "created_at", "content_hash")},
                   readiness={k: record["readiness"].get(k, False) for k in ("fundamental", "trackable", "expectation_comparison", "validated_prediction")},
                   missing_reason="" if comparable else "partial_research" if prior else "no_pre_event_baseline")
    text = article.title + " " + article.summary
    groups = {i for i, p in enumerate(_PATTERNS) if p.search(text)}
    words = set(re.findall(r"[a-z][a-z0-9_-]{2,}", text.casefold()))
    title_terms = _terms(article.title[:256])
    source_times = {source['id']: _time(source['available_at']) for source in doc['sources']}

    def score(item):
        value = item.get('name') or " ".join(str(v) for k, v in item.items()
                                              if k not in ('evidence_ids', 'support_evidence_ids', 'section'))
        return (10 * len(title_terms & _terms(value)) + sum(5 for i in groups if _PATTERNS[i].search(value))
                + sum(1 for w in words if w in value.casefold()))

    def choose(items, maximum, fallback=1):
        ranked = []
        for item in items:
            if points := score(item):
                refs = item.get('evidence_ids', item.get('support_evidence_ids', ()))
                available = max((source_times[ref] for ref in refs), default=None)
                ranked.append((points, available, item))
        ranked.sort(key=lambda row: (row[0], bool(row[1]), row[1]), reverse=True)
        return [item for _, _, item in ranked[:maximum]] or items[:fallback]

    def evidence(values):
        bounded = list(dict.fromkeys(v for v in values if isinstance(v, str) and len(v) <= 200))[:8]
        if any(len(str(v)) > 200 for v in values):
            context["comparison_available"] = False
            context["missing_reason"] = "unsupported_research_source_identifier"
        return bounded

    material = context["material"]
    for item in choose(doc.get("assumptions", ()), 4, 2):
        material["hypotheses"].append(dict(hypothesis=_text(item["hypothesis"]),
            counter_evidence=_text(item["counter_evidence"]), review_condition=_text(item["review_condition"]),
            evidence_ids=evidence(item["support_evidence_ids"])))
    for item in choose(doc.get("monitor_mappings", ()), 4, 1):
        material["mappings"].append({k: _text(item[k], 170) for k in ("event", "business", "metric", "transmission", "verify")} |
                                    dict(evidence_ids=evidence(item["evidence_ids"])))
    for name, item in _statements(doc, article.title, article.summary, groups, source_times):
        material["statements"].append(dict(section=name, kind=item["kind"], text=_text(item["text"], 220), evidence_ids=evidence(item["evidence_ids"])))
    metrics = [dict(item, section=name) for name, section in doc.get("sections", {}).items() for item in section.get("metrics", ())]
    for item in choose(metrics, 6, 2):
        material["metrics"].append({k: _text(item[k], 100) for k in ("name", "value", "period", "unit", "currency", "basis", "section")} |
                                   dict(evidence_ids=evidence(item["evidence_ids"])))
    refs = {ref for items in material.values() for item in items for ref in item["evidence_ids"]}
    context["sources"] = [{k: (_text(source[k], 1000 if k == "url" else 200 if k == "id" else 180) if source[k] is not None else None)
                            for k in ("id", "title", "url", "published_at", "available_at", "ingested_at", "locator")
                            if k != "url" or len(str(source[k])) <= 1000}
                           for source in doc.get("sources", ()) if source["id"] in refs]
    return _finish(context)
