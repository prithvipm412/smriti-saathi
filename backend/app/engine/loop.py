import asyncio
import traceback

from ..db import SessionLocal
from .tick import tick

TICK_SECONDS = 5


async def run_forever() -> None:
    while True:
        try:
            with SessionLocal() as session:
                tick(session)
        except Exception:
            traceback.print_exc()
        await asyncio.sleep(TICK_SECONDS)
