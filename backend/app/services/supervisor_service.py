"""Glue between the API, the Supervisor workflow (Module 7), the database and report generation (Module 8)."""
import logging
import threading
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from ..analysis.utils import jsonable
from ..database import SessionLocal
from ..models import AgentResult, ResearchReport, ResearchTask, SourceDocument
from ..reporting.builder import build_report
from ..reporting.render import to_markdown
from ..supervisor.nodes import AGENTS
from ..supervisor.provider import DataProvider
from ..supervisor.workflow import run_research
from .market_data import PROVIDER
from .sources import record_source

SUPERVISOR_ROW = "supervisor"
log = logging.getLogger(__name__)


def make_provider(ticker: str, market: str, period: str) -> DataProvider:
    return DataProvider(ticker, market, period)


def create_task(db: Session, user_id: int, ticker: str, market: str, period: str) -> ResearchTask:
    task = ResearchTask(user_id=user_id, ticker=ticker.strip().upper(), market=market, requested_period=period, status="pending")
    db.add(task)
    db.commit()
    db.refresh(task)
    for a in AGENTS:
        db.add(AgentResult(task_id=task.task_id, agent_name=a, status="pending"))
    db.commit()
    return task


def _store_sources(db: Session, provider: DataProvider, task: ResearchTask):
    for entry in provider.log:
        base = dict(provider=PROVIDER, url=entry["url"], ticker=task.ticker, market=task.market,
                    user_id=task.user_id, task_id=task.task_id)
        if entry["source_type"] == "news" and entry["status"] == "ok":
            for a in entry.get("articles", []):
                pub = None
                try:
                    pub = datetime.fromisoformat(str(a["published_at"]).replace("Z", "+00:00")) if a.get("published_at") else None
                except ValueError:
                    pass
                record_source(db, source_type="news", payload=a, title=a["title"], published_at=pub,
                              **{**base, "url": a["url"], "provider": a.get("publisher") or PROVIDER})
            if not entry.get("articles"):
                record_source(db, source_type="news", payload=None, status="empty", error="No articles returned", **base)
        else:
            record_source(db, source_type=entry["source_type"], payload=entry.get("payload"), status=entry["status"],
                          error=entry.get("error"), row_count=entry.get("row_count"), issues=entry.get("issues"),
                          date_from=entry.get("date_from"), date_to=entry.get("date_to"), **base)


def run_task(task_id: int, company_name: str, provider_factory=None):
    """Executed in the background. Uses its own DB session; never raises."""
    db = SessionLocal()
    try:
        task = db.get(ResearchTask, task_id)
        rows = {r.agent_name: r for r in db.query(AgentResult).filter(AgentResult.task_id == task_id)}
        task.status = "running"
        db.commit()
        provider = (provider_factory or make_provider)(task.ticker, task.market, task.requested_period)

        status_lock = threading.Lock()

        def on_status(agent, status, error=None):
            """Called from LangGraph worker threads (the agents run in parallel). A SQLAlchemy Session must not be
            shared between threads, so each update uses its own short-lived session, one at a time."""
            try:
                with status_lock:
                    s = SessionLocal()
                    try:
                        s.query(AgentResult).filter(AgentResult.task_id == task_id, AgentResult.agent_name == agent).update(
                            {"status": status, "error_message": error if status in ("failed", "unavailable") else None})
                        s.commit()
                    finally:
                        s.close()
            except Exception:  # a failed progress update must never stop the research itself
                log.exception("could not store status %s for %s", status, agent)

        final = run_research(company_name or task.ticker, task.ticker, task.market, task.requested_period, provider, on_status)
        data = jsonable(final["final_data"])
        for a in AGENTS:
            rows[a].status = data["agent_status"][a]
            rows[a].output_json = data[a] if rows[a].status == "completed" else None
            rows[a].error_message = data["errors"].get(a) if rows[a].status != "completed" else None
        db.add(AgentResult(task_id=task_id, agent_name=SUPERVISOR_ROW, status="completed", output_json={
            "conflicts": data["conflicts"], "warnings": data["warnings"], "agent_status": data["agent_status"],
            "retry_count": data["retry_count"], "company": company_name or None}))
        db.commit()
        _store_sources(db, provider, task)

        done = sum(1 for s in data["agent_status"].values() if s == "completed")
        task.status = "completed" if done == len(AGENTS) else "failed" if done == 0 else "partial"
        task.completed_at = datetime.now(timezone.utc)
        db.commit()
        save_report(db, task)
    except Exception as e:  # last-resort guard: record the failure instead of leaving the task 'running'
        log.exception("research task %s failed", task_id)
        db.rollback()
        task = db.get(ResearchTask, task_id)
        task.status, task.completed_at = "failed", datetime.now(timezone.utc)
        db.add(AgentResult(task_id=task_id, agent_name=SUPERVISOR_ROW, status="failed", error_message=f"{type(e).__name__}: {e}"))
        db.commit()
    finally:
        db.close()


# ---------- reading results back ----------
def consolidated(db: Session, task: ResearchTask) -> dict:
    rows = {r.agent_name: r for r in db.query(AgentResult).filter(AgentResult.task_id == task.task_id)}
    sup = (rows.get(SUPERVISOR_ROW).output_json or {}) if rows.get(SUPERVISOR_ROW) else {}
    results = {a: {"status": rows[a].status, "output": rows[a].output_json, "error": rows[a].error_message}
               for a in AGENTS if a in rows}
    # tasks created by the older /analysis/run endpoint have no supervisor row: still readable
    results.update({a: {"status": r.status, "output": r.output_json, "error": r.error_message}
                    for a, r in rows.items() if a not in AGENTS and a != SUPERVISOR_ROW})
    return {"task_id": task.task_id, "ticker": task.ticker, "market": task.market, "period": task.requested_period,
            "status": task.status, "company": sup.get("company"), "created_at": task.created_at.isoformat() if task.created_at else None,
            "completed_at": task.completed_at.isoformat() if task.completed_at else None,
            "results": results, "conflicts": sup.get("conflicts", []), "warnings": sup.get("warnings", []),
            "agent_status": {a: results[a]["status"] for a in results},
            "errors": {a: results[a]["error"] for a in results if results[a]["error"]},
            "retry_count": sup.get("retry_count", {})}


def report_input(db: Session, task: ResearchTask) -> dict:
    c = consolidated(db, task)
    return {"company": c["company"], "ticker": c["ticker"], "market": c["market"], "period": c["period"],
            **{a: (c["results"].get(a) or {}).get("output") for a in AGENTS}, "conflicts": c["conflicts"],
            "warnings": c["warnings"], "agent_status": c["agent_status"], "errors": c["errors"]}


def source_dicts(db: Session, task: ResearchTask) -> list:
    rows = db.query(SourceDocument).filter(SourceDocument.task_id == task.task_id).order_by(SourceDocument.source_id).all()
    return [{"source_type": r.source_type, "title": r.title, "source_url": r.source_url,
             "published_at": r.published_at.isoformat() if r.published_at else None,
             "retrieved_at": r.retrieved_at.isoformat() if r.retrieved_at else None, "meta": r.meta} for r in rows]


def report_document(db: Session, task: ResearchTask) -> dict:
    stored: Optional[ResearchReport] = db.query(ResearchReport).filter(ResearchReport.task_id == task.task_id).first()
    when = stored.created_at if stored and stored.created_at else None
    if when is not None and when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return build_report(report_input(db, task), source_dicts(db, task), generated_at=when)


def save_report(db: Session, task: ResearchTask) -> ResearchReport:
    doc = build_report(report_input(db, task), source_dicts(db, task))
    risk = (report_input(db, task).get("risk") or {})
    rep = ResearchReport(task_id=task.task_id, report_content=to_markdown(doc), summary=doc["summary"],
                         limitations="\n".join(risk.get("limitations", [])))
    db.add(rep)
    db.commit()
    db.refresh(rep)
    return rep