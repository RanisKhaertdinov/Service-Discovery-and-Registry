from __future__ import annotations

import logging
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Query, Request, status

from .models import (
    HeartbeatRequest,
    HeartbeatResponse,
    RegistrationResponse,
    ServiceInstance,
    ServiceListResponse,
    ServiceLookupResponse,
    ServiceRegistration,
)

logger = logging.getLogger(__name__)
router = APIRouter()


async def _replicate(
    request: Request,
    path: str,
    payload: dict[str, Any],
) -> None:
    peer_registry_url: str | None = request.app.state.peer_registry_url
    if not peer_registry_url:
        return

    client: httpx.AsyncClient = request.app.state.http_client
    target_url = f"{peer_registry_url.rstrip('/')}{path}"

    try:
        await client.post(
            target_url,
            json=payload,
            headers={"X-Internal-Replication": "true"},
        )
    except httpx.HTTPError as exc:
        logger.warning("Replication request failed for %s: %s", target_url, exc)


@router.get("/")
async def root() -> dict[str, str]:
    return {
        "service": "service-registry",
        "status": "running",
        "docs": "/docs",
    }


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/register", response_model=RegistrationResponse, status_code=status.HTTP_201_CREATED)
async def register_service(request: Request, registration: ServiceRegistration) -> RegistrationResponse:
    service = await request.app.state.storage.register_service(registration)

    if request.headers.get("X-Internal-Replication") != "true":
        await _replicate(request, "/internal/replicate/register", registration.model_dump(mode="json"))

    return RegistrationResponse(message="Service registered successfully.", service=service)


@router.post("/heartbeat", response_model=HeartbeatResponse)
async def send_heartbeat(request: Request, heartbeat: HeartbeatRequest) -> HeartbeatResponse:
    service = await request.app.state.storage.update_heartbeat(
        service_name=heartbeat.service_name,
        instance_id=heartbeat.instance_id,
    )
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service instance not found. Register it first.",
        )

    if request.headers.get("X-Internal-Replication") != "true":
        await _replicate(request, "/internal/replicate/heartbeat", heartbeat.model_dump(mode="json"))

    return HeartbeatResponse(message="Heartbeat received.", service=service)


@router.get("/services", response_model=ServiceListResponse)
async def list_services(
    request: Request,
    only_alive: bool = Query(default=True, description="Return only active services."),
) -> ServiceListResponse:
    services = await request.app.state.storage.get_all_services(only_alive=only_alive)
    return ServiceListResponse(services=services)


@router.get("/services/{service_name}", response_model=list[ServiceInstance])
async def list_service_instances(
    request: Request,
    service_name: str,
    only_alive: bool = Query(default=True, description="Return only active instances."),
):
    instances = await request.app.state.storage.get_service_instances(
        service_name=service_name,
        only_alive=only_alive,
    )
    if not instances:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No instances found for service '{service_name}'.",
        )
    return instances


@router.get("/lookup/{service_name}", response_model=ServiceLookupResponse)
async def lookup_service(
    request: Request,
    service_name: str,
    strategy: str = Query(default="round_robin", pattern="^round_robin$"),
) -> ServiceLookupResponse:
    instance = await request.app.state.storage.choose_instance(
        service_name=service_name,
        strategy=strategy,
    )
    if instance is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No active instances found for service '{service_name}'.",
        )

    return ServiceLookupResponse(strategy=strategy, service_name=service_name, instance=instance)


@router.post("/internal/replicate/register", response_model=RegistrationResponse)
async def replicate_register(request: Request, registration: ServiceRegistration) -> RegistrationResponse:
    service = await request.app.state.storage.register_service(registration)
    return RegistrationResponse(message="Replication register applied.", service=service)


@router.post("/internal/replicate/heartbeat", response_model=HeartbeatResponse)
async def replicate_heartbeat(request: Request, heartbeat: HeartbeatRequest) -> HeartbeatResponse:
    service = await request.app.state.storage.update_heartbeat(
        service_name=heartbeat.service_name,
        instance_id=heartbeat.instance_id,
    )
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service instance not found on replica.",
        )
    return HeartbeatResponse(message="Replication heartbeat applied.", service=service)
