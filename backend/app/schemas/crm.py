from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.lead import OptionalText, RequiredText


class LeadAssignRequest(BaseModel):
    assigned_to_user_id: int | None = Field(default=None, ge=1)


class LeadNoteCreate(BaseModel):
    content: RequiredText = Field(..., min_length=1, max_length=3000)


class LeadNoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    agency_id: int
    author_user_id: int | None
    author_name: str | None = None
    content: str
    created_at: datetime
    updated_at: datetime


class ReminderStatus(str, Enum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class LeadFollowUpCreate(BaseModel):
    title: RequiredText = Field(..., min_length=1, max_length=200)
    due_at: datetime
    notes: OptionalText = Field(default=None, max_length=2000)
    assigned_user_id: int | None = Field(default=None, ge=1)


class LeadFollowUpUpdate(BaseModel):
    title: RequiredText | None = Field(default=None, min_length=1, max_length=200)
    due_at: datetime | None = Field(default=None)
    notes: OptionalText = Field(default=None, max_length=2000)
    reminder_status: ReminderStatus | None = Field(default=None)
    assigned_user_id: int | None = Field(default=None, ge=1)


class LeadFollowUpResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    agency_id: int
    lead_name: str | None = None
    assigned_user_id: int | None
    assigned_user_name: str | None = None
    title: str
    due_at: datetime
    reminder_status: str
    is_overdue: bool = False
    completed_at: datetime | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ManualActivityType(str, Enum):
    CALL = "CALL"
    EMAIL = "EMAIL"
    MEETING = "MEETING"
    NOTE = "NOTE"


class ManualActivityCreate(BaseModel):
    activity_type: ManualActivityType
    description: RequiredText = Field(..., min_length=1, max_length=2000)
    outcome: OptionalText = Field(default=None, max_length=120)


class OutboxEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agency_id: int
    lead_id: int | None
    event_type: str
    idempotency_key: str
    payload: dict[str, Any]
    status: str
    attempts: int
    max_attempts: int
    next_attempt_at: datetime
    last_error: str | None
    processed_at: datetime | None
    created_at: datetime


class OutboxProcessResponse(BaseModel):
    processed: int
    succeeded: int
    failed: int
    dead_lettered: int
