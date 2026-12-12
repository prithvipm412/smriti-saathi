"""Family-recorded reminder voices: storage, lookup and cleanup helpers shared
by the upload routes, /api/schedule, medicine deletion and elder deletion.

Files live at DATA_DIR/reminder_voices/elder_<elder_id>/<slot>-<sha16>.<ext>.
Every path component is built from validated integers, a fixed slot enum and
an extension chosen by sniffing the bytes — never from anything the client
sent — and is re-checked to resolve inside REMINDER_VOICES_DIR.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.orm import Session

from .config import REMINDER_VOICES_DIR
from .events import bus
from .models import Device, Elder, ReminderVoice

KINDS = ("medicine", "checkin_morning", "checkin_evening")

MAX_BYTES = 1024 * 1024  # 1 MiB
MAX_DURATION_S = 15.0
# MediaRecorder stops a beat after the UI's 15 s cut-off and lossy encoders
# pad the last frame (an ffmpeg 3 s mp3 measures 3.056 s), so a recording
# the app capped at exactly 15 s must not be rejected for a few ms of slack.
DURATION_GRACE_S = 0.5

# Roles that get the voice_updated SSE event. "caregiver" is included with
# "family" for the same reason as every other caregiver-facing event (see
# tests/test_family_stream_parity.py).
VOICE_EVENT_ROLES = ["elder", "caregiver", "family"]


def slot_for(kind: str, medicine_id: int | None) -> str:
    if kind == "medicine" and medicine_id is not None:
        return f"medicine:{int(medicine_id)}"
    return kind


def _elder_dir(elder_id: int) -> Path:
    return REMINDER_VOICES_DIR / f"elder_{int(elder_id)}"


def voice_path(elder_id: int, filename: str) -> Path:
    """Absolute path for a stored voice, refusing anything that would land
    outside REMINDER_VOICES_DIR (defence in depth: filenames are generated
    server-side, but a tampered DB row must still not become a read/unlink
    primitive)."""
    path = (_elder_dir(elder_id) / filename).resolve()
    root = REMINDER_VOICES_DIR.resolve()
    if path.parent != _elder_dir(elder_id).resolve() or not path.is_relative_to(root):
        raise ValueError("reminder voice path escapes its directory")
    return path


def build_filename(slot: str, sha256: str, ext: str) -> str:
    return f"{slot.replace(':', '-')}-{sha256[:16]}.{ext}"


def write_file(elder_id: int, filename: str, content: bytes) -> Path:
    path = voice_path(elder_id, filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(content)
    os.replace(tmp, path)  # atomic: a reader never sees a half-written clip
    return path


def remove_file(elder_id: int, filename: str) -> None:
    try:
        voice_path(elder_id, filename).unlink(missing_ok=True)
    except ValueError:
        pass


def voice_version(v: ReminderVoice) -> str:
    return v.sha256[:16]


def voice_url(v: ReminderVoice) -> str:
    return f"/api/reminder-voices/{v.id}/audio?v={voice_version(v)}"


def voice_dict(v: ReminderVoice) -> dict:
    return {
        "id": v.id,
        "elder_id": v.elder_id,
        "kind": v.kind,
        "medicine_id": v.medicine_id,
        "content_type": v.content_type,
        "size_bytes": v.size_bytes,
        "duration_ms": v.duration_ms,
        "voice_url": voice_url(v),
        "voice_version": voice_version(v),
        "created_at": v.created_at,
        "updated_at": v.updated_at,
    }


def publish_voice_updated(
    *, elder_id: int, kind: str, medicine_id: int | None, action: str, voice: ReminderVoice | None
) -> None:
    bus.publish(VOICE_EVENT_ROLES, "voice_updated", {
        "elder_id": elder_id,
        "kind": kind,
        "medicine_id": medicine_id,
        "action": action,  # created | replaced | deleted
        "voice_url": voice_url(voice) if voice else None,
        "voice_version": voice_version(voice) if voice else None,
    })


def household_elder_id(session: Session) -> int | None:
    elder = session.query(Elder).order_by(Elder.id).first()
    return elder.id if elder else None


def device_elder_id(session: Session, device: Device) -> int | None:
    return device.elder_id if device.elder_id is not None else household_elder_id(session)


def voices_by_slot(session: Session, elder_id: int | None) -> dict[str, ReminderVoice]:
    if elder_id is None:
        return {}
    rows = session.query(ReminderVoice).filter(ReminderVoice.elder_id == elder_id).all()
    return {v.slot: v for v in rows}


def resolve_for_dose(voices: dict[str, ReminderVoice], medicine_id: int) -> ReminderVoice | None:
    """Per-medicine recording if there is one, else the generic medicine one."""
    return voices.get(slot_for("medicine", medicine_id)) or voices.get("medicine")


def resolve_for_checkin(voices: dict[str, ReminderVoice], slot: str) -> ReminderVoice | None:
    return voices.get(f"checkin_{slot}")


def delete_medicine_voices(session: Session, medicine_ids: list[int] | None = None) -> list[ReminderVoice]:
    """Deletes per-medicine recordings for the given medicines (all of them
    when None). The caller commits; files are removed after a successful
    commit via the after_commit hook below. Returns the deleted rows."""
    q = session.query(ReminderVoice).filter(ReminderVoice.kind == "medicine", ReminderVoice.medicine_id.isnot(None))
    if medicine_ids is not None:
        q = q.filter(ReminderVoice.medicine_id.in_(medicine_ids))
    rows = q.all()
    for v in rows:
        _queue_file_removal(session, v.elder_id, v.filename)
        session.delete(v)
    return rows


def wipe_all_files() -> None:
    """Removes every stored recording (used by the demo reseed, which bulk
    deletes every table including elder and reminder_voices)."""
    if REMINDER_VOICES_DIR.exists():
        for child in REMINDER_VOICES_DIR.iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)


# --- Elder deletion cascades to its recordings ------------------------------
# Any ORM delete of an Elder removes its reminder_voices rows in the same
# transaction and its files once that transaction commits (not before: a
# rolled-back delete must not leave rows pointing at missing files).

_PENDING_KEY = "reminder_voice_files_to_remove"
_PENDING_DIRS_KEY = "reminder_voice_dirs_to_remove"


def _queue_file_removal(session: Session, elder_id: int, filename: str) -> None:
    session.info.setdefault(_PENDING_KEY, []).append((elder_id, filename))


@event.listens_for(Elder, "before_delete")
def _cascade_elder_voices(mapper, connection, target: Elder) -> None:
    connection.execute(ReminderVoice.__table__.delete().where(ReminderVoice.elder_id == target.id))
    session = Session.object_session(target)
    if session is not None:
        session.info.setdefault(_PENDING_DIRS_KEY, []).append(target.id)


@event.listens_for(Session, "after_commit")
def _remove_files_after_commit(session: Session) -> None:
    for elder_id, filename in session.info.pop(_PENDING_KEY, []):
        remove_file(elder_id, filename)
    for elder_id in session.info.pop(_PENDING_DIRS_KEY, []):
        shutil.rmtree(_elder_dir(elder_id), ignore_errors=True)


@event.listens_for(Session, "after_rollback")
def _forget_pending_on_rollback(session: Session) -> None:
    session.info.pop(_PENDING_KEY, None)
    session.info.pop(_PENDING_DIRS_KEY, None)
