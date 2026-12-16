"""Output checks the Supervisor applies to every agent result before accepting it."""
from pydantic import ValidationError
from ..agents.schemas import FundamentalOutput, NewsOutput, RiskOutput, TechnicalOutput

EXPECTED = {"fundamental": FundamentalOutput, "technical": TechnicalOutput, "news": NewsOutput, "risk": RiskOutput}


def validate_output(name: str, out) -> list[str]:
    cls = EXPECTED[name]
    if not isinstance(out, cls):
        return [f"Expected {cls.__name__} but got {type(out).__name__}."]
    try:
        cls.model_validate(out.model_dump())
    except ValidationError as e:
        return [f"Output structure is invalid: {e.errors()[0]['msg']}."]
    issues = []
    if out.agent != name:
        issues.append(f"Output is labelled '{out.agent}' but came from the {name} agent.")
    if out.status == "failed":
        return issues  # an honest 'unavailable' result needs no further content
    if not out.summary.strip():
        issues.append("The explanation is empty.")
    if name == "fundamental" and (not out.metrics or not out.history):
        issues.append("Metrics or history are missing.")
    if name == "technical" and (not out.series.get("close") or not out.signals or out.latest.get("close") is None):
        issues.append("Series, signals or latest values are missing.")
    if name == "news":
        if not out.items:
            issues.append("No articles in a result that is not marked unavailable.")
        if any(not i.url or not i.title for i in out.items):
            issues.append("An article has no title or source link, so it cannot be cited.")
    if name == "risk" and (not out.volatility or not out.max_drawdown or len(out.scenarios) != 3):
        issues.append("Volatility, drawdown or the three scenarios are missing.")
    return issues
