"""Output validation for the Supervisor: reject empty, malformed or schema-invalid agent results."""
from typing import Any, Tuple

REQUIRED_KEYS = {
    "fundamental": ["ticker", "metrics", "explanation"],
    "technical": ["ticker", "trend", "latest", "conditions", "series", "explanation"],
    "news": ["ticker", "status", "articles", "overall_sentiment", "counts", "explanation"],
    "risk": ["ticker", "metrics", "overall_risk_level", "scenarios", "explanation"],
}


def validate_agent_output(agent: str, output: Any) -> Tuple[bool, str]:
    """Return (is_valid, reason). Step 1: structure. Step 2: Pydantic schema, when the schemas are importable."""
    if not output:
        return False, "empty output"
    if not isinstance(output, dict):
        return False, "output is not a dictionary"
    missing = [k for k in REQUIRED_KEYS[agent] if k not in output]
    if missing:
        return False, "missing fields: " + ", ".join(missing)
    try:
        from ..schemas import AGENT_SCHEMAS
    except ImportError:  # schemas need pydantic; structure check above still ran
        return True, ""
    try:
        AGENT_SCHEMAS[agent].model_validate(output)
    except Exception as e:  # pydantic.ValidationError
        return False, f"schema validation failed: {str(e)[:200]}"
    return True, ""
