import asyncio

from ..db import SessionLocal
from ..logging_setup import get_logger
from .tick import tick

TICK_SECONDS = 5

_logger = get_logger("smriti.engine.loop")


async def run_forever() -> None:
    while True:
        try:
            with SessionLocal() as session:
                tick(session)
        except Exception:
            _logger.exception("engine tick failed")
        await asyncio.sleep(TICK_SECONDS)
