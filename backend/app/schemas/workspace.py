from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.lead import OptionalCurrency, OptionalEmail, OptionalText


class SubscriptionResponse(BaseModel):
    """SaaS billing plan & limit metadata (billing enforcement disabled in current milestone)."""

    model_config = ConfigDict(from_attributes=True)

    plan_tier: str
    billing_status: str
    lead_limit: int
    member_limit: int
    integration_limit: int
    enforcement_enabled: bool


class AgencyResponse(BaseModel):
    """Workspace / agency details returned by /api/v1/workspace."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    contact_email: str | None
    website: str | None = None
    timezone: str = "Asia/Kolkata"
    default_currency: str = "INR"
    status: str
    created_at: datetime
    updated_at: datetime
    auth_mode: str = "session_rbac"
    subscription: SubscriptionResponse | None = None


class AgencyUpdate(BaseModel):
    """Editable settings for the active workspace."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    contact_email: OptionalEmail = Field(default=None, max_length=255)
    website: OptionalText = Field(default=None, max_length=255)
    timezone: OptionalText = Field(default=None, max_length=64)
    default_currency: OptionalCurrency = Field(default=None, max_length=10)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Workspace name cannot be empty")
        return cleaned


class LeadSourceResponse(BaseModel):
    """Lead source channel configuration scoped to the workspace."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    agency_id: int
    name: str
    source_key: str
    source_type: str
    status: str
    config_metadata: dict[str, Any]
    created_at: datetime
