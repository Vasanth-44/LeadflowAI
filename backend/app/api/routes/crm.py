from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_roles
from app.database import get_db
from app.schemas.crm import (
    LeadAssignRequest,
    LeadFollowUpCreate,
    LeadFollowUpResponse,
    LeadFollowUpUpdate,
    LeadNoteCreate,
    LeadNoteResponse,
    ManualActivityCreate,
)
from app.schemas.lead import LeadResponse
from app.schemas.qualification import LeadActivityResponse
from app.services import crm_service
from app.services.crm_service import InvalidAssigneeError
from app.services.lead_service import get_latest_qualification_map
from app.services.qualification_service import LeadNotFoundError

router = APIRouter(prefix="/api/v1", tags=["CRM Pipeline & Activities"])


@router.patch(
    "/leads/{lead_id}/assign",
    response_model=LeadResponse,
    status_code=status.HTTP_200_OK,
    summary="Assign or unassign a lead to an active workspace member",
)
def assign_lead_endpoint(
    payload: LeadAssignRequest,
    lead_id: int = Path(..., ge=1),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> LeadResponse:
    try:
        lead = crm_service.assign_lead(
            db,
            lead_id=lead_id,
            agency_id=ctx.agency.id,
            actor_user_id=ctx.user.id,
            assigned_to_user_id=payload.assigned_to_user_id,
        )
    except LeadNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidAssigneeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to assign lead",
        ) from exc

    qual_map = get_latest_qualification_map(db, [lead.id])
    resp = LeadResponse.model_validate(lead)
    latest = qual_map.get(lead.id)
    if latest is not None:
        resp = resp.model_copy(
            update={
                "latest_qualification_score": latest[0],
                "latest_qualification_status": latest[1],
            }
        )
    return resp


@router.get(
    "/leads/{lead_id}/notes",
    response_model=list[LeadNoteResponse],
    status_code=status.HTTP_200_OK,
    summary="List internal CRM notes for a lead",
)
def list_lead_notes_endpoint(
    lead_id: int = Path(..., ge=1),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[LeadNoteResponse]:
    try:
        return crm_service.list_lead_notes(db, lead_id=lead_id, agency_id=ctx.agency.id)
    except LeadNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/leads/{lead_id}/notes",
    response_model=LeadNoteResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add an internal CRM note to a lead",
)
def create_lead_note_endpoint(
    payload: LeadNoteCreate,
    lead_id: int = Path(..., ge=1),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> LeadNoteResponse:
    try:
        return crm_service.create_lead_note(
            db,
            lead_id=lead_id,
            agency_id=ctx.agency.id,
            author_user_id=ctx.user.id,
            author_name=ctx.user.full_name,
            content=payload.content,
        )
    except LeadNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save lead note",
        ) from exc


@router.delete(
    "/leads/{lead_id}/notes/{note_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete an internal CRM note (OWNER or ADMIN)",
)
def delete_lead_note_endpoint(
    lead_id: int = Path(..., ge=1),
    note_id: int = Path(..., ge=1),
    ctx: AuthContext = Depends(require_roles("OWNER", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    deleted = crm_service.delete_lead_note(
        db,
        lead_id=lead_id,
        note_id=note_id,
        agency_id=ctx.agency.id,
    )
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")
    return {"detail": "Note deleted"}


@router.get(
    "/follow-ups",
    response_model=list[LeadFollowUpResponse],
    status_code=status.HTTP_200_OK,
    summary="List workspace follow-ups (supports overdue filter)",
)
def list_follow_ups_endpoint(
    lead_id: int | None = Query(default=None, ge=1),
    reminder_status: str | None = Query(default=None),
    overdue_only: bool = Query(default=False),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[LeadFollowUpResponse]:
    try:
        return crm_service.list_follow_ups(
            db,
            agency_id=ctx.agency.id,
            lead_id=lead_id,
            reminder_status=reminder_status,
            overdue_only=overdue_only,
        )
    except LeadNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/leads/{lead_id}/follow-ups",
    response_model=LeadFollowUpResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Schedule a follow-up task for a lead",
)
def create_follow_up_endpoint(
    payload: LeadFollowUpCreate,
    lead_id: int = Path(..., ge=1),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> LeadFollowUpResponse:
    try:
        return crm_service.create_follow_up(
            db,
            lead_id=lead_id,
            agency_id=ctx.agency.id,
            actor_user_id=ctx.user.id,
            payload=payload,
        )
    except LeadNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidAssigneeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create follow-up",
        ) from exc


@router.patch(
    "/follow-ups/{follow_up_id}",
    response_model=LeadFollowUpResponse,
    status_code=status.HTTP_200_OK,
    summary="Update or complete a follow-up task",
)
def update_follow_up_endpoint(
    payload: LeadFollowUpUpdate,
    follow_up_id: int = Path(..., ge=1),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> LeadFollowUpResponse:
    try:
        updated = crm_service.update_follow_up(
            db,
            follow_up_id=follow_up_id,
            agency_id=ctx.agency.id,
            actor_user_id=ctx.user.id,
            payload=payload,
        )
    except InvalidAssigneeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update follow-up",
        ) from exc
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow-up not found")
    return updated


@router.post(
    "/leads/{lead_id}/activities",
    response_model=LeadActivityResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Log a manual sales call, email, meeting, or note",
)
def log_manual_activity_endpoint(
    payload: ManualActivityCreate,
    lead_id: int = Path(..., ge=1),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> LeadActivityResponse:
    try:
        activity = crm_service.log_manual_activity(
            db,
            lead_id=lead_id,
            agency_id=ctx.agency.id,
            actor_user_id=ctx.user.id,
            payload=payload,
        )
        return LeadActivityResponse.model_validate(activity)
    except LeadNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to log lead activity",
        ) from exc
