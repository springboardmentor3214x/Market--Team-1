from datetime import datetime
from typing import Literal
from pydantic import BaseModel, EmailStr, Field

Market = Literal["NSE", "BSE", "NYSE", "NASDAQ"]
Period = Literal["1mo", "3mo", "6mo", "1y", "2y", "5y"]


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)  # bcrypt limit is 72 bytes


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    user_id: int
    email: EmailStr
    created_at: datetime
    preferred_market: Market
    preferred_period: Period
    model_config = {"from_attributes": True}


class PreferencesIn(BaseModel):
    preferred_market: Market
    preferred_period: Period


class WatchlistIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=30)
    name: str | None = None
    market: Market | None = None


class WatchlistOut(BaseModel):
    saved_stock_id: int
    ticker: str
    name: str | None
    market: str | None
    created_at: datetime
    model_config = {"from_attributes": True}


class ResearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=60, description="Company name or ticker")
    market: Market = "NSE"
    period: Period = "1y"
    peers: list[str] = Field(default_factory=list, max_length=5, description="Optional peer tickers")
    agents: list[Literal["fundamental", "technical", "news", "risk"]] = Field(
        default_factory=lambda: ["fundamental", "technical", "news", "risk"]
    )
