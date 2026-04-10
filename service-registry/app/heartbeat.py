from __future__ import annotations

import asyncio
import logging
import os
from contextlib import suppress

from fastapi import FastAPI

logger = logging.getLogger(__name__)


def cleanup_interval_seconds() -> float:
    return float(os.getenv("CLEANUP_INTERVAL_SECONDS", "5"))


async def cleanup_expired_services_loop(app: FastAPI) -> None:
    interval = cleanup_interval_seconds()
    logger.info("Started cleanup loop with interval=%s seconds", interval)

    while True:
        removed = await app.state.storage.remove_expired_instances()
        if removed:
            removed_ids = [f"{item.service_name}:{item.instance_id}" for item in removed]
            logger.info("Removed expired service instances: %s", ", ".join(removed_ids))
        await asyncio.sleep(interval)


def start_cleanup_task(app: FastAPI) -> asyncio.Task:
    return asyncio.create_task(cleanup_expired_services_loop(app))


async def stop_cleanup_task(task: asyncio.Task | None) -> None:
    if task is None:
        return
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
