from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field

MarketT = Literal["NSE", "BSE", "US"]
PeriodT = Literal["6mo", "1y", "2y", "5y"]


# ---------- Module 1: auth, preferences, watchlist ----------
class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    user_id: int
    email: EmailStr
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class PreferencesIO(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    preferred_market: MarketT = "NSE"
    preferred_period: PeriodT = "1y"


class WatchlistIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=30)
    market: MarketT = "NSE"


class WatchlistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    saved_stock_id: int
    ticker: str
    market: str
    created_at: datetime


class TaskSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    task_id: int
    ticker: str
    market: str
    requested_period: str
    status: str
    created_at: datetime
    completed_at: Optional[datetime] = None


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    source_id: int
    task_id: Optional[int] = None
    ticker: Optional[str] = None
    market: Optional[str] = None
    source_type: str
    title: Optional[str] = None
    source_url: Optional[str] = None
    published_at: Optional[datetime] = None
    retrieved_at: datetime
    content_hash: Optional[str] = None
    meta: Optional[Dict[str, Any]] = None


# ---------- Modules 3 & 4: structured agent outputs ----------
class RunRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=30)
    market: MarketT = "NSE"
    period: PeriodT = "1y"
    agents: List[Literal["technical", "fundamental", "news", "risk"]] = ["technical", "fundamental", "news", "risk"]


class Condition(BaseModel):
    name: str
    status: str
    detail: str


class TechnicalOutput(BaseModel):
    ticker: str
    as_of: Optional[str] = None
    data_points: int
    trend: str
    latest: Dict[str, Optional[float]]
    volatility: Dict[str, Any]
    conditions: List[Condition]
    explanation: str
    notes: List[str] = []
    disclaimer: str
    series: Dict[str, List[Any]]


class FundamentalOutput(BaseModel):
    ticker: str
    company: Optional[str] = None
    sector: Optional[str] = None
    currency: Optional[str] = None
    latest_period: Optional[str] = None
    metrics: Dict[str, Optional[float]]
    history: List[Dict[str, Any]] = []
    flags: List[Dict[str, Any]] = []
    data_issues: List[str] = []
    peer_comparison: Optional[List[Dict[str, Any]]] = None
    explanation: str
    notes: List[str] = []


class NewsArticle(BaseModel):
    title: Optional[str] = None
    summary: Optional[str] = None
    publisher: Optional[str] = None
    url: Optional[str] = None
    published_at: Optional[str] = None
    age_days: Optional[int] = None
    is_stale: bool = False
    sentiment: str
    events: List[str] = []
    uncertain: bool = False
    event_summary: Optional[str] = None


class NewsOutput(BaseModel):
    ticker: str
    status: str
    articles: List[NewsArticle] = []
    overall_sentiment: str
    counts: Dict[str, int]
    events: List[str] = []
    conflicts: List[str] = []
    uncertain_items: List[str] = []
    stale_count: int = 0
    explanation: str
    notes: List[str] = []


class RiskOutput(BaseModel):
    ticker: str
    metrics: Dict[str, Any]
    volatility_assessment: str
    drawdown_assessment: str
    overall_risk_level: str
    risk_score: int
    financial_risks: List[str] = []
    sector_risks: List[str] = []
    conflicts: List[str] = []
    data_quality: List[str] = []
    missing_information: List[str] = []
    scenarios: List[str] = []
    known: List[str] = []
    uncertain: List[str] = []
    limitations: List[str] = []
    explanation: str


AGENT_SCHEMAS = {"technical": TechnicalOutput, "fundamental": FundamentalOutput,
                 "news": NewsOutput, "risk": RiskOutput}


class ResearchRequest(BaseModel):
    """Body of POST /api/research (Module 7)."""
    company_name: str = Field(default="", max_length=120)
    ticker: str = Field(min_length=1, max_length=30)
    market: MarketT = "NSE"
    period: PeriodT = "1y"
