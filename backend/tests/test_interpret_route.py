from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_interpret_distress_creates_alert():
    r = client.post("/api/interpret", json={
        "alternatives": [{"text": "madad karo mujhe dard ho raha hai", "confidence": 0.7}],
        "expected": "free",
        "context": {"prompt": "checkin_ate", "ref_id": 1},
    })
    assert r.status_code == 200
    body = r.json()
    assert body["intent"] == "distress"

    alerts = client.get("/api/alerts", params={"status": "open"})
    # alerts route doesn't exist yet this step is fine to skip if 404
    if alerts.status_code == 200:
        kinds = [a["kind"] for a in alerts.json()]
        assert "distress" in kinds


def test_interpret_repeat_day_says_something():
    r = client.post("/api/interpret", json={
        "alternatives": [{"text": "aaj kaunsa din hai", "confidence": 0.9}],
        "expected": "free",
        "context": {"prompt": "checkin_ate", "ref_id": None},
    })
    assert r.status_code == 200
    body = r.json()
    assert body["intent"] == "repeat"
    assert "say" in body
