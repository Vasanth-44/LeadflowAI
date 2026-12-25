from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class IntegrationUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=120)
    config_metadata: dict[str, Any] = Field(default_factory=dict)
    credentials: dict[str, str] | None = Field(default=None)


class IntegrationResponse(BaseModel):
    """Safe integration representation (never exposes encrypted or plaintext credentials)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    agency_id: int
    provider: str
    display_name: str
    config_metadata: dict[str, Any]
    has_credentials: bool = False
    status: str
    last_sync_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime
