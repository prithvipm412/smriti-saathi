from sqlalchemy.orm import Session

from ..clock import virtual_now, fmt, get_or_create_clock
from .scheduler import materialize_doses, materialize_checkins
from .ladder import tick_doses, tick_checkins
from ..events import bus
from ..insights.metrics import upsert_daily_metric


def tick(session: Session) -> None:
    now = virtual_now(session)
    materialize_doses(session, now)
    materialize_checkins(session, now)
    tick_doses(session, now)
    tick_checkins(session, now)
    if upsert_daily_metric(session, now):
        bus.publish(["caregiver"], "insights_update", {})
    clock = get_or_create_clock(session)
    bus.publish(["elder", "caregiver"], "clock", {"virtual_now": fmt(now), "speed": clock.speed})
