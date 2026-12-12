from fastapi.testclient import TestClient

from app.auth import clear_login_attempts
from app.main import app
from app.db import SessionLocal
from app.models import Caregiver, CaregiverToken
from app.seed import DEMO_CAREGIVER_EMAIL, DEMO_CAREGIVER_PASSWORD

client = TestClient(app)

# starlette's TestClient reports this as request.client.host for every request.
TEST_CLIENT_IP = "testclient"


def _reset_caregivers():
    with SessionLocal() as session:
        session.query(CaregiverToken).delete()
        session.query(Caregiver).delete()
        session.commit()
    clear_login_attempts(DEMO_CAREGIVER_EMAIL, TEST_CLIENT_IP)


def _register_and_login(email=DEMO_CAREGIVER_EMAIL, password=DEMO_CAREGIVER_PASSWORD):
    _reset_caregivers()
    clear_login_attempts(email, TEST_CLIENT_IP)
    r = client.post("/api/auth/register", json={"email": email, "password": password, "name": "Rohan"})
    assert r.status_code == 200, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def test_register_only_allowed_once():
    _register_and_login()
    r = client.post(
        "/api/auth/register", json={"email": "other@example.com", "password": "whatever123", "name": "X"}
    )
    assert r.status_code == 409


def test_me_requires_auth():
    client.cookies.clear()
    r = client.get("/api/me")
    assert r.status_code == 401


def test_login_and_me_with_bearer_token():
    token = _register_and_login()
    r = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["email"] == DEMO_CAREGIVER_EMAIL


def test_login_sets_a_cookie_the_web_app_can_use():
    _reset_caregivers()
    client.post(
        "/api/auth/register",
        json={"email": DEMO_CAREGIVER_EMAIL, "password": DEMO_CAREGIVER_PASSWORD, "name": "Rohan"},
    )
    r = client.post(
        "/api/auth/login", json={"email": DEMO_CAREGIVER_EMAIL, "password": DEMO_CAREGIVER_PASSWORD}
    )
    assert "ss_session" in r.cookies
    r2 = client.get("/api/me")  # cookie jar carries over on the same TestClient
    assert r2.status_code == 200


def test_login_rejects_wrong_password_and_then_rate_limits():
    _register_and_login()
    for _ in range(5):
        r = client.post("/api/auth/login", json={"email": DEMO_CAREGIVER_EMAIL, "password": "wrong-pass"})
        assert r.status_code == 401
    r = client.post("/api/auth/login", json={"email": DEMO_CAREGIVER_EMAIL, "password": "wrong-pass"})
    assert r.status_code == 429


def test_logout_revokes_the_bearer_token():
    token = _register_and_login()
    r = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    r = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_pair_start_requires_caregiver_auth():
    _reset_caregivers()
    client.cookies.clear()
    r = client.post("/api/pair/start")
    assert r.status_code == 401


def test_pair_flow_claim_gives_a_working_device_token():
    token = _register_and_login()
    r = client.post("/api/pair/start", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    code = r.json()["code"]
    assert len(code) == 6 and code.isdigit()

    r = client.post("/api/pair/claim", json={"code": code, "role": "elder", "device_name": "Pixel"})
    assert r.status_code == 200, r.text
    body = r.json()
    device_token = body["device_token"]
    assert body["role"] == "elder"
    assert device_token

    # Single-use: the same code cannot be claimed again.
    r2 = client.post("/api/pair/claim", json={"code": code, "role": "elder", "device_name": "Pixel"})
    assert r2.status_code == 404

    # The new device token actually authenticates a mobile route.
    r3 = client.get("/api/schedule", headers={"Authorization": f"Bearer {device_token}"})
    assert r3.status_code == 200
    assert "schedule_version" in r3.json()


def test_claiming_a_second_elder_device_revokes_the_first():
    token = _register_and_login()

    code1 = client.post("/api/pair/start", headers={"Authorization": f"Bearer {token}"}).json()["code"]
    device_token_1 = client.post(
        "/api/pair/claim", json={"code": code1, "role": "elder", "device_name": "Phone A"}
    ).json()["device_token"]

    code2 = client.post("/api/pair/start", headers={"Authorization": f"Bearer {token}"}).json()["code"]
    device_token_2 = client.post(
        "/api/pair/claim", json={"code": code2, "role": "elder", "device_name": "Phone B"}
    ).json()["device_token"]

    # Isolate device-token auth from the caregiver's own session cookie (still
    # valid in this client's cookie jar from the logins above).
    client.cookies.clear()

    r1 = client.get("/api/schedule", headers={"Authorization": f"Bearer {device_token_1}"})
    assert r1.status_code == 401

    r2 = client.get("/api/schedule", headers={"Authorization": f"Bearer {device_token_2}"})
    assert r2.status_code == 200


def test_claiming_an_expired_code_is_rejected():
    token = _register_and_login()
    r = client.post("/api/pair/start", headers={"Authorization": f"Bearer {token}"})
    code = r.json()["code"]

    with SessionLocal() as session:
        from app.models import PairingCode

        row = session.query(PairingCode).filter(PairingCode.code == code).first()
        row.expires_at = "2000-01-01T00:00:00+05:30"
        session.commit()

    r2 = client.post("/api/pair/claim", json={"code": code, "role": "family", "device_name": "Old"})
    assert r2.status_code == 410
