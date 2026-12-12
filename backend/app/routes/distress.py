from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_session
from ..clock import now_real, parse
from ..engine.alerts import create_distress_alert

router = APIRouter()


class DistressBody(BaseModel):
    transcript: str | None = None
    uttered_at: str | None = None
    # voice | button | fall; anything else is accepted with generic wording.
    source: str


@router.post("/api/distress")
def post_distress(body: DistressBody, session: Session = Depends(get_session)):
    # Latency is always real wall-clock time (request received minus when the
    # elder actually spoke/pressed the button), never the virtual demo clock
    # -- otherwise it would be wildly wrong whenever speed is 60x.
    received_at = now_real()
    latency_ms = 0
    if body.uttered_at:
        try:
            uttered = parse(body.uttered_at)
            latency_ms = max(0, int((received_at - uttered).total_seconds() * 1000))
        except ValueError:
            latency_ms = 0
    alert = create_distress_alert(session, body.transcript, latency_ms=latency_ms, source=body.source)
    return {"alert_id": alert.id, "latency_ms": latency_ms}
