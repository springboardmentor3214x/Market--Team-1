"""Structured inputs/outputs for every agent (the contract the Module 4 Supervisor will rely on)."""
from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field

Status = Literal["success", "partial", "failed"]
Direction = Literal["bullish", "bearish", "neutral"]


def _now():
    return datetime.now(timezone.utc)


class AgentOutput(BaseModel):
    agent: str
    status: Status
    summary: str = ""
    explanation_source: Literal["llm", "template"] = "template"
    data_limitations: list[str] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=_now)


# ---------- Fundamental ----------
class FundamentalInput(BaseModel):
    symbol: str
    currency: str
    latest_price: float | None
    shares_outstanding: float | None = None
    income_statement: dict[str, dict[str, float | None]] = {}
    balance_sheet: dict[str, dict[str, float | None]] = {}
    cash_flow: dict[str, dict[str, float | None]] = {}
    provider_reference: dict[str, float | None] = {}
    peers: list[dict] = []


class FundamentalOutput(AgentOutput):
    agent: str = "fundamental"
    metrics: dict[str, float | None] = {}
    history: list[dict] = []
    peer_comparison: list[dict] = []
    reference_check: dict[str, dict] = {}
    assessment: list[str] = []
    view: Literal["strong", "mixed", "weak", "insufficient_data"] = "insufficient_data"


# ---------- Technical ----------
class OHLCVRecord(BaseModel):
    date: str
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    volume: float | None = None


class TechnicalInput(BaseModel):
    symbol: str
    currency: str = ""
    records: list[OHLCVRecord]


class Signal(BaseModel):
    name: str
    direction: Direction
    detail: str  # plain-language explanation of the condition


class TechnicalOutput(AgentOutput):
    agent: str = "technical"
    symbol: str | None = None
    trend: Literal["upward", "downward", "mixed", "insufficient_data"] = "insufficient_data"
    period_used: dict = {}
    parameters: dict = {}
    indicator_availability: dict[str, dict] = {}
    latest: dict[str, float | None] = {}
    signals: list[Signal] = []
    volatility: dict = {}
    volatility_annualised: float | None = None
    series: dict[str, list] = {}
    disclaimer: str = (
        "Technical indicators describe historical market conditions. They are not predictions of future prices."
    )


# ---------- News ----------
class NewsInput(BaseModel):
    symbol: str
    company_name: str | None = None
    items: list[dict] = []             # news reports / press releases
    official_items: list[dict] = []    # official filings / announcements
    official_status: str | None = None
    providers: list[dict] = []


SourceKind = Literal["official_announcement", "press_release", "news_report"]


class NewsItem(BaseModel):
    title: str
    publisher: str | None
    url: str
    published_at: str | None
    source_kind: SourceKind = "news_report"
    summary: str = ""
    summary_basis: Literal["provider_text", "llm_from_provider_text", "headline_only", "filing_metadata"] = "headline_only"
    sentiment: Literal["positive", "negative", "neutral"]
    sentiment_confidence: float = 0.0
    sentiment_method: str = ""
    sentiment_reason: str = ""
    events: list[str] = []
    significance: str | None = None    # interpretation, NOT part of the source
    verification: Literal["official", "company_press_release", "reported", "unverified_language"] = "reported"
    also_reported_by: list[str] = []


class ConflictingReport(BaseModel):
    kind: Literal["different_figures", "opposite_sentiment"]
    topic: str
    summary: str
    sources: list[dict]


class NewsOutput(AgentOutput):
    agent: str = "news"
    symbol: str | None = None
    company_name: str | None = None
    items: list[NewsItem] = []
    sentiment_counts: dict[str, int] = {}
    net_sentiment: Literal["positive", "negative", "neutral", "mixed", "unavailable"] = "unavailable"
    important_events: list[dict] = []
    conflicting_reports: list[ConflictingReport] = []
    uncertain_information: list[str] = []
    official_announcements: dict = {}
    providers: list[dict] = []
    processing: dict = {}
    sentiment_method: str = ""
    disclaimer: str = ("This is a summary of reported information and an automated reading of its tone. "
                       "It is not a prediction and not investment advice. Check the linked sources.")


# ---------- Risk ----------
class RiskItem(BaseModel):
    category: str
    title: str
    severity: Literal["high", "medium", "low", "unrated"]
    # data = calculated from financial data, reported = from news (unverified), general = sector-level consideration
    evidence_level: Literal["data", "reported", "general"]
    evidence: list[str] = []
    explanation: str
    sources: list[str] = []


class ConflictFinding(BaseModel):
    agents: list[str]
    finding: str
    why_it_matters: str
    sources: list[dict] = []


class GapItem(BaseModel):
    area: str
    issue: str
    impact: str


class Scenario(BaseModel):
    name: str
    type: Literal["positive", "negative", "uncertain"]
    description: str
    supporting_evidence: list[str] = []
    drivers: list[str] = []
    would_weaken: list[str] = []
    hypothetical: bool = True


class RiskOutput(AgentOutput):
    agent: str = "risk"
    symbol: str | None = None
    period: str | None = None
    volatility: dict = {}
    volatility_annualised: float | None = None
    max_drawdown: dict = {}
    financial_risks: list[RiskItem] = []
    sector_risks: list[RiskItem] = []
    unconfirmed_checks: list[str] = []
    conflicting_findings: list[ConflictFinding] = []
    missing_or_outdated: list[GapItem] = []
    scenarios: list[Scenario] = []
    price_range_scenarios: list[dict] = []
    agent_reliability: dict[str, dict] = {}
    uncertainty: list[str] = []
    score_breakdown: list[dict] = []
    risk_level: Literal["low", "moderate", "high", "insufficient_data"] = "insufficient_data"
    disclaimer: str = ("Risk analysis describes historical behaviour and available evidence. Scenarios are hypothetical, "
                       "not forecasts. This is not investment advice.")
