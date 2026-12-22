"""Research history + running analyses. Ownership is checked on every task lookup (404, not 403)."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import ResearchTask, SourceDocument, User
from ..schemas import RunRequest, SourceOut, TaskSummary
from ..services.research import execute, task_detail

router = APIRouter(tags=["research"])


def _own_task(db: Session, user: User, task_id: int) -> ResearchTask:
    task = db.query(ResearchTask).filter(ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id).first()
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Research task not found")
    return task


@router.post("/analysis/run")
def run_analysis(body: RunRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Run any combination of the four agents for one stock (default: all four)."""
    return execute(db, user, body.ticker, body.market, body.period, body.agents)


@router.post("/analysis/{agent}")
def run_single_agent(agent: str, body: RunRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if agent not in ("technical", "fundamental", "news", "risk"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown agent")
    return execute(db, user, body.ticker, body.market, body.period, [agent])


@router.get("/research/history", response_model=List[TaskSummary])
def history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (db.query(ResearchTask).filter(ResearchTask.user_id == user.user_id)
            .order_by(ResearchTask.created_at.desc()).limit(100).all())


@router.get("/research/{task_id}")
def get_task(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return task_detail(_own_task(db, user, task_id))


@router.get("/research/{task_id}/sources", response_model=List[SourceOut])
def task_sources(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = _own_task(db, user, task_id)
    return db.query(SourceDocument).filter(SourceDocument.task_id == task.task_id).order_by(SourceDocument.source_id).all()
