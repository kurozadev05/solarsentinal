"""Refresh live data in the background while somebody is looking at it."""

import asyncio
import logging

from app.services.live_data_manager import get_live_data

log = logging.getLogger("uvicorn.error")
TICK_SECONDS = 5


async def run_scheduler() -> None:
    manager = await asyncio.to_thread(get_live_data)
    while True:
        # Each request runs in its own thread, so one slow file does not delay the others.
        jobs = [asyncio.to_thread(manager.refresh, name) for name in manager.due()]
        for result in await asyncio.gather(*jobs, return_exceptions=True):
            if isinstance(result, Exception):
                log.error("live data refresh failed", exc_info=result)
        await asyncio.sleep(TICK_SECONDS)
