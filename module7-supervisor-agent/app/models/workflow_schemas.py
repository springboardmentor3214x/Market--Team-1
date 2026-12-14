from typing import Any, Literal

from pydantic import BaseModel, Field


AgentStatus = Literal[
    "pending",
    "running",
    "completed",
    "partial",
    "failed",
    "unavailable"
]


class ResearchRequest(BaseModel):

    company_name: str
    ticker: str
    market: str = "NSE"
    period: str = "1y"


class AgentExecutionStatus(BaseModel):

    status: AgentStatus = "pending"
    attempts: int = 0
    error: str | None = None


class ConsolidatedResearch(BaseModel):

    company_name: str
    ticker: str
    market: str
    period: str

    fundamental: Any = None
    technical: Any = None
    news: Any = None
    risk: Any = None

    agent_status: dict[str, str] = Field(
        default_factory=dict
    )

    conflicts: list[dict[str, Any]] = Field(
        default_factory=list
    )

    validation_errors: dict[str, str] = Field(
        default_factory=dict
    )