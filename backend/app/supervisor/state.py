"""Shared workflow state for the Supervisor graph (Module 7, step 2)."""
from typing import Annotated, Any, TypedDict


def merge_dicts(left, right):
    """Reducer: lets several nodes update different keys of the same dict in one step."""
    return {**(left or {}), **(right or {})}


class ResearchState(TypedDict, total=False):
    # request
    company_name: str
    ticker: str
    market: str
    period: str
    # agent outputs (None until an agent produces a validated or raw result)
    fundamental_result: Any
    technical_result: Any
    news_result: Any
    risk_result: Any
    # progress tracking. status: pending | running | executed | completed | failed | unavailable
    agent_status: Annotated[dict, merge_dicts]
    errors: Annotated[dict, merge_dicts]
    error_kind: Annotated[dict, merge_dicts]      # "temporary" | "permanent"
    retry_count: Annotated[dict, merge_dicts]     # retries performed per agent
    passes: int                                   # loop guard
    # findings and final output
    conflicts: list
    warnings: list
    final_data: dict
