from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.main import app
from app.clock import now_real, parse, set_virtual_now, virtual_now, fmt
from app.db import SessionLocal
from app.models import Checkin, Dose, DoseStep
from app.seed import seed

client = TestClient(app)


def test_reseed_resets_clock_to_real_time_and_speed_1():
    client.post("/api/demo/speed", json={"speed": 60})

    r = client.post("/api/demo/reseed")
    assert r.status_code == 200

    state = client.get("/api/demo/state").json()
    assert state["speed"] == 1

    reported_now = parse(state["virtual_now"])
    assert abs((reported_now - now_real()).total_seconds()) < 5


def test_reseed_seeds_todays_earlier_events_so_today_is_never_empty():
    session = SessionLocal()
    try:
        anchor = virtual_now(session).replace(hour=10, minute=0, second=0, microsecond=0)
        set_virtual_now(session, anchor)
        seed(session)

        today_start = anchor.replace(hour=0, minute=0, second=0, microsecond=0)
        today_end = today_start + timedelta(days=1)

        doses = (
            session.query(Dose)
            .filter(Dose.scheduled_at >= fmt(today_start), Dose.scheduled_at < fmt(today_end))
            .all()
        )
        confirmed_doses = [d for d in doses if d.status == "confirmed"]
        assert confirmed_doses, "expected at least the 9:00 AM dose to already be confirmed by 10:00 AM"
        for dose in confirmed_doses:
            steps = session.query(DoseStep).filter(DoseStep.dose_id == dose.id).all()
            assert any(s.step == "confirmed" for s in steps)
            for step in steps:
                assert parse(step.executed_at) <= anchor

        morning_checkins = (
            session.query(Checkin)
            .filter(
                Checkin.slot == "morning",
                Checkin.scheduled_at >= fmt(today_start),
                Checkin.scheduled_at < fmt(today_end),
            )
            .all()
        )
        assert morning_checkins and morning_checkins[0].status == "completed"
    finally:
        session.close()
        # Leave the shared demo DB back in its normal state (real time, speed 1)
        # for any tests that run after this one.
        client.post("/api/demo/reseed")


def test_distress_latency_uses_real_wall_clock_even_at_60x_speed():
    client.post("/api/demo/speed", json={"speed": 60})
    try:
        uttered_at = datetime.utcnow().isoformat() + "Z"
        r = client.post("/api/distress", json={"transcript": None, "uttered_at": uttered_at, "source": "button"})
        assert r.status_code == 200
        body = r.json()
        # A few seconds of real request/processing time, never the virtual
        # (60x-scaled) clock, which would report minutes of "latency".
        assert body["latency_ms"] < 5000
    finally:
        client.post("/api/demo/speed", json={"speed": 1})
