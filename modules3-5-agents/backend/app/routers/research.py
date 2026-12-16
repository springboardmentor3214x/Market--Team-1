from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..agents import fundamental, news, risk, technical
from ..agents.schemas import FundamentalInput, NewsInput
from ..database import get_db
from ..deps import get_current_user
from ..models import AgentResult, ResearchTask, SourceDocument, User
from ..schemas import ResearchIn
from ..services import market_data as md, news_sources
from ..utils import clean

router = APIRouter(prefix="/research", tags=["research"])


def _dt(s):
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


@router.post("")
def run_research(body: ResearchIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Runs the selected agents independently. (Module 4 will replace this loop with the LangGraph Supervisor.)"""
    try:
        pkg = md.fetch_market_data(body.query, body.market, body.period)
    except md.SymbolNotFound as e:
        raise HTTPException(404, str(e))
    except md.ProviderError as e:
        raise HTTPException(502, str(e))

    task = ResearchTask(user_id=user.user_id, ticker=pkg["symbol"], market=body.market, requested_period=body.period)
    db.add(task)
    db.commit()
    df, profile, retrieved_at = pkg["ohlcv"], pkg["profile"], _dt(pkg["source"]["retrieved_at"])

    sources = [SourceDocument(task_id=task.task_id, source_type="market_data", retrieved_at=retrieved_at,
                              title=f"{pkg['symbol']} daily OHLCV ({body.period}) - {md.PROVIDER}",
                              source_url=f"https://finance.yahoo.com/quote/{pkg['symbol']}",
                              content_hash=md.content_hash(md.ohlcv_records(df)))]
    if not pkg["unavailable"] or len(pkg["unavailable"]) < 3:
        sources.append(SourceDocument(task_id=task.task_id, source_type="financials", retrieved_at=retrieved_at,
                                      title=f"{pkg['symbol']} financial statements - {md.PROVIDER}",
                                      source_url=f"https://finance.yahoo.com/quote/{pkg['symbol']}/financials",
                                      content_hash=md.content_hash(pkg["statements"])))
    results: dict[str, object] = {}
    errors: dict[str, str] = {}
    wanted = body.agents

    def attempt(name, fn):
        try:
            results[name] = fn()
        except Exception as e:  # one agent failing must not stop the others
            errors[name] = f"{type(e).__name__}: {e}"

    if "fundamental" in wanted:
        peers = md.fetch_peer_reference(body.peers) if body.peers else []
        attempt("fundamental", lambda: fundamental.run(FundamentalInput(
            symbol=pkg["symbol"], currency=profile["currency"], latest_price=float(df["close"].iloc[-1]),
            shares_outstanding=profile.get("shares_outstanding"), income_statement=pkg["statements"]["income_statement"],
            balance_sheet=pkg["statements"]["balance_sheet"], cash_flow=pkg["statements"]["cash_flow"],
            provider_reference=pkg["provider_reference_ratios"], peers=peers)))
    if "technical" in wanted:
        attempt("technical", lambda: technical.run(df, profile["currency"]))
    if "news" in wanted:
        def _news():
            got = news_sources.collect(pkg["symbol"], profile.get("name"), body.market, profile.get("website"))
            for it in got["official_items"] + got["items"]:
                sources.append(SourceDocument(task_id=task.task_id, source_type="official_filing" if it.get("source_kind") == "official_announcement" else "news",
                                              title=it["title"][:500], source_url=it["url"][:1000], published_at=_dt(it.get("published_at")),
                                              retrieved_at=datetime.now(timezone.utc), content_hash=md.content_hash(it)))
            return news.run(NewsInput(symbol=pkg["symbol"], company_name=profile.get("name"), **got))
        attempt("news", _news)
    if "risk" in wanted:
        attempt("risk", lambda: risk.run(df, profile, pkg["validation"], results.get("fundamental"),
                                         results.get("technical"), results.get("news")))

    out = {}
    for name in wanted:
        if name in results:
            payload = clean(results[name].model_dump(mode="json"))
            db.add(AgentResult(task_id=task.task_id, agent_name=name, status=results[name].status, output_json=payload))
            out[name] = payload
        else:
            db.add(AgentResult(task_id=task.task_id, agent_name=name, status="failed", error_message=errors.get(name)))
            out[name] = {"agent": name, "status": "failed", "error": errors.get(name)}
    db.add_all(sources)
    ok = [n for n in wanted if n in results and results[n].status != "failed"]
    task.status = "completed" if len(ok) == len(wanted) else "partial" if ok else "failed"
    task.completed_at = datetime.now(timezone.utc)
    db.commit()
    return clean({
        "task": {"task_id": task.task_id, "ticker": task.ticker, "market": task.market, "period": task.requested_period,
                 "status": task.status, "created_at": task.created_at, "completed_at": task.completed_at},
        "profile": profile, "validation": pkg["validation"], "source": pkg["source"],
        "sources": [{"type": s.source_type, "title": s.title, "url": s.source_url,
                     "published_at": s.published_at, "retrieved_at": s.retrieved_at} for s in sources],
        "results": out,
    })


@router.get("")
def history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ResearchTask).where(ResearchTask.user_id == user.user_id)
                      .order_by(ResearchTask.created_at.desc()).limit(50)).all()
    return clean([{"task_id": t.task_id, "ticker": t.ticker, "market": t.market, "period": t.requested_period,
                   "status": t.status, "created_at": t.created_at} for t in rows])


@router.get("/{task_id}")
def get_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = db.get(ResearchTask, task_id)
    if not task or task.user_id != user.user_id:  # 404 (not 403) so other users' task ids are not revealed
        raise HTTPException(404, "Research task not found")
    res = db.scalars(select(AgentResult).where(AgentResult.task_id == task_id)).all()
    src = db.scalars(select(SourceDocument).where(SourceDocument.task_id == task_id)).all()
    return clean({
        "task": {"task_id": task.task_id, "ticker": task.ticker, "market": task.market, "period": task.requested_period,
                 "status": task.status, "created_at": task.created_at, "completed_at": task.completed_at},
        "results": {r.agent_name: (r.output_json or {"agent": r.agent_name, "status": r.status, "error": r.error_message})
                    for r in res},
        "sources": [{"type": s.source_type, "title": s.title, "url": s.source_url,
                     "published_at": s.published_at, "retrieved_at": s.retrieved_at} for s in src],
    })
