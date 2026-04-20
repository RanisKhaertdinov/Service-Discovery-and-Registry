from __future__ import annotations

import asyncio
import logging
import os
import uuid
from contextlib import asynccontextmanager

import httpx
import uvicorn
from fastapi import FastAPI, Query, Request, status

from .models import Notification, NotificationCreateRequest, NotificationListResponse

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)

SERVICE_NAME = os.getenv("SERVICE_NAME", "notification-service")
INSTANCE_ID = os.getenv("INSTANCE_ID", str(uuid.uuid4()))
SERVICE_HOST = os.getenv("SERVICE_HOST", "127.0.0.1")
SERVICE_PORT = int(os.getenv("SERVICE_PORT", "8003"))
REGISTRY_URL = os.getenv("REGISTRY_URL", "http://127.0.0.1:8000")
TTL_SECONDS = int(os.getenv("TTL_SECONDS", "30"))
HEARTBEAT_INTERVAL = int(os.getenv("HEARTBEAT_INTERVAL", "10"))
HTTP_TIMEOUT_SECONDS = float(os.getenv("HTTP_TIMEOUT_SECONDS", "5"))


class NotificationStorage:
    def __init__(self) -> None:
        self._notifications: dict[str, Notification] = {}
        self._lock = asyncio.Lock()

    async def create(self, payload: NotificationCreateRequest) -> Notification:
        async with self._lock:
            notification = Notification(
                notification_id=str(uuid.uuid4()),
                user_id=payload.user_id,
                channel=payload.channel,
                recipient=payload.recipient,
                subject=payload.subject,
                message=payload.message,
                metadata=payload.metadata,
                status="sent",
            )
            self._notifications[notification.notification_id] = notification
            return notification.model_copy(deep=True)

    async def list(self, user_id: int | None = None) -> list[Notification]:
        async with self._lock:
            notifications = list(self._notifications.values())
            if user_id is not None:
                notifications = [item for item in notifications if item.user_id == user_id]
            notifications.sort(key=lambda item: item.created_at, reverse=True)
            return [item.model_copy(deep=True) for item in notifications]

    async def get(self, notification_id: str) -> Notification | None:
        async with self._lock:
            notification = self._notifications.get(notification_id)
            return notification.model_copy(deep=True) if notification else None


async def register_service(client: httpx.AsyncClient) -> bool:
    payload = {
        "service_name": SERVICE_NAME,
        "instance_id": INSTANCE_ID,
        "host": SERVICE_HOST,
        "port": SERVICE_PORT,
        "role": "backend",
        "ttl_seconds": TTL_SECONDS,
        "metadata": {"capabilities": ["notifications"]},
    }
    try:
        response = await client.post(f"{REGISTRY_URL}/register", json=payload)
        response.raise_for_status()
        logger.info("Registered in registry: %s (%s)", SERVICE_NAME, INSTANCE_ID)
        return True
    except httpx.HTTPError as exc:
        logger.error("Service registration failed: %s", exc)
        return False


async def heartbeat_loop(client: httpx.AsyncClient) -> None:
    payload = {
        "service_name": SERVICE_NAME,
        "instance_id": INSTANCE_ID,
    }
    while True:
        try:
            await asyncio.sleep(HEARTBEAT_INTERVAL)
            response = await client.post(f"{REGISTRY_URL}/heartbeat", json=payload)
            if response.status_code == status.HTTP_404_NOT_FOUND:
                logger.warning("Instance is absent in registry, trying to re-register.")
                await register_service(client)
                continue
            response.raise_for_status()
        except asyncio.CancelledError:
            break
        except httpx.HTTPError as exc:
            logger.error("Heartbeat failed: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = httpx.AsyncClient(timeout=HTTP_TIMEOUT_SECONDS)
    app.state.storage = NotificationStorage()

    await register_service(app.state.http_client)
    task = asyncio.create_task(heartbeat_loop(app.state.http_client))
    app.state.heartbeat_task = task

    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        await app.state.http_client.aclose()


app = FastAPI(
    title="Notification Service",
    version="1.0.0",
    description="Stores and exposes notifications after discovery through the registry.",
    lifespan=lifespan,
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/notifications", response_model=Notification, status_code=status.HTTP_201_CREATED)
async def create_notification(payload: NotificationCreateRequest, request: Request) -> Notification:
    return await request.app.state.storage.create(payload)


@app.get("/notifications", response_model=NotificationListResponse)
async def list_notifications(
    request: Request,
    user_id: int | None = Query(default=None, ge=1),
) -> NotificationListResponse:
    notifications = await request.app.state.storage.list(user_id=user_id)
    return NotificationListResponse(notifications=notifications)


@app.get("/notifications/{notification_id}", response_model=Notification)
async def get_notification(notification_id: str, request: Request) -> Notification:
    notification = await request.app.state.storage.get(notification_id)
    if notification is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    return notification


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", str(SERVICE_PORT))),
        reload=os.getenv("RELOAD", "false").lower() == "true",
    )

