from datetime import datetime, timezone
import logging

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.lead import Lead
from app.models.lead_activity import LeadActivity
from app.models.lead_follow_up import LeadFollowUp
from app.models.lead_note import LeadNote
from app.models.user import User
from app.schemas.crm import (
    LeadFollowUpCreate,
    LeadFollowUpResponse,
    LeadFollowUpUpdate,
    LeadNoteResponse,
    ManualActivityCreate,
    ManualActivityType,
    ReminderStatus,
)
from app.services import audit_service
from app.services.qualification_service import LeadNotFoundError

logger = logging.getLogger("leadflow.crm_service")


class InvalidAssigneeError(Exception):
    """Raised when attempting to assign a lead or follow-up outside the active workspace."""


def _get_scoped_lead(db: Session, lead_id: int, agency_id: int) -> Lead:
    lead = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.agency_id == agency_id))
    if lead is None:
        raise LeadNotFoundError(f"Lead with id {lead_id} not found.")
    return lead


def _validate_agency_member(db: Session, user_id: int, agency_id: int) -> User:
    member = db.scalar(
        select(User).where(
            User.id == user_id,
            User.agency_id == agency_id,
            User.is_active.is_(True),
        )
    )
    if member is None:
        raise InvalidAssigneeError("Selected user is not an active member of this workspace.")
    return member


def assign_lead(
    db: Session,
    *,
    lead_id: int,
    agency_id: int,
    actor_user_id: int,
    assigned_to_user_id: int | None,
) -> Lead:
    lead = _get_scoped_lead(db, lead_id, agency_id)
    assignee_name = "Unassigned"
    if assigned_to_user_id is not None:
        assignee = _validate_agency_member(db, assigned_to_user_id, agency_id)
        assignee_name = assignee.full_name

    previous_user_id = lead.assigned_to_user_id
    if previous_user_id == assigned_to_user_id:
        return lead

    lead.assigned_to_user_id = assigned_to_user_id
    try:
        db.add(
            LeadActivity(
                lead_id=lead.id,
                activity_type="LEAD_ASSIGNED",
                description=f"Lead assigned to {assignee_name}.",
                activity_metadata={
                    "previous_user_id": previous_user_id,
                    "assigned_to_user_id": assigned_to_user_id,
                },
                actor=f"user:{actor_user_id}",
            )
        )
        audit_service.record_audit_event(
            db,
            agency_id=agency_id,
            user_id=actor_user_id,
            action="LEAD_ASSIGNED",
            resource_type="lead",
            resource_id=lead.id,
            details={"assigned_to_user_id": assigned_to_user_id},
        )
        db.commit()
        db.refresh(lead)
        return lead
    except SQLAlchemyError:
        db.rollback()
        raise


def list_lead_notes(
    db: Session,
    *,
    lead_id: int,
    agency_id: int,
) -> list[LeadNoteResponse]:
    _get_scoped_lead(db, lead_id, agency_id)
    rows = db.execute(
        select(LeadNote, User.full_name)
        .outerjoin(User, User.id == LeadNote.author_user_id)
        .where(LeadNote.lead_id == lead_id, LeadNote.agency_id == agency_id)
        .order_by(LeadNote.created_at.desc(), LeadNote.id.desc())
    ).all()
    return [
        LeadNoteResponse.model_validate(note).model_copy(
            update={"author_name": author_name}
        )
        for note, author_name in rows
    ]


def create_lead_note(
    db: Session,
    *,
    lead_id: int,
    agency_id: int,
    author_user_id: int,
    author_name: str,
    content: str,
) -> LeadNoteResponse:
    lead = _get_scoped_lead(db, lead_id, agency_id)
    note = LeadNote(
        lead_id=lead.id,
        agency_id=agency_id,
        author_user_id=author_user_id,
        content=content,
    )
    try:
        db.add(note)
        db.flush()
        db.add(
            LeadActivity(
                lead_id=lead.id,
                activity_type="NOTE_ADDED",
                description=f"Internal CRM note added by {author_name}.",
                activity_metadata={"note_id": note.id},
                actor=f"user:{author_user_id}",
            )
        )
        db.commit()
        db.refresh(note)
        return LeadNoteResponse.model_validate(note).model_copy(
            update={"author_name": author_name}
        )
    except SQLAlchemyError:
        db.rollback()
        raise


def delete_lead_note(
    db: Session,
    *,
    lead_id: int,
    note_id: int,
    agency_id: int,
) -> bool:
    note = db.scalar(
        select(LeadNote).where(
            LeadNote.id == note_id,
            LeadNote.lead_id == lead_id,
            LeadNote.agency_id == agency_id,
        )
    )
    if note is None:
        return False
    db.delete(note)
    db.commit()
    return True


def _serialize_follow_up(
    item: LeadFollowUp,
    *,
    lead_name: str | None = None,
    assigned_user_name: str | None = None,
) -> LeadFollowUpResponse:
    now = datetime.now(timezone.utc)
    due = item.due_at
    if due.tzinfo is None:
        due = due.replace(tzinfo=timezone.utc)
    is_overdue = item.reminder_status == ReminderStatus.PENDING.value and due < now
    return LeadFollowUpResponse.model_validate(item).model_copy(
        update={
            "lead_name": lead_name,
            "assigned_user_name": assigned_user_name,
            "is_overdue": is_overdue,
        }
    )


def list_follow_ups(
    db: Session,
    *,
    agency_id: int,
    lead_id: int | None = None,
    reminder_status: str | None = None,
    overdue_only: bool = False,
) -> list[LeadFollowUpResponse]:
    if lead_id is not None:
        _get_scoped_lead(db, lead_id, agency_id)

    stmt = (
        select(LeadFollowUp, Lead.name, User.full_name)
        .join(Lead, Lead.id == LeadFollowUp.lead_id)
        .outerjoin(User, User.id == LeadFollowUp.assigned_user_id)
        .where(LeadFollowUp.agency_id == agency_id)
    )
    if lead_id is not None:
        stmt = stmt.where(LeadFollowUp.lead_id == lead_id)
    if reminder_status and reminder_status.strip():
        stmt = stmt.where(
            LeadFollowUp.reminder_status == reminder_status.strip().upper()
        )
    if overdue_only:
        stmt = stmt.where(
            LeadFollowUp.reminder_status == ReminderStatus.PENDING.value,
            LeadFollowUp.due_at < datetime.now(timezone.utc),
        )
    stmt = stmt.order_by(LeadFollowUp.due_at.asc(), LeadFollowUp.id.asc())

    rows = db.execute(stmt).all()
    return [
        _serialize_follow_up(item, lead_name=lead_name, assigned_user_name=user_name)
        for item, lead_name, user_name in rows
    ]


def create_follow_up(
    db: Session,
    *,
    lead_id: int,
    agency_id: int,
    actor_user_id: int,
    payload: LeadFollowUpCreate,
) -> LeadFollowUpResponse:
    lead = _get_scoped_lead(db, lead_id, agency_id)
    assigned_id = payload.assigned_user_id or actor_user_id
    assigned_member = _validate_agency_member(db, assigned_id, agency_id)

    follow_up = LeadFollowUp(
        lead_id=lead.id,
        agency_id=agency_id,
        assigned_user_id=assigned_member.id,
        title=payload.title,
        due_at=payload.due_at,
        notes=payload.notes,
        reminder_status=ReminderStatus.PENDING.value,
    )
    lead.next_action = payload.title
    try:
        db.add(follow_up)
        db.flush()
        db.add(
            LeadActivity(
                lead_id=lead.id,
                activity_type="FOLLOW_UP_SCHEDULED",
                description=f"Follow-up '{payload.title}' scheduled for {payload.due_at.isoformat()}.",
                activity_metadata={
                    "follow_up_id": follow_up.id,
                    "assigned_user_id": assigned_member.id,
                },
                actor=f"user:{actor_user_id}",
            )
        )
        db.commit()
        db.refresh(follow_up)
        return _serialize_follow_up(
            follow_up,
            lead_name=lead.name,
            assigned_user_name=assigned_member.full_name,
        )
    except SQLAlchemyError:
        db.rollback()
        raise


def update_follow_up(
    db: Session,
    *,
    follow_up_id: int,
    agency_id: int,
    actor_user_id: int,
    payload: LeadFollowUpUpdate,
) -> LeadFollowUpResponse | None:
    follow_up = db.scalar(
        select(LeadFollowUp).where(
            LeadFollowUp.id == follow_up_id,
            LeadFollowUp.agency_id == agency_id,
        )
    )
    if follow_up is None:
        return None

    updates = payload.model_dump(exclude_unset=True)
    if "assigned_user_id" in updates and updates["assigned_user_id"] is not None:
        _validate_agency_member(db, updates["assigned_user_id"], agency_id)

    if "reminder_status" in updates and updates["reminder_status"] is not None:
        new_status = updates["reminder_status"].value
        updates["reminder_status"] = new_status
        if new_status == ReminderStatus.COMPLETED.value and follow_up.completed_at is None:
            follow_up.completed_at = datetime.now(timezone.utc)
        elif new_status == ReminderStatus.PENDING.value:
            follow_up.completed_at = None

    old_status = follow_up.reminder_status
    for k, v in updates.items():
        setattr(follow_up, k, v)

    try:
        if (
            old_status != ReminderStatus.COMPLETED.value
            and follow_up.reminder_status == ReminderStatus.COMPLETED.value
        ):
            db.add(
                LeadActivity(
                    lead_id=follow_up.lead_id,
                    activity_type="FOLLOW_UP_COMPLETED",
                    description=f"Completed follow-up '{follow_up.title}'.",
                    activity_metadata={"follow_up_id": follow_up.id},
                    actor=f"user:{actor_user_id}",
                )
            )
        db.commit()
        db.refresh(follow_up)
        lead = db.get(Lead, follow_up.lead_id)
        assignee = (
            db.get(User, follow_up.assigned_user_id)
            if follow_up.assigned_user_id
            else None
        )
        return _serialize_follow_up(
            follow_up,
            lead_name=lead.name if lead else None,
            assigned_user_name=assignee.full_name if assignee else None,
        )
    except SQLAlchemyError:
        db.rollback()
        raise


def log_manual_activity(
    db: Session,
    *,
    lead_id: int,
    agency_id: int,
    actor_user_id: int,
    payload: ManualActivityCreate,
) -> LeadActivity:
    lead = _get_scoped_lead(db, lead_id, agency_id)
    now = datetime.now(timezone.utc)
    if payload.activity_type in (
        ManualActivityType.CALL,
        ManualActivityType.EMAIL,
        ManualActivityType.MEETING,
    ):
        lead.last_contacted_at = now

    activity = LeadActivity(
        lead_id=lead.id,
        activity_type=payload.activity_type.value,
        description=payload.description,
        activity_metadata={
            "manual": True,
            "outcome": payload.outcome,
        }
        if payload.outcome
        else {"manual": True},
        actor=f"user:{actor_user_id}",
    )
    try:
        db.add(activity)
        db.commit()
        db.refresh(activity)
        return activity
    except SQLAlchemyError:
        db.rollback()
        raise
