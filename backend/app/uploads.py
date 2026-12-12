from fastapi import HTTPException, UploadFile

# Generous but bounded: a 30s voice message/STT clip or a photo should never
# need anywhere near this much.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "svg", "webp"}
AUDIO_EXTENSIONS = {"webm", "ogg", "m4a", "mp3", "wav", "aac", "mp4"}


def safe_extension(filename: str | None, allowed: set[str], default: str) -> str:
    """A filename-derived suffix is attacker-controlled (multipart clients can
    send anything). Never use it as-is: it's later interpolated straight into
    a path (`MESSAGES_DIR / f"message_{id}.{suffix}"`), so an extension like
    `"png/../../../etc/cron.d/x"` is a path-traversal write primitive, not
    just a cosmetic issue. Only a whitelisted, single-component extension is
    ever returned."""
    if filename and "." in filename:
        candidate = filename.rsplit(".", 1)[-1].lower().strip()
        if candidate in allowed:
            return candidate
    return default


async def read_upload_within_limit(file: UploadFile, max_bytes: int = MAX_UPLOAD_BYTES) -> bytes:
    """Reads an UploadFile in chunks, rejecting it (413) before buffering the
    whole thing in memory if it exceeds max_bytes — an unbounded `await
    file.read()` lets any caller hand the server an arbitrarily large body."""
    chunks = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=413, detail="file too large")
        chunks.append(chunk)
    return b"".join(chunks)
