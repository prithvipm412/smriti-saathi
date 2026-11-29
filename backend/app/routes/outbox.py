from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Outbox

router = APIRouter()


@router.get("/api/outbox")
def list_outbox(session: Session = Depends(get_session)):
    rows = session.query(Outbox).order_by(Outbox.id.desc()).all()
    return [
        {
            "id": r.id, "channel": r.channel, "recipient": r.recipient,
            "body": r.body, "status": r.status, "created_at": r.created_at,
        }
        for r in rows
    ]
