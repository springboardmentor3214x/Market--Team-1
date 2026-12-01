"""Module 5 - news and announcement collection.

Sources (each isolated so one failing never blocks the others):
  * Yahoo Finance news (via yfinance)           - news reports and wire press releases, all markets
  * NewsAPI.org (optional, needs NEWS_API_KEY)  - news reports, all markets
  * SEC EDGAR (official, free)                  - 8-K/10-Q/10-K filings for NYSE/Nasdaq companies
NSE/BSE do not offer an open official announcements API, so for Indian stocks the agent says so and points to the
official pages instead of scraping them.
"""
import httpx
from ..config import settings
from . import market_data as md

WIRES = {"business wire", "pr newswire", "prnewswire", "globenewswire", "globe newswire", "accesswire", "newsfile corp"}
OFFICIAL_DOMAINS = ("sec.gov", "nseindia.com", "bseindia.com")
EDGAR_FORMS = {"8-K", "10-Q", "10-K", "6-K", "20-F"}
ITEM_MEANING = {  # SEC Form 8-K item numbers -> plain meaning and event type
    "1.01": ("Entry into a material agreement", "partnership"), "1.02": ("Termination of a material agreement", None),
    "2.01": ("Completion of an acquisition or disposal", "acquisition"), "2.02": ("Results of operations and financial condition", "earnings"),
    "2.03": ("Creation of a direct financial obligation", None), "3.01": ("Notice of listing or delisting matters", "regulatory"),
    "4.02": ("Non-reliance on previously issued financial statements", "regulatory"),
    "5.02": ("Departure or appointment of directors or officers", "leadership"), "5.07": ("Shareholder vote results", None),
    "7.01": ("Regulation FD disclosure", None), "8.01": ("Other events", None), "9.01": ("Financial statements and exhibits", None),
}
EXCHANGE_PAGES = {
    "NSE": "https://www.nseindia.com/companies-listing/corporate-filings-announcements",
    "BSE": "https://www.bseindia.com/corporates/ann.html",
}


def _kind(item: dict) -> str:
    if any(d in (item.get("url") or "") for d in OFFICIAL_DOMAINS):
        return "official_announcement"
    return "press_release" if (item.get("publisher") or "").strip().lower() in WIRES else "news_report"


def _yahoo(symbol: str) -> list[dict]:
    return md.fetch_news(symbol)


def _newsapi(company_name: str) -> list[dict]:
    r = httpx.get("https://newsapi.org/v2/everything", timeout=15, params={
        "q": f'"{company_name}"', "language": "en", "sortBy": "publishedAt", "pageSize": 20, "apiKey": settings.news_api_key})
    r.raise_for_status()
    return [{"title": a["title"], "publisher": (a.get("source") or {}).get("name"), "url": a["url"],
             "published_at": a.get("publishedAt"), "summary": a.get("description") or ""}
            for a in r.json().get("articles", []) if a.get("title") and a.get("url")]


def _sec(symbol: str, limit: int = 10) -> list[dict]:
    h = {"User-Agent": settings.sec_user_agent}
    r = httpx.get("https://www.sec.gov/files/company_tickers.json", headers=h, timeout=15)
    r.raise_for_status()
    rec = next((v for v in r.json().values() if v["ticker"].upper() == symbol.upper()), None)
    if not rec:
        raise LookupError(f"{symbol} not found in SEC company list")
    cik = str(rec["cik_str"]).zfill(10)
    sub = httpx.get(f"https://data.sec.gov/submissions/CIK{cik}.json", headers=h, timeout=15)
    sub.raise_for_status()
    sub = sub.json()
    rc, out = sub["filings"]["recent"], []
    for i, form in enumerate(rc["form"]):
        if form not in EDGAR_FORMS:
            continue
        acc, doc = rc["accessionNumber"][i].replace("-", ""), rc["primaryDocument"][i]
        codes = [c.strip() for c in (rc.get("items", [""] * len(rc["form"]))[i] or "").split(",") if c.strip()]
        meaning = [ITEM_MEANING[c][0] for c in codes if c in ITEM_MEANING and c != "9.01"]
        events = sorted({ITEM_MEANING[c][1] for c in codes if c in ITEM_MEANING and ITEM_MEANING[c][1]})
        if form in ("10-Q", "10-K", "20-F"):
            events = ["earnings"]
            meaning = ["Periodic financial report"]
        out.append({"title": f"{sub['name']} filed Form {form}" + (f": {'; '.join(meaning)}" if meaning else ""),
                    "publisher": "SEC EDGAR", "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{doc}",
                    "published_at": rc["filingDate"][i], "summary": f"Form {form} filed with the U.S. SEC on {rc['filingDate'][i]}."
                    + (f" Items reported: {'; '.join(meaning)}." if meaning else ""),
                    "source_kind": "official_announcement", "events": events, "filing_metadata_only": True})
        if len(out) >= limit:
            break
    return out


def collect(symbol: str, company_name: str | None, market: str, website: str | None = None) -> dict:
    providers, items, official = [], [], []

    def attempt(name, fn, bucket):
        try:
            got = fn()
            bucket.extend(got)
            providers.append({"name": name, "status": "ok", "count": len(got)})
        except Exception as e:
            providers.append({"name": name, "status": "failed", "count": 0, "error": f"{type(e).__name__}: {str(e)[:160]}"})

    attempt("Yahoo Finance news", lambda: _yahoo(symbol), items)
    if settings.news_api_key and company_name:
        attempt("NewsAPI.org", lambda: _newsapi(company_name), items)
    else:
        providers.append({"name": "NewsAPI.org", "status": "not_configured", "count": 0})

    if market in ("NYSE", "NASDAQ"):
        attempt("SEC EDGAR (official filings)", lambda: _sec(symbol.split(".")[0]), official)
        status = ("Official filings were read from SEC EDGAR (form type and items only; filing text is not analysed)."
                  if official else "No official SEC filings could be retrieved for this company.")
    else:
        status = ("No open official-announcement API is integrated for NSE/BSE, so official announcements are NOT included. "
                  f"Check the exchange page ({EXCHANGE_PAGES[market]})" + (f" or the company's investor pages ({website})." if website else "."))
        providers.append({"name": f"{market} official announcements", "status": "not_integrated", "count": 0})

    for it in items:
        it["source_kind"] = _kind(it)
    return {"items": items, "official_items": official, "official_status": status, "providers": providers}
