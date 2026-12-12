from fastapi.testclient import TestClient

from app.main import app
from app.db import SessionLocal
from app.clock import set_virtual_now, virtual_now
from app.engine.tick import tick
from app.fcm import fcm_configured, send_fcm
from app.seed import seed, DEMO_ELDER_DEVICE_TOKEN

client = TestClient(app)
HEADERS = {"Authorization": f"Bearer {DEMO_ELDER_DEVICE_TOKEN}"}


def test_summary_works_without_auth_in_demo_mode():
    # The plain web demo never pairs a device or logs a caregiver in at all —
    # /api/summary/today (unlike /api/schedule, which only ever gets called
    # by a paired native elder device) must stay reachable there, the same
    # way GET /api/stream only enforces auth in home mode.
    r = client.get("/api/summary/today")
    assert r.status_code == 200


def test_summary_placeholder_before_generation_then_generated_at_20h():
    with SessionLocal() as session:
        seed(session)
        morning = virtual_now(session).replace(hour=10, minute=0, second=0, microsecond=0)
        set_virtual_now(session, morning)
        tick(session)

    r = client.get("/api/summary/today", headers=HEADERS)
    assert r.status_code == 200
    assert r.json()["generated_at"] is None

    with SessionLocal() as session:
        evening = morning.replace(hour=20, minute=0, second=1)
        set_virtual_now(session, evening)
        tick(session)

    r2 = client.get("/api/summary/today", headers=HEADERS)
    body = r2.json()
    assert body["generated_at"] is not None
    assert body["date"] == evening.date().isoformat()
    assert "doses_total" in body and "text_hi" in body

    # Ticking again the same (post-20:00) day must not regenerate/duplicate.
    generated_at_1 = body["generated_at"]
    with SessionLocal() as session:
        tick(session)
    r3 = client.get("/api/summary/today", headers=HEADERS)
    assert r3.json()["generated_at"] == generated_at_1


def test_stt_without_key_returns_404():
    r = client.post(
        "/api/stt",
        headers=HEADERS,
        files={"audio": ("clip.webm", b"fake-audio-bytes", "audio/webm")},
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "key not set"


def test_fcm_is_a_clean_noop_without_credentials():
    assert fcm_configured() is False
    assert send_fcm("some-token", "title", "body") is False


def test_push_register_requires_device_auth():
    r = client.post("/api/push/register", json={"fcm_token": "abc"})
    assert r.status_code == 401

    r2 = client.post("/api/push/register", json={"fcm_token": "abc"}, headers=HEADERS)
    assert r2.status_code == 200
    assert r2.json() == {"ok": True}
