"""Module 7 + 8 endpoints: start a supervised research run, poll its status, read results, download the report."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import AgentResult, ResearchTask, User
from ..reporting.render import to_markdown, to_pdf
from ..schemas import ResearchRequest
from ..services import supervisor_service as svc

router = APIRouter(prefix="/api/research", tags=["supervisor"])


def _own(db: Session, user: User, task_id: int) -> ResearchTask:
    task = db.query(ResearchTask).filter(ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id).first()
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Research task not found")
    return task


def _finished(task: ResearchTask):
    if task.status in ("pending", "running"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Research is still running")


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def start_research(body: ResearchRequest, background: BackgroundTasks, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    task = svc.create_task(db, user.user_id, body.ticker, body.market, body.period)
    background.add_task(svc.run_task, task.task_id, body.company_name.strip())
    return {"task_id": task.task_id, "status": task.status}


@router.get("/{task_id}/status")
def research_status(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = _own(db, user, task_id)
    rows = db.query(AgentResult).filter(AgentResult.task_id == task_id, AgentResult.agent_name.in_(svc.AGENTS)).all()
    order = {a: i for i, a in enumerate(svc.AGENTS)}
    return {"task_id": task_id, "status": task.status,
            "agents": [{"agent": r.agent_name, "status": r.status, "error": r.error_message}
                       for r in sorted(rows, key=lambda r: order[r.agent_name])]}


@router.get("/{task_id}")
def research_result(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.consolidated(db, _own(db, user, task_id))


@router.get("/{task_id}/report")
def research_report(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = _own(db, user, task_id)
    _finished(task)
    doc = svc.report_document(db, task)
    return {"task_id": task_id, "title": doc["title"], "summary": doc["summary"], "markdown": to_markdown(doc)}


@router.get("/{task_id}/report/download")
def download_report(task_id: int, format: str = Query("md", pattern="^(md|pdf)$"),
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = _own(db, user, task_id)
    _finished(task)
    doc = svc.report_document(db, task)
    name = f"{task.ticker}_research_report"
    if format == "pdf":
        return Response(to_pdf(doc), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    return Response(to_markdown(doc), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}.md"'})
