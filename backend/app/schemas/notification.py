from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class NotificationStatus(str, Enum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"


class NotificationPrepareRequest(BaseModel):
    """Payload to idempotently reserve or check an external notification send."""

    channel: str = Field(default="email", min_length=1, max_length=30)
    notification_type: str = Field(default="CUSTOMER_CONFIRMATION", min_length=1, max_length=50)
    recipient: str | None = Field(default=None, max_length=255)
    idempotency_key: str = Field(..., min_length=1, max_length=120)


class NotificationCompleteRequest(BaseModel):
    """Result recorded after attempting email or Telegram delivery."""

    status: NotificationStatus
    last_error: str | None = Field(default=None, max_length=1000)


class LeadNotificationResponse(BaseModel):
    """Persisted notification attempt record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    agency_id: int
    channel: str
    notification_type: str
    recipient: str | None
    status: str
    idempotency_key: str
    attempts: int
    last_error: str | None
    sent_at: datetime | None
    created_at: datetime
    updated_at: datetime


class NotificationPrepareResponse(BaseModel):
    """Idempotency decision + notification record."""

    should_send: bool
    notification: LeadNotificationResponse
