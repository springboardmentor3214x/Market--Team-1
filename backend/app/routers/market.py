"""Module 2: stock search, historical prices, and data-source records."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import SourceDocument, User
from ..schemas import MarketT, PeriodT, SourceOut
from ..services.market_data import fetch_history, search_companies  # noqa: F401  (fetch_history used via research)
from ..services.research import load_prices

router = APIRouter(prefix="/market", tags=["market data"])


@router.get("/search")
def search(q: str = Query(min_length=1), market: MarketT = "NSE", user: User = Depends(get_current_user)):
    return search_companies(q, market)


@router.get("/history")
def history(ticker: str, market: MarketT = "NSE", period: PeriodT = "1y",
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Validated OHLCV data plus the provenance record (source, retrieval timestamp, issues found)."""
    try:
        df, issues, src = load_prices(db, user_id=user.user_id, task_id=None, ticker=ticker, market=market, period=period)
    except ValueError as e:
        raise HTTPException(404, str(e))
    except Exception as e:
        raise HTTPException(502, f"Market data provider error: {e}")
    rows = df.assign(Date=df["Date"].dt.strftime("%Y-%m-%d")).to_dict("records")
    return {"ticker": ticker.upper(), "market": market, "period": period, "row_count": len(rows),
            "validation_issues": issues, "source": SourceOut.model_validate(src).model_dump(mode="json"), "data": rows}


@router.get("/sources", response_model=List[SourceOut])
def sources(ticker: Optional[str] = None, market: Optional[MarketT] = None, source_type: Optional[str] = None,
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(SourceDocument).filter(SourceDocument.user_id == user.user_id)
    if ticker:
        q = q.filter(SourceDocument.ticker == ticker.upper())
    if market:
        q = q.filter(SourceDocument.market == market)
    if source_type:
        q = q.filter(SourceDocument.source_type == source_type)
    return q.order_by(SourceDocument.retrieved_at.desc()).limit(200).all()
