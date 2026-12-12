from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..auth import get_current_caregiver_in_home_mode
from ..db import get_session
from ..clock import fmt, virtual_now
from ..config import MESSAGES_DIR
from ..models import VoiceMessage
from ..audit import log
from ..events import bus
from ..uploads import AUDIO_EXTENSIONS, read_upload_within_limit, safe_extension

router = APIRouter()


def _message_dict(m: VoiceMessage) -> dict:
    return {
        "id": m.id, "from_name": m.from_name, "created_at": m.created_at,
        "duration_s": m.duration_s, "played": m.played, "audio_url": f"/api/messages/{m.id}/audio",
    }


@router.get("/api/messages")
def list_messages(session: Session = Depends(get_session)):
    rows = session.query(VoiceMessage).order_by(VoiceMessage.created_at.desc()).all()
    return [_message_dict(m) for m in rows]


@router.get("/api/messages/unplayed")
def list_unplayed(session: Session = Depends(get_session)):
    rows = (
        session.query(VoiceMessage)
        .filter(VoiceMessage.played == False)  # noqa: E712
        .order_by(VoiceMessage.created_at.asc())
        .all()
    )
    return [_message_dict(m) for m in rows]


@router.post("/api/messages")
async def create_message(
    file: UploadFile = File(...),
    from_name: str = Form(...),
    duration_s: int = Form(default=0),
    session: Session = Depends(get_session),
    _caregiver=Depends(get_current_caregiver_in_home_mode),
):
    from_name = from_name.strip()[:200]
    if not from_name:
        raise HTTPException(status_code=400, detail="from_name is required")
    duration_s = max(0, min(duration_s, 300))

    now = fmt(virtual_now(session))
    suffix = safe_extension(file.filename, AUDIO_EXTENSIONS, "webm")
    content = await read_upload_within_limit(file)
    message = VoiceMessage(from_name=from_name, created_at=now, duration_s=duration_s, played=False, audio_path="")
    session.add(message)
    session.commit()

    path = MESSAGES_DIR / f"message_{message.id}.{suffix}"
    path.write_bytes(content)
    message.audio_path = str(path)
    session.commit()

    log(session, actor="caregiver", action="message.create", details={"id": message.id, "from_name": from_name})
    bus.publish(["elder"], "message", {"id": message.id})

    return _message_dict(message)


@router.get("/api/messages/{message_id}/audio")
def get_message_audio(message_id: int, session: Session = Depends(get_session)):
    message = session.get(VoiceMessage, message_id)
    if message is None or not message.audio_path:
        raise HTTPException(status_code=404, detail="Message not found")
    return FileResponse(message.audio_path)


@router.post("/api/messages/{message_id}/played")
def mark_played(message_id: int, session: Session = Depends(get_session)):
    message = session.get(VoiceMessage, message_id)
    if message is None:
        raise HTTPException(status_code=404, detail="Message not found")
    message.played = True
    session.commit()
    log(session, actor="elder", action="message.played", details={"id": message.id})
    return _message_dict(message)
