import asyncio
import json

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from ..db import SessionLocal
from ..clock import virtual_now, fmt, get_or_create_clock
from ..models import Elder
from ..events import bus

router = APIRouter()

HEARTBEAT_SECONDS = 5


def _sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _elder_state() -> dict:
    with SessionLocal() as session:
        elder = session.query(Elder).first()
        paused = elder.paused if elder else False
    return {"paused": paused, "device_online": bus.connected_count("elder") > 0}


@router.get("/api/stream")
async def stream(role: str = Query(...)):
    if role not in ("elder", "caregiver"):
        raise HTTPException(status_code=400, detail="role must be elder or caregiver")

    queue = bus.subscribe(role)
    if role == "elder":
        bus.publish_both("elder_state", _elder_state())

    async def gen():
        try:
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

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
