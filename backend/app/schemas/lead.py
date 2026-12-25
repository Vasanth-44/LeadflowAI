from datetime import datetime
from decimal import Decimal
from enum import Enum
import re
from typing import Annotated

from pydantic import (
    AfterValidator,
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LeadStatus(str, Enum):
    """Allowed lifecycle statuses for a lead (backward-compatible + pipeline stages)."""

    NEW = "NEW"
    CONTACTED = "CONTACTED"
    MEETING_SCHEDULED = "MEETING_SCHEDULED"
    PROPOSAL_SENT = "PROPOSAL_SENT"
    NEGOTIATION = "NEGOTIATION"
    WON = "WON"
    LOST = "LOST"
    QUALIFIED = "QUALIFIED"
    DISQUALIFIED = "DISQUALIFIED"
    CONVERTED = "CONVERTED"


def _strip_required_text(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Field cannot be empty or whitespace")
    return cleaned


def _normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _normalize_source(value: str) -> str:
    return _strip_required_text(value).lower()


def _normalize_currency(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().upper()
    return cleaned or None


def _normalize_optional_email(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().lower()
    if not cleaned:
        return None
    if not EMAIL_PATTERN.match(cleaned):
        raise ValueError("Invalid email address format")
    return cleaned


def _normalize_optional_phone(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _coerce_lead_status(value: str | LeadStatus) -> LeadStatus:
    if isinstance(value, LeadStatus):
        return value
    normalized = _strip_required_text(value).upper()
    return LeadStatus(normalized)


RequiredText = Annotated[str, AfterValidator(_strip_required_text)]
NormalizedSource = Annotated[str, AfterValidator(_normalize_source)]
OptionalEmail = Annotated[str | None, AfterValidator(_normalize_optional_email)]
OptionalPhone = Annotated[str | None, AfterValidator(_normalize_optional_phone)]
OptionalText = Annotated[str | None, AfterValidator(_normalize_optional_text)]
OptionalCurrency = Annotated[str | None, AfterValidator(_normalize_currency)]


class LeadBase(BaseModel):
    """Shared lead fields and normalization rules."""

    name: RequiredText = Field(..., min_length=1, max_length=120)
    email: OptionalEmail = Field(default=None, max_length=255)
    phone: OptionalPhone = Field(default=None, max_length=20)
    company: OptionalText = Field(default=None, max_length=120)
    industry: OptionalText = Field(default=None, max_length=100)
    project_type: OptionalText = Field(default=None, max_length=100)
    source: NormalizedSource = Field(default="website", min_length=1, max_length=50)
    requirement: RequiredText = Field(..., min_length=1, max_length=5000)
    budget: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    budget_currency: OptionalCurrency = Field(default="INR", max_length=10)
    timeline: OptionalText = Field(default=None, max_length=100)
    additional_notes: OptionalText = Field(default=None, max_length=3000)
    status: LeadStatus = Field(default=LeadStatus.NEW)

    @field_validator("status", mode="before")
    @classmethod
    def validate_status(cls, value: str | LeadStatus) -> LeadStatus:
        return _coerce_lead_status(value)


class LeadCreate(LeadBase):
    """Schema for creating a new lead."""

    idempotency_key: OptionalText = Field(default=None, max_length=120)
    agency_slug: OptionalText = Field(default=None, max_length=80)


class ExternalIntakeRequest(BaseModel):
    """Normalized intake payload for external website webhooks and embedded forms."""

    name: RequiredText = Field(..., min_length=1, max_length=120)
    email: OptionalEmail = Field(default=None, max_length=255)
    phone: OptionalPhone = Field(default=None, max_length=20)
    company: OptionalText = Field(default=None, max_length=120)
    industry: OptionalText = Field(default=None, max_length=100)
    project_type: OptionalText = Field(default=None, max_length=100)
    source: NormalizedSource = Field(default="website_webhook", min_length=1, max_length=50)
    requirement: RequiredText = Field(
        ...,
        min_length=1,
        max_length=5000,
        validation_alias=AliasChoices("requirement", "message", "project_details"),
    )
    budget: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    budget_currency: OptionalCurrency = Field(default="INR", max_length=10)
    timeline: OptionalText = Field(default=None, max_length=100)
    additional_notes: OptionalText = Field(default=None, max_length=3000)
    idempotency_key: OptionalText = Field(default=None, max_length=120)
    agency_slug: OptionalText = Field(default=None, max_length=80)
    website_url_confirm: OptionalText = Field(default=None, max_length=200)


class LeadUpdate(BaseModel):
    """Schema for updating an existing lead."""

    name: RequiredText | None = Field(default=None, min_length=1, max_length=120)
    email: OptionalEmail = Field(default=None, max_length=255)
    phone: OptionalPhone = Field(default=None, max_length=20)
    company: OptionalText = Field(default=None, max_length=120)
    industry: OptionalText = Field(default=None, max_length=100)
    project_type: OptionalText = Field(default=None, max_length=100)
    source: NormalizedSource | None = Field(default=None, min_length=1, max_length=50)
    requirement: RequiredText | None = Field(default=None, min_length=1, max_length=5000)
    budget: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    budget_currency: OptionalCurrency = Field(default=None, max_length=10)
    timeline: OptionalText = Field(default=None, max_length=100)
    additional_notes: OptionalText = Field(default=None, max_length=3000)
    status: LeadStatus | None = Field(default=None)
    assigned_to_user_id: int | None = Field(default=None, ge=1)
    next_action: OptionalText = Field(default=None, max_length=255)
    last_contacted_at: datetime | None = Field(default=None)

    @field_validator("status", mode="before")
    @classmethod
    def validate_status(cls, value: str | LeadStatus | None) -> LeadStatus | None:
        if value is None:
            return None
        return _coerce_lead_status(value)

    @model_validator(mode="after")
    def reject_null_on_required_columns(self) -> "LeadUpdate":
        """Prevent explicit null values from hitting NOT NULL database constraints."""
        for field_name in ("name", "requirement", "source", "status"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class LeadResponse(BaseModel):
    """Schema returned for a single lead."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    agency_id: int
    source_id: int | None = None
    idempotency_key: str | None = None
    name: str
    email: str | None
    phone: str | None
    company: str | None = None
    industry: str | None = None
    project_type: str | None = None
    source: str
    requirement: str
    budget: Decimal | None
    budget_currency: str | None = "INR"
    timeline: str | None = None
    additional_notes: str | None = None
    status: str
    assigned_to_user_id: int | None = None
    last_contacted_at: datetime | None = None
    next_action: str | None = None
    ai_status: str = "IDLE"
    created_at: datetime
    updated_at: datetime
    latest_qualification_score: int | None = None
    latest_qualification_status: str | None = None


class LeadListResponse(BaseModel):
    """Paginated response for listing leads."""

    items: list[LeadResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class RecentActivityItem(BaseModel):
    """Compact activity item surfaced on dashboard analytics."""

    id: int
    lead_id: int
    lead_name: str
    activity_type: str
    description: str
    actor: str
    created_at: datetime


class OwnerAnalyticsItem(BaseModel):
    """Per-owner pipeline breakdown row."""

    user_id: int | None
    full_name: str
    lead_count: int
    won_count: int


class LeadAnalyticsResponse(BaseModel):
    """Aggregated CRM and AI qualification analytics."""

    total_leads: int
    qualified_leads: int
    average_score: float | None
    won_count: int = 0
    lost_count: int = 0
    conversion_rate: float = 0.0
    follow_ups_pending: int = 0
    follow_ups_completed: int = 0
    follow_ups_overdue: int = 0
    by_status: dict[str, int]
    by_priority: dict[str, int]
    by_source: dict[str, int]
    score_distribution: dict[str, int] = Field(default_factory=dict)
    owner_breakdown: list[OwnerAnalyticsItem] = Field(default_factory=list)
    recent_activities: list[RecentActivityItem] = Field(default_factory=list)
