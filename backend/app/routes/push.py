from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import get_current_device
from ..clock import fmt, virtual_now
from ..db import get_session
from ..models import Device, PushToken

router = APIRouter()


class PushRegisterBody(BaseModel):
    fcm_token: str


@router.post("/api/push/register")
def register_push_token(
    body: PushRegisterBody,
    session: Session = Depends(get_session),
    device: Device = Depends(get_current_device),
):
    existing = session.query(PushToken).filter(PushToken.device_id == device.id).first()
    if existing is not None:
        existing.fcm_token = body.fcm_token
    else:
        session.add(
            PushToken(device_id=device.id, fcm_token=body.fcm_token, created_at=fmt(virtual_now(session)))
        )
    session.commit()
    return {"ok": True}
