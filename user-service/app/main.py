import asyncio
import logging
import os
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException

from .models import MOCK_USERS, User

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Config from environment variables
SERVICE_NAME = os.getenv("SERVICE_NAME", "user-service")
INSTANCE_ID = os.getenv("INSTANCE_ID", str(uuid.uuid4()))
SERVICE_HOST = os.getenv("SERVICE_HOST", "127.0.0.1")
SERVICE_PORT = int(os.getenv("SERVICE_PORT", "8001"))
REGISTRY_URL = os.getenv("REGISTRY_URL", "http://127.0.0.1:8000")
TTL_SECONDS = int(os.getenv("TTL_SECONDS", "30"))
HEARTBEAT_INTERVAL = int(os.getenv("HEARTBEAT_INTERVAL", "10"))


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
        logger.info(f"Successfully registered service {SERVICE_NAME} (instance: {INSTANCE_ID})")
        return True
    except Exception as e:
        logger.error(f"Failed to register service: {e}")
        return False


async def heartbeat_loop(client: httpx.AsyncClient):
    payload = {
        "service_name": SERVICE_NAME,
        "instance_id": INSTANCE_ID,
    }
    while True:
        try:
            await asyncio.sleep(HEARTBEAT_INTERVAL)
            response = await client.post(f"{REGISTRY_URL}/heartbeat", json=payload)
            if response.status_code == 404:
                # Need to re-register
                logger.warning("Service not found in registry (TTL expired?). Re-registering...")
                await register_service(client)
            else:
                response.raise_for_status()
                logger.debug(f"Heartbeat sent for {INSTANCE_ID}")
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Failed to send heartbeat: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup processing
    app.state.http_client = httpx.AsyncClient()
    
    # Try to register synchronously on startup
    await register_service(app.state.http_client)
    
    # Start heartbeat loop
    task = asyncio.create_task(heartbeat_loop(app.state.http_client))
    app.state.heartbeat_task = task
    
    yield
    
    # Shutdown processing
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    finally:
        await app.state.http_client.aclose()


app = FastAPI(title="User Service", lifespan=lifespan)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/users/{user_id}", response_model=User)
async def get_user(user_id: int):
    user = MOCK_USERS.get(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user
