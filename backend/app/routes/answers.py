from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_session
from ..clock import fmt, virtual_now
from ..models import Answer, Dose, Checkin, Medicine
from ..serializers import dose_dict, checkin_dict
from ..audit import log
from ..events import bus
from ..engine.alerts import create_alert
from ..insights.metrics import upsert_daily_metric

router = APIRouter()


class AnswerBody(BaseModel):
    idempotency_key: str
    prompt: str
    ref_id: int | None = None
    state: str
    value: str | None = None
    transcript: str | None = None
    latency_ms: int | None = None
    answered_at: str | None = None


def _apply_dose_answer(session: Session, dose_id: int, state: str) -> None:
    dose = session.get(Dose, dose_id)
    if dose is None or dose.status in ("confirmed", "declined"):
        return
    med = session.get(Medicine, dose.medicine_id)
    medicine_name = med.name if med else "Dawai"
    if state == "confirmed":
        dose.status = "confirmed"
        session.commit()
        bus.publish(["caregiver", "family"], "dose_update", dose_dict(session, dose, medicine_name))
    elif state == "declined":
        dose.status = "declined"
        session.commit()
        bus.publish(["caregiver", "family"], "dose_update", dose_dict(session, dose, medicine_name))
        create_alert(
            session, kind="declined_dose", severity="low",
            reason=f"The {medicine_name} was declined.",
            reason_hi=f"{medicine_name} lene se mana kar diya.",
            source_ref_type="dose", source_ref_id=dose.id,
        )
    elif state == "heard":
        if dose.status == "pending":
            dose.status = "reminded"
            session.commit()
            bus.publish(["caregiver", "family"], "dose_update", dose_dict(session, dose, medicine_name))
    elif state == "snoozed":
        # "Baad mein": distinct from "declined" — the dose stays exactly as
        # it was (pending/reminded) and the normal ladder keeps ticking.
        # Snoozing never starts the declined-dose escalation.
        bus.publish(["caregiver", "family"], "dose_update", dose_dict(session, dose, medicine_name))


def _apply_checkin_answer(session: Session, checkin_id: int, prompt: str, state: str, value: str | None) -> None:
    checkin = session.get(Checkin, checkin_id)
    if checkin is None or checkin.status == "completed":
        return
    field = {"checkin_ate": "ate", "checkin_mood": "mood", "checkin_help": "needs_help"}.get(prompt)
    if field is not None and state in ("confirmed", "declined", "unclear"):
        setattr(checkin, field, value if state != "unclear" else "unclear")
    if checkin.ate is not None and checkin.mood is not None and checkin.needs_help is not None:
        checkin.status = "completed"
    session.commit()
    bus.publish(["caregiver", "family"], "checkin_update", checkin_dict(checkin))


@router.post("/api/answers")
def post_answer(body: AnswerBody, session: Session = Depends(get_session)):
    existing = session.query(Answer).filter(Answer.idempotency_key == body.idempotency_key).first()
    if existing is not None:
        return {"ok": True, "duplicate": True}

    answered_at = body.answered_at or fmt(virtual_now(session))
    answer = Answer(
        idempotency_key=body.idempotency_key, prompt=body.prompt, ref_id=body.ref_id,
        state=body.state, value=body.value, transcript=body.transcript,
        latency_ms=body.latency_ms, answered_at=answered_at,
    )
    session.add(answer)
    session.commit()

    log(session, actor="elder", action=f"answer.{body.prompt}.{body.state}", details={
        "ref_id": body.ref_id, "value": body.value,
    })

    if body.prompt == "dose" and body.ref_id is not None:
        _apply_dose_answer(session, body.ref_id, body.state)
    elif body.prompt in ("checkin_ate", "checkin_mood", "checkin_help") and body.ref_id is not None:
        _apply_checkin_answer(session, body.ref_id, body.prompt, body.state, body.value)

    if upsert_daily_metric(session, virtual_now(session)):
        bus.publish(["caregiver", "family"], "insights_update", {})

    return {"ok": True, "duplicate": False}
