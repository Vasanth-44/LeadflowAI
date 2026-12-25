from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    RequestPrincipal,
    get_auth_context,
    require_user_or_internal_service,
)
from app.database import get_db
from app.schemas.notification import (
    LeadNotificationResponse,
    NotificationCompleteRequest,
    NotificationPrepareRequest,
    NotificationPrepareResponse,
)
from app.services import notification_service
from app.services.qualification_service import LeadNotFoundError

router = APIRouter(prefix="/api/v1", tags=["Lead Notifications"])


@router.post(
    "/leads/{lead_id}/notifications/prepare",
    response_model=NotificationPrepareResponse,
    status_code=status.HTTP_200_OK,
    summary="Idempotently check or reserve a lead notification",
)
def prepare_lead_notification_endpoint(
    payload: NotificationPrepareRequest,
    lead_id: int = Path(..., ge=1),
    principal: RequestPrincipal = Depends(require_user_or_internal_service),
    db: Session = Depends(get_db),
) -> NotificationPrepareResponse:
    """Reserve a notification send so workflow retries never send duplicate customer emails."""
    try:
        record, should_send = notification_service.prepare_notification(
            db,
            lead_id,
            payload,
            agency_id=principal.agency_id,
        )
        return NotificationPrepareResponse(
            should_send=should_send,
            notification=LeadNotificationResponse.model_validate(record),
        )
    except LeadNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead with id {lead_id} not found",
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to prepare notification record",
        ) from exc


@router.patch(
    "/notifications/{notification_id}",
    response_model=LeadNotificationResponse,
    status_code=status.HTTP_200_OK,
    summary="Record delivery outcome for a notification attempt",
)
def record_notification_result_endpoint(
    payload: NotificationCompleteRequest,
    notification_id: int = Path(..., ge=1),
    principal: RequestPrincipal = Depends(require_user_or_internal_service),
    db: Session = Depends(get_db),
) -> LeadNotificationResponse:
    """Update notification status (SENT or FAILED) and log a LeadActivity audit record."""
    actor = "n8n" if principal.is_internal_service else f"user:{principal.user.id}" if principal.user else "system"
    try:
        record = notification_service.record_notification_result(
            db,
            notification_id,
            payload,
            agency_id=principal.agency_id,
            actor=actor,
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to record notification outcome",
        ) from exc

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Notification with id {notification_id} not found",
        )
    return LeadNotificationResponse.model_validate(record)


@router.get(
    "/leads/{lead_id}/notifications",
    response_model=list[LeadNotificationResponse],
    status_code=status.HTTP_200_OK,
    summary="List delivery attempts and notification status for a lead",
)
def list_lead_notifications_endpoint(
    lead_id: int = Path(..., ge=1),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[LeadNotificationResponse]:
    """Return all recorded customer/business notification attempts for a tenant-scoped lead."""
    try:
        records = notification_service.list_lead_notifications(
            db,
            lead_id,
            agency_id=ctx.agency.id,
        )
        return [LeadNotificationResponse.model_validate(item) for item in records]
    except LeadNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead with id {lead_id} not found",
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve lead notifications",
        ) from exc


@router.post(
    "/leads/{lead_id}/notifications/{notification_id}/retry",
    response_model=LeadNotificationResponse,
    status_code=status.HTTP_200_OK,
    summary="Retry a failed or pending email notification via configured SMTP",
)
def retry_lead_notification_endpoint(
    lead_id: int = Path(..., ge=1),
    notification_id: int = Path(..., ge=1),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> LeadNotificationResponse:
    try:
        record = notification_service.retry_customer_notification(
            db,
            lead_id=lead_id,
            notification_id=notification_id,
            agency_id=ctx.agency.id,
            actor=f"user:{ctx.user.id}",
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retry notification delivery",
        ) from exc
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found",
        )
    return LeadNotificationResponse.model_validate(record)
