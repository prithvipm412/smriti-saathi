import asyncio
import os
import sqlite3
import tarfile
from datetime import date

from ..config import BACKUPS_DIR, DB_PATH, REMINDER_VOICES_DIR
from ..logging_setup import get_logger

CHECK_INTERVAL_SECONDS = 3600
KEEP_DAYS = 14

_logger = get_logger("smriti.engine.backup")


def backup_once() -> None:
    """Daily, idempotent per day: a consistent SQLite copy plus a tarball of
    the family-recorded reminder voices (the DB rows only hold their
    metadata, so restoring the DB alone would leave every voice_url 404ing).
    Each half is written independently, so a server upgraded mid-day still
    gets today's voice archive even though today's DB copy already exists."""
    today = date.today().isoformat()
    _backup_db(BACKUPS_DIR / f"smriti-{today}.db")
    _backup_reminder_voices(BACKUPS_DIR / f"reminder-voices-{today}.tar.gz")
    _prune_old_backups()


def _backup_db(dest) -> None:
    if dest.exists():
        return
    src_conn = sqlite3.connect(str(DB_PATH))
    dest_conn = sqlite3.connect(str(dest))
    try:
        src_conn.backup(dest_conn)
    finally:
        src_conn.close()
        dest_conn.close()
    _logger.info("backed up database to %s", dest)


def _backup_reminder_voices(dest) -> None:
    if dest.exists():
        return
    tmp = dest.with_name(f".{dest.name}.tmp")
    with tarfile.open(tmp, "w:gz") as tar:
        if REMINDER_VOICES_DIR.exists():
            for path in sorted(REMINDER_VOICES_DIR.rglob("*")):
                # Skip in-flight temp files from an upload happening right now.
                if path.is_file() and not path.name.startswith("."):
                    tar.add(path, arcname=str(path.relative_to(REMINDER_VOICES_DIR.parent)))
    os.replace(tmp, dest)
    _logger.info("backed up reminder voices to %s", dest)


def _prune_old_backups() -> None:
    for pattern in ("smriti-*.db", "reminder-voices-*.tar.gz"):
        backups = sorted(BACKUPS_DIR.glob(pattern))
        excess = len(backups) - KEEP_DAYS
        for old in backups[: max(excess, 0)]:
            old.unlink(missing_ok=True)


async def run_backup_loop() -> None:
    while True:
        try:
            backup_once()
        except Exception:
            _logger.exception("daily backup failed")
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)
