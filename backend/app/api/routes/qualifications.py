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
from app.schemas.qualification import (
    LeadActivityResponse,
    LeadQualificationResponse,
)
from app.services import qualification_service
from app.services.qualification_service import (
    LeadNotFoundError,
    QualificationAnalysisError,
)

router = APIRouter(
    prefix="/api/v1/leads",
    tags=["Lead Qualification & Activity"],
)


@router.post(
    "/{lead_id}/qualify",
    response_model=LeadQualificationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Qualify a lead using Gemini analysis and deterministic scoring",
)
def qualify_lead_endpoint(
    lead_id: int = Path(..., ge=1, description="Lead ID"),
    principal: RequestPrincipal = Depends(require_user_or_internal_service),
    db: Session = Depends(get_db),
) -> LeadQualificationResponse:
    """Run AI extraction + deterministic scoring and persist qualification history."""
    try:
        qualification = qualification_service.qualify_lead(
            db,
            lead_id,
            agency_id=principal.agency_id,
        )
        return LeadQualificationResponse.model_validate(qualification)
    except LeadNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead with id {lead_id} not found",
        ) from exc
    except QualificationAnalysisError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to complete lead qualification analysis right now.",
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist qualification result to database",
        ) from exc


@router.get(
    "/{lead_id}/qualifications",
    response_model=list[LeadQualificationResponse],
    status_code=status.HTTP_200_OK,
    summary="Retrieve qualification history for a lead",
)
def list_lead_qualifications_endpoint(
    lead_id: int = Path(..., ge=1, description="Lead ID"),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[LeadQualificationResponse]:
    """Return all qualification records for a tenant-scoped lead, ordered newest first."""
    try:
        records = qualification_service.get_lead_qualifications(
            db,
            lead_id,
            agency_id=ctx.agency.id,
        )
        return [LeadQualificationResponse.model_validate(item) for item in records]
    except LeadNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead with id {lead_id} not found",
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve lead qualifications from database",
        ) from exc


@router.get(
    "/{lead_id}/activities",
    response_model=list[LeadActivityResponse],
    status_code=status.HTTP_200_OK,
    summary="Retrieve activity history for a lead",
)
def list_lead_activities_endpoint(
    lead_id: int = Path(..., ge=1, description="Lead ID"),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[LeadActivityResponse]:
    """Return all activity records for a tenant-scoped lead in chronological order."""
    try:
        records = qualification_service.get_lead_activities(
            db,
            lead_id,
            agency_id=ctx.agency.id,
        )
        return [LeadActivityResponse.model_validate(item) for item in records]
    except LeadNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead with id {lead_id} not found",
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve lead activities from database",
        ) from exc
