"""Run one agent on its own (useful for testing/demos; the Supervisor in a later module will call the same functions)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from ..agents import news, technical
from ..agents.schemas import NewsInput, TechnicalInput
from ..deps import get_current_user
from ..schemas import Market, Period
from ..services import market_data as md, news_sources
from ..utils import clean

router = APIRouter(prefix="/agents", tags=["individual agents"], dependencies=[Depends(get_current_user)])


class AgentIn(BaseModel):
    query: str = Field(min_length=1, max_length=60)
    market: Market = "NSE"
    period: Period = "1y"


def _guard(fn):
    try:
        return fn()
    except md.SymbolNotFound as e:
        raise HTTPException(404, str(e))
    except md.ProviderError as e:
        raise HTTPException(502, str(e))


@router.post("/technical")
def technical_agent(body: AgentIn):
    pkg = _guard(lambda: md.fetch_market_data(body.query, body.market, body.period))
    inp = TechnicalInput(symbol=pkg["symbol"], currency=pkg["profile"]["currency"], records=md.ohlcv_records(pkg["ohlcv"]))
    return clean({"profile": pkg["profile"], "source": pkg["source"], "validation": pkg["validation"],
                  "result": technical.run(inp).model_dump(mode="json")})


@router.post("/news")
def news_agent(body: AgentIn):
    co = _guard(lambda: md.get_company(body.query, body.market))
    got = news_sources.collect(co["symbol"], co["name"], body.market, co.get("website"))
    result = news.run(NewsInput(symbol=co["symbol"], company_name=co["name"], **got))
    return clean({"company": co, "result": result.model_dump(mode="json")})
