import httpx
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File

from ..auth import get_current_device
from ..config import SARVAM_API_KEY
from ..models import Device

router = APIRouter()

SARVAM_URL = "https://api.sarvam.ai/speech-to-text"


@router.post("/api/stt")
async def speech_to_text(
    audio: UploadFile = File(...),
    device: Device = Depends(get_current_device),
):
    if not SARVAM_API_KEY:
        raise HTTPException(status_code=404, detail="key not set")

    content = await audio.read()
    try:
        resp = httpx.post(
            SARVAM_URL,
            headers={"api-subscription-key": SARVAM_API_KEY},
            files={"file": (audio.filename or "audio.webm", content, audio.content_type or "application/octet-stream")},
            data={"model": "saaras:v4", "mode": "transcribe"},
            timeout=20,
        )
        resp.raise_for_status()
        body = resp.json()
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="speech-to-text upstream error")

    transcript = body.get("transcript", "") or ""
    confidence = body.get("language_probability")
    confidence = confidence if isinstance(confidence, (int, float)) else 1.0
    return {"alternatives": [{"text": transcript, "confidence": confidence}]}
