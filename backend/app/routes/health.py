from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_session
from ..clock import virtual_now, fmt, get_or_create_clock
from ..engine.tick import LAST_TICK_AT

router = APIRouter()


@router.get("/api/health")
def health(session: Session = Depends(get_session)):
    clock = get_or_create_clock(session)
    return {
        "status": "ok",
        "virtual_now": fmt(virtual_now(session)),
        "speed": clock.speed,
        "scheduler": {
            "last_tick_virtual_now": LAST_TICK_AT["virtual_now"],
            "last_tick_real_at": LAST_TICK_AT["real_at"],
        },
    }
