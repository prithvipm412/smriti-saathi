from sqlalchemy.orm import Session

from ..clock import virtual_now, fmt, get_or_create_clock, now_real
from .scheduler import materialize_doses, materialize_checkins
from .ladder import tick_doses, tick_checkins
from ..events import bus
from ..insights.metrics import upsert_daily_metric
from .summary import maybe_generate_daily_summary

LAST_TICK_AT: dict[str, str] = {"virtual_now": None, "real_at": None}


def tick(session: Session) -> None:
    now = virtual_now(session)
    materialize_doses(session, now)
    materialize_checkins(session, now)
    tick_doses(session, now)
    tick_checkins(session, now)
    maybe_generate_daily_summary(session, now)
    if upsert_daily_metric(session, now):
        bus.publish(["caregiver", "family"], "insights_update", {})
    clock = get_or_create_clock(session)
    bus.publish(["elder", "caregiver", "family"], "clock", {"virtual_now": fmt(now), "speed": clock.speed})
    LAST_TICK_AT["virtual_now"] = fmt(now)
    LAST_TICK_AT["real_at"] = fmt(now_real())
