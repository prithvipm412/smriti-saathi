import os
from datetime import timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DATA_DIR = Path(os.environ.get("DATA_DIR", str(Path(__file__).resolve().parent.parent / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)

MESSAGES_DIR = DATA_DIR / "messages"
MESSAGES_DIR.mkdir(parents=True, exist_ok=True)

PHOTOS_DIR = DATA_DIR / "photos"
PHOTOS_DIR.mkdir(parents=True, exist_ok=True)

REMINDER_VOICES_DIR = DATA_DIR / "reminder_voices"
REMINDER_VOICES_DIR.mkdir(parents=True, exist_ok=True)

BACKUPS_DIR = DATA_DIR / "backups"
BACKUPS_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "smriti.db"

# APP_MODE: "demo" (hackathon default — virtual clock, seed data, demo endpoints) or
# "home" (real households — real time only, no seed, first-run setup wizard, no
# demo endpoints).
APP_MODE = os.environ.get("APP_MODE", "demo")

HOUSEHOLD_TZ_NAME = os.environ.get("HOUSEHOLD_TZ", "Asia/Kolkata")
try:
    HOUSEHOLD_TZ = ZoneInfo(HOUSEHOLD_TZ_NAME)
except Exception:
    HOUSEHOLD_TZ = timezone(timedelta(hours=5, minutes=30))

# Kept for existing imports; now follows HOUSEHOLD_TZ rather than a fixed offset.
IST = HOUSEHOLD_TZ

TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM_NUMBER = os.environ.get("TWILIO_FROM_NUMBER", "")
SARVAM_API_KEY = os.environ.get("SARVAM_API_KEY", "")
FCM_SERVICE_ACCOUNT_PATH = os.environ.get("FCM_SERVICE_ACCOUNT_PATH", "")

DEVICE_TOKEN_PREFIX = "dt_"
CAREGIVER_TOKEN_PREFIX = "bt_"

FRONTEND_DIST_CANDIDATES = [
    Path("/app/frontend_dist"),
    Path(__file__).resolve().parent.parent.parent / "frontend" / "dist",
]
