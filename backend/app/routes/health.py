from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_session
from ..clock import virtual_now, fmt, get_or_create_clock

router = APIRouter()


@router.get("/api/health")
def health(session: Session = Depends(get_session)):
    clock = get_or_create_clock(session)
    return {
        "status": "ok",
        "virtual_now": fmt(virtual_now(session)),
        "speed": clock.speed,
    }
