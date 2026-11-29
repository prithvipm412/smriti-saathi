import os
from datetime import timezone, timedelta
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", str(Path(__file__).resolve().parent.parent / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)

MESSAGES_DIR = DATA_DIR / "messages"
MESSAGES_DIR.mkdir(parents=True, exist_ok=True)

PHOTOS_DIR = DATA_DIR / "photos"
PHOTOS_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "smriti.db"

IST = timezone(timedelta(hours=5, minutes=30))

TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM_NUMBER = os.environ.get("TWILIO_FROM_NUMBER", "")
SARVAM_API_KEY = os.environ.get("SARVAM_API_KEY", "")

FRONTEND_DIST_CANDIDATES = [
    Path("/app/frontend_dist"),
    Path(__file__).resolve().parent.parent.parent / "frontend" / "dist",
]
