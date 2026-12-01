"""LLM is used ONLY to explain numbers Python already calculated. If no key is configured (or the call fails) a
deterministic template explanation is used, so the pipeline never depends on the LLM."""
import json
from ..config import settings

SYSTEM = (
    "You are a financial research assistant. Explain the supplied analysis results in plain language for a retail "
    "investor in 4-6 sentences. Use ONLY the numbers and facts in the JSON. Never invent figures, news or sources. "
    "Say clearly when something is unavailable. Do not predict prices or give buy/sell advice."
)


def explain(agent: str, payload: dict, fallback: str) -> tuple[str, str]:
    if not settings.anthropic_api_key:
        return fallback, "template"
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        msg = client.messages.create(
            model=settings.llm_model,
            max_tokens=500,
            system=SYSTEM,
            messages=[{"role": "user", "content": f"Agent: {agent}\n{json.dumps(payload, default=str)[:12000]}"}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
        return (text, "llm") if text else (fallback, "template")
    except Exception:
        return fallback, "template"


CLASSIFY_SYSTEM = (
    "You analyse financial news about ONE company. For each article decide the sentiment for that company's investors "
    "from the overall CONTEXT (not single words): positive = favourable development, negative = unfavourable, neutral = "
    "routine or no clear impact. Also write a summary of at most 2 sentences using ONLY the text provided; if only a "
    "headline is given, set summary to an empty string. Never add facts. Reply with JSON only: "
    '[{"id": 0, "sentiment": "positive|negative|neutral", "summary": "...", "reason": "max 15 words"}]'
)


def classify_articles(company: str, articles: list[dict]) -> dict[int, dict] | None:
    """Returns {id: {sentiment, summary, reason}} or None when no LLM is configured / the reply is unusable."""
    if not settings.anthropic_api_key or not articles:
        return None
    try:
        import anthropic

        payload = [{"id": i, "headline": a["title"], "text": (a.get("summary") or "")[:700]} for i, a in articles]
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        msg = client.messages.create(model=settings.llm_model, max_tokens=2500, system=CLASSIFY_SYSTEM,
                                     messages=[{"role": "user", "content": f"Company: {company}\n{json.dumps(payload)}"}])
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
        text = text[text.index("["): text.rindex("]") + 1]
        out = {}
        for r in json.loads(text):
            if r.get("sentiment") in ("positive", "negative", "neutral"):
                out[int(r["id"])] = {"sentiment": r["sentiment"], "summary": (r.get("summary") or "").strip(),
                                     "reason": (r.get("reason") or "").strip()}
        return out or None
    except Exception:
        return None
