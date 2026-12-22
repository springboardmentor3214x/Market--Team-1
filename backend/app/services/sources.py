"""Module 2 (data provenance): record where every piece of data came from and when it was retrieved."""
import hashlib
import json
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from ..models import SourceDocument


def compute_hash(payload) -> Optional[str]:
    if payload is None:
        return None
    raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def record_source(db: Session, *, source_type: str, provider: str, url: Optional[str], payload,
                  ticker: str, market: str, user_id: Optional[int] = None, task_id: Optional[int] = None,
                  title: Optional[str] = None, published_at: Optional[datetime] = None,
                  date_from=None, date_to=None, row_count: Optional[int] = None,
                  status: str = "ok", error: Optional[str] = None, issues: Optional[list] = None) -> SourceDocument:
    """Store one provenance row. retrieved_at is always UTC. Failures are recorded too (status='error')."""
    doc = SourceDocument(
        user_id=user_id, task_id=task_id, ticker=ticker.upper(), market=market, source_type=source_type,
        title=title or f"{provider} {source_type} for {ticker.upper()}", source_url=url,
        published_at=published_at, retrieved_at=datetime.now(timezone.utc),
        content_hash=compute_hash(payload),
        meta={"provider": provider, "date_from": str(date_from) if date_from else None,
              "date_to": str(date_to) if date_to else None, "row_count": row_count,
              "status": status, "error": error, "issues": issues or []},
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc
