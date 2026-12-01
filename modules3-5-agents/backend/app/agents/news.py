"""News and Sentiment Analysis Agent (Module 5). Method notes are in docs/NEWS_AGENT.md.

Pipeline: relevance filter -> duplicate removal -> event detection -> sentiment + summary (LLM if configured, else
rule-based) -> verification status -> conflict detection. Nothing is generated that is not in the source text.
"""
import re
from datetime import datetime, timedelta, timezone
from itertools import combinations
from . import llm
from .llm import explain
from .schemas import ConflictingReport, NewsInput, NewsItem, NewsOutput

STOP = set("a an the and or of to in on for at by with as is are was were be its it this that from after over into amid "
           "says say said new will has have had than more us".split())
RANK = {"official_announcement": 0, "press_release": 1, "news_report": 2}
COMPANY_SUFFIX = {"limited", "ltd", "inc", "incorporated", "corp", "corporation", "plc", "co", "company", "holdings", "the"}

# ---- sentiment lexicon (rule-based fallback) ----
POS = {"beat": 2, "beats": 2, "surge": 2, "surges": 2, "soar": 2, "soars": 2, "jump": 1, "jumps": 1, "rally": 1, "rallies": 1,
       "growth": 1, "grows": 1, "gain": 1, "gains": 1, "rise": 1, "rises": 1, "upgrade": 2, "upgraded": 2, "wins": 1,
       "strong": 1, "outperform": 2, "expands": 1, "approval": 1, "approved": 1, "launches": 1, "partnership": 1,
       "milestone": 1, "improves": 1, "robust": 1}
NEG = {"miss": 2, "misses": 2, "missed": 2, "plunge": 2, "plunges": 2, "slump": 2, "slumps": 2, "fall": 1, "falls": 1,
       "drop": 1, "drops": 1, "decline": 1, "declines": 1, "loss": 1, "losses": 1, "downgrade": 2, "downgraded": 2,
       "lawsuit": 1, "probe": 1, "investigation": 1, "fraud": 2, "penalty": 1, "fined": 1, "weak": 1, "layoffs": 2,
       "recall": 1, "warning": 1, "slowdown": 1, "concerns": 1, "default": 2, "bankruptcy": 2}
PHRASES = {"beats estimates": 2, "beat estimates": 2, "tops estimates": 2, "raises guidance": 2, "raises forecast": 2,
           "raises outlook": 2, "record profit": 2, "record revenue": 2, "record high": 2, "all-time high": 2,
           "falls short": -2, "misses estimates": -2, "cuts guidance": -2, "cuts forecast": -2, "cuts outlook": -2,
           "lowers guidance": -2, "lowers outlook": -2, "record loss": -2, "profit warning": -2, "profit falls": -2}
NEGATORS = {"not", "no", "never", "without", "fails", "failed", "unable", "denies", "denied", "dismissed", "avoids", "averts"}
HEDGES = ("reportedly", "rumor", "rumour", "unconfirmed", "sources said", "sources say", "people familiar", "speculation",
          "alleged", "allegedly", "in talks", "plans to", "expected to", "considering", "likely to", "may ", "could ")
EVENTS = {
    "earnings": ("earnings", "quarterly", " q1", " q2", " q3", " q4", "results", "net profit", "revenue", "guidance", "eps"),
    "acquisition": ("acquire", "acquires", "acquired", "acquisition", "merger", "takeover", "buyout", "to buy ", "buys "),
    "partnership": ("partnership", "partners with", "collaborat", "alliance", "joint venture", "mou", "strategic deal", "wins contract", "contract"),
    "regulatory": ("sebi", "sec ", "regulator", "regulatory", "lawsuit", "probe", "penalty", "antitrust", "investigation", "court", "fined"),
    "product": ("launch", "unveil", "introduces", "rolls out", "new product"),
    "leadership": (" ceo", " cfo", "appoints", "resigns", "steps down", "chairman"),
    "dividend": ("dividend", "buyback", "share repurchase"),
}
SIGNIFICANCE = {  # interpretations, shown to the user labelled as such (not part of the source)
    "earnings": "Results show how revenue and profit are trending, which investors use to judge business performance.",
    "acquisition": "Acquisitions and mergers can change a company's size, costs and future revenue, and may involve spending or debt.",
    "partnership": "Partnerships and contracts can bring customers or capabilities; the real impact depends on terms that are often undisclosed.",
    "regulatory": "Regulatory or legal developments can lead to penalties, restrictions or extra compliance costs.",
    "product": "New products can open revenue streams, but success is uncertain until customers adopt them.",
    "leadership": "Changes in senior management can affect strategy and investor confidence.",
    "dividend": "Dividends and buybacks affect how much cash is returned to shareholders.",
}
NUM = re.compile(r"(?:[$₹€£]\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:billion|bn|million|mn|crore|cr|lakh|trillion|tn|b|m)\b)?)"
                 r"|(?:\d[\d,]*(?:\.\d+)?\s?(?:%|billion|bn|million|mn|crore|cr|lakh|trillion|tn)\b)", re.I)


def _toks(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _key(text: str) -> set[str]:
    return {t for t in _toks(text) if t not in STOP and (len(t) > 1 or t.isdigit())}


def _jac(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _strip_publisher(title: str) -> str:
    return re.sub(r"\s[-|–—]\s[^-|–—]{2,40}$", "", title)


def _parse(s):
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def name_variants(company_name: str | None, symbol: str) -> tuple[list[str], str]:
    names = []
    if company_name:
        words = [w for w in re.findall(r"[A-Za-z0-9&'-]+", company_name) if w.lower().strip(".") not in COMPANY_SUFFIX]
        if words:
            names.append(" ".join(words).lower())
    return names, symbol.split(".")[0]


def is_relevant(item: dict, names: list[str], ticker: str) -> bool:
    if item.get("source_kind") == "official_announcement" or (not names and len(ticker) < 3):
        return True
    text = f"{item['title']} {item.get('summary', '')}"
    if any(re.search(rf"\b{re.escape(n)}\b", text, re.I) for n in names):
        return True
    return len(ticker) >= 3 and bool(re.search(rf"\b{re.escape(ticker)}\b", text, re.I))


def dedupe(items: list[dict]) -> tuple[list[dict], int]:
    ordered = sorted(items, key=lambda i: (RANK.get(i["source_kind"], 2), i.get("published_at") or "9999"))
    kept, removed = [], 0
    for it in ordered:
        url = (it["url"] or "").split("?")[0].rstrip("/").lower()
        words = _key(_strip_publisher(it["title"]))
        nums = _numbers(f"{it['title']} {it.get('summary', '')}")

        def same(k):  # same story, unless the two reports state different figures (that is a conflict, not a duplicate)
            if k["_url"] == url:
                return True
            return _jac(k["_words"], words) >= 0.8 and not (nums and k["_nums"] and not (nums & k["_nums"]))
        dup = next((k for k in kept if same(k)), None)
        if dup:
            removed += 1
            if it.get("publisher") and it["publisher"] not in dup["also_reported_by"] and it["publisher"] != dup.get("publisher"):
                dup["also_reported_by"].append(it["publisher"])
        else:
            kept.append({**it, "_url": url, "_words": words, "_nums": nums, "also_reported_by": []})
    return kept, removed


def classify_rules(title: str, summary: str) -> tuple[str, float, str]:
    """Negation-aware keyword scoring. Headline counts double. A transparent baseline, not true language understanding."""
    score, hits = 0.0, []
    for text, w in ((title, 2), (summary, 1)):
        low = f" {text.lower()} "
        for ph, v in PHRASES.items():
            if ph in low:
                score += v * w; hits.append(ph)
        t = _toks(text)
        for i, tok in enumerate(t):
            v = POS.get(tok, 0) or -NEG.get(tok, 0)
            if v:
                if any(x in NEGATORS for x in t[max(0, i - 3):i]):
                    v = -v; tok = f"not {tok}"
                score += v * w; hits.append(tok)
    label = "positive" if score >= 2 else "negative" if score <= -2 else "neutral"
    return label, round(min(1.0, abs(score) / 6), 2), ("; ".join(hits[:5]) if hits else "no clear positive or negative signals")


def _sentences(text: str, n: int = 2, cap: int = 300) -> str:
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return " ".join(parts[:n])[:cap]


def _numbers(text: str) -> set[str]:
    return {re.sub(r"[\s,]", "", m.group()).lower().replace("billion", "bn").replace("million", "mn") for m in NUM.finditer(text)}


def find_conflicts(items: list[NewsItem]) -> list[ConflictingReport]:
    out = []
    for a, b in combinations(items, 2):
        shared = set(a.events) & set(b.events)
        if not shared or _jac(_key(a.title), _key(b.title)) < 0.2:
            continue
        da, db = _parse(a.published_at), _parse(b.published_at)
        if da and db and abs(da - db) > timedelta(days=7):
            continue
        srcs = [{"title": x.title, "publisher": x.publisher, "url": x.url} for x in (a, b)]
        na, nb = _numbers(f"{a.title} {a.summary}"), _numbers(f"{b.title} {b.summary}")
        topic = sorted(shared)[0]
        if na and nb and not (na & nb):
            out.append(ConflictingReport(kind="different_figures", topic=topic, sources=srcs,
                summary=f"Reports on the same {topic} event give different figures ({', '.join(sorted(na))} vs {', '.join(sorted(nb))}). "
                        "Neither is confirmed here; open both sources."))
        elif {a.sentiment, b.sentiment} == {"positive", "negative"}:
            out.append(ConflictingReport(kind="opposite_sentiment", topic=topic, sources=srcs,
                summary=f"Coverage of the same {topic} event differs in tone ({a.publisher or 'source A'}: {a.sentiment}, "
                        f"{b.publisher or 'source B'}: {b.sentiment}). Details may differ between reports."))
    return out[:5]


def run(inp: NewsInput) -> NewsOutput:
    now = datetime.now(timezone.utc)
    limits = [inp.official_status] if inp.official_status else []
    base = dict(symbol=inp.symbol, company_name=inp.company_name, providers=inp.providers,
                official_announcements={"status": inp.official_status, "count": len(inp.official_items)})
    raw = [{**i, "source_kind": i.get("source_kind", "news_report")} for i in inp.official_items + inp.items]
    names, ticker = name_variants(inp.company_name, inp.symbol)
    relevant = [i for i in raw if is_relevant(i, names, ticker)]
    irrelevant = len(raw) - len(relevant)
    kept, dups = dedupe(relevant)
    if not kept:
        failed = [p for p in inp.providers if p.get("status") == "failed"]
        return NewsOutput(status="failed", net_sentiment="unavailable", **base,
                          summary="No relevant recent news or announcements could be retrieved, so no news analysis is provided.",
                          processing={"retrieved": len(raw), "irrelevant_removed": irrelevant, "duplicates_removed": dups, "analysed": 0},
                          data_limitations=["No relevant articles were found."] + limits
                          + [f"{p['name']} failed: {p.get('error')}" for p in failed])

    # LLM sentiment + grounded summary (articles from news providers only; filings are metadata)
    to_llm = [(i, k) for i, k in enumerate(kept) if not k.get("filing_metadata_only")]
    llm_out = llm.classify_articles(inp.company_name or inp.symbol, to_llm[:15]) or {}
    items: list[NewsItem] = []
    for idx, k in enumerate(kept):
        text = f"{k['title']} {k.get('summary', '')}"
        low = f" {text.lower()} "
        events = k.get("events") or [e for e, kws in EVENTS.items() if any(w in low for w in kws)]
        kind = k["source_kind"]
        if k.get("filing_metadata_only"):
            sent, conf, why, method = "neutral", 0.0, "Filing metadata only; the filing text is not analysed.", "not analysed"
            summ, basis = k["summary"], "filing_metadata"
        elif idx in llm_out:
            r = llm_out[idx]
            sent, conf, why, method = r["sentiment"], 0.8, r["reason"], "LLM (reads headline and provider text in context)"
            if r["summary"]:
                summ, basis = r["summary"], "llm_from_provider_text"
            else:
                summ, basis = _sentences(k.get("summary", "")), ("provider_text" if k.get("summary") else "headline_only")
        else:
            sent, conf, why = classify_rules(k["title"], k.get("summary", ""))
            method = "rule-based (negation-aware keywords)"
            summ = _sentences(k.get("summary", ""))
            basis = "provider_text" if summ else "headline_only"
        ver = ("official" if kind == "official_announcement" else "company_press_release" if kind == "press_release"
               else "unverified_language" if any(h in low for h in HEDGES) else "reported")
        items.append(NewsItem(title=k["title"], publisher=k.get("publisher"), url=k["url"], published_at=k.get("published_at"),
                              source_kind=kind, summary=summ, summary_basis=basis, sentiment=sent, sentiment_confidence=conf,
                              sentiment_method=method, sentiment_reason=why, events=events,
                              significance=SIGNIFICANCE.get(events[0]) if events else None, verification=ver,
                              also_reported_by=k["also_reported_by"]))

    counts = {s: sum(i.sentiment == s for i in items) for s in ("positive", "negative", "neutral")}
    pos, neg = counts["positive"], counts["negative"]
    net = "mixed" if pos and neg and abs(pos - neg) <= 1 else "positive" if pos > neg else "negative" if neg > pos else "neutral"

    events_out = []
    for ev in EVENTS:
        grp = [i for i in items if ev in i.events]
        if grp:
            conf = ("official filing" if any(i.source_kind == "official_announcement" for i in grp)
                    else "company press release" if any(i.source_kind == "press_release" for i in grp)
                    else "news reports only (not verified against an official source)")
            events_out.append({"event": ev, "count": len(grp), "confirmation": conf, "sources": [i.url for i in grp[:3]]})

    uncertain = [f"“{i.title}” uses uncertain language (e.g. reported, expected, may); treat it as unconfirmed." for i in items
                 if i.verification == "unverified_language"][:5]
    dates = [d for d in (_parse(i.published_at) for i in items) if d]
    if dates and max(dates) < now - timedelta(days=14):
        limits.append("The newest retrieved item is more than 14 days old; news may be outdated.")
    if not dates:
        limits.append("Publication dates were missing for the retrieved items.")
    if any(i.summary_basis == "headline_only" for i in items):
        limits.append("Some items had only a headline, so no summary is given for them.")
    limits += [f"{p['name']} failed: {p.get('error')}" for p in inp.providers if p.get("status") == "failed"]
    conflicts = find_conflicts(items)

    fallback = (f"{len(items)} relevant items were analysed ({pos} positive, {neg} negative, {counts['neutral']} neutral; overall {net}). "
                + (f"Important events: {', '.join(e['event'] for e in events_out)}. " if events_out else "")
                + (f"{len(conflicts)} conflicting report(s) were found. " if conflicts else "")
                + "Open the linked sources for the full details.")
    text, src = explain("news", {"counts": counts, "net": net, "events": events_out,
                                 "conflicts": [c.summary for c in conflicts], "uncertain": uncertain,
                                 "articles": [{"title": i.title, "sentiment": i.sentiment, "kind": i.source_kind,
                                               "published_at": i.published_at} for i in items]}, fallback)
    methods = sorted({i.sentiment_method for i in items if i.sentiment_method != "not analysed"})
    return NewsOutput(status="partial" if limits else "success", summary=text, explanation_source=src, **base, items=items,
                      sentiment_counts=counts, net_sentiment=net, important_events=events_out, conflicting_reports=conflicts,
                      uncertain_information=uncertain, sentiment_method=" + ".join(methods),
                      processing={"retrieved": len(raw), "irrelevant_removed": irrelevant, "duplicates_removed": dups,
                                  "analysed": len(items), "retrieved_at": now.isoformat()},
                      data_limitations=limits)
