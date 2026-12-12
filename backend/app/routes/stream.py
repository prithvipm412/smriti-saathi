import asyncio
import json

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from ..db import SessionLocal
from ..clock import virtual_now, fmt, get_or_create_clock
from ..config import APP_MODE
from ..models import Elder, Device, CaregiverToken
from ..events import bus

router = APIRouter()

HEARTBEAT_SECONDS = 10
# Some reverse proxies (observed with Cloudflare's anonymous quick tunnels)
# buffer a chunked/streamed response until enough bytes accumulate, which
# for an SSE stream means "forever". Padding the very first chunk past
# whatever threshold they're buffering to forces an immediate flush.
LEADING_PADDING = ":" + (" " * 2048) + "\n\n"


def _authorized(role: str, token: str | None, request: Request) -> bool:
    if APP_MODE != "home":
        return True
    with SessionLocal() as session:
        if role in ("elder", "family"):
            device = (
                session.query(Device)
                .filter(Device.token == token, Device.role == role, Device.revoked == False)  # noqa: E712
                .first()
            )
            return device is not None
        caregiver_token = token or request.cookies.get("ss_session")
        row = (
            session.query(CaregiverToken)
            .filter(CaregiverToken.token == caregiver_token, CaregiverToken.revoked == False)  # noqa: E712
            .first()
        )
        return row is not None


def _sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _elder_state() -> dict:
    with SessionLocal() as session:
        elder = session.query(Elder).first()
        paused = elder.paused if elder else False
    return {"paused": paused, "device_online": bus.connected_count("elder") > 0}


@router.get("/api/stream")
async def stream(request: Request, role: str = Query(...), token: str | None = Query(default=None)):
    if role not in ("elder", "caregiver", "family"):
        raise HTTPException(status_code=400, detail="role must be elder, caregiver or family")
    if not _authorized(role, token, request):
        raise HTTPException(status_code=401, detail="device not paired")

    queue = bus.subscribe(role)
    if role == "elder":
        bus.publish_both("elder_state", _elder_state())

    async def gen():
        try:
            yield LEADING_PADDING
            with SessionLocal() as session:
                now = virtual_now(session)
                speed = get_or_create_clock(session).speed
            yield _sse("clock", {"virtual_now": fmt(now), "speed": speed})
            while True:
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=HEARTBEAT_SECONDS)
                    yield _sse(payload["event"], payload["data"])
                except asyncio.TimeoutError:
                    with SessionLocal() as session:
                        now = virtual_now(session)
                        speed = get_or_create_clock(session).speed
                    yield _sse("clock", {"virtual_now": fmt(now), "speed": speed})
        finally:
            bus.unsubscribe(role, queue)
            if role == "elder":
                bus.publish_both("elder_state", _elder_state())

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            # Nginx-style hint some proxies (and Cloudflare) honor to skip
            # response buffering on a streamed endpoint.
            "X-Accel-Buffering": "no",
        },
    )
