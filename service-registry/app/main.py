from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

import httpx
import uvicorn
from fastapi import FastAPI

from .heartbeat import start_cleanup_task, stop_cleanup_task
from .routes import router
from .storage import RegistryStorage


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    timeout_seconds = float(os.getenv("HTTP_TIMEOUT_SECONDS", "5"))
    peer_registry_url = os.getenv("PEER_REGISTRY_URL")

    app.state.storage = RegistryStorage()
    app.state.http_client = httpx.AsyncClient(timeout=timeout_seconds)
    app.state.peer_registry_url = peer_registry_url
    app.state.cleanup_task = start_cleanup_task(app)

    logger.info("Service registry started. peer_registry_url=%s", peer_registry_url or "not set")
    try:
        yield
    finally:
        await stop_cleanup_task(app.state.cleanup_task)
        await app.state.http_client.aclose()
        logger.info("Service registry stopped.")


app = FastAPI(
    title="Service Registry",
    version="1.0.0",
    description=(
        "Registry for dynamic service registration, heartbeat tracking, service lookup, "
        "TTL cleanup, and basic peer replication."
    ),
    lifespan=lifespan,
)
app.include_router(router)


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
        reload=os.getenv("RELOAD", "false").lower() == "true",
    )
