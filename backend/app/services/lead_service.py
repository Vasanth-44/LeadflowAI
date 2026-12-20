import logging

from sqlalchemy import desc, func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.lead import Lead
from app.models.lead_activity import LeadActivity
from app.models.lead_qualification import LeadQualification
from app.schemas.lead import LeadCreate, LeadUpdate

logger = logging.getLogger("leadflow.lead_service")


class DuplicateLeadError(Exception):
    """Raised when an identical lead submission already exists."""


def _escape_like(value: str) -> str:
    """Escape SQL LIKE/ILIKE wildcard characters so user search input is literal."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _find_duplicate_lead(
    db: Session,
    *,
    email: str | None,
    requirement: str,
    exclude_lead_id: int | None = None,
) -> Lead | None:
    """Detect duplicate submissions sharing the same email and requirement."""
    if not email:
        return None

    stmt = select(Lead).where(
        func.lower(Lead.email) == email.strip().lower(),
        func.lower(func.trim(Lead.requirement)) == requirement.strip().lower(),
    )
    if exclude_lead_id is not None:
        stmt = stmt.where(Lead.id != exclude_lead_id)
    return db.scalar(stmt)


def create_lead(
    db: Session,
    payload: LeadCreate,
    *,
    actor: str = "system",
) -> Lead:
    """Persist a new lead and its LEAD_CREATED activity in one transaction."""
    if _find_duplicate_lead(db, email=payload.email, requirement=payload.requirement):
        raise DuplicateLeadError(
            "A lead with this email and identical requirement already exists."
        )

    data = payload.model_dump()
    data["status"] = payload.status.value
    lead = Lead(**data)
    try:
        db.add(lead)
        # Flush assigns lead.id within the open transaction before creating child activity
        db.flush()

        activity = LeadActivity(
            lead_id=lead.id,
            activity_type="LEAD_CREATED",
            description=f"Lead '{lead.name}' created from source '{lead.source}'.",
            activity_metadata={
                "source": lead.source,
                "initial_status": lead.status,
            },
            actor=actor,
        )
        db.add(activity)
        db.commit()
        db.refresh(lead)
        return lead
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to create lead: %s", exc.__class__.__name__)
        raise


def list_leads(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
    source: str | None = None,
    search: str | None = None,
) -> tuple[list[Lead], int]:
    """Return a paginated list of leads and total matching count."""
    filters = []

    if status and status.strip():
        filters.append(func.upper(Lead.status) == status.strip().upper())

    if source and source.strip():
        filters.append(func.lower(Lead.source) == source.strip().lower())

    if search and search.strip():
        escaped = _escape_like(search.strip())
        pattern = f"%{escaped}%"
        filters.append(
            or_(
                Lead.name.ilike(pattern, escape="\\"),
                Lead.email.ilike(pattern, escape="\\"),
            )
        )

    count_stmt = select(func.count()).select_from(Lead)
    items_stmt = select(Lead)

    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)

    total = int(db.scalar(count_stmt) or 0)
    items_stmt = (
        items_stmt.order_by(Lead.created_at.desc(), Lead.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = list(db.scalars(items_stmt).all())
    return items, total


def get_lead_by_id(db: Session, lead_id: int) -> Lead | None:
    """Fetch a single lead by primary key ID."""
    return db.get(Lead, lead_id)


def update_lead(
    db: Session,
    lead_id: int,
    payload: LeadUpdate,
    *,
    actor: str = "system",
) -> Lead | None:
    """Update fields on an existing lead and log meaningful changes atomically."""
    lead = db.get(Lead, lead_id)
    if lead is None:
        return None

    updates = payload.model_dump(exclude_unset=True)
    if "status" in updates and updates["status"] is not None:
        updates["status"] = updates["status"].value

    candidate_email = updates.get("email", lead.email)
    candidate_requirement = updates.get("requirement", lead.requirement)
    if (
        ("email" in updates or "requirement" in updates)
        and candidate_email
        and _find_duplicate_lead(
            db,
            email=candidate_email,
            requirement=candidate_requirement,
            exclude_lead_id=lead_id,
        )
    ):
        raise DuplicateLeadError(
            "Another lead with this email and identical requirement already exists."
        )

    old_status = lead.status
    status_changed = False
    changed_detail_fields: list[str] = []

    for field, new_value in updates.items():
        current_value = getattr(lead, field)
        if new_value == current_value:
            continue
        setattr(lead, field, new_value)
        if field == "status":
            status_changed = True
        else:
            changed_detail_fields.append(field)

    if not status_changed and not changed_detail_fields:
        return lead

    try:
        if status_changed:
            db.add(
                LeadActivity(
                    lead_id=lead.id,
                    activity_type="STATUS_CHANGED",
                    description=(
                        f"Lead status changed from '{old_status}' to '{lead.status}'."
                    ),
                    activity_metadata={
                        "old_status": old_status,
                        "new_status": lead.status,
                    },
                    actor=actor,
                )
            )

        if changed_detail_fields:
            sorted_fields = sorted(changed_detail_fields)
            db.add(
                LeadActivity(
                    lead_id=lead.id,
                    activity_type="LEAD_UPDATED",
                    description=(
                        f"Lead details updated ({', '.join(sorted_fields)})."
                    ),
                    activity_metadata={
                        "changed_fields": sorted_fields,
                    },
                    actor=actor,
                )
            )

        db.commit()
        db.refresh(lead)
        return lead
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to update lead %s: %s", lead_id, exc.__class__.__name__)
        raise


def delete_lead(db: Session, lead_id: int) -> bool:
    """Delete a lead by ID. Returns True if deleted, False if not found."""
    lead = db.get(Lead, lead_id)
    if lead is None:
        return False

    try:
        db.delete(lead)
        db.commit()
        return True
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to delete lead %s: %s", lead_id, exc.__class__.__name__)
        raise


def get_lead_analytics(db: Session) -> dict[str, object]:
    """Compute aggregated lead counts and latest AI qualification metrics."""
    total_leads = int(db.scalar(select(func.count()).select_from(Lead)) or 0)

    status_rows = db.execute(
        select(Lead.status, func.count(Lead.id)).group_by(Lead.status)
    ).all()
    by_status = {str(status): int(count) for status, count in status_rows}

    source_rows = db.execute(
        select(Lead.source, func.count(Lead.id)).group_by(Lead.source)
    ).all()
    by_source = {str(source): int(count) for source, count in source_rows}

    # Pick each lead's latest qualification using PostgreSQL DISTINCT ON
    latest_subq = (
        select(
            LeadQualification.lead_id,
            LeadQualification.score,
            LeadQualification.status,
        )
        .distinct(LeadQualification.lead_id)
        .order_by(
            LeadQualification.lead_id.asc(),
            desc(LeadQualification.created_at),
            desc(LeadQualification.id),
        )
        .subquery()
    )

    latest_rows = db.execute(
        select(latest_subq.c.status, latest_subq.c.score)
    ).all()

    by_priority: dict[str, int] = {"HOT": 0, "WARM": 0, "COLD": 0}
    scores: list[int] = []
    for priority_status, score in latest_rows:
        key = str(priority_status)
        by_priority[key] = by_priority.get(key, 0) + 1
        scores.append(int(score))

    qualified_leads = len(scores)
    average_score = round(sum(scores) / qualified_leads, 1) if qualified_leads else None

    return {
        "total_leads": total_leads,
        "qualified_leads": qualified_leads,
        "average_score": average_score,
        "by_status": by_status,
        "by_priority": by_priority,
        "by_source": by_source,
    }
