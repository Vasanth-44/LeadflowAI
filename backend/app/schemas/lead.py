from datetime import datetime
from decimal import Decimal
from enum import Enum
import re
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LeadStatus(str, Enum):
    """Allowed lifecycle statuses for a lead."""

    NEW = "NEW"
    CONTACTED = "CONTACTED"
    QUALIFIED = "QUALIFIED"
    DISQUALIFIED = "DISQUALIFIED"
    CONVERTED = "CONVERTED"


def _strip_required_text(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Field cannot be empty or whitespace")
    return cleaned


def _normalize_source(value: str) -> str:
    return _strip_required_text(value).lower()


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


class LeadBase(BaseModel):
    """Shared lead fields and normalization rules."""

    name: RequiredText = Field(..., min_length=1, max_length=120)
    email: OptionalEmail = Field(default=None, max_length=255)
    phone: OptionalPhone = Field(default=None, max_length=20)
    source: NormalizedSource = Field(default="website", min_length=1, max_length=50)
    requirement: RequiredText = Field(..., min_length=1)
    budget: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    status: LeadStatus = Field(default=LeadStatus.NEW)

    @field_validator("status", mode="before")
    @classmethod
    def validate_status(cls, value: str | LeadStatus) -> LeadStatus:
        return _coerce_lead_status(value)


class LeadCreate(LeadBase):
    """Schema for creating a new lead."""


class LeadUpdate(BaseModel):
    """Schema for updating an existing lead."""

    name: RequiredText | None = Field(default=None, min_length=1, max_length=120)
    email: OptionalEmail = Field(default=None, max_length=255)
    phone: OptionalPhone = Field(default=None, max_length=20)
    source: NormalizedSource | None = Field(default=None, min_length=1, max_length=50)
    requirement: RequiredText | None = Field(default=None, min_length=1)
    budget: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    status: LeadStatus | None = Field(default=None)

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
    name: str
    email: str | None
    phone: str | None
    source: str
    requirement: str
    budget: Decimal | None
    status: str
    created_at: datetime
    updated_at: datetime


class LeadListResponse(BaseModel):
    """Paginated response for listing leads."""

    items: list[LeadResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class LeadAnalyticsResponse(BaseModel):
    """Aggregated CRM and AI qualification analytics."""

    total_leads: int
    qualified_leads: int
    average_score: float | None
    by_status: dict[str, int]
    by_priority: dict[str, int]
    by_source: dict[str, int]
