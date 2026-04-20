from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class NotificationCreateRequest(BaseModel):
    user_id: int = Field(..., ge=1)
    channel: str = Field(default="email", min_length=1, max_length=32)
    recipient: str = Field(..., min_length=3, max_length=255)
    subject: str = Field(..., min_length=1, max_length=128)
    message: str = Field(..., min_length=1, max_length=2000)
    metadata: dict[str, Any] = Field(default_factory=dict)


class Notification(BaseModel):
    notification_id: str
    user_id: int
    channel: str
    recipient: str
    subject: str
    message: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    status: str = "queued"
    created_at: datetime = Field(default_factory=utc_now)


class NotificationListResponse(BaseModel):
    notifications: list[Notification]

