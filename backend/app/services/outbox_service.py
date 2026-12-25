from datetime import datetime, timedelta, timezone
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.lead import Lead
from app.models.outbox_event import OutboxEvent
from app.services import qualification_service
from app.services.qualification_service import LeadNotFoundError, QualificationAnalysisError

logger = logging.getLogger("leadflow.outbox_service")


def enqueue_event(
    db: Session,
    *,
    agency_id: int,
    lead_id: int | None,
    event_type: str,
    idempotency_key: str,
    payload: dict[str, Any],
    commit: bool = False,
) -> OutboxEvent:
    """Enqueue a transactional outbox event safely (idempotent on idempotency_key)."""
    existing = db.scalar(
        select(OutboxEvent).where(OutboxEvent.idempotency_key == idempotency_key)
    )
    if existing is not None:
        return existing

    event = OutboxEvent(
        agency_id=agency_id,
        lead_id=lead_id,
        event_type=event_type,
        idempotency_key=idempotency_key,
        payload=dict(payload),
        status="PENDING",
    )
    db.add(event)
    if commit:
        try:
            db.commit()
            db.refresh(event)
        except IntegrityError:
            db.rollback()
            existing = db.scalar(
                select(OutboxEvent).where(OutboxEvent.idempotency_key == idempotency_key)
            )
            if existing is not None:
                return existing
            raise
    return event


def list_outbox_events(
    db: Session,
    *,
    agency_id: int,
    status_filter: str | None = None,
    limit: int = 50,
) -> list[OutboxEvent]:
    stmt = select(OutboxEvent).where(OutboxEvent.agency_id == agency_id)
    if status_filter and status_filter.strip():
        stmt = stmt.where(OutboxEvent.status == status_filter.strip().upper())
    stmt = stmt.order_by(OutboxEvent.created_at.desc(), OutboxEvent.id.desc()).limit(limit)
    return list(db.scalars(stmt).all())


def retry_outbox_event(
    db: Session,
    *,
    event_id: int,
    agency_id: int,
) -> OutboxEvent | None:
    ev = db.scalar(
        select(OutboxEvent).where(
            OutboxEvent.id == event_id,
            OutboxEvent.agency_id == agency_id,
        )
    )
    if ev is None:
        return None
    ev.status = "PENDING"
    ev.next_attempt_at = datetime.now(timezone.utc)
    if ev.attempts >= ev.max_attempts:
        ev.max_attempts = ev.attempts + 1
    ev.last_error = None
    db.commit()
    db.refresh(ev)
    return ev


def process_pending_outbox_events(
    db: Session,
    *,
    agency_id: int | None = None,
    limit: int = 10,
) -> dict[str, int]:
    """Process due PENDING outbox events with exponential backoff & DEAD_LETTER."""
    now = datetime.now(timezone.utc)
    stmt = select(OutboxEvent).where(
        OutboxEvent.status == "PENDING",
        OutboxEvent.next_attempt_at <= now,
    )
    if agency_id is not None:
        stmt = stmt.where(OutboxEvent.agency_id == agency_id)
    stmt = stmt.order_by(OutboxEvent.next_attempt_at.asc(), OutboxEvent.id.asc()).limit(limit)
    events = list(db.scalars(stmt).all())

    stats = {"processed": 0, "succeeded": 0, "failed": 0, "dead_lettered": 0}
    for ev in events:
        ev_id = ev.id
        ev_agency_id = ev.agency_id
        ev_type = ev.event_type
        ev_lead_id = ev.lead_id
        ev_payload = dict(ev.payload or {})
        stats["processed"] += 1

        try:
            if ev_type == "LEAD_QUALIFICATION_REQUESTED":
                target_lead_id = int(ev_payload.get("lead_id") or ev_lead_id or 0)
                qualification_service.qualify_lead(
                    db, target_lead_id, agency_id=ev_agency_id
                )
            else:
                logger.info("Skipping unknown outbox event_type=%s", ev_type)

            # Re-fetch after sub-service commit/rollback
            refreshed = db.get(OutboxEvent, ev_id)
            if refreshed is not None:
                refreshed.attempts += 1
                refreshed.status = "COMPLETED"
                refreshed.processed_at = datetime.now(timezone.utc)
                refreshed.last_error = None
                db.commit()
            stats["succeeded"] += 1
        except (QualificationAnalysisError, LeadNotFoundError, SQLAlchemyError, ValueError) as exc:
            db.rollback()
            refreshed = db.get(OutboxEvent, ev_id)
            if refreshed is not None:
                refreshed.attempts += 1
                refreshed.last_error = str(exc)[:500]
                if refreshed.attempts >= refreshed.max_attempts:
                    refreshed.status = "DEAD_LETTER"
                    stats["dead_lettered"] += 1
                else:
                    refreshed.status = "PENDING"
                    backoff_seconds = 30 * (2 ** (refreshed.attempts - 1))
                    refreshed.next_attempt_at = datetime.now(timezone.utc) + timedelta(
                        seconds=backoff_seconds
                    )
                if refreshed.lead_id and ev_type == "LEAD_QUALIFICATION_REQUESTED":
                    lead = db.get(Lead, refreshed.lead_id)
                    if lead is not None:
                        lead.ai_status = "FAILED"
                db.commit()
            stats["failed"] += 1

    return stats
