from fastapi import APIRouter, Depends, HTTPException, Query
from ..deps import get_current_user
from ..schemas import Market, Period
from ..services import market_data as md
from ..utils import clean

router = APIRouter(prefix="/stocks", tags=["stocks"], dependencies=[Depends(get_current_user)])


@router.get("/search")
def search(q: str = Query(min_length=1, max_length=60), market: Market = "NSE"):
    try:
        results = md.search_companies(q, market)
    except md.ProviderError as e:
        raise HTTPException(502, str(e))
    if not results:
        raise HTTPException(404, f"No {market}-listed company matches '{q}'.")
    return results


@router.get("/data")
def market_data(q: str = Query(min_length=1, max_length=60), market: Market = "NSE", period: Period = "1y"):
    try:
        pkg = md.fetch_market_data(q, market, period)
    except md.SymbolNotFound as e:
        raise HTTPException(404, str(e))
    except md.ProviderError as e:
        raise HTTPException(502, str(e))
    pkg["ohlcv"] = md.ohlcv_records(pkg["ohlcv"])
    return clean(pkg)
