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
    distress_source: str | None = None,
) -> Alert:
    now = fmt(virtual_now(session))
    alert = Alert(
        kind=kind, severity=severity, reason=reason, reason_hi=reason_hi,
        status="open", created_at=now, ack_at=None, handled_at=None,
        source_ref_type=source_ref_type, source_ref_id=source_ref_id,
        latency_ms=latency_ms, distress_source=distress_source,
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


DISTRESS_SOURCES = ("voice", "button", "fall")


def normalize_distress_source(source: str | None) -> str:
    """Never rejects: an unknown source still raises the alert (losing an SOS
    to validation would be far worse than generic wording)."""
    source = (source or "").strip().lower()
    return source if source in DISTRESS_SOURCES else "other"


def distress_reason(address: str, source: str, transcript: str | None) -> tuple[str, str]:
    """(reason, reason_hi) for a distress alert; see docs/MOBILE_CONTRACT.md → Distress."""
    if source == "fall":
        if transcript:
            return (f'{address} may have fallen: said "{transcript}".',
                    f'{address} shayad gir gaye: "{transcript}" kaha.')
        return (f"{address} may have fallen and did not respond.",
                f"{address} shayad gir gaye aur jawab nahi diya.")
    if source == "button":
        return (f"{address} may need help (distress button pressed).",
                f"{address} ko madad ki zarurat ho sakti hai (button dabaya gaya).")
    if transcript:  # voice, or an unknown source that carried words
        return (f'{address} may need help: said "{transcript}".',
                f'{address} ko madad ki zarurat ho sakti hai: "{transcript}" kaha.')
    if source == "voice":
        return (f"{address} may need help (asked for help by voice).",
                f"{address} ko madad ki zarurat ho sakti hai (awaaz se madad maangi).")
    return (f"{address} may need help.", f"{address} ko madad ki zarurat ho sakti hai.")


def create_distress_alert(
    session: Session, transcript: str | None, source_ref_id: int | None = None, latency_ms: int | None = None,
    source: str | None = "voice",
) -> Alert:
    elder = session.query(Elder).first()
    address = elder.address_term if elder else "the elder"
    distress_source = normalize_distress_source(source)
    reason, reason_hi = distress_reason(address, distress_source, transcript)
    return create_alert(
        session, kind="distress", severity="critical", reason=reason, reason_hi=reason_hi,
        source_ref_type="utterance", source_ref_id=source_ref_id,
        first_step="distress_detected", notify_now=True, latency_ms=latency_ms,
        distress_source=distress_source,
    )
