import hashlib

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..audio_probe import AudioProbeError, UnsupportedAudio, probe
from ..audit import log
from ..auth import get_current_caregiver, get_current_device_or_caregiver
from ..clock import fmt, virtual_now
from ..db import get_session
from ..models import Caregiver, Device, Elder, Medicine, ReminderVoice
from ..reminder_voices import (
    DURATION_GRACE_S, KINDS, MAX_BYTES, MAX_DURATION_S,
    build_filename, device_elder_id, publish_voice_updated, remove_file,
    slot_for, voice_dict, voice_path, voice_version, write_file,
)
from ..schedule_version import bump_schedule_version
from ..uploads import read_upload_within_limit

router = APIRouter()

# The declared Content-Type is only a first filter (the real type is sniffed
# from the bytes). Browsers label audio-only MediaRecorder output as
# video/webm or video/mp4 surprisingly often, and some multipart clients send
# octet-stream, so those are let through to the sniffer rather than rejected.
_DECLARED_TYPES_OK = {"application/octet-stream", "video/webm", "video/mp4", "video/ogg"}

LIMITS = {
    "max_bytes": MAX_BYTES,
    "max_duration_ms": int(MAX_DURATION_S * 1000),
    "formats": ["webm", "ogg", "m4a", "mp3", "wav"],
}


def _get_elder(session: Session, elder_id: int) -> Elder:
    elder = session.get(Elder, elder_id)
    if elder is None:
        raise HTTPException(status_code=404, detail="elder not found")
    return elder


def _slot(session: Session, kind: str, medicine_id: int | None) -> str:
    if kind not in KINDS:
        raise HTTPException(status_code=404, detail=f"kind must be one of {', '.join(KINDS)}")
    if medicine_id is not None:
        if kind != "medicine":
            raise HTTPException(status_code=422, detail="medicine_id is only allowed for kind=medicine")
        if session.get(Medicine, medicine_id) is None:
            raise HTTPException(status_code=404, detail="medicine not found")
    return slot_for(kind, medicine_id)


@router.get("/api/elders/{elder_id}/reminder-voices")
def list_reminder_voices(
    elder_id: int,
    session: Session = Depends(get_session),
    _caregiver: Caregiver = Depends(get_current_caregiver),
):
    _get_elder(session, elder_id)
    rows = (
        session.query(ReminderVoice)
        .filter(ReminderVoice.elder_id == elder_id)
        .order_by(ReminderVoice.kind, ReminderVoice.medicine_id)
        .all()
    )
    return {"elder_id": elder_id, "limits": LIMITS, "voices": [voice_dict(v) for v in rows]}


@router.put("/api/elders/{elder_id}/reminder-voices/{kind}")
async def put_reminder_voice(
    elder_id: int,
    kind: str,
    request: Request,
    audio: UploadFile = File(...),
    medicine_id: int | None = Query(default=None, ge=1),
    session: Session = Depends(get_session),
    caregiver: Caregiver = Depends(get_current_caregiver),
):
    _get_elder(session, elder_id)
    slot = _slot(session, kind, medicine_id)

    declared = (audio.content_type or "").split(";", 1)[0].strip().lower()
    if declared and not declared.startswith("audio/") and declared not in _DECLARED_TYPES_OK:
        raise HTTPException(status_code=415, detail="upload must be an audio file")

    content = await read_upload_within_limit(audio, MAX_BYTES)
    try:
        info = probe(content)
    except UnsupportedAudio as e:
        raise HTTPException(status_code=415, detail=str(e))
    except AudioProbeError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if info.duration_s > MAX_DURATION_S + DURATION_GRACE_S:
        raise HTTPException(
            status_code=422,
            detail=f"recording is {info.duration_s:.1f} s; the limit is {MAX_DURATION_S:.0f} s",
        )

    sha = hashlib.sha256(content).hexdigest()
    filename = build_filename(slot, sha, info.format)
    write_file(elder_id, filename, content)

    now = fmt(virtual_now(session))
    voice = (
        session.query(ReminderVoice)
        .filter(ReminderVoice.elder_id == elder_id, ReminderVoice.slot == slot)
        .first()
    )
    created = voice is None
    old_filename = None if created else voice.filename
    if created:
        voice = ReminderVoice(elder_id=elder_id, slot=slot, kind=kind, medicine_id=medicine_id, created_at=now)
        session.add(voice)
    voice.filename = filename
    voice.content_type = info.mime
    voice.size_bytes = len(content)
    voice.duration_ms = int(round(info.duration_s * 1000))
    voice.sha256 = sha
    voice.updated_at = now
    try:
        session.commit()
    except IntegrityError:
        # A concurrent first upload for the same slot won the insert.
        session.rollback()
        still_used = session.query(ReminderVoice).filter(
            ReminderVoice.elder_id == elder_id, ReminderVoice.filename == filename
        ).first()
        if still_used is None:
            remove_file(elder_id, filename)
        raise HTTPException(status_code=409, detail="another upload for this reminder is in progress; retry")

    if old_filename and old_filename != filename:
        remove_file(elder_id, old_filename)

    action = "created" if created else "replaced"
    log(session, actor="caregiver", action=f"reminder_voice.{action}", details={
        "caregiver_id": caregiver.id,
        "paired_device_id": getattr(request.state, "paired_device_id", None),
        "elder_id": elder_id, "kind": kind, "medicine_id": medicine_id,
        "voice_version": voice_version(voice), "duration_ms": voice.duration_ms,
    })
    # The phone keys its local alarms (whose sound may be this clip) off
    # schedule_version, so a voice change is a schedule change too.
    bump_schedule_version(session)
    publish_voice_updated(elder_id=elder_id, kind=kind, medicine_id=medicine_id, action=action, voice=voice)
    return JSONResponse(voice_dict(voice), status_code=201 if created else 200)


@router.delete("/api/elders/{elder_id}/reminder-voices/{kind}")
def delete_reminder_voice(
    elder_id: int,
    kind: str,
    request: Request,
    medicine_id: int | None = Query(default=None, ge=1),
    session: Session = Depends(get_session),
    caregiver: Caregiver = Depends(get_current_caregiver),
):
    _get_elder(session, elder_id)
    if kind not in KINDS:
        raise HTTPException(status_code=404, detail=f"kind must be one of {', '.join(KINDS)}")
    if medicine_id is not None and kind != "medicine":
        raise HTTPException(status_code=422, detail="medicine_id is only allowed for kind=medicine")
    # No medicine-exists check: a recording for a since-deleted medicine
    # must still be deletable.
    slot = slot_for(kind, medicine_id)
    voice = (
        session.query(ReminderVoice)
        .filter(ReminderVoice.elder_id == elder_id, ReminderVoice.slot == slot)
        .first()
    )
    if voice is None:
        raise HTTPException(status_code=404, detail="no recording for this reminder")
    filename = voice.filename
    session.delete(voice)
    session.commit()
    remove_file(elder_id, filename)

    log(session, actor="caregiver", action="reminder_voice.deleted", details={
        "caregiver_id": caregiver.id,
        "paired_device_id": getattr(request.state, "paired_device_id", None),
        "elder_id": elder_id, "kind": kind, "medicine_id": medicine_id,
    })
    bump_schedule_version(session)
    publish_voice_updated(elder_id=elder_id, kind=kind, medicine_id=medicine_id, action="deleted", voice=None)
    return {"ok": True}


@router.get("/api/reminder-voices/{voice_id}/audio")
def get_reminder_voice_audio(
    voice_id: int,
    request: Request,
    session: Session = Depends(get_session),
    requester=Depends(get_current_device_or_caregiver),
):
    voice = session.get(ReminderVoice, voice_id)
    # A device only ever sees its own elder's recordings; anything else is
    # a 404 (not 403) so IDs of other elders' recordings aren't confirmed.
    if voice is None or (isinstance(requester, Device) and device_elder_id(session, requester) != voice.elder_id):
        raise HTTPException(status_code=404, detail="recording not found")
    try:
        path = voice_path(voice.elder_id, voice.filename)
    except ValueError:
        raise HTTPException(status_code=404, detail="recording not found")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="recording not found")

    etag = f'"{voice.sha256}"'
    headers = {
        "ETag": etag,
        # The phone caches by voice_version itself; make HTTP caches revalidate.
        "Cache-Control": "private, no-cache",
        "X-Content-Type-Options": "nosniff",
    }
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return FileResponse(path, media_type=voice.content_type, headers=headers)
