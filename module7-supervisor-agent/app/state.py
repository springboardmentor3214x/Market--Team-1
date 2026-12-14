
from typing import Annotated, TypedDict


def merge_dicts(
    existing: dict | None,
    updates: dict | None
) -> dict:
    """Merge updates from parallel LangGraph nodes."""
    return {
        **(existing or {}),
        **(updates or {})
    }


class ResearchState(TypedDict, total=False):

    company_name: str
    ticker: str
    market: str
    period: str

    # Individual agent outputs
    fundamental_result: dict
    technical_result: dict
    news_result: dict
    risk_result: dict

    # Merge parallel updates without overwriting other agents
    agent_status: Annotated[dict, merge_dicts]
    errors: Annotated[dict, merge_dicts]
    retry_count: Annotated[dict, merge_dicts]

    conflicts: list
    final_data: dict
    validation_errors: list
    agent_inputs: dict
