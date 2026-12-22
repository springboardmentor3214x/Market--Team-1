"""Runs the individual agents for one research task and persists tasks, results and sources.

Each agent is independent: one failing does not stop the others (its error is stored).
The Supervisor/LangGraph orchestration is a later module and will call these same agents.
"""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..analysis.fundamental import run_fundamental_analysis
from ..analysis.news import run_news_analysis
from ..analysis.risk import run_risk_analysis
from ..analysis.technical import run_technical_analysis
from ..analysis.utils import jsonable
from ..models import AgentResult, ResearchTask, User
from ..schemas import AGENT_SCHEMAS
from .market_data import (PROVIDER, fetch_financials, fetch_history, fetch_news, to_symbol,
                          validate_prices, yahoo_url)
from .sources import record_source


def load_prices(db: Session, *, user_id, task_id, ticker, market, period):
    """Fetch + validate prices and record the provenance row. Returns (clean_df, issues, source)."""
    symbol = to_symbol(ticker, market)
    try:
        raw = fetch_history(symbol, period)
    except Exception as e:
        record_source(db, source_type="price_data", provider=PROVIDER, url=yahoo_url(symbol), payload=None,
                      ticker=ticker, market=market, user_id=user_id, task_id=task_id, status="error", error=str(e))
        raise
    df, issues = validate_prices(raw)
    src = record_source(db, source_type="price_data", provider=PROVIDER, url=yahoo_url(symbol),
                        payload=df.assign(Date=df["Date"].astype(str)).to_dict("records"),
                        ticker=ticker, market=market, user_id=user_id, task_id=task_id,
                        date_from=df["Date"].iloc[0].date() if len(df) else None,
                        date_to=df["Date"].iloc[-1].date() if len(df) else None,
                        row_count=len(df), issues=issues)
    return df, issues, src


def execute(db: Session, user: User, ticker: str, market: str, period: str, agents: list) -> dict:
    symbol = to_symbol(ticker, market)
    task = ResearchTask(user_id=user.user_id, ticker=ticker.strip().upper(), market=market,
                        requested_period=period, status="running")
    db.add(task)
    db.commit()
    db.refresh(task)
    ctx = {}  # cache so shared data is fetched once per task

    def get_prices():
        if "prices" not in ctx:
            ctx["prices"] = load_prices(db, user_id=user.user_id, task_id=task.task_id, ticker=task.ticker,
                                        market=market, period=period)[0]
        return ctx["prices"]

    def get_fin():
        if "fin" not in ctx:
            try:
                fin = fetch_financials(symbol)
            except Exception as e:
                record_source(db, source_type="financials", provider=PROVIDER, url=yahoo_url(symbol), payload=None,
                              ticker=task.ticker, market=market, user_id=user.user_id, task_id=task.task_id,
                              status="error", error=str(e))
                raise
            record_source(db, source_type="financials", provider=PROVIDER, url=yahoo_url(symbol), payload=fin,
                          ticker=task.ticker, market=market, user_id=user.user_id, task_id=task.task_id,
                          row_count=len(fin.get("income", [])))
            ctx["fin"] = fin
        return ctx["fin"]

    def get_news():
        if "news" not in ctx:
            try:
                arts = fetch_news(symbol)
            except Exception as e:
                record_source(db, source_type="news", provider=PROVIDER, url=yahoo_url(symbol), payload=None,
                              ticker=task.ticker, market=market, user_id=user.user_id, task_id=task.task_id,
                              status="error", error=str(e))
                arts = []
            for a in arts:
                pub = None
                try:
                    pub = datetime.fromisoformat(str(a["published_at"]).replace("Z", "+00:00")) if a.get("published_at") else None
                except ValueError:
                    pass
                record_source(db, source_type="news", provider=a.get("publisher") or PROVIDER, url=a["url"], payload=a,
                              ticker=task.ticker, market=market, user_id=user.user_id, task_id=task.task_id,
                              title=a["title"], published_at=pub)
            ctx["news"] = arts
        return ctx["news"]

    def tech():
        if "tech" not in ctx:
            ctx["tech"] = run_technical_analysis(get_prices(), task.ticker)
        return ctx["tech"]

    def fund():
        if "fund" not in ctx:
            ctx["fund"] = run_fundamental_analysis(get_fin(), task.ticker)
        return ctx["fund"]

    def news():
        if "news_out" not in ctx:
            ctx["news_out"] = run_news_analysis(get_news(), task.ticker)
        return ctx["news_out"]

    def safe(fn):
        try:
            return fn()
        except Exception:
            return None

    def risk():
        # Risk uses whatever the other agents could produce; missing ones are reported as limitations.
        return run_risk_analysis(get_prices(), task.ticker, safe(tech), safe(fund), safe(news))

    runners = {"technical": tech, "fundamental": fund, "news": news, "risk": risk}
    results = {}
    for name in agents:
        try:
            raw = runners[name]()
            output = AGENT_SCHEMAS[name].model_validate(jsonable(raw)).model_dump(mode="json")
            row = AgentResult(task_id=task.task_id, agent_name=name, status="completed", output_json=output)
            results[name] = {"status": "completed", "output": output, "error": None}
        except Exception as e:
            row = AgentResult(task_id=task.task_id, agent_name=name, status="failed", error_message=str(e))
            results[name] = {"status": "failed", "output": None, "error": str(e)}
        db.add(row)
        db.commit()

    done = sum(1 for r in results.values() if r["status"] == "completed")
    task.status = "completed" if done == len(results) else "failed" if done == 0 else "partial"
    task.completed_at = datetime.now(timezone.utc)
    db.commit()
    return task_detail(task)


def task_detail(task: ResearchTask) -> dict:
    return {"task_id": task.task_id, "ticker": task.ticker, "market": task.market, "period": task.requested_period,
            "status": task.status, "created_at": task.created_at.isoformat() if task.created_at else None,
            "results": {r.agent_name: {"status": r.status, "output": r.output_json, "error": r.error_message}
                        for r in task.results}}
