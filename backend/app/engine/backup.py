import asyncio
import sqlite3
from datetime import date

from ..config import BACKUPS_DIR, DB_PATH
from ..logging_setup import get_logger

CHECK_INTERVAL_SECONDS = 3600
KEEP_DAYS = 14

_logger = get_logger("smriti.engine.backup")


def backup_once() -> None:
    dest = BACKUPS_DIR / f"smriti-{date.today().isoformat()}.db"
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
    _prune_old_backups()


def _prune_old_backups() -> None:
    backups = sorted(BACKUPS_DIR.glob("smriti-*.db"))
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
