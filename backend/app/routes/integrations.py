from fastapi import APIRouter

from ..config import TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER, SARVAM_API_KEY

router = APIRouter()


@router.get("/api/integrations")
def get_integrations():
    sms_configured = bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_FROM_NUMBER)
    sarvam_configured = bool(SARVAM_API_KEY)
    return {
        "sms": {
            "configured": sms_configured,
            "label": "SMS: configured via Twilio" if sms_configured else "SMS: key not set — simulated",
        },
        "sarvam": {
            "configured": sarvam_configured,
            "label": "Sarvam: configured" if sarvam_configured else "Sarvam: key not set — using browser voice",
        },
    }
