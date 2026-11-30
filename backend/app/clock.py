from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from .config import IST
from .models import ClockState


def now_real() -> datetime:
    return datetime.now(tz=IST)


def parse(s: str) -> datetime:
    return datetime.fromisoformat(s)


def fmt(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    return dt.isoformat()


def get_or_create_clock(session: Session) -> ClockState:
    clock = session.query(ClockState).first()
    if clock is None:
        now = now_real()
        clock = ClockState(speed=1, anchor_real=fmt(now), anchor_virtual=fmt(now), simulate_no_response=False)
        session.add(clock)
        session.commit()
    return clock


def virtual_now(session: Session) -> datetime:
    clock = get_or_create_clock(session)
    anchor_real = parse(clock.anchor_real)
    anchor_virtual = parse(clock.anchor_virtual)
    elapsed = now_real() - anchor_real
    return anchor_virtual + elapsed * clock.speed


def set_speed(session: Session, speed: int) -> ClockState:
    clock = get_or_create_clock(session)
    current_virtual = virtual_now(session)
    clock.speed = speed
    clock.anchor_real = fmt(now_real())
    clock.anchor_virtual = fmt(current_virtual)
    session.commit()
    return clock


def set_virtual_now(session: Session, virtual_dt: datetime) -> ClockState:
    clock = get_or_create_clock(session)
    clock.anchor_real = fmt(now_real())
    clock.anchor_virtual = fmt(virtual_dt)
    session.commit()
    return clock


def reset_to_real_time(session: Session) -> ClockState:
    clock = get_or_create_clock(session)
    now = now_real()
    clock.speed = 1
    clock.anchor_real = fmt(now)
    clock.anchor_virtual = fmt(now)
    clock.simulate_no_response = False
    session.commit()
    return clock


def set_simulate_no_response(session: Session, flag: bool) -> ClockState:
    clock = get_or_create_clock(session)
    clock.simulate_no_response = flag
    session.commit()
    return clock


def consume_simulate_no_response(session: Session) -> bool:
    clock = get_or_create_clock(session)
    flag = clock.simulate_no_response
    if flag:
        clock.simulate_no_response = False
        session.commit()
    return flag
