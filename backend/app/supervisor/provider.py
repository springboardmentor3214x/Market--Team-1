"""Data access for the agents. Successful fetches are cached for one run; failures are NOT cached,
so a retry really fetches again. Every attempt is logged so the API layer can store source records."""
from typing import Callable, Optional

from ..services import market_data as md


class DataProvider:
    def __init__(self, ticker: str, market: str, period: str, *, fetch_history: Optional[Callable] = None,
                 fetch_financials: Optional[Callable] = None, fetch_news: Optional[Callable] = None):
        self.ticker, self.market, self.period = ticker, market, period
        self.symbol = md.to_symbol(ticker, market)
        self._history = fetch_history or md.fetch_history
        self._financials = fetch_financials or md.fetch_financials
        self._news = fetch_news or md.fetch_news
        self._cache = {}
        self.log = []  # dicts: source_type, url, payload, status, error, extra

    def _record(self, source_type, status, payload=None, error=None, **extra):
        self.log.append({"source_type": source_type, "url": md.yahoo_url(self.symbol), "payload": payload,
                         "status": status, "error": error, **extra})

    def prices(self):
        if "prices" not in self._cache:
            try:
                raw = self._history(self.symbol, self.period)
                df, issues = md.validate_prices(raw)
            except Exception as e:
                self._record("price_data", "error", error=str(e))
                raise
            self._cache["prices"] = df
            self._record("price_data", "ok", payload=df.assign(Date=df["Date"].astype(str)).to_dict("records"),
                         row_count=len(df), issues=issues,
                         date_from=df["Date"].iloc[0].date() if len(df) else None,
                         date_to=df["Date"].iloc[-1].date() if len(df) else None)
        return self._cache["prices"]

    def financials(self):
        if "fin" not in self._cache:
            try:
                fin = self._financials(self.symbol)
            except Exception as e:
                self._record("financials", "error", error=str(e))
                raise
            self._cache["fin"] = fin
            self._record("financials", "ok", payload=fin, row_count=len(fin.get("income", [])))
        return self._cache["fin"]

    def news(self):
        if "news" not in self._cache:
            try:
                arts = self._news(self.symbol)
            except Exception as e:
                self._record("news", "error", error=str(e))
                raise
            self._cache["news"] = arts
            self._record("news", "ok", payload=arts, row_count=len(arts), articles=arts)
        return self._cache["news"]
