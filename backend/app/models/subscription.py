from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AgencySubscription(Base):
    """SaaS billing plan & limit metadata foundation (enforcement disabled by default)."""

    __tablename__ = "agency_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    agency_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("agencies.id", name="fk_agency_subscriptions_agency_id_agencies", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    plan_tier: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="FREE",
        server_default="FREE",
    )
    billing_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="BILLING_DISABLED",
        server_default="BILLING_DISABLED",
    )
    lead_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=250, server_default="250")
    member_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=5, server_default="5")
    integration_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=5, server_default="5")
    enforcement_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
