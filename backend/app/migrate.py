from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def run_migrations() -> None:
    """Bring the sqlite DB at config.DB_PATH up to the latest Alembic revision.

    Safe to call on every startup: a DB already at head is a no-op, and a
    brand-new empty DB file gets the full schema applied.
    """
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    command.upgrade(cfg, "head")
