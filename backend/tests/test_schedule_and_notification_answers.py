import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db import SessionLocal
from app.clock import fmt, virtual_now
from app.models import Dose
from app.seed import DEMO_ELDER_DEVICE_TOKEN
from app.seed import seed

client = TestClient(app)

HEADERS = {"Authorization": f"Bearer {DEMO_ELDER_DEVICE_TOKEN}"}


@pytest.fixture(autouse=True, scope="module")
def _fresh_demo_state():
    # Independent of whatever other test modules left behind: reseed once so
    # the demo device tokens and schedule_version start from a known state.
    with SessionLocal() as session:
        seed(session)


def test_schedule_requires_device_or_caregiver_auth():
    r = client.get("/api/schedule")
    assert r.status_code == 401


def test_schedule_returns_future_items_with_stable_ids_and_version():
    r = client.get("/api/schedule?days=2", headers=HEADERS)
    assert r.status_code == 200
    body = r.json()
    assert isinstance(body["schedule_version"], int)
    assert "household_tz" in body
    for item in body["items"]:
        assert item["id"] == f"{item['kind']}:{item['ref_id']}"
        assert item["kind"] in ("dose", "checkin")


def test_schedule_version_bumps_when_a_medicine_changes_and_not_when_a_dose_is_answered():
    v1 = client.get("/api/schedule", headers=HEADERS).json()["schedule_version"]

    med = client.post("/api/medicines", json={"name": "Vitamin D", "times": ["08:00"]}).json()
    v2 = client.get("/api/schedule", headers=HEADERS).json()["schedule_version"]
    assert v2 == v1 + 1

    # Answering a dose changes its status, not the set of scheduled times —
    # schedule_version must not move.
    with SessionLocal() as session:
        dose = session.query(Dose).filter(Dose.medicine_id == med["id"]).first()
        if dose is not None:
            key = str(uuid.uuid4())
            client.post(
                "/api/answers",
                json={
                    "idempotency_key": key,
                    "prompt": "dose",
                    "ref_id": dose.id,
                    "state": "confirmed",
                    "value": "yes",
                },
            )
    v3 = client.get("/api/schedule", headers=HEADERS).json()["schedule_version"]
    assert v3 == v2

    client.delete(f"/api/medicines/{med['id']}")
    v4 = client.get("/api/schedule", headers=HEADERS).json()["schedule_version"]
    assert v4 == v3 + 1


def test_notification_action_answer_is_idempotent():
    with SessionLocal() as session:
        seed(session)
        now = virtual_now(session)
        dose = Dose(medicine_id=session.query(Dose).first().medicine_id, scheduled_at=fmt(now), status="reminded")
        session.add(dose)
        session.commit()
        dose_id = dose.id

    key = str(uuid.uuid4())
    body = {
        "idempotency_key": key,
        "prompt": "dose",
        "ref_id": dose_id,
        "state": "confirmed",
        "value": "yes",
        "transcript": None,
        "latency_ms": None,
    }

    r1 = client.post("/api/answers", json=body)
    assert r1.status_code == 200
    assert r1.json() == {"ok": True, "duplicate": False}

    with SessionLocal() as session:
        d = session.get(Dose, dose_id)
        assert d.status == "confirmed"

    # A retried/offline-queued notification-action tap with the same key must
    # not double count.
    r2 = client.post("/api/answers", json=body)
    assert r2.status_code == 200
    assert r2.json() == {"ok": True, "duplicate": True}

    with SessionLocal() as session:
        from app.models import Answer

        assert session.query(Answer).filter(Answer.idempotency_key == key).count() == 1
