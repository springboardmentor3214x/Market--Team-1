"""Module 2 - symbol search and market-data collection.

Provider: Yahoo Finance through the `yfinance` library. It is free and covers NSE/BSE/NYSE/Nasdaq, but it is an
unofficial API (no SLA, can rate-limit or change). Every payload therefore records provider + retrieval time, and
provider calls are isolated here so the provider can be swapped (Alpha Vantage, Twelve Data, ...) without touching agents.
"""
import hashlib
import json
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

from .validation import validate_ohlcv

PROVIDER = "Yahoo Finance (via yfinance)"
MARKETS = {
    "NSE": {"suffix": ".NS", "exchanges": {"NSI"}, "currency": "INR", "name": "National Stock Exchange of India"},
    "BSE": {"suffix": ".BO", "exchanges": {"BSE", "BOM"}, "currency": "INR", "name": "Bombay Stock Exchange"},
    "NYSE": {"suffix": "", "exchanges": {"NYQ", "NYSE"}, "currency": "USD", "name": "New York Stock Exchange"},
    "NASDAQ": {"suffix": "", "exchanges": {"NMS", "NGM", "NCM", "NASDAQ"}, "currency": "USD", "name": "Nasdaq"},
}


class SymbolNotFound(Exception):
    pass


class ProviderError(Exception):
    pass


def _now():
    return datetime.now(timezone.utc)


def search_companies(query: str, market: str) -> list[dict]:
    cfg = MARKETS[market]
    try:
        quotes = yf.Search(query, max_results=20).quotes
    except Exception as e:  # network / provider failure
        raise ProviderError(f"Search provider unavailable: {e}") from e
    out = []
    for q in quotes:
        if q.get("quoteType") != "EQUITY":
            continue
        sym = q.get("symbol", "")
        in_market = q.get("exchange") in cfg["exchanges"] or (cfg["suffix"] and sym.endswith(cfg["suffix"]))
        if in_market:
            out.append({
                "symbol": sym,
                "name": q.get("longname") or q.get("shortname"),
                "exchange": market,
                "currency": cfg["currency"],
            })
    return out


def _has_prices(symbol: str) -> bool:
    try:
        return not yf.Ticker(symbol).history(period="5d").empty
    except Exception:
        return False


def resolve_symbol(query: str, market: str) -> str:
    """Accept a ticker (INFY, TCS.NS, AAPL) or a company name (Infosys)."""
    cfg = MARKETS[market]
    q = query.strip().upper()
    if " " not in q:
        candidate = q if (not cfg["suffix"] or q.endswith(cfg["suffix"])) else q + cfg["suffix"]
        if _has_prices(candidate):
            return candidate
    matches = search_companies(query.strip(), market)
    if not matches:
        raise SymbolNotFound(f"No {market}-listed company found for '{query}'. Check the spelling or the ticker.")
    return matches[0]["symbol"]


def _statement_to_dict(df) -> dict:
    """yfinance statements are rows=line items, columns=period end dates -> {period: {item: value}}."""
    if df is None or getattr(df, "empty", True):
        return {}
    out = {}
    for col in df.columns:
        out[pd.Timestamp(col).date().isoformat()] = {
            str(item): (None if pd.isna(v) else float(v)) for item, v in df[col].items()
        }
    return out


def ohlcv_records(df: pd.DataFrame) -> list[dict]:
    r = df.reset_index()
    r["date"] = r["date"].dt.date.astype(str)
    return r.astype(object).where(r.notna(), None).to_dict("records")


def fetch_market_data(query: str, market: str, period: str) -> dict:
    symbol = resolve_symbol(query, market)
    t = yf.Ticker(symbol)
    retrieved_at = _now()
    try:
        raw = t.history(period=period, interval="1d", auto_adjust=False)
    except Exception as e:
        raise ProviderError(f"Could not retrieve prices for {symbol}: {e}") from e
    if raw.empty:
        raise SymbolNotFound(f"No price history is available for {symbol}.")
    df, validation = validate_ohlcv(raw)

    try:
        info = t.info or {}
    except Exception:
        info = {}
    profile = {
        "symbol": symbol,
        "name": info.get("longName") or info.get("shortName"),
        "description": info.get("longBusinessSummary"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "exchange": market,
        "exchange_code": info.get("exchange"),
        "currency": info.get("currency") or MARKETS[market]["currency"],
        "country": info.get("country"),
        "website": info.get("website"),
        "market_cap": info.get("marketCap"),
        "shares_outstanding": info.get("sharesOutstanding"),
        "beta": info.get("beta"),
    }
    # Provider's own ratios: used only as an independent cross-check of our calculations
    reference = {
        "trailingPE": info.get("trailingPE"), "priceToBook": info.get("priceToBook"),
        "returnOnEquity": info.get("returnOnEquity"),
        "debtToEquity_pct": info.get("debtToEquity"), "trailingEps": info.get("trailingEps"),
    }
    statements, unavailable = {}, []
    for key, attr in [("income_statement", "financials"), ("balance_sheet", "balance_sheet"), ("cash_flow", "cashflow")]:
        try:
            statements[key] = _statement_to_dict(getattr(t, attr))
        except Exception:
            statements[key] = {}
        if not statements[key]:
            unavailable.append(key)

    last_trading_date = df.index.max().date().isoformat() if len(df) else None
    return {
        "symbol": symbol,
        "market": market,
        "period": period,
        "profile": profile,
        "provider_reference_ratios": reference,
        "ohlcv": df,
        "validation": validation,
        "statements": statements,
        "unavailable": unavailable,
        # retrieval time (when WE collected it) is kept apart from trading dates (the market's own dates)
        "source": {"provider": PROVIDER, "retrieved_at": retrieved_at.isoformat(), "last_trading_date": last_trading_date},
    }


def fetch_news(symbol: str) -> list[dict]:
    """Normalise yfinance news (two payload shapes exist across versions)."""
    try:
        raw = yf.Ticker(symbol).news or []
    except Exception as e:
        raise ProviderError(f"News provider unavailable: {e}") from e
    items = []
    for n in raw:
        c = n.get("content") or n
        url = ((c.get("canonicalUrl") or c.get("clickThroughUrl") or {}).get("url")) or c.get("link")
        published = c.get("pubDate") or c.get("providerPublishTime")
        if isinstance(published, (int, float)):
            published = datetime.fromtimestamp(published, tz=timezone.utc).isoformat()
        title = c.get("title")
        if not title or not url:
            continue  # without title + link we cannot cite it, so we do not use it
        items.append({
            "title": title,
            "publisher": (c.get("provider") or {}).get("displayName") or c.get("publisher"),
            "url": url,
            "published_at": published,
            "summary": c.get("summary") or c.get("description") or "",
        })
    return items


def fetch_peer_reference(symbols: list[str]) -> list[dict]:
    peers = []
    for s in symbols:
        try:
            i = yf.Ticker(s).info or {}
        except Exception:
            i = {}
        peers.append({
            "symbol": s, "name": i.get("shortName"), "pe": i.get("trailingPE"), "pb": i.get("priceToBook"),
            "roe": i.get("returnOnEquity"),
            "debt_to_equity": (i["debtToEquity"] / 100) if i.get("debtToEquity") is not None else None,
        })
    return peers


def content_hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def get_company(query: str, market: str) -> dict:
    """Light lookup (symbol, name, website) for agents that don't need prices or statements."""
    symbol = resolve_symbol(query, market)
    try:
        info = yf.Ticker(symbol).info or {}
    except Exception:
        info = {}
    return {"symbol": symbol, "name": info.get("longName") or info.get("shortName"), "website": info.get("website")}
