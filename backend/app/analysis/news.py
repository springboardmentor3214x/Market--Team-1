"""Module 5 - News & Sentiment Analysis Agent.

Never invents news: only analyses articles passed in. Sentiment and event summaries are rule-based
(keyword lexicon and templates), not LLM output, and every article keeps its source link and date.
"""
from datetime import datetime, timezone
from typing import List, Optional

STALE_AFTER_DAYS = 30

POSITIVE = {"surge", "surges", "rally", "rallies", "beat", "beats", "record", "growth", "profit", "gain", "gains",
            "upgrade", "upgrades", "wins", "win", "strong", "rises", "jumps", "soars", "outperform", "approval",
            "dividend", "buyback", "expands"}
NEGATIVE = {"fall", "falls", "drop", "drops", "plunge", "plunges", "miss", "misses", "loss", "losses", "downgrade",
            "downgrades", "lawsuit", "probe", "fraud", "penalty", "fine", "decline", "declines", "weak", "cuts",
            "layoffs", "recall", "slump", "warning", "investigation"}
EVENT_KEYWORDS = {
    "earnings": ["earnings", "quarterly results", "q1", "q2", "q3", "q4", "revenue", "profit"],
    "acquisition": ["acquire", "acquires", "acquisition", "merger", "takeover", "buyout", "stake"],
    "regulatory": ["sebi", "sec ", "regulator", "regulatory", "fine", "penalty", "probe", "investigation", "lawsuit", "approval"],
}
WHY_IT_MATTERS = {
    "earnings": "Earnings results can change expectations about the company's profitability.",
    "acquisition": "Acquisitions and stake changes can alter the company's size, costs, debt and strategy.",
    "regulatory": "Regulatory actions can affect operating freedom, costs or legal exposure.",
}
UNCERTAIN_WORDS = ("reportedly", "rumor", "rumour", "sources said", "sources say", "speculat", "may ", "could ", "might ", "unconfirmed")


def classify(text: str) -> dict:
    words = {w.strip(".,:;!?()'\"").lower() for w in text.split()}
    pos, neg = len(words & POSITIVE), len(words & NEGATIVE)
    label = "positive" if pos > neg else "negative" if neg > pos else "neutral"
    lowered = text.lower()
    events = [name for name, kws in EVENT_KEYWORDS.items() if any(k in lowered for k in kws)]
    return {"sentiment": label, "events": events}


def _parse_date(value) -> Optional[datetime]:
    if not value:
        return None
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _event_summary(a: dict, events: List[str], published: Optional[datetime]) -> str:
    when = published.date().isoformat() if published else "an unknown date"
    who = a.get("publisher") or "An unnamed publisher"
    text = f"{who} reported on {when}: {a.get('title')}."
    if events:
        text += " " + " ".join(WHY_IT_MATTERS[e] for e in events)
    return text


def run_news_analysis(articles: List[dict], ticker: str, now: Optional[datetime] = None) -> dict:
    now = now or datetime.now(timezone.utc)
    notes = ["Sentiment is keyword-based (rule-based) and should be read as indicative only.",
             "Official company announcements are not included: no permitted announcement source is configured. "
             "Only news from the configured news feed is analysed."]
    if not articles:
        return {"ticker": ticker, "status": "unavailable", "articles": [], "overall_sentiment": "unavailable",
                "counts": {"positive": 0, "negative": 0, "neutral": 0}, "events": [], "conflicts": [],
                "uncertain_items": [], "stale_count": 0,
                "explanation": "No recent news could be retrieved from the configured source. No news is inferred or generated.",
                "notes": notes}

    out, counts, events, uncertain_items = [], {"positive": 0, "negative": 0, "neutral": 0}, set(), []
    stale = 0
    for a in articles:
        text = f"{a.get('title') or ''} {a.get('summary') or ''}"
        res = classify(text)
        counts[res["sentiment"]] += 1
        events.update(res["events"])
        published = _parse_date(a.get("published_at"))
        age = (now - published).days if published else None
        is_stale = age is not None and age > STALE_AFTER_DAYS
        stale += 1 if is_stale else 0
        uncertain = any(w in text.lower() for w in UNCERTAIN_WORDS)
        if uncertain:
            uncertain_items.append(f"Hedged or unconfirmed wording: {a.get('title')}")
        out.append({"title": a.get("title"), "summary": a.get("summary"), "publisher": a.get("publisher"),
                    "url": a.get("url"), "published_at": a.get("published_at"), "age_days": age,
                    "is_stale": is_stale, "sentiment": res["sentiment"], "events": res["events"],
                    "uncertain": uncertain, "event_summary": _event_summary(a, res["events"], published)})

    conflicts = []
    if counts["positive"] and counts["negative"]:
        conflicts.append(f"Conflicting coverage: {counts['positive']} positive and {counts['negative']} negative articles.")
    undated = sum(1 for a in out if not a["published_at"])
    if undated:
        notes.append(f"{undated} article(s) have no publication date.")
    if stale:
        notes.append(f"{stale} article(s) are older than {STALE_AFTER_DAYS} days.")

    overall = ("mixed" if conflicts else "positive" if counts["positive"] > counts["negative"]
               else "negative" if counts["negative"] > counts["positive"] else "neutral")
    explanation = (f"Analysed {len(out)} recent articles: {counts['positive']} positive, {counts['negative']} negative, "
                   f"{counts['neutral']} neutral. Overall tone: {overall}."
                   + (f" Event types mentioned: {', '.join(sorted(events))}." if events else ""))
    return {"ticker": ticker, "status": "ok", "articles": out, "overall_sentiment": overall, "counts": counts,
            "events": sorted(events), "conflicts": conflicts, "uncertain_items": uncertain_items,
            "stale_count": stale, "explanation": explanation, "notes": notes}
