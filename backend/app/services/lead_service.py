import csv
from datetime import date, datetime, time, timezone
import io
import logging

from sqlalchemy import desc, func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.lead import Lead
from app.models.lead_activity import LeadActivity
from app.models.lead_follow_up import LeadFollowUp
from app.models.lead_qualification import LeadQualification
from app.models.outbox_event import OutboxEvent
from app.models.user import User
from app.schemas.lead import LeadCreate, LeadUpdate
from app.services import audit_service, workspace_service

logger = logging.getLogger("leadflow.lead_service")


class DuplicateLeadError(Exception):
    """Raised when an identical lead submission already exists."""


def _actor_user_id(actor: str) -> int | None:
    if actor.startswith("user:"):
        raw = actor.split(":", 1)[1]
        if raw.isdigit():
            return int(raw)
    return None


def _escape_like(value: str) -> str:
    """Escape SQL LIKE/ILIKE wildcard characters so user search input is literal."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _find_duplicate_lead(
    db: Session,
    *,
    agency_id: int,
    email: str | None,
    requirement: str,
    exclude_lead_id: int | None = None,
) -> Lead | None:
    """Detect duplicate submissions sharing the same workspace, email, and requirement."""
    if not email:
        return None

    stmt = select(Lead).where(
        Lead.agency_id == agency_id,
        func.lower(Lead.email) == email.strip().lower(),
        func.lower(func.trim(Lead.requirement)) == requirement.strip().lower(),
    )
    if exclude_lead_id is not None:
        stmt = stmt.where(Lead.id != exclude_lead_id)
    return db.scalar(stmt)


def create_lead_with_idempotency(
    db: Session,
    payload: LeadCreate,
    *,
    agency_id: int | None = None,
    actor: str = "system",
) -> tuple[Lead, bool]:
    """Persist a new lead + LEAD_CREATED activity atomically, honoring idempotency_key.

    Returns (lead, is_replay). When agency_id is supplied from an authenticated
    session principal, payload.agency_slug is ignored to enforce tenant isolation.
    """
    resolved_agency_id = (
        agency_id
        if agency_id is not None
        else workspace_service.resolve_agency(db, payload.agency_slug).id
    )

    if payload.idempotency_key:
        existing_idempotent = db.scalar(
            select(Lead).where(
                Lead.agency_id == resolved_agency_id,
                Lead.idempotency_key == payload.idempotency_key,
            )
        )
        if existing_idempotent is not None:
            return existing_idempotent, True

    if _find_duplicate_lead(
        db,
        agency_id=resolved_agency_id,
        email=payload.email,
        requirement=payload.requirement,
    ):
        raise DuplicateLeadError(
            "A lead with this email and identical requirement already exists."
        )

    data = payload.model_dump(exclude={"agency_slug"})
    data["status"] = payload.status.value
    data["agency_id"] = resolved_agency_id
    data["source_id"] = workspace_service.resolve_source_id(
        db, resolved_agency_id, payload.source
    )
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
                "agency_id": resolved_agency_id,
            },
            actor=actor,
        )
        db.add(activity)
        db.add(
            OutboxEvent(
                agency_id=resolved_agency_id,
                lead_id=lead.id,
                event_type="LEAD_QUALIFICATION_REQUESTED",
                idempotency_key=f"qualify:lead:{lead.id}:initial",
                payload={"lead_id": lead.id, "agency_id": resolved_agency_id},
                status="PENDING",
            )
        )
        audit_service.record_audit_event(
            db,
            agency_id=resolved_agency_id,
            user_id=_actor_user_id(actor),
            action="LEAD_CREATED",
            resource_type="lead",
            resource_id=lead.id,
            details={"source": lead.source},
        )
        db.commit()
        db.refresh(lead)
        return lead, False
    except IntegrityError as exc:
        db.rollback()
        if payload.idempotency_key:
            existing_idempotent = db.scalar(
                select(Lead).where(
                    Lead.agency_id == resolved_agency_id,
                    Lead.idempotency_key == payload.idempotency_key,
                )
            )
            if existing_idempotent is not None:
                return existing_idempotent, True
        logger.error("Integrity error creating lead: %s", exc.__class__.__name__)
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to create lead: %s", exc.__class__.__name__)
        raise


def create_lead(
    db: Session,
    payload: LeadCreate,
    *,
    agency_id: int | None = None,
    actor: str = "system",
) -> Lead:
    """Persist a new lead and its LEAD_CREATED activity in one transaction."""
    lead, _ = create_lead_with_idempotency(db, payload, agency_id=agency_id, actor=actor)
    return lead


def _latest_qualification_subquery():
    """Return a PostgreSQL DISTINCT ON subquery selecting each lead's latest qualification."""
    return (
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


def get_latest_qualification_map(
    db: Session,
    lead_ids: list[int],
) -> dict[int, tuple[int, str]]:
    """Fetch latest (score, status) for a batch of lead IDs in a single query."""
    if not lead_ids:
        return {}
    latest_subq = _latest_qualification_subquery()
    rows = db.execute(
        select(latest_subq.c.lead_id, latest_subq.c.score, latest_subq.c.status).where(
            latest_subq.c.lead_id.in_(lead_ids)
        )
    ).all()
    return {int(lid): (int(score), str(status)) for lid, score, status in rows}


def _build_lead_filters(
    *,
    resolved_agency_id: int,
    status: str | None = None,
    source: str | None = None,
    search: str | None = None,
    assigned_to_user_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list:
    filters = [Lead.agency_id == resolved_agency_id]

    if status and status.strip():
        filters.append(func.upper(Lead.status) == status.strip().upper())

    if source and source.strip():
        filters.append(func.lower(Lead.source) == source.strip().lower())

    if assigned_to_user_id is not None:
        if assigned_to_user_id == 0:
            filters.append(Lead.assigned_to_user_id.is_(None))
        else:
            filters.append(Lead.assigned_to_user_id == assigned_to_user_id)

    if date_from is not None:
        start_dt = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        filters.append(Lead.created_at >= start_dt)

    if date_to is not None:
        end_dt = datetime.combine(date_to, time.max, tzinfo=timezone.utc)
        filters.append(Lead.created_at <= end_dt)

    if search and search.strip():
        escaped = _escape_like(search.strip())
        pattern = f"%{escaped}%"
        filters.append(
            or_(
                Lead.name.ilike(pattern, escape="\\"),
                Lead.email.ilike(pattern, escape="\\"),
                Lead.company.ilike(pattern, escape="\\"),
            )
        )
    return filters


def list_leads(
    db: Session,
    *,
    agency_id: int | None = None,
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
    source: str | None = None,
    priority: str | None = None,
    search: str | None = None,
    assigned_to_user_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> tuple[list[Lead], int]:
    """Return a paginated list of workspace-scoped leads and total matching count."""
    resolved_agency_id = agency_id or workspace_service.resolve_agency(db).id
    filters = _build_lead_filters(
        resolved_agency_id=resolved_agency_id,
        status=status,
        source=source,
        search=search,
        assigned_to_user_id=assigned_to_user_id,
        date_from=date_from,
        date_to=date_to,
    )

    needs_priority_join = bool(priority and priority.strip())
    if needs_priority_join:
        latest_subq = _latest_qualification_subquery()
        normalized_priority = priority.strip().upper()
        count_stmt = (
            select(func.count())
            .select_from(Lead)
            .outerjoin(latest_subq, Lead.id == latest_subq.c.lead_id)
        )
        items_stmt = select(Lead).outerjoin(latest_subq, Lead.id == latest_subq.c.lead_id)
        if normalized_priority == "UNQUALIFIED":
            filters.append(latest_subq.c.status.is_(None))
        else:
            filters.append(func.upper(latest_subq.c.status) == normalized_priority)
    else:
        count_stmt = select(func.count()).select_from(Lead)
        items_stmt = select(Lead)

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


def get_lead_by_id(
    db: Session,
    lead_id: int,
    *,
    agency_id: int | None = None,
) -> Lead | None:
    """Fetch a single lead scoped to the active agency."""
    resolved_agency_id = agency_id or workspace_service.resolve_agency(db).id
    return db.scalar(
        select(Lead).where(Lead.id == lead_id, Lead.agency_id == resolved_agency_id)
    )


def update_lead(
    db: Session,
    lead_id: int,
    payload: LeadUpdate,
    *,
    agency_id: int | None = None,
    actor: str = "system",
) -> Lead | None:
    """Update fields on an existing lead and log meaningful changes atomically."""
    resolved_agency_id = agency_id or workspace_service.resolve_agency(db).id
    lead = db.scalar(
        select(Lead).where(Lead.id == lead_id, Lead.agency_id == resolved_agency_id)
    )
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
            agency_id=lead.agency_id,
            email=candidate_email,
            requirement=candidate_requirement,
            exclude_lead_id=lead_id,
        )
    ):
        raise DuplicateLeadError(
            "Another lead with this email and identical requirement already exists."
        )

    if "source" in updates and updates["source"]:
        lead.source_id = workspace_service.resolve_source_id(
            db, lead.agency_id, updates["source"]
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


def delete_lead(
    db: Session,
    lead_id: int,
    *,
    agency_id: int | None = None,
    actor_user_id: int | None = None,
) -> bool:
    """Delete a workspace-scoped lead by ID. Returns True if deleted, False if not found."""
    resolved_agency_id = agency_id or workspace_service.resolve_agency(db).id
    lead = db.scalar(
        select(Lead).where(Lead.id == lead_id, Lead.agency_id == resolved_agency_id)
    )
    if lead is None:
        return False

    try:
        audit_service.record_audit_event(
            db,
            agency_id=resolved_agency_id,
            user_id=actor_user_id,
            action="LEAD_DELETED",
            resource_type="lead",
            resource_id=lead.id,
            details={"source": lead.source},
        )
        db.delete(lead)
        db.commit()
        return True
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to delete lead %s: %s", lead_id, exc.__class__.__name__)
        raise


def _csv_safe_cell(value: object) -> str:
    """Neutralize spreadsheet formula injection when exporting CSV cells."""
    if value is None:
        return ""
    text_val = str(value)
    if text_val and text_val[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text_val
    return text_val


def export_leads_csv(
    db: Session,
    *,
    agency_id: int,
    status: str | None = None,
    source: str | None = None,
    priority: str | None = None,
    search: str | None = None,
    assigned_to_user_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> str:
    """Export filtered workspace-scoped leads as safe CSV text."""
    items, _ = list_leads(
        db,
        agency_id=agency_id,
        page=1,
        page_size=2000,
        status=status,
        source=source,
        priority=priority,
        search=search,
        assigned_to_user_id=assigned_to_user_id,
        date_from=date_from,
        date_to=date_to,
    )
    qual_map = get_latest_qualification_map(db, [item.id for item in items])
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "ID",
            "Name",
            "Email",
            "Phone",
            "Company",
            "Source",
            "Pipeline Status",
            "AI Priority",
            "AI Score",
            "Budget",
            "Currency",
            "Timeline",
            "Created At",
        ]
    )
    for item in items:
        latest = qual_map.get(item.id)
        writer.writerow(
            [
                item.id,
                _csv_safe_cell(item.name),
                _csv_safe_cell(item.email),
                _csv_safe_cell(item.phone),
                _csv_safe_cell(item.company),
                _csv_safe_cell(item.source),
                _csv_safe_cell(item.status),
                _csv_safe_cell(latest[1] if latest else "UNQUALIFIED"),
                latest[0] if latest else "",
                str(item.budget) if item.budget is not None else "",
                _csv_safe_cell(item.budget_currency),
                _csv_safe_cell(item.timeline),
                item.created_at.isoformat(),
            ]
        )
    return buf.getvalue()


def get_lead_analytics(
    db: Session,
    *,
    agency_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    source: str | None = None,
) -> dict[str, object]:
    """Compute workspace-scoped lead counts, conversion metrics, follow-ups, and AI stats."""
    resolved_agency_id = agency_id or workspace_service.resolve_agency(db).id
    lead_filters = _build_lead_filters(
        resolved_agency_id=resolved_agency_id,
        source=source,
        date_from=date_from,
        date_to=date_to,
    )

    total_leads = int(
        db.scalar(select(func.count()).select_from(Lead).where(*lead_filters)) or 0
    )

    status_rows = db.execute(
        select(Lead.status, func.count(Lead.id))
        .where(*lead_filters)
        .group_by(Lead.status)
    ).all()
    by_status = {str(status_val): int(count) for status_val, count in status_rows}

    won_count = by_status.get("WON", 0) + by_status.get("CONVERTED", 0)
    lost_count = by_status.get("LOST", 0) + by_status.get("DISQUALIFIED", 0)
    conversion_rate = round((won_count / total_leads) * 100.0, 1) if total_leads else 0.0

    source_rows = db.execute(
        select(Lead.source, func.count(Lead.id))
        .where(*lead_filters)
        .group_by(Lead.source)
    ).all()
    by_source = {str(src_val): int(count) for src_val, count in source_rows}

    latest_subq = _latest_qualification_subquery()
    latest_rows = db.execute(
        select(latest_subq.c.status, latest_subq.c.score)
        .join(Lead, Lead.id == latest_subq.c.lead_id)
        .where(*lead_filters)
    ).all()

    by_priority: dict[str, int] = {"HOT": 0, "WARM": 0, "COLD": 0}
    score_distribution: dict[str, int] = {"80-100": 0, "50-79": 0, "0-49": 0}
    scores: list[int] = []
    for priority_status, score in latest_rows:
        key = str(priority_status)
        numeric_score = int(score)
        by_priority[key] = by_priority.get(key, 0) + 1
        scores.append(numeric_score)
        if numeric_score >= 80:
            score_distribution["80-100"] += 1
        elif numeric_score >= 50:
            score_distribution["50-79"] += 1
        else:
            score_distribution["0-49"] += 1

    qualified_leads = len(scores)
    average_score = round(sum(scores) / qualified_leads, 1) if qualified_leads else None

    now = datetime.now(timezone.utc)
    follow_up_rows = db.execute(
        select(LeadFollowUp.reminder_status, LeadFollowUp.due_at).where(
            LeadFollowUp.agency_id == resolved_agency_id
        )
    ).all()
    follow_ups_pending = 0
    follow_ups_completed = 0
    follow_ups_overdue = 0
    for rem_status, due_at in follow_up_rows:
        if rem_status == "COMPLETED":
            follow_ups_completed += 1
        elif rem_status == "PENDING":
            follow_ups_pending += 1
            due_cmp = due_at if due_at.tzinfo else due_at.replace(tzinfo=timezone.utc)
            if due_cmp < now:
                follow_ups_overdue += 1

    owner_rows = db.execute(
        select(
            Lead.assigned_to_user_id,
            User.full_name,
            Lead.status,
            func.count(Lead.id),
        )
        .outerjoin(User, User.id == Lead.assigned_to_user_id)
        .where(*lead_filters)
        .group_by(Lead.assigned_to_user_id, User.full_name, Lead.status)
    ).all()
    owner_map: dict[int | None, dict[str, object]] = {}
    for uid, uname, st, cnt in owner_rows:
        bucket = owner_map.setdefault(
            uid,
            {
                "user_id": uid,
                "full_name": str(uname) if uname else "Unassigned",
                "lead_count": 0,
                "won_count": 0,
            },
        )
        bucket["lead_count"] = int(bucket["lead_count"]) + int(cnt)
        if st in ("WON", "CONVERTED"):
            bucket["won_count"] = int(bucket["won_count"]) + int(cnt)
    owner_breakdown = sorted(
        owner_map.values(),
        key=lambda x: (-int(x["lead_count"]), str(x["full_name"])),
    )

    recent_rows = db.execute(
        select(
            LeadActivity.id,
            LeadActivity.lead_id,
            Lead.name,
            LeadActivity.activity_type,
            LeadActivity.description,
            LeadActivity.actor,
            LeadActivity.created_at,
        )
        .join(Lead, Lead.id == LeadActivity.lead_id)
        .where(Lead.agency_id == resolved_agency_id)
        .order_by(LeadActivity.created_at.desc(), LeadActivity.id.desc())
        .limit(8)
    ).all()
    recent_activities = [
        {
            "id": int(row.id),
            "lead_id": int(row.lead_id),
            "lead_name": str(row.name),
            "activity_type": str(row.activity_type),
            "description": str(row.description),
            "actor": str(row.actor),
            "created_at": row.created_at,
        }
        for row in recent_rows
    ]

    return {
        "total_leads": total_leads,
        "qualified_leads": qualified_leads,
        "average_score": average_score,
        "won_count": won_count,
        "lost_count": lost_count,
        "conversion_rate": conversion_rate,
        "follow_ups_pending": follow_ups_pending,
        "follow_ups_completed": follow_ups_completed,
        "follow_ups_overdue": follow_ups_overdue,
        "by_status": by_status,
        "by_priority": by_priority,
        "by_source": by_source,
        "score_distribution": score_distribution,
        "owner_breakdown": owner_breakdown,
        "recent_activities": recent_activities,
    }
