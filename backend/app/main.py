import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from .db import SessionLocal
from .config import FRONTEND_DIST_CANDIDATES, APP_MODE
from .events import bus
from .logging_setup import setup_logging, get_logger
from .migrate import run_migrations
from .seed import seed_if_empty

setup_logging()
_logger = get_logger("smriti.main")
from .routes import (
    health, elder, medicines, settings as settings_routes, contacts, family, today,
    interpret, stream, answers, distress, demo, alerts, audit as audit_routes,
    system_health, integrations, outbox, insights, games, messages, report,
    auth_routes, pair, schedule, push, stt, summary, setup, export, reminder_voices,
)
from .engine.loop import run_forever
from .engine.backup import run_backup_loop

run_migrations()
_logger.info("migrations applied, app_mode=%s", APP_MODE)

if APP_MODE == "demo":
    with SessionLocal() as _session:
        seed_if_empty(_session)


@asynccontextmanager
async def lifespan(app: FastAPI):
    bus.set_loop(asyncio.get_event_loop())
    task = asyncio.create_task(run_forever())
    backup_task = asyncio.create_task(run_backup_loop())
    try:
        yield
    finally:
        task.cancel()
        backup_task.cancel()


app = FastAPI(title="Smriti Saathi", lifespan=lifespan)

ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "https://localhost",
    "capacitor://localhost",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    # "*" already covers the custom X-Device-Token header a paired
    # caregiver/family phone sends alongside its caregiver bearer/cookie
    # (see auth.get_current_caregiver) — Access-Control-Allow-Headers: *
    # is permitted together with credentials per the Fetch spec, unlike
    # Allow-Origin/Allow-Methods.
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(elder.router)
app.include_router(medicines.router)
app.include_router(settings_routes.router)
app.include_router(contacts.router)
app.include_router(family.router)
app.include_router(today.router)
app.include_router(interpret.router)
app.include_router(stream.router)
app.include_router(answers.router)
app.include_router(distress.router)
app.include_router(alerts.router)
app.include_router(audit_routes.router)
app.include_router(system_health.router)
app.include_router(integrations.router)
app.include_router(outbox.router)
app.include_router(insights.router)
app.include_router(games.router)
app.include_router(messages.router)
app.include_router(report.router)
app.include_router(auth_routes.router)
app.include_router(pair.router)
app.include_router(schedule.router)
app.include_router(push.router)
app.include_router(stt.router)
app.include_router(summary.router)
app.include_router(export.router)
app.include_router(reminder_voices.router)

if APP_MODE == "demo":
    app.include_router(demo.router)
else:
    app.include_router(setup.router)

PLACEHOLDER_HTML = """<!doctype html>
<html><head><meta charset="utf-8"><title>Smriti Saathi</title></head>
<body style="font-family: sans-serif; background:#07142E; color:white; display:flex; align-items:center; justify-content:center; height:100vh; margin:0;">
<h1>Smriti Saathi backend is running. Frontend not built yet.</h1>
</body></html>"""


def _frontend_dist() -> Path | None:
    for candidate in FRONTEND_DIST_CANDIDATES:
        if candidate.exists() and (candidate / "index.html").exists():
            return candidate
    return None


_dist = _frontend_dist()

if _dist is not None:
    app.mount("/assets", StaticFiles(directory=str(_dist / "assets")), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        if full_path.startswith("api"):
            return HTMLResponse("Not found", status_code=404)
        candidate = _dist / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(_dist / "index.html"))
else:
    @app.get("/", response_class=HTMLResponse)
    def placeholder():
        return PLACEHOLDER_HTML
