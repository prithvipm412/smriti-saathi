from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Elder, Consent
from ..serializers import elder_dict
from ..clock import fmt, virtual_now
from ..audit import log
from ..events import bus

router = APIRouter()


def _get_elder(session: Session) -> Elder:
    elder = session.query(Elder).first()
    if elder is None:
        raise HTTPException(status_code=404, detail="Elder not found")
    return elder


@router.get("/api/elder")
def get_elder(session: Session = Depends(get_session)):
    return elder_dict(_get_elder(session))


class PauseBody(BaseModel):
    paused: bool
    by: str


@router.post("/api/elder/pause")
def pause_elder(body: PauseBody, session: Session = Depends(get_session)):
    elder = _get_elder(session)
    elder.paused = body.paused
    session.commit()
    log(session, actor=body.by, action="elder.pause" if body.paused else "elder.resume", details={"by": body.by})
    bus.publish_both("elder_state", {"paused": elder.paused, "device_online": bus.connected_count("elder") > 0})
    return elder_dict(elder)


class ConsentBody(BaseModel):
    given: bool
    method: str


@router.post("/api/consent")
def post_consent(body: ConsentBody, session: Session = Depends(get_session)):
    elder = _get_elder(session)
    elder.consent_given = body.given
    session.add(Consent(given=body.given, method=body.method, at=fmt(virtual_now(session))))
    session.commit()
    log(session, actor="caregiver", action="consent.update", details={"given": body.given, "method": body.method})
    return elder_dict(elder)
