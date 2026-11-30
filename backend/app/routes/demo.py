from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_session
from ..clock import (
    virtual_now,
    fmt,
    set_speed,
    set_simulate_no_response,
    consume_simulate_no_response,
    get_or_create_clock,
    reset_to_real_time,
)
from ..models import Medicine, Dose, Checkin
from ..engine.ladder import tick_doses, tick_checkins
from ..events import bus
from ..seed import seed
from ..audit import log

router = APIRouter()


@router.get("/api/demo/state")
def demo_state(session: Session = Depends(get_session)):
    clock = get_or_create_clock(session)
    return {
        "speed": clock.speed,
        "virtual_now": fmt(virtual_now(session)),
        "simulate_no_response": clock.simulate_no_response,
    }


class SpeedBody(BaseModel):
    speed: int


@router.post("/api/demo/speed")
def demo_speed(body: SpeedBody, session: Session = Depends(get_session)):
    if body.speed not in (1, 60):
        raise HTTPException(status_code=400, detail="speed must be 1 or 60")
    clock = set_speed(session, body.speed)
    log(session, actor="caregiver", action="demo.speed", details={"speed": body.speed})
    return {
        "speed": clock.speed,
        "virtual_now": fmt(virtual_now(session)),
        "simulate_no_response": clock.simulate_no_response,
    }


@router.post("/api/demo/trigger/{kind}")
def demo_trigger(kind: str, session: Session = Depends(get_session)):
    now = virtual_now(session)

    if kind == "dose":
        med = session.query(Medicine).filter(Medicine.active == True).first()  # noqa: E712
        if med is None:
            raise HTTPException(status_code=400, detail="No active medicine")
        dose = Dose(medicine_id=med.id, scheduled_at=fmt(now), status="pending")
        session.add(dose)
        session.commit()
        tick_doses(session, now)
        log(session, actor="caregiver", action="demo.trigger.dose", details={"dose_id": dose.id})
        return {"ok": True}

    if kind == "checkin":
        checkin = Checkin(slot="morning", scheduled_at=fmt(now), status="pending")
        session.add(checkin)
        session.commit()
        tick_checkins(session, now)
        log(session, actor="caregiver", action="demo.trigger.checkin", details={"checkin_id": checkin.id})
        return {"ok": True}

    if kind == "game":
        bus.publish(["elder"], "game", {})
        log(session, actor="caregiver", action="demo.trigger.game", details={})
        return {"ok": True}

    if kind == "no_response":
        set_simulate_no_response(session, True)
        bus.publish(["elder"], "simulate_no_response", {})
        consume_simulate_no_response(session)
        log(session, actor="caregiver", action="demo.trigger.no_response", details={})
        return {"ok": True}

    raise HTTPException(status_code=400, detail="Unknown trigger kind")


@router.post("/api/demo/reseed")
def demo_reseed(session: Session = Depends(get_session)):
    reset_to_real_time(session)
    seed(session)
    log(session, actor="caregiver", action="demo.reseed", details={})
    return {"ok": True}
