import os
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def _run(script: str, app_mode: str) -> subprocess.CompletedProcess:
    tmp = tempfile.mkdtemp(prefix="smriti-home-")
    env = dict(os.environ)
    env["DATA_DIR"] = tmp
    env["APP_MODE"] = app_mode
    full_script = f"import sys\nsys.path.insert(0, {str(BACKEND_ROOT)!r})\n{script}"
    return subprocess.run(
        [sys.executable, "-c", full_script], capture_output=True, text=True, env=env, timeout=30
    )


def test_home_mode_has_no_demo_routes_but_has_setup():
    result = _run(
        """
from app.main import app
paths = {r.path for r in app.routes if hasattr(r, "path")}
demo_paths = [p for p in paths if p.startswith("/api/demo")]
print("DEMO_PATHS=" + str(len(demo_paths)))
print("HAS_SETUP=" + str("/api/setup" in paths))
""",
        app_mode="home",
    )
    assert result.returncode == 0, result.stderr
    assert "DEMO_PATHS=0" in result.stdout
    assert "HAS_SETUP=True" in result.stdout


def test_demo_mode_has_demo_routes_and_no_setup():
    result = _run(
        """
from app.main import app
paths = {r.path for r in app.routes if hasattr(r, "path")}
demo_paths = [p for p in paths if p.startswith("/api/demo")]
print("DEMO_PATHS=" + str(len(demo_paths)))
print("HAS_SETUP=" + str("/api/setup" in paths))
""",
        app_mode="demo",
    )
    assert result.returncode == 0, result.stderr
    assert "DEMO_PATHS=0" not in result.stdout
    assert "HAS_SETUP=False" in result.stdout


def test_home_mode_starts_with_no_seed_data():
    result = _run(
        """
from app.main import app
from app.db import SessionLocal
from app.models import Elder, Caregiver, Device
with SessionLocal() as session:
    print("ELDER=" + str(session.query(Elder).count()))
    print("CAREGIVER=" + str(session.query(Caregiver).count()))
    print("DEVICE=" + str(session.query(Device).count()))
""",
        app_mode="home",
    )
    assert result.returncode == 0, result.stderr
    assert "ELDER=0" in result.stdout
    assert "CAREGIVER=0" in result.stdout
    assert "DEVICE=0" in result.stdout


def test_home_mode_setup_wizard_is_retry_safe_until_a_device_pairs():
    result = _run(
        """
from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)

r = client.post("/api/auth/register", json={"email": "a@b.com", "password": "password123", "name": "A"})
assert r.status_code == 200, r.text
token = client.post("/api/auth/login", json={"email": "a@b.com", "password": "password123"}).json()["token"]
headers = {"Authorization": f"Bearer {token}"}

body = {
    "elder": {"name": "Shanti Sharma", "address_term": "Mummy", "language": "hi-IN"},
    "medicines": [{"name": "BP ki dawai", "times": ["09:00"]}],
    "checkin_times": {"morning": "09:30", "evening": "19:00"},
    "quiet_hours": {"start": "22:30", "end": "06:30"},
    "contacts": [{"name": "Rohan", "relation": "beta", "phone": "+911234", "role": "primary"}],
    "consent": {"given": True, "method": "button"},
}
r = client.post("/api/setup", json=body, headers=headers)
print("SETUP_STATUS=" + str(r.status_code))

# A retry before any device is paired must succeed again, replacing the
# draft rather than duplicating it.
r2 = client.post("/api/setup", json=body, headers=headers)
print("RETRY_SETUP_STATUS=" + str(r2.status_code))

meds = client.get("/api/medicines").json()
print("MEDICINE_COUNT=" + str(len(meds)))

r3 = client.get("/api/elder")
print("ELDER_NAME=" + r3.json()["name"])

# Once a device has paired, setup locks to avoid wiping a live household.
code = client.post("/api/pair/start", headers=headers).json()["code"]
client.post("/api/pair/claim", json={"code": code, "role": "elder", "device_name": "Pixel"})
r4 = client.post("/api/setup", json=body, headers=headers)
print("AFTER_PAIR_SETUP_STATUS=" + str(r4.status_code))
""",
        app_mode="home",
    )
    assert result.returncode == 0, result.stderr
    assert "SETUP_STATUS=200" in result.stdout
    assert "RETRY_SETUP_STATUS=200" in result.stdout
    assert "MEDICINE_COUNT=1" in result.stdout
    assert "ELDER_NAME=Shanti Sharma" in result.stdout
    assert "AFTER_PAIR_SETUP_STATUS=409" in result.stdout


def test_summary_requires_auth_in_home_mode():
    result = _run(
        """
from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)
r = client.get("/api/summary/today")
print("STATUS=" + str(r.status_code))
""",
        app_mode="home",
    )
    assert result.returncode == 0, result.stderr
    assert "STATUS=401" in result.stdout
