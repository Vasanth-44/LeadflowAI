from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.lead import _normalize_optional_email


class UserRole(str, Enum):
    OWNER = "OWNER"
    ADMIN = "ADMIN"
    MEMBER = "MEMBER"


def _require_valid_email(value: str) -> str:
    normalized = _normalize_optional_email(value)
    if not normalized:
        raise ValueError("A valid email address is required")
    return normalized


class RegisterRequest(BaseModel):
    """Register a new agency workspace and its initial OWNER user."""

    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    agency_name: str | None = Field(default=None, min_length=2, max_length=120)

    @field_validator("full_name", mode="before")
    @classmethod
    def strip_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters")
        return cleaned

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _require_valid_email(value)

    @field_validator("agency_name", mode="before")
    @classmethod
    def strip_agency_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class LoginRequest(BaseModel):
    """Authenticate an existing CRM user."""

    email: str = Field(..., max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _require_valid_email(value)


class ChangePasswordRequest(BaseModel):
    """Change password for the currently signed-in user."""

    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class PasswordResetRequest(BaseModel):
    """Request a password recovery email."""

    email: str = Field(..., max_length=255)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _require_valid_email(value)


class PasswordResetConfirmRequest(BaseModel):
    """Confirm a password recovery using a single-use token."""

    token: str = Field(..., min_length=10, max_length=255)
    new_password: str = Field(..., min_length=8, max_length=128)


class AuthUserResponse(BaseModel):
    """Authenticated user + workspace summary returned by auth endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    agency_id: int
    agency_name: str
    agency_slug: str
    full_name: str
    email: str
    role: str
    is_active: bool
    email_verified_at: datetime | None
    created_at: datetime


class AuthMessageResponse(BaseModel):
    """Standard status message response for auth operations."""

    detail: str
