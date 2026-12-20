from datetime import datetime
from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class LeadQualificationResponse(BaseModel):
    """Response schema for a lead qualification record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    score: int
    status: str
    summary: str
    score_breakdown: dict[str, Any]
    created_at: datetime


class LeadActivityResponse(BaseModel):
    """Response schema for a lead activity history record."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    lead_id: int
    activity_type: str
    description: str
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        validation_alias=AliasChoices("activity_metadata", "metadata"),
    )
    actor: str
    created_at: datetime
