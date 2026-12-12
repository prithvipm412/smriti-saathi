from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Alert
from ..serializers import alert_dict
from ..clock import fmt, virtual_now
from ..audit import log
from ..events import bus

router = APIRouter()


@router.get("/api/alerts")
def list_alerts(
    status: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    session: Session = Depends(get_session),
):
    q = session.query(Alert)
    if status:
        q = q.filter(Alert.status == status)
    if severity:
        q = q.filter(Alert.severity == severity)
    alerts = q.order_by(Alert.created_at.desc()).all()
    return [alert_dict(session, a) for a in alerts]


@router.post("/api/alerts/{alert_id}/ack")
def ack_alert(alert_id: int, session: Session = Depends(get_session)):
    alert = session.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    if alert.status == "open":
        alert.status = "acknowledged"
        alert.ack_at = fmt(virtual_now(session))
        session.commit()
        log(session, actor="caregiver", action="alert.ack", details={"alert_id": alert.id})
        bus.publish(["caregiver", "family"], "alert_update", alert_dict(session, alert))
    return alert_dict(session, alert)


@router.post("/api/alerts/{alert_id}/handle")
def handle_alert(alert_id: int, session: Session = Depends(get_session)):
    alert = session.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    if alert.status != "handled":
        alert.status = "handled"
        alert.handled_at = fmt(virtual_now(session))
        if alert.ack_at is None:
            alert.ack_at = alert.handled_at
        session.commit()
        log(session, actor="caregiver", action="alert.handle", details={"alert_id": alert.id})
        bus.publish(["caregiver", "family"], "alert_update", alert_dict(session, alert))
    return alert_dict(session, alert)
