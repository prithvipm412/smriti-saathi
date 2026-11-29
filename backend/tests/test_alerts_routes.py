from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_alerts_list_and_filter():
    r = client.get("/api/alerts")
    assert r.status_code == 200
    all_alerts = r.json()
    assert len(all_alerts) >= 2

    r = client.get("/api/alerts", params={"status": "handled"})
    assert all(a["status"] == "handled" for a in r.json())


def test_ack_and_handle_alert():
    alerts = client.get("/api/alerts", params={"status": "open"}).json()
    if not alerts:
        return
    alert_id = alerts[0]["id"]
    r = client.post(f"/api/alerts/{alert_id}/ack")
    assert r.json()["status"] in ("acknowledged", "handled")
    r = client.post(f"/api/alerts/{alert_id}/handle")
    assert r.json()["status"] == "handled"
    assert r.json()["handled_at"] is not None


def test_system_health_shape():
    r = client.get("/api/system-health")
    body = r.json()
    assert body["duplicate_reminders"] == 0
    assert "median_distress_latency_ms" in body
    assert "checkin_valid_rate" in body
    assert "unclear_rate" in body


def test_integrations_show_key_not_set_without_env():
    r = client.get("/api/integrations")
    body = r.json()
    assert body["sms"]["configured"] is False
    assert "key not set" in body["sms"]["label"]
    assert body["sarvam"]["configured"] is False


def test_outbox_and_audit_endpoints_respond():
    assert client.get("/api/outbox").status_code == 200
    r = client.get("/api/audit", params={"page": 1})
    assert r.status_code == 200
    assert "items" in r.json()
