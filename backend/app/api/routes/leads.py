import math

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.lead import (
    LeadAnalyticsResponse,
    LeadCreate,
    LeadListResponse,
    LeadResponse,
    LeadUpdate,
)
from app.services import lead_service
from app.services.lead_service import DuplicateLeadError

router = APIRouter(prefix="/api/v1/leads", tags=["Leads"])


@router.post(
    "",
    response_model=LeadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new lead",
)
def create_lead_endpoint(
    payload: LeadCreate,
    db: Session = Depends(get_db),
) -> LeadResponse:
    """Create and persist a new lead in PostgreSQL."""
    try:
        lead = lead_service.create_lead(db, payload)
        return LeadResponse.model_validate(lead)
    except DuplicateLeadError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist lead to database",
        ) from exc


@router.get(
    "",
    response_model=LeadListResponse,
    status_code=status.HTTP_200_OK,
    summary="List leads with pagination and filtering",
)
def list_leads_endpoint(
    page: int = Query(default=1, ge=1, description="1-based page number"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    lead_status: str | None = Query(
        default=None,
        alias="status",
        description="Filter by lead status (e.g., NEW, QUALIFIED)",
    ),
    source: str | None = Query(
        default=None,
        description="Filter by lead source (e.g., website, telegram)",
    ),
    search: str | None = Query(
        default=None,
        description="Case-insensitive search across name and email",
    ),
    db: Session = Depends(get_db),
) -> LeadListResponse:
    """Retrieve paginated leads filtered by status, source, or search query."""
    try:
        items, total = lead_service.list_leads(
            db,
            page=page,
            page_size=page_size,
            status=lead_status,
            source=source,
            search=search,
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leads from database",
        ) from exc

    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return LeadListResponse(
        items=[LeadResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/analytics",
    response_model=LeadAnalyticsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get CRM lead and qualification analytics",
)
def get_lead_analytics_endpoint(
    db: Session = Depends(get_db),
) -> LeadAnalyticsResponse:
    """Return aggregated lead counts, source/status breakdowns, and latest AI priority stats."""
    try:
        data = lead_service.get_lead_analytics(db)
        return LeadAnalyticsResponse(**data)  # type: ignore[arg-type]
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to compute lead analytics",
        ) from exc


@router.get(
    "/{lead_id}",
    response_model=LeadResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a lead by ID",
)
def get_lead_endpoint(
    lead_id: int = Path(..., ge=1, description="Lead ID"),
    db: Session = Depends(get_db),
) -> LeadResponse:
    """Retrieve a single lead by ID or return 404 if not found."""
    try:
        lead = lead_service.get_lead_by_id(db, lead_id)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve lead from database",
        ) from exc

    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead with id {lead_id} not found",
        )
    return LeadResponse.model_validate(lead)


@router.put(
    "/{lead_id}",
    response_model=LeadResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a lead by ID",
)
def update_lead_endpoint(
    payload: LeadUpdate,
    lead_id: int = Path(..., ge=1, description="Lead ID"),
    db: Session = Depends(get_db),
) -> LeadResponse:
    """Update an existing lead by ID or return 404 if not found."""
    try:
        lead = lead_service.update_lead(db, lead_id, payload)
    except DuplicateLeadError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update lead in database",
        ) from exc

    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead with id {lead_id} not found",
        )
    return LeadResponse.model_validate(lead)


@router.delete(
    "/{lead_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a lead by ID",
)
def delete_lead_endpoint(
    lead_id: int = Path(..., ge=1, description="Lead ID"),
    db: Session = Depends(get_db),
) -> dict[str, int | str]:
    """Delete an existing lead by ID or return 404 if not found."""
    try:
        deleted = lead_service.delete_lead(db, lead_id)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete lead from database",
        ) from exc

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead with id {lead_id} not found",
        )
    return {"detail": "Lead deleted successfully", "id": lead_id}
