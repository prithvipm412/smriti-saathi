from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_session
from ..clock import virtual_now, parse
from ..engine.alerts import create_distress_alert

router = APIRouter()


class DistressBody(BaseModel):
    transcript: str | None = None
    uttered_at: str | None = None
    source: str


@router.post("/api/distress")
def post_distress(body: DistressBody, session: Session = Depends(get_session)):
    now = virtual_now(session)
    latency_ms = 0
    if body.uttered_at:
        try:
            uttered = parse(body.uttered_at)
            latency_ms = max(0, int((now - uttered).total_seconds() * 1000))
        except ValueError:
            latency_ms = 0
    alert = create_distress_alert(session, body.transcript, latency_ms=latency_ms)
    return {"alert_id": alert.id, "latency_ms": latency_ms}
