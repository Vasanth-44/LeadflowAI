from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.auth import UserRole, _require_valid_email


class TeamMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agency_id: int
    full_name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime


class TeamInviteRequest(BaseModel):
    email: str = Field(..., max_length=255)
    role: UserRole = Field(default=UserRole.MEMBER)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _require_valid_email(value)


class TeamInviteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agency_id: int
    email: str
    role: str
    accepted_at: datetime | None
    expires_at: datetime
    created_at: datetime
    invite_token: str | None = None


class AcceptInviteRequest(BaseModel):
    token: str = Field(..., min_length=10, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("full_name", mode="before")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters")
        return cleaned


class RoleUpdateRequest(BaseModel):
    role: UserRole
