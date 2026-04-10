from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, computed_field


SelectionStrategy = Literal["round_robin"]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ServiceRegistration(BaseModel):
    service_name: str = Field(..., min_length=1, max_length=128)
    instance_id: str = Field(..., min_length=1, max_length=128)
    host: str = Field(..., min_length=1, max_length=255)
    port: int = Field(..., ge=1, le=65535)
    role: str = Field(default="backend", min_length=1, max_length=64)
    metadata: dict[str, Any] = Field(default_factory=dict)
    ttl_seconds: int = Field(default=30, ge=5, le=300)


class HeartbeatRequest(BaseModel):
    service_name: str = Field(..., min_length=1, max_length=128)
    instance_id: str = Field(..., min_length=1, max_length=128)


class ServiceInstance(BaseModel):
    service_name: str
    instance_id: str
    host: str
    port: int
    role: str = "backend"
    metadata: dict[str, Any] = Field(default_factory=dict)
    ttl_seconds: int = 30
    registered_at: datetime = Field(default_factory=utc_now)
    last_heartbeat: datetime = Field(default_factory=utc_now)

    @computed_field(return_type=str)
    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    @computed_field(return_type=bool)
    @property
    def is_alive(self) -> bool:
        age_seconds = (utc_now() - self.last_heartbeat).total_seconds()
        return age_seconds <= self.ttl_seconds


class RegistrationResponse(BaseModel):
    message: str
    service: ServiceInstance


class HeartbeatResponse(BaseModel):
    message: str
    service: ServiceInstance


class ServiceLookupResponse(BaseModel):
    strategy: SelectionStrategy
    service_name: str
    instance: ServiceInstance


class ServiceListResponse(BaseModel):
    services: dict[str, list[ServiceInstance]]


class CleanupSummary(BaseModel):
    removed_instances: list[ServiceInstance] = Field(default_factory=list)
