
from typing import Literal

from pydantic import BaseModel, Field


class LeadAnalysis(BaseModel):
    """Structured information extracted from a lead's requirement."""

    industry: str | None = Field(
        default=None,
        description="Industry of the lead's business, if explicitly identifiable.",
    )

    business_type: str | None = Field(
        default=None,
        description="Business type, such as retailer, agency, startup, or restaurant.",
    )

    project_type: str | None = Field(
        default=None,
        description="Product or service the lead is looking for.",
    )

    budget_min: float | None = Field(
        default=None,
        ge=0,
        description="Lower end of the stated budget, if available.",
    )

    budget_max: float | None = Field(
        default=None,
        ge=0,
        description="Upper end of the stated budget, if available.",
    )

    budget_currency: str | None = Field(
        default=None,
        description="Currency code such as INR or USD, only when identifiable.",
    )

    timeline: str | None = Field(
        default=None,
        description="Requested project timeline, if mentioned.",
    )

    urgency: Literal["low", "medium", "high", "unknown"] = Field(
        description="Urgency indicated by the lead's message.",
    )

    intent: Literal[
        "researching",
        "considering",
        "ready_to_purchase",
        "unknown",
    ] = Field(
        description="Buying intent demonstrated by the message.",
    )

    buying_signals: list[str] = Field(
        default_factory=list,
        description="Evidence of buying interest found in the message.",
    )

    missing_information: list[str] = Field(
        default_factory=list,
        description="Important information not provided by the lead.",
    )

    summary: str = Field(
        description="Short factual summary of the lead's requirement.",
    )
