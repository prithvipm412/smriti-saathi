import uuid

from fastapi.testclient import TestClient

from app.main import app
from app.db import SessionLocal
from app.clock import virtual_now, fmt
from app.models import Alert, Dose
from app.seed import DEMO_ELDER_DEVICE_TOKEN, seed

client = TestClient(app)
HEADERS = {"Authorization": f"Bearer {DEMO_ELDER_DEVICE_TOKEN}"}


def test_health_reports_app_mode_and_setup_required():
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["app_mode"] == "demo"
    assert body["mode"] == "demo"
    # Demo mode always has a seeded elder, so setup is never "required".
    assert body["setup_required"] is False


def test_integrations_exposes_push_and_stt_configured_flags():
    r = client.get("/api/integrations")
    assert r.status_code == 200
    body = r.json()
    assert body["stt"]["configured"] is False  # no SARVAM_API_KEY in tests
    assert body["push"]["configured"] is False  # no FCM_SERVICE_ACCOUNT_PATH in tests


def test_snoozed_dose_answer_does_not_decline_or_alert():
    with SessionLocal() as session:
        seed(session)
        now = virtual_now(session)
        dose = Dose(medicine_id=session.query(Dose).first().medicine_id, scheduled_at=fmt(now), status="reminded")
        session.add(dose)
        session.commit()
        dose_id = dose.id
        alerts_before = session.query(Alert).count()

    r = client.post(
        "/api/answers",
        json={
            "idempotency_key": str(uuid.uuid4()),
            "prompt": "dose",
            "ref_id": dose_id,
            "state": "snoozed",
            "value": None,
        },
    )
    assert r.status_code == 200
    assert r.json() == {"ok": True, "duplicate": False}

    with SessionLocal() as session:
        dose = session.get(Dose, dose_id)
        assert dose.status == "reminded"  # unchanged — not declined
        assert session.query(Alert).count() == alerts_before  # no declined_dose alert
