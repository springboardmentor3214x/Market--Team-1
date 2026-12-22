"""Module 2: stock search, OHLCV retrieval, financials, news, and data validation.

Data comes from Yahoo Finance via the `yfinance` package (no API key). yfinance is imported lazily
so unit tests can run without network access. If a value cannot be retrieved it is returned as
None / empty - nothing is ever generated or estimated here.
"""
from datetime import datetime, timezone
from typing import List, Optional, Tuple

import pandas as pd

MARKETS = {"NSE": ".NS", "BSE": ".BO", "US": ""}  # US covers NYSE/Nasdaq
PERIODS = {"6mo", "1y", "2y", "5y"}
PROVIDER = "Yahoo Finance (yfinance)"

# Small local fallback so name search still works if the search endpoint is unavailable.
FALLBACK_CATALOG = [
    ("Reliance Industries", "RELIANCE", "NSE"), ("Infosys", "INFY", "NSE"), ("Tata Consultancy Services", "TCS", "NSE"),
    ("HDFC Bank", "HDFCBANK", "NSE"), ("Tata Motors", "TATAMOTORS", "NSE"), ("ICICI Bank", "ICICIBANK", "NSE"),
    ("Apple", "AAPL", "US"), ("Microsoft", "MSFT", "US"), ("Alphabet (Google)", "GOOGL", "US"),
    ("Amazon", "AMZN", "US"), ("Tesla", "TSLA", "US"), ("NVIDIA", "NVDA", "US"),
]


def to_symbol(ticker: str, market: str) -> str:
    ticker = ticker.strip().upper()
    if market not in MARKETS:
        raise ValueError(f"Unsupported market '{market}'. Use one of {list(MARKETS)}.")
    suffix = MARKETS[market]
    if "." in ticker or ticker.startswith("^"):  # already a full symbol
        return ticker
    return ticker + suffix


def yahoo_url(symbol: str) -> str:
    return f"https://finance.yahoo.com/quote/{symbol}"


def search_companies(query: str, market: str) -> List[dict]:
    q = query.strip().lower()
    results: List[dict] = []
    try:
        import yfinance as yf
        for item in (yf.Search(query, max_results=8).quotes or []):
            symbol = item.get("symbol")
            if not symbol:
                continue
            is_nse, is_bse = symbol.endswith(".NS"), symbol.endswith(".BO")
            mk = "NSE" if is_nse else "BSE" if is_bse else "US"
            if mk != market:
                continue
            results.append({"symbol": symbol, "ticker": symbol.split(".")[0], "name": item.get("shortname") or item.get("longname"),
                            "market": mk, "exchange": item.get("exchDisp")})
    except Exception:
        pass
    if not results:
        for name, tkr, mk in FALLBACK_CATALOG:
            if mk == market and (q in name.lower() or q in tkr.lower()):
                results.append({"symbol": to_symbol(tkr, mk), "ticker": tkr, "name": name, "market": mk, "exchange": None})
    return results


def validate_prices(df: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """Clean OHLCV data and report every problem found. Returns (clean_df, issues)."""
    issues: List[str] = []
    df = df.copy()
    df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
    n0 = len(df)

    dups = int(df.duplicated(subset="Date").sum())
    if dups:
        issues.append(f"Removed {dups} duplicate date(s).")
        df = df.drop_duplicates(subset="Date", keep="last")

    missing = int(df[["Open", "High", "Low", "Close"]].isna().any(axis=1).sum())
    if missing:
        issues.append(f"Removed {missing} row(s) with missing OHLC values.")
        df = df.dropna(subset=["Open", "High", "Low", "Close"])

    bad_price = int((df[["Open", "High", "Low", "Close"]] <= 0).any(axis=1).sum())
    if bad_price:
        issues.append(f"Removed {bad_price} row(s) with non-positive prices.")
        df = df[(df[["Open", "High", "Low", "Close"]] > 0).all(axis=1)]

    inconsistent = (df["High"] < df["Low"]) | (df["Close"] > df["High"] * 1.0001) | (df["Close"] < df["Low"] * 0.9999)
    if int(inconsistent.sum()):
        issues.append(f"Removed {int(inconsistent.sum())} row(s) where High/Low/Close are inconsistent.")
        df = df[~inconsistent]

    if "Volume" in df and int((df["Volume"] < 0).sum()):
        issues.append(f"Removed {int((df['Volume'] < 0).sum())} row(s) with negative volume.")
        df = df[df["Volume"] >= 0]
    if "Volume" in df:
        df["Volume"] = df["Volume"].fillna(0)

    df = df.sort_values("Date").reset_index(drop=True)
    if len(df) < n0 and not issues:
        issues.append("Some rows were removed during validation.")
    return df[["Date", "Open", "High", "Low", "Close", "Volume"]], issues


def fetch_history(symbol: str, period: str = "1y") -> pd.DataFrame:
    """Raw OHLCV from Yahoo Finance with columns Date, Open, High, Low, Close, Volume."""
    import yfinance as yf
    if period not in PERIODS:
        raise ValueError(f"Unsupported period '{period}'. Use one of {sorted(PERIODS)}.")
    hist = yf.Ticker(symbol).history(period=period, auto_adjust=False)
    if hist is None or hist.empty:
        raise ValueError(f"No price data returned for '{symbol}'. Check the ticker and market.")
    hist = hist.reset_index()
    return hist[["Date", "Open", "High", "Low", "Close", "Volume"]]


def _row(df, names):
    for n in names:
        if n in df.index:
            return df.loc[n]
    return None


def _num(v):
    try:
        return None if v is None or pd.isna(v) else float(v)
    except (TypeError, ValueError):
        return None


def fetch_financials(symbol: str) -> dict:
    """Profile + income statement + balance sheet, normalised. Missing values stay None."""
    import yfinance as yf
    t = yf.Ticker(symbol)
    info = t.info or {}
    out = {"name": info.get("longName") or info.get("shortName"), "sector": info.get("sector"),
           "currency": info.get("currency"),
           "price": _num(info.get("currentPrice") or info.get("regularMarketPrice")),
           "eps": _num(info.get("trailingEps")), "book_value_per_share": _num(info.get("bookValue")),
           "income": [], "balance": [], "cashflow": []}
    inc, bal = t.financials, t.balance_sheet
    if inc is not None and not inc.empty:
        rev = _row(inc, ["Total Revenue", "Operating Revenue"])
        ni = _row(inc, ["Net Income", "Net Income Common Stockholders"])
        opex = _row(inc, ["Operating Expense", "Total Expenses"])
        for col in inc.columns[:4]:
            out["income"].append({"period": str(pd.Timestamp(col).date()),
                                  "revenue": _num(rev[col]) if rev is not None else None,
                                  "net_income": _num(ni[col]) if ni is not None else None,
                                  "operating_expense": _num(opex[col]) if opex is not None else None})
    if bal is not None and not bal.empty:
        debt = _row(bal, ["Total Debt"])
        eq = _row(bal, ["Stockholders Equity", "Common Stock Equity", "Total Stockholder Equity"])
        for col in bal.columns[:4]:
            out["balance"].append({"period": str(pd.Timestamp(col).date()),
                                   "total_debt": _num(debt[col]) if debt is not None else None,
                                   "equity": _num(eq[col]) if eq is not None else None})
    try:  # cash flow statement is optional; absence is reported, not guessed
        cf = t.cashflow
        if cf is not None and not cf.empty:
            ocf = _row(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"])
            for col in cf.columns[:4]:
                out["cashflow"].append({"period": str(pd.Timestamp(col).date()),
                                        "operating_cash_flow": _num(ocf[col]) if ocf is not None else None})
    except Exception:
        pass
    return out


def fetch_news(symbol: str, limit: int = 10) -> List[dict]:
    """Recent news from Yahoo Finance. Handles both old and new yfinance response shapes."""
    import yfinance as yf
    articles = []
    for item in (yf.Ticker(symbol).news or [])[:limit]:
        c = item.get("content") or item
        url = ((c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url")
               or c.get("link") or c.get("url"))
        pub = c.get("pubDate") or c.get("providerPublishTime")
        if isinstance(pub, (int, float)):
            pub = datetime.fromtimestamp(pub, tz=timezone.utc).isoformat()
        provider = c.get("provider")
        articles.append({"title": c.get("title"), "summary": c.get("summary") or c.get("description"),
                         "publisher": provider.get("displayName") if isinstance(provider, dict) else c.get("publisher"),
                         "url": url, "published_at": pub})
    return [a for a in articles if a["title"] and a["url"]]
