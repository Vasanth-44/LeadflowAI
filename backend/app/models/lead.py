
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.agency import Agency
    from app.models.lead_activity import LeadActivity
    from app.models.lead_notification import LeadNotification
    from app.models.lead_qualification import LeadQualification


class Lead(Base):

    __tablename__ = "leads"
    __table_args__ = (
        UniqueConstraint(
            "agency_id",
            "idempotency_key",
            name="uq_leads_agency_idempotency",
        ),
    )

    # Primary key
    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    # Multi-tenant workspace scope
    agency_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "agencies.id",
            name="fk_leads_agency_id_agencies",
            ondelete="CASCADE",
        ),
        nullable=False,
        default=1,
        server_default="1",
        index=True,
    )

    source_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "lead_sources.id",
            name="fk_leads_source_id_lead_sources",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
    )

    # Customer information
    name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    email: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        index=True,
    )

    phone: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    company: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
    )

    industry: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    project_type: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # Lead information
    source: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="website",
    )

    requirement: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    budget: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )

    budget_currency: Mapped[str | None] = mapped_column(
        String(10),
        nullable=True,
        default="INR",
        server_default="INR",
    )

    timeline: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    additional_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="NEW",
        index=True,
    )

    assigned_to_user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "users.id",
            name="fk_leads_assigned_to_user_id_users",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    last_contacted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    next_action: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    ai_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="IDLE",
        server_default="IDLE",
        index=True,
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relationships
    agency: Mapped["Agency"] = relationship(
        "Agency",
        back_populates="leads",
    )

    qualifications: Mapped[list["LeadQualification"]] = relationship(
        "LeadQualification",
        back_populates="lead",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="LeadQualification.created_at.desc(), LeadQualification.id.desc()",
    )

    activities: Mapped[list["LeadActivity"]] = relationship(
        "LeadActivity",
        back_populates="lead",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="LeadActivity.created_at.asc(), LeadActivity.id.asc()",
    )

    notifications: Mapped[list["LeadNotification"]] = relationship(
        "LeadNotification",
        back_populates="lead",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="LeadNotification.created_at.desc(), LeadNotification.id.desc()",
    )
