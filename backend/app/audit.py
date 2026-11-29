from typing import Optional

from sqlalchemy.orm import Session

from .clock import fmt, virtual_now
from .models import AuditLog


def log(session: Session, actor: str, action: str, details: Optional[dict] = None) -> None:
    entry = AuditLog(
        at=fmt(virtual_now(session)),
        actor=actor,
        action=action,
        details=details or {},
    )
    session.add(entry)
    session.commit()
