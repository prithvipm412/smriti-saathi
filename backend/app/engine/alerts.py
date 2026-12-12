from sqlalchemy.orm import Session

from ..clock import fmt, virtual_now
from ..models import Alert, AlertStep, Elder
from ..serializers import alert_dict
from ..audit import log
from ..events import bus
from .notify import notify_contact, notify_family_push


def create_alert(
    session: Session,
    kind: str,
    severity: str,
    reason: str,
    reason_hi: str,
    source_ref_type: str | None = None,
    source_ref_id: int | None = None,
    first_step: str | None = None,
    notify_now: bool = False,
    latency_ms: int | None = None,
) -> Alert:
    now = fmt(virtual_now(session))
    alert = Alert(
        kind=kind, severity=severity, reason=reason, reason_hi=reason_hi,
        status="open", created_at=now, ack_at=None, handled_at=None,
        source_ref_type=source_ref_type, source_ref_id=source_ref_id,
        latency_ms=latency_ms,
    )
    session.add(alert)
    session.flush()
    if first_step:
        session.add(AlertStep(alert_id=alert.id, step=first_step, executed_at=now))
    session.commit()

    elder = session.query(Elder).first()
    address = elder.address_term if elder else "the elder"
    log(session, actor="system", action=f"alert.{kind}", details={"alert_id": alert.id, "severity": severity})
    bus.publish(["caregiver", "family"], "alert", alert_dict(session, alert))
    notify_family_push(session, title="Smriti Saathi alert", body=reason, data={"alert_id": alert.id, "kind": kind})

    if notify_now or severity == "critical":
        notify_contact(session, "primary", f"{reason} Please check on {address}.")

    return alert


def create_distress_alert(
    session: Session, transcript: str | None, source_ref_id: int | None = None, latency_ms: int | None = None,
) -> Alert:
    elder = session.query(Elder).first()
    address = elder.address_term if elder else "the elder"
    reason = f'{address} may need help: said "{transcript}".' if transcript else f"{address} may need help (distress button pressed)."
    reason_hi = f'{address} ko madad ki zarurat ho sakti hai: "{transcript}" kaha.' if transcript else f"{address} ko madad ki zarurat ho sakti hai (button dabaya gaya)."
    return create_alert(
        session, kind="distress", severity="critical", reason=reason, reason_hi=reason_hi,
        source_ref_type="utterance", source_ref_id=source_ref_id,
        first_step="distress_detected", notify_now=True, latency_ms=latency_ms,
    )
