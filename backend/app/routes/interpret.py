from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_session
from ..clock import virtual_now, fmt
from ..models import RepeatEvent, VoiceMessage, Elder
from ..interpret.interpreter import interpret as run_interpret
from ..engine.alerts import create_distress_alert, create_alert
from ..audit import log

router = APIRouter()

WEEKDAY_HI = ["Somvaar", "Mangalvaar", "Budhvaar", "Guruvaar", "Shukravaar", "Shanivaar", "Ravivaar"]
MONTHS_EN = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


class Alternative(BaseModel):
    text: str
    confidence: float


class Context(BaseModel):
    prompt: str | None = None
    ref_id: int | None = None


class InterpretBody(BaseModel):
    alternatives: list[Alternative]
    expected: str
    context: Context | None = None


def _say_for_repeat(session: Session, kind: str) -> str | None:
    now = virtual_now(session)
    if kind == "day":
        weekday = WEEKDAY_HI[now.weekday()]
        return f"Aaj {weekday} hai, {now.day} {MONTHS_EN[now.month - 1]}."
    if kind == "time":
        return f"Abhi {now.hour:02d}:{now.minute:02d} baje hain."
    return None


@router.post("/api/interpret")
def interpret_route(body: InterpretBody, session: Session = Depends(get_session)):
    context = body.context or Context()
    alternatives = [{"text": a.text, "confidence": a.confidence} for a in body.alternatives]
    result = run_interpret(alternatives, body.expected, context.model_dump() if context else None)

    log(session, actor="elder", action="interpret", details={
        "expected": body.expected, "intent": result["intent"], "flags": result["flags"],
    })

    if result["intent"] == "distress":
        transcript = body.alternatives[0].text if body.alternatives else None
        create_distress_alert(session, transcript, source_ref_id=context.ref_id if context else None, source="voice")
        return result

    if result["intent"] == "repeat":
        kind = result["value"]
        session.add(RepeatEvent(kind=kind, occurred_at=fmt(virtual_now(session))))
        session.commit()
        if kind == "family":
            latest = session.query(VoiceMessage).order_by(VoiceMessage.created_at.desc()).first()
            if latest is None:
                elder = session.query(Elder).first()
                address = elder.address_term if elder else "Mummy"
                create_alert(
                    session, kind="family_question", severity="info",
                    reason=f"{address} asked when family would visit; no recent message to play.",
                    reason_hi=f"{address} ne pucha beta kab aayega; koi recent sandesh nahi mila.",
                )
                result["say"] = "Main Rohan ko bata deti hoon ki aap unhe yaad kar rahi thi."
        else:
            say = _say_for_repeat(session, kind)
            if say:
                result["say"] = say
        return result

    return result
