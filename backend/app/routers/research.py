from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..deps import get_current_user
from ..models import AgentResult, ResearchTask, SourceDocument, User
from ..orchestration import graph as supervisor
from ..schemas import ResearchIn
from ..utils import clean

router = APIRouter(prefix="/research", tags=["research"])
FAIL_HTTP = {"symbol_not_found": 404, "bad_request": 400, "provider_error": 502}


def _dt(s):
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def _task_json(t: ResearchTask):
    return {"task_id": t.task_id, "ticker": t.ticker, "market": t.market, "period": t.requested_period,
            "status": t.status, "created_at": t.created_at, "completed_at": t.completed_at}


def _src_json(s: SourceDocument):
    return {"type": s.source_type, "title": s.title, "url": s.source_url, "published_at": s.published_at, "retrieved_at": s.retrieved_at}


@router.get("/workflow/diagram")
def workflow_diagram(_: User = Depends(get_current_user)):
    """The LangGraph workflow as Mermaid text (paste into any Mermaid viewer)."""
    return {"mermaid": supervisor.mermaid()}


@router.post("")
def run_research(body: ResearchIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The Supervisor Agent (LangGraph) plans the run, calls the agents, validates, retries and consolidates."""
    run = supervisor.run_research(body.model_dump())
    sup = run.supervisor
    if sup.failure:   # nothing could be analysed: report it, store nothing
        raise HTTPException(FAIL_HTTP.get(sup.failure["type"], 502), sup.failure["message"])
    pkg = run.pkg
    task = ResearchTask(user_id=user.user_id, ticker=sup.symbol, market=body.market, requested_period=body.period,
                        status=sup.status, completed_at=datetime.now(timezone.utc))
    db.add(task)
    db.commit()
    results = {}
    for r in sup.agent_runs:
        out = run.outputs.get(r.agent)
        if out is not None:
            payload = clean(out.model_dump(mode="json"))
            db.add(AgentResult(task_id=task.task_id, agent_name=r.agent, status=out.status, output_json=payload))
        else:
            payload = {"agent": r.agent, "status": "failed", "error": "; ".join(r.errors + r.validation_issues) or "No usable result."}
            db.add(AgentResult(task_id=task.task_id, agent_name=r.agent, status="failed", error_message=payload["error"]))
        results[r.agent] = payload
    context = {"profile": pkg["profile"], "validation": pkg["validation"], "source": pkg["source"]}
    sup_json = clean({**sup.model_dump(mode="json"), "context": context})
    db.add(AgentResult(task_id=task.task_id, agent_name="supervisor", status=sup.status, output_json=sup_json))
    for s in run.sources:
        db.add(SourceDocument(task_id=task.task_id, source_type=s["type"], title=s["title"], source_url=s["url"],
                              published_at=_dt(s["published_at"]), retrieved_at=_dt(s["retrieved_at"]) or datetime.now(timezone.utc),
                              content_hash=s["content_hash"]))
    db.commit()
    srcs = db.scalars(select(SourceDocument).where(SourceDocument.task_id == task.task_id)).all()
    return clean({"task": _task_json(task), **context, "sources": [_src_json(s) for s in srcs], "results": results,
                  "supervisor": sup.model_dump(mode="json")})


@router.get("")
def history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ResearchTask).where(ResearchTask.user_id == user.user_id)
                      .order_by(ResearchTask.created_at.desc()).limit(50)).all()
    return clean([_task_json(t) for t in rows])


def _load(task_id: int, user: User, db: Session):
    task = db.get(ResearchTask, task_id)
    if not task or task.user_id != user.user_id:  # 404 (not 403) so other users' task ids are not revealed
        raise HTTPException(404, "Research task not found")
    rows = db.scalars(select(AgentResult).where(AgentResult.task_id == task_id)).all()
    results = {r.agent_name: (r.output_json or {"agent": r.agent_name, "status": r.status, "error": r.error_message}) for r in rows}
    sup = results.pop("supervisor", None)
    srcs = db.scalars(select(SourceDocument).where(SourceDocument.task_id == task_id)).all()
    return task, results, sup, srcs


@router.get("/{task_id}")
def get_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task, results, sup, srcs = _load(task_id, user, db)
    ctx = (sup or {}).get("context", {})
    sup_view = {k: v for k, v in (sup or {}).items() if k != "context"} or None
    return clean({"task": _task_json(task), "profile": ctx.get("profile"), "validation": ctx.get("validation"),
                  "source": ctx.get("source"), "results": results, "supervisor": sup_view, "sources": [_src_json(s) for s in srcs]})


@router.get("/{task_id}/report-input")
def report_input(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Validated hand-off package for the Module 8 report generator."""
    task, results, sup, srcs = _load(task_id, user, db)
    sup = sup or {}
    usable_states = {r["agent"]: r["state"] for r in sup.get("agent_runs", [])}
    ok = {k: v for k, v in results.items() if usable_states.get(k) in ("ok", "partial")}
    return clean({"task": _task_json(task), "profile": sup.get("context", {}).get("profile"),
                  "data_source": sup.get("context", {}).get("source"), "analyses": ok,
                  "unavailable": [k for k in usable_states if k not in ok], "conflicts": sup.get("conflicts", []),
                  "warnings": sup.get("warnings", []), "limitations": sup.get("limitations", {}),
                  "sources": [_src_json(s) for s in srcs]})
