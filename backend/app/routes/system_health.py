import statistics
from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import DoseStep, Alert, Checkin, AuditLog

router = APIRouter()


def _duplicate_reminders(session: Session) -> int:
    rows = session.query(DoseStep.dose_id, DoseStep.step).all()
    counts = Counter(rows)
    return sum(1 for c in counts.values() if c > 1)


def _median_distress_latency_ms(session: Session) -> int:
    values = [
        a.latency_ms for a in session.query(Alert).filter(Alert.kind == "distress").all()
        if a.latency_ms is not None
    ]
    if not values:
        return 0
    return int(statistics.median(values))


def _checkin_valid_rate(session: Session) -> float:
    resolved = session.query(Checkin).filter(Checkin.status != "pending").all()
    if not resolved:
        return 1.0
    completed = sum(1 for c in resolved if c.status == "completed")
    return round(completed / len(resolved), 2)


def _unclear_rate(session: Session) -> float:
    rows = session.query(AuditLog).filter(AuditLog.action == "interpret").all()
    if not rows:
        return 0.0
    unclear = sum(1 for r in rows if (r.details or {}).get("intent") == "unclear")
    return round(unclear / len(rows), 2)


@router.get("/api/system-health")
def system_health(session: Session = Depends(get_session)):
    return {
        "duplicate_reminders": _duplicate_reminders(session),
        "median_distress_latency_ms": _median_distress_latency_ms(session),
        "checkin_valid_rate": _checkin_valid_rate(session),
        "unclear_rate": _unclear_rate(session),
    }
