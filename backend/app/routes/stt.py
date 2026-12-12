import httpx
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File

from ..auth import get_current_device
from ..config import SARVAM_API_KEY
from ..models import Device
from ..uploads import read_upload_within_limit

router = APIRouter()

SARVAM_URL = "https://api.sarvam.ai/speech-to-text"
# A ~30s clip at a generous bitrate is well under 1MB; this just keeps a
# misbehaving/malicious client from handing the server (and then Sarvam) an
# arbitrarily large body.
MAX_AUDIO_BYTES = 5 * 1024 * 1024


@router.post("/api/stt")
async def speech_to_text(
    audio: UploadFile = File(...),
    device: Device = Depends(get_current_device),
):
    if not SARVAM_API_KEY:
        raise HTTPException(status_code=404, detail="key not set")

    content = await read_upload_within_limit(audio, MAX_AUDIO_BYTES)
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
