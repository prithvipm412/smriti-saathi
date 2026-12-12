from fastapi import APIRouter

from ..config import TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER, SARVAM_API_KEY
from ..fcm import fcm_configured

router = APIRouter()


@router.get("/api/integrations")
def get_integrations():
    sms_configured = bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_FROM_NUMBER)
    sarvam_configured = bool(SARVAM_API_KEY)
    push_configured = fcm_configured()
    return {
        "sms": {
            "configured": sms_configured,
            "label": "SMS: configured via Twilio" if sms_configured else "SMS: key not set — simulated",
        },
        "sarvam": {
            "configured": sarvam_configured,
            "label": "Sarvam: configured" if sarvam_configured else "Sarvam: key not set — using browser voice",
        },
        # Mobile-facing aliases for discoverability (same booleans as above).
        "stt": {
            "configured": sarvam_configured,
            "label": "Speech-to-text: configured" if sarvam_configured else "Speech-to-text: key not set",
        },
        "push": {
            "configured": push_configured,
            "label": "Push: configured via FCM" if push_configured else "Push: not configured — SSE/SMS fallback only",
        },
    }
