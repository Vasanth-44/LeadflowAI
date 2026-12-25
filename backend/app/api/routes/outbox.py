from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    RequestPrincipal,
    get_auth_context,
    require_roles,
    require_user_or_internal_service,
)
from app.database import get_db
from app.schemas.crm import OutboxEventResponse, OutboxProcessResponse
from app.services import outbox_service

router = APIRouter(prefix="/api/v1/outbox", tags=["Outbox & Reliability"])


@router.get(
    "",
    response_model=list[OutboxEventResponse],
    status_code=status.HTTP_200_OK,
    summary="List outbox events scoped to the workspace",
)
def list_outbox_events_endpoint(
    status_filter: str | None = Query(default=None, alias="status", max_length=20),
    limit: int = Query(default=50, ge=1, le=200),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[OutboxEventResponse]:
    rows = outbox_service.list_outbox_events(
        db,
        agency_id=ctx.agency.id,
        status_filter=status_filter,
        limit=limit,
    )
    return [OutboxEventResponse.model_validate(item) for item in rows]


@router.post(
    "/{event_id}/retry",
    response_model=OutboxEventResponse,
    status_code=status.HTTP_200_OK,
    summary="Reset a failed or dead-letter outbox event back to PENDING (OWNER/ADMIN)",
)
def retry_outbox_event_endpoint(
    event_id: int = Path(..., ge=1),
    ctx: AuthContext = Depends(require_roles("OWNER", "ADMIN")),
    db: Session = Depends(get_db),
) -> OutboxEventResponse:
    row = outbox_service.retry_outbox_event(
        db,
        event_id=event_id,
        agency_id=ctx.agency.id,
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outbox event not found")
    return OutboxEventResponse.model_validate(row)


@router.post(
    "/process",
    response_model=OutboxProcessResponse,
    status_code=status.HTTP_200_OK,
    summary="Process due PENDING outbox events (User session or Internal Service)",
)
def process_outbox_endpoint(
    limit: int = Query(default=10, ge=1, le=50),
    principal: RequestPrincipal = Depends(require_user_or_internal_service),
    db: Session = Depends(get_db),
) -> OutboxProcessResponse:
    try:
        stats = outbox_service.process_pending_outbox_events(
            db,
            agency_id=principal.agency_id,
            limit=limit,
        )
        return OutboxProcessResponse(**stats)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process outbox events",
        ) from exc
