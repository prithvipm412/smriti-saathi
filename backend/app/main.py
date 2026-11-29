from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from .db import Base, engine
from .config import FRONTEND_DIST_CANDIDATES
from .routes import health

app = FastAPI(title="Smriti Saathi")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)

app.include_router(health.router)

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
