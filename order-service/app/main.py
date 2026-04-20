from __future__ import annotations

import asyncio
import logging
import os
import uuid
from contextlib import asynccontextmanager

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request, status

from .models import (
    LookupResponse,
    NotificationCreateRequest,
    NotificationResponse,
    Order,
    OrderCreateRequest,
    UserDTO,
)

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)

SERVICE_NAME = os.getenv("SERVICE_NAME", "order-service")
INSTANCE_ID = os.getenv("INSTANCE_ID", str(uuid.uuid4()))
SERVICE_HOST = os.getenv("SERVICE_HOST", "127.0.0.1")
SERVICE_PORT = int(os.getenv("SERVICE_PORT", "8002"))
REGISTRY_URL = os.getenv("REGISTRY_URL", "http://127.0.0.1:8000")
USER_SERVICE_NAME = os.getenv("USER_SERVICE_NAME", "user-service")
NOTIFICATION_SERVICE_NAME = os.getenv("NOTIFICATION_SERVICE_NAME", "notification-service")
LOOKUP_STRATEGY = os.getenv("LOOKUP_STRATEGY", "round_robin")
TTL_SECONDS = int(os.getenv("TTL_SECONDS", "30"))
HEARTBEAT_INTERVAL = int(os.getenv("HEARTBEAT_INTERVAL", "10"))
HTTP_TIMEOUT_SECONDS = float(os.getenv("HTTP_TIMEOUT_SECONDS", "5"))


class OrderStorage:
    def __init__(self) -> None:
        self._orders: dict[str, Order] = {}
        self._lock = asyncio.Lock()

    async def create(self, order: Order) -> Order:
        async with self._lock:
            self._orders[order.order_id] = order
            return order.model_copy(deep=True)

    async def get(self, order_id: str) -> Order | None:
        async with self._lock:
            order = self._orders.get(order_id)
            return order.model_copy(deep=True) if order else None


async def register_service(client: httpx.AsyncClient) -> bool:
    payload = {
        "service_name": SERVICE_NAME,
        "instance_id": INSTANCE_ID,
        "host": SERVICE_HOST,
        "port": SERVICE_PORT,
        "role": "backend",
        "ttl_seconds": TTL_SECONDS,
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


async def lookup_service(client: httpx.AsyncClient, service_name: str) -> LookupResponse:
    url = f"{REGISTRY_URL}/lookup/{service_name}"
    try:
        response = await client.get(url, params={"strategy": LOOKUP_STRATEGY})
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Registry lookup failed: {exc}",
        ) from exc

    if response.status_code == status.HTTP_404_NOT_FOUND:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"No active instances found for '{service_name}'.",
        )
    try:
        response.raise_for_status()
        return LookupResponse.model_validate(response.json())
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Invalid lookup response from registry: {exc}",
        ) from exc


async def fetch_user(client: httpx.AsyncClient, user_id: int, lookup: LookupResponse) -> UserDTO:
    target_url = f"http://{lookup.instance.host}:{lookup.instance.port}/users/{user_id}"
    try:
        response = await client.get(target_url)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"Selected user-service instance '{lookup.instance.instance_id}' is unavailable: {exc}"
            ),
        ) from exc

    if response.status_code == status.HTTP_404_NOT_FOUND:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    try:
        response.raise_for_status()
        return UserDTO.model_validate(response.json())
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Invalid response from user-service: {exc}",
        ) from exc


async def send_notification_request(
    client: httpx.AsyncClient,
    lookup: LookupResponse,
    payload: NotificationCreateRequest,
) -> NotificationResponse:
    target_url = f"http://{lookup.instance.host}:{lookup.instance.port}/notifications"
    try:
        response = await client.post(target_url, json=payload.model_dump(mode="json"))
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Selected notification-service instance "
                f"'{lookup.instance.instance_id}' is unavailable: {exc}"
            ),
        ) from exc

    try:
        response.raise_for_status()
        return NotificationResponse.model_validate(response.json())
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Invalid response from notification-service: {exc}",
        ) from exc


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = httpx.AsyncClient(timeout=HTTP_TIMEOUT_SECONDS)
    app.state.storage = OrderStorage()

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
    title="Order Service",
    version="1.0.0",
    description="Creates orders and discovers user-service via the registry.",
    lifespan=lifespan,
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/orders", response_model=Order, status_code=status.HTTP_201_CREATED)
async def create_order(payload: OrderCreateRequest, request: Request) -> Order:
    client: httpx.AsyncClient = request.app.state.http_client

    user_lookup = await lookup_service(client, USER_SERVICE_NAME)
    user = await fetch_user(client=client, user_id=payload.user_id, lookup=user_lookup)

    notification_lookup = await lookup_service(client, NOTIFICATION_SERVICE_NAME)
    notification_payload = NotificationCreateRequest(
        user_id=payload.user_id,
        recipient=user.email,
        subject=f"Order created: {payload.item}",
        message=(
            f"Order for '{payload.item}' was created successfully. "
            f"Quantity: {payload.quantity}."
        ),
        metadata={
            "item": payload.item,
            "quantity": payload.quantity,
            "source_service": SERVICE_NAME,
        },
    )
    notification = await send_notification_request(client, notification_lookup, notification_payload)

    order = Order(
        order_id=str(uuid.uuid4()),
        user_id=payload.user_id,
        item=payload.item,
        quantity=payload.quantity,
        user_name=user.name,
        user_email=user.email,
        user_role=user.role,
        user_service_instance_id=user_lookup.instance.instance_id,
        notification_status=notification.status,
        notification_id=notification.notification_id,
        notification_service_instance_id=notification_lookup.instance.instance_id,
    )
    return await request.app.state.storage.create(order)


@app.get("/orders/{order_id}", response_model=Order)
async def get_order(order_id: str, request: Request) -> Order:
    order = await request.app.state.storage.get(order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    return order


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", str(SERVICE_PORT))),
        reload=os.getenv("RELOAD", "false").lower() == "true",
    )
