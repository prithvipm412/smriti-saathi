from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_session
from ..clock import virtual_now, fmt, get_or_create_clock
from ..config import APP_MODE
from ..engine.tick import LAST_TICK_AT
from ..models import Elder

router = APIRouter()


@router.get("/api/health")
def health(session: Session = Depends(get_session)):
    clock = get_or_create_clock(session)
    setup_required = APP_MODE == "home" and session.query(Elder).first() is None
    return {
        "status": "ok",
        "virtual_now": fmt(virtual_now(session)),
        "speed": clock.speed,
        "app_mode": APP_MODE,
        "mode": APP_MODE,  # alias some mobile builds fall back to
        "setup_required": setup_required,
        "scheduler": {
            "last_tick_virtual_now": LAST_TICK_AT["virtual_now"],
            "last_tick_real_at": LAST_TICK_AT["real_at"],
        },
    }
