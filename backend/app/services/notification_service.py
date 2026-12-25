from datetime import datetime, timezone
from email.message import EmailMessage
import json
import logging
import smtplib

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_secret
from app.models.integration import Integration
from app.models.lead import Lead
from app.models.lead_activity import LeadActivity
from app.models.lead_notification import LeadNotification
from app.schemas.notification import (
    NotificationCompleteRequest,
    NotificationPrepareRequest,
    NotificationStatus,
)
from app.services.integration_service import _encryption_secret
from app.services.qualification_service import LeadNotFoundError

logger = logging.getLogger("leadflow.notification_service")


def prepare_notification(
    db: Session,
    lead_id: int,
    payload: NotificationPrepareRequest,
    *,
    agency_id: int | None = None,
) -> tuple[LeadNotification, bool]:
    """Reserve or check an idempotent notification send for a lead.

    Returns (notification, should_send). If status is already SENT,
    should_send is False so webhook retries do not send duplicate emails.
    """
    lead = db.get(Lead, lead_id)
    if lead is None or (agency_id is not None and lead.agency_id != agency_id):
        raise LeadNotFoundError(f"Lead with id {lead_id} not found.")

    existing = db.scalar(
        select(LeadNotification).where(
            LeadNotification.idempotency_key == payload.idempotency_key
        )
    )
    if existing is not None:
        should_send = existing.status != NotificationStatus.SENT.value
        return existing, should_send

    notification = LeadNotification(
        lead_id=lead.id,
        agency_id=lead.agency_id,
        channel=payload.channel.strip().lower(),
        notification_type=payload.notification_type.strip().upper(),
        recipient=payload.recipient.strip().lower() if payload.recipient else lead.email,
        status=NotificationStatus.PENDING.value,
        idempotency_key=payload.idempotency_key.strip(),
        attempts=0,
    )
    try:
        db.add(notification)
        db.commit()
        db.refresh(notification)
        return notification, True
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(LeadNotification).where(
                LeadNotification.idempotency_key == payload.idempotency_key
            )
        )
        if existing is not None:
            return existing, existing.status != NotificationStatus.SENT.value
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to prepare notification: %s", exc.__class__.__name__)
        raise


def record_notification_result(
    db: Session,
    notification_id: int,
    payload: NotificationCompleteRequest,
    *,
    agency_id: int | None = None,
    actor: str = "n8n",
) -> LeadNotification | None:
    """Update notification delivery status and log an audit activity atomically."""
    notification = db.get(LeadNotification, notification_id)
    if notification is None or (agency_id is not None and notification.agency_id != agency_id):
        return None

    notification.attempts += 1
    notification.status = payload.status.value
    if payload.status == NotificationStatus.SENT:
        notification.sent_at = datetime.now(timezone.utc)
        notification.last_error = None
        activity_type = "NOTIFICATION_SENT"
        description = (
            f"{notification.notification_type} via {notification.channel} "
            f"delivered (attempt #{notification.attempts})."
        )
    else:
        notification.last_error = (payload.last_error or "Delivery failed")[:1000]
        activity_type = "NOTIFICATION_FAILED"
        description = (
            f"{notification.notification_type} via {notification.channel} "
            f"failed on attempt #{notification.attempts}."
        )

    try:
        db.add(
            LeadActivity(
                lead_id=notification.lead_id,
                activity_type=activity_type,
                description=description,
                activity_metadata={
                    "notification_id": notification.id,
                    "channel": notification.channel,
                    "notification_type": notification.notification_type,
                    "status": notification.status,
                    "attempts": notification.attempts,
                },
                actor=actor,
            )
        )
        db.commit()
        db.refresh(notification)
        return notification
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to record notification result: %s", exc.__class__.__name__)
        raise


def list_lead_notifications(
    db: Session,
    lead_id: int,
    *,
    agency_id: int | None = None,
) -> list[LeadNotification]:
    """Return notification records for a lead, newest first."""
    stmt_exists = select(Lead.id).where(Lead.id == lead_id)
    if agency_id is not None:
        stmt_exists = stmt_exists.where(Lead.agency_id == agency_id)
    exists = db.scalar(stmt_exists)
    if exists is None:
        raise LeadNotFoundError(f"Lead with id {lead_id} not found.")

    stmt = (
        select(LeadNotification)
        .where(LeadNotification.lead_id == lead_id)
        .order_by(LeadNotification.created_at.desc(), LeadNotification.id.desc())
    )
    return list(db.scalars(stmt).all())


def _resolve_smtp_settings(db: Session, agency_id: int) -> tuple[str, int, str, str | None, str | None]:
    integration = db.scalar(
        select(Integration).where(
            Integration.agency_id == agency_id,
            Integration.provider == "smtp",
            Integration.status == "CONNECTED",
        )
    )
    if integration is not None:
        meta = integration.config_metadata or {}
        host = str(meta.get("host") or settings.smtp_host)
        port = int(meta.get("port") or settings.smtp_port)
        from_email = str(meta.get("from_email") or settings.smtp_from_email)
        username: str | None = None
        password: str | None = None
        if integration.encrypted_credentials:
            raw_json = decrypt_secret(integration.encrypted_credentials, _encryption_secret())
            if raw_json:
                creds = json.loads(raw_json)
                username = creds.get("username")
                password = creds.get("password")
        return host, port, from_email, username, password

    pwd = settings.smtp_password.get_secret_value() if settings.smtp_password else None
    return settings.smtp_host, settings.smtp_port, settings.smtp_from_email, settings.smtp_user, pwd


def retry_customer_notification(
    db: Session,
    *,
    lead_id: int,
    notification_id: int,
    agency_id: int,
    actor: str = "system",
) -> LeadNotification | None:
    """Retry sending a failed or pending email notification via configured SMTP."""
    notification = db.scalar(
        select(LeadNotification).where(
            LeadNotification.id == notification_id,
            LeadNotification.lead_id == lead_id,
            LeadNotification.agency_id == agency_id,
        )
    )
    if notification is None:
        return None
    if notification.status == NotificationStatus.SENT.value:
        return notification

    lead = db.get(Lead, lead_id)
    recipient = notification.recipient or (lead.email if lead else None)
    if not recipient:
        return record_notification_result(
            db,
            notification.id,
            NotificationCompleteRequest(
                status=NotificationStatus.FAILED,
                last_error="Lead has no recipient email address",
            ),
            agency_id=agency_id,
            actor=actor,
        )

    host, port, from_email, username, password = _resolve_smtp_settings(db, agency_id)
    msg = EmailMessage()
    msg["Subject"] = "We received your inquiry — LEADFLOW AI"
    msg["From"] = from_email
    msg["To"] = recipient
    lead_name = lead.name if lead else "there"
    msg.set_content(
        f"Hello {lead_name},\n\n"
        "Thank you for contacting us. Your inquiry has been received and our team is reviewing your requirements.\n\n"
        "Best regards,\nLEADFLOW AI Team\n"
    )
    try:
        with smtplib.SMTP(host, port, timeout=5) as smtp:
            if username and password:
                smtp.starttls()
                smtp.login(username, password)
            smtp.send_message(msg)
        return record_notification_result(
            db,
            notification.id,
            NotificationCompleteRequest(status=NotificationStatus.SENT),
            agency_id=agency_id,
            actor=actor,
        )
    except Exception as exc:
        return record_notification_result(
            db,
            notification.id,
            NotificationCompleteRequest(
                status=NotificationStatus.FAILED,
                last_error=f"SMTP delivery failed ({exc.__class__.__name__})",
            ),
            agency_id=agency_id,
            actor=actor,
        )
