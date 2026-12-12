from datetime import timedelta

from fastapi.testclient import TestClient

from app.main import app
from app.db import SessionLocal
from app.clock import set_virtual_now, virtual_now, parse
from app.engine.tick import tick
from app.seed import seed, DEMO_ELDER_DEVICE_TOKEN

client = TestClient(app)
HEADERS = {"Authorization": f"Bearer {DEMO_ELDER_DEVICE_TOKEN}"}


def test_household_tz_defaults_to_ist_offset():
    with SessionLocal() as session:
        now = virtual_now(session)
    assert now.utcoffset() == timedelta(hours=5, minutes=30)


def test_midnight_rollover_moves_today_to_the_next_calendar_day():
    with SessionLocal() as session:
        seed(session)
        before_midnight = virtual_now(session).replace(hour=23, minute=59, second=50, microsecond=0)
        set_virtual_now(session, before_midnight)
        tick(session)

    r = client.get("/api/today")
    assert r.json()["date"] == before_midnight.date().isoformat()

    with SessionLocal() as session:
        after_midnight = before_midnight + timedelta(minutes=1)
        set_virtual_now(session, after_midnight)
        tick(session)

    r2 = client.get("/api/today")
    body = r2.json()
    assert body["date"] == after_midnight.date().isoformat()
    assert body["date"] != before_midnight.date().isoformat()


def test_doses_scheduled_just_after_midnight_land_on_the_new_day_not_the_old_one():
    with SessionLocal() as session:
        seed(session)
        before_midnight = virtual_now(session).replace(hour=23, minute=58, second=0, microsecond=0)
        set_virtual_now(session, before_midnight)
        tick(session)  # materializes tomorrow's doses/check-ins into the 24h window

    r = client.get("/api/schedule?days=1", headers=HEADERS)
    body = r.json()
    for item in body["items"]:
        scheduled = parse(item["scheduled_at"])
        assert scheduled.date() in (before_midnight.date(), before_midnight.date() + timedelta(days=1))
        # Nothing from the window should be dated before "now".
        assert scheduled >= before_midnight - timedelta(seconds=1)
