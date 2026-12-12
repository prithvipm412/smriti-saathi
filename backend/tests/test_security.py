import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.auth import _pair_claim_attempts
from app.main import app
from app.config import MESSAGES_DIR, PHOTOS_DIR
from app.db import SessionLocal
from app.models import FamilyMember
from app.seed import DEMO_CAREGIVER_EMAIL, DEMO_CAREGIVER_PASSWORD, seed

client = TestClient(app)
BACKEND_ROOT = Path(__file__).resolve().parent.parent


def _caregiver_headers():
    with SessionLocal() as session:
        seed(session)
    client.post(
        "/api/auth/register",
        json={"email": "soak-sec@example.com", "password": "password123", "name": "Sec"},
    )
    # register is single-use globally; if it 409s, fall back to the seeded demo account.
    for email, password in (("soak-sec@example.com", "password123"), (DEMO_CAREGIVER_EMAIL, DEMO_CAREGIVER_PASSWORD)):
        r = client.post("/api/auth/login", json={"email": email, "password": password})
        if r.status_code == 200:
            return {"Authorization": f"Bearer {r.json()['token']}"}
    raise AssertionError("could not obtain a caregiver token")


def _run_home(script: str) -> subprocess.CompletedProcess:
    tmp = tempfile.mkdtemp(prefix="smriti-sec-")
    env = dict(os.environ)
    env["DATA_DIR"] = tmp
    env["APP_MODE"] = "home"
    full_script = f"import sys\nsys.path.insert(0, {str(BACKEND_ROOT)!r})\n{script}"
    return subprocess.run([sys.executable, "-c", full_script], capture_output=True, text=True, env=env, timeout=30)


# --- Pairing: single-use, expiring, rate-limited ---------------------------


def test_pair_claim_is_rate_limited_against_brute_force():
    _pair_claim_attempts.clear()
    for _ in range(10):
        r = client.post("/api/pair/claim", json={"code": "000000", "role": "family", "device_name": "x"})
        assert r.status_code == 404  # wrong code, but not yet rate-limited
    r = client.post("/api/pair/claim", json={"code": "000000", "role": "family", "device_name": "x"})
    assert r.status_code == 429
    _pair_claim_attempts.clear()


def test_pair_claim_rejects_malformed_codes():
    r = client.post("/api/pair/claim", json={"code": "abc", "role": "family", "device_name": "x"})
    assert r.status_code == 422
    r = client.post("/api/pair/claim", json={"code": "12", "role": "family", "device_name": "x"})
    assert r.status_code == 422


# --- Home-mode caregiver auth on pure caregiver mutation endpoints ---------


def test_medicines_settings_contacts_mutations_require_caregiver_in_home_mode():
    result = _run_home(
        """
from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)
r1 = client.post("/api/medicines", json={"name": "x", "times": ["09:00"]})
print("MED_STATUS=" + str(r1.status_code))
r2 = client.put("/api/settings", json={
    "checkin_times": {"morning": "09:30", "evening": "19:00"},
    "quiet_hours": {"start": "22:30", "end": "06:30"},
    "sensitivity": "normal", "address_term": "Mummy", "language": "hi-IN",
})
print("SETTINGS_STATUS=" + str(r2.status_code))
r3 = client.put("/api/contacts", json=[{"name": "A", "relation": "beta", "phone": "+911234567", "role": "primary"}])
print("CONTACTS_STATUS=" + str(r3.status_code))
"""
    )
    assert result.returncode == 0, result.stderr
    assert "MED_STATUS=401" in result.stdout
    assert "SETTINGS_STATUS=401" in result.stdout
    assert "CONTACTS_STATUS=401" in result.stdout


def test_medicines_mutation_allowed_with_caregiver_auth_in_demo_mode():
    headers = _caregiver_headers()
    r = client.post("/api/medicines", json={"name": "Vitamin D", "times": ["08:00"]}, headers=headers)
    assert r.status_code == 200


# --- Input validation -------------------------------------------------------


def test_medicine_rejects_malformed_time():
    r = client.post("/api/medicines", json={"name": "x", "times": ["25:99"]})
    assert r.status_code == 422


def test_settings_rejects_bad_sensitivity_and_time():
    r = client.put("/api/settings", json={
        "checkin_times": {"morning": "notatime", "evening": "19:00"},
        "quiet_hours": {"start": "22:30", "end": "06:30"},
        "sensitivity": "extreme", "address_term": "Mummy", "language": "hi-IN",
    })
    assert r.status_code == 422


def test_contact_rejects_bad_phone_and_role():
    r = client.put("/api/contacts", json=[{"name": "A", "relation": "beta", "phone": "not-a-phone!!", "role": "primary"}])
    assert r.status_code == 422
    r = client.put("/api/contacts", json=[{"name": "A", "relation": "beta", "phone": "+91 90000 00001", "role": "owner"}])
    assert r.status_code == 422


# --- File uploads: size limit, extension whitelist / path traversal -------


def test_message_upload_rejects_oversized_file():
    big = b"0" * (11 * 1024 * 1024)
    r = client.post(
        "/api/messages",
        data={"from_name": "Rohan", "duration_s": "5"},
        files={"file": ("clip.webm", io.BytesIO(big), "audio/webm")},
    )
    assert r.status_code == 413


def test_message_upload_with_path_traversal_filename_cannot_escape_messages_dir():
    r = client.post(
        "/api/messages",
        data={"from_name": "Rohan", "duration_s": "5"},
        files={"file": ("clip.webm/../../../../tmp/evil", io.BytesIO(b"x"), "audio/webm")},
    )
    assert r.status_code == 200
    body = r.json()
    with SessionLocal() as session:
        from app.models import VoiceMessage

        msg = session.get(VoiceMessage, body["id"])
        written_path = Path(msg.audio_path).resolve()
    assert written_path.is_relative_to(Path(MESSAGES_DIR).resolve()), (
        f"upload escaped MESSAGES_DIR: {written_path}"
    )
    assert not Path("/tmp/evil").exists() or Path("/tmp/evil").stat().st_size != 1


def test_family_photo_upload_with_path_traversal_filename_cannot_escape_photos_dir():
    with SessionLocal() as session:
        seed(session)
        member = session.query(FamilyMember).first()
        member_id = member.id

    headers = _caregiver_headers()
    r = client.post(
        f"/api/family/{member_id}/photo",
        files={"file": ("x.png/../../../../tmp/evil2", io.BytesIO(b"y"), "image/png")},
        headers=headers,
    )
    assert r.status_code == 200
    with SessionLocal() as session:
        member = session.get(FamilyMember, member_id)
        written_path = Path(member.photo_path).resolve()
    assert written_path.is_relative_to(Path(PHOTOS_DIR).resolve())
