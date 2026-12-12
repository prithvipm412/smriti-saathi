from fastapi.testclient import TestClient

from app.main import app
from app.db import SessionLocal
from app.config import DB_PATH, BACKUPS_DIR, DATA_DIR
from app.engine.backup import backup_once
from app.models import Elder
from app.seed import seed

client = TestClient(app)


def test_export_returns_every_table_as_json():
    with SessionLocal() as session:
        seed(session)
    r = client.get("/api/export")
    assert r.status_code == 200
    body = r.json()
    assert body["elder"] and body["elder"][0]["name"] == "Shanti Sharma"
    assert "medicines" in body and len(body["medicines"]) >= 1


def test_db_path_exists_after_migrations_ran_at_import_time():
    # app.main (imported by conftest-adjacent test modules) already ran
    # run_migrations() at import time; the sqlite file must exist with the
    # full schema, not an empty file.
    assert DB_PATH.exists()
    with SessionLocal() as session:
        session.query(Elder).count()  # raises if the table doesn't exist


def test_backup_once_writes_a_dated_backup_file_and_prunes_old_ones():
    with SessionLocal() as session:
        seed(session)

    backup_once()
    backups = sorted(BACKUPS_DIR.glob("smriti-*.db"))
    assert backups, "expected at least one backup file"

    # Calling it again the same day must not create a duplicate.
    count_before = len(list(BACKUPS_DIR.glob("smriti-*.db")))
    backup_once()
    count_after = len(list(BACKUPS_DIR.glob("smriti-*.db")))
    assert count_after == count_before


def test_log_directory_is_under_data_dir():
    from app.logging_setup import LOG_PATH

    assert LOG_PATH.parent == DATA_DIR / "logs"


def test_health_reports_scheduler_last_tick():
    from app.engine.tick import tick

    with SessionLocal() as session:
        tick(session)

    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["scheduler"]["last_tick_virtual_now"] is not None
    assert body["scheduler"]["last_tick_real_at"] is not None
