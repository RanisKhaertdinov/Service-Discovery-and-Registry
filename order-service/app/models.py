from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class OrderCreateRequest(BaseModel):
    user_id: int = Field(..., ge=1)
    item: str = Field(..., min_length=1, max_length=128)
    quantity: int = Field(default=1, ge=1, le=1000)


class UserDTO(BaseModel):
    id: int
    name: str
    email: str
    role: str


class Order(BaseModel):
    order_id: str
    user_id: int
    item: str
    quantity: int
    user_name: str
    user_email: str
    user_role: str
    user_service_instance_id: str
    notification_status: str = "pending"
    notification_id: str | None = None
    notification_service_instance_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    status: str = "created"


class ServiceInstance(BaseModel):
    service_name: str
    instance_id: str
    host: str
    port: int


class LookupResponse(BaseModel):
    strategy: str
    service_name: str
    instance: ServiceInstance


class NotificationCreateRequest(BaseModel):
    user_id: int = Field(..., ge=1)
    channel: str = Field(default="email", min_length=1, max_length=32)
    recipient: str = Field(..., min_length=3, max_length=255)
    subject: str = Field(..., min_length=1, max_length=128)
    message: str = Field(..., min_length=1, max_length=2000)
    metadata: dict[str, str | int] = Field(default_factory=dict)


class NotificationResponse(BaseModel):
    notification_id: str
    user_id: int
    channel: str
    recipient: str
    subject: str
    message: str
    status: str
