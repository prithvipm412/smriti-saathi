from sqlalchemy.orm import Session

from ..config import TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER
from ..clock import fmt, virtual_now
from ..fcm import fcm_configured, send_fcm
from ..models import Outbox, Contact, Device, PushToken


def twilio_configured() -> bool:
    return bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_FROM_NUMBER)


def send_sms(session: Session, recipient: str, body: str) -> Outbox:
    status = "simulated"
    if twilio_configured():
        try:
            from twilio.rest import Client  # type: ignore

            client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
            client.messages.create(to=recipient, from_=TWILIO_FROM_NUMBER, body=body)
            status = "sent"
        except Exception:
            status = "failed"
    entry = Outbox(channel="sms", recipient=recipient, body=body, status=status, created_at=fmt(virtual_now(session)))
    session.add(entry)
    session.commit()
    return entry


def notify_contact(session: Session, role: str, body: str) -> Outbox | None:
    contact = session.query(Contact).filter(Contact.role == role).first()
    if contact is None:
        return None
    return send_sms(session, contact.phone, body)


def notify_family_push(session: Session, title: str, body: str, data: dict | None = None) -> None:
    """Best-effort FCM push to every registered family device. No-op cleanly when
    Firebase credentials aren't configured."""
    if not fcm_configured():
        return
    tokens = (
        session.query(PushToken.fcm_token)
        .join(Device, Device.id == PushToken.device_id)
        .filter(Device.role == "family", Device.revoked == False)  # noqa: E712
        .all()
    )
    for (fcm_token,) in tokens:
        send_fcm(fcm_token, title, body, data)
