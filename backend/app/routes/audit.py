import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import AuditLog

router = APIRouter()

PAGE_SIZE = 20


@router.get("/api/audit")
def get_audit(page: int = Query(default=1, ge=1), session: Session = Depends(get_session)):
    total = session.query(AuditLog).count()
    pages = max(1, math.ceil(total / PAGE_SIZE))
    rows = (
        session.query(AuditLog)
        .order_by(AuditLog.id.desc())
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE)
        .all()
    )
    items = [{"id": r.id, "at": r.at, "actor": r.actor, "action": r.action, "details": r.details} for r in rows]
    return {"items": items, "page": page, "pages": pages}
