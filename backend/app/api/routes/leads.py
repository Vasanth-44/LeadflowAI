from datetime import date
import math

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from fastapi.responses import PlainTextResponse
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
from app.schemas.lead import (
    LeadAnalyticsResponse,
    LeadCreate,
    LeadListResponse,
    LeadResponse,
    LeadUpdate,
)
from app.services import lead_service
from app.services.lead_service import DuplicateLeadError
from app.services.workspace_service import AgencyNotFoundError

router = APIRouter(prefix="/api/v1/leads", tags=["Leads"])


def _serialize_leads(db: Session, leads: list) -> list[LeadResponse]:
    """Attach each lead's latest qualification score/priority in a single batched query."""
    qual_map = lead_service.get_latest_qualification_map(db, [item.id for item in leads])
    responses: list[LeadResponse] = []
    for item in leads:
        base = LeadResponse.model_validate(item)
        latest = qual_map.get(item.id)
        if latest is not None:
            base = base.model_copy(
                update={
                    "latest_qualification_score": latest[0],
                    "latest_qualification_status": latest[1],
                }
            )
        responses.append(base)
    return responses


@router.post(
    "",
    response_model=LeadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new lead",
)
def create_lead_endpoint(
    payload: LeadCreate,
    response: Response,
    principal: RequestPrincipal = Depends(require_user_or_internal_service),
    db: Session = Depends(get_db),
) -> LeadResponse:
    """Create and persist a new tenant-scoped lead in PostgreSQL, honoring idempotency_key."""
    actor = "n8n" if principal.is_internal_service else f"user:{principal.user.id}" if principal.user else "system"
    try:
        lead, is_replay = lead_service.create_lead_with_idempotency(
            db,
            payload,
            agency_id=principal.agency_id,
            actor=actor,
        )
        if is_replay:
            response.status_code = status.HTTP_200_OK
            response.headers["X-Idempotent-Replay"] = "true"
        return _serialize_leads(db, [lead])[0]
    except AgencyNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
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
        description="Filter by lead status",
    ),
    source: str | None = Query(
        default=None,
        description="Filter by lead source (e.g., hosted_form, website)",
    ),
    priority: str | None = Query(
        default=None,
        description="Filter by latest AI priority (HOT, WARM, COLD, UNQUALIFIED)",
    ),
    search: str | None = Query(
        default=None,
        description="Case-insensitive search across name, email, and company",
    ),
    assigned_to_user_id: int | None = Query(
        default=None,
        ge=0,
        description="Filter by owner user ID (0 for unassigned)",
    ),
    date_from: date | None = Query(default=None, description="Filter created_at >= YYYY-MM-DD"),
    date_to: date | None = Query(default=None, description="Filter created_at <= YYYY-MM-DD"),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> LeadListResponse:
    """Retrieve tenant-scoped paginated leads filtered by status, source, priority, owner, dates, or search query."""
    try:
        items, total = lead_service.list_leads(
            db,
            agency_id=ctx.agency.id,
            page=page,
            page_size=page_size,
            status=lead_status,
            source=source,
            priority=priority,
            search=search,
            assigned_to_user_id=assigned_to_user_id,
            date_from=date_from,
            date_to=date_to,
        )
        serialized_items = _serialize_leads(db, items)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leads from database",
        ) from exc

    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return LeadListResponse(
        items=serialized_items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/export",
    status_code=status.HTTP_200_OK,
    summary="Export filtered workspace leads as CSV",
)
def export_leads_endpoint(
    lead_status: str | None = Query(default=None, alias="status"),
    source: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    search: str | None = Query(default=None),
    assigned_to_user_id: int | None = Query(default=None, ge=0),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> PlainTextResponse:
    csv_body = lead_service.export_leads_csv(
        db,
        agency_id=ctx.agency.id,
        status=lead_status,
        source=source,
        priority=priority,
        search=search,
        assigned_to_user_id=assigned_to_user_id,
        date_from=date_from,
        date_to=date_to,
    )
    return PlainTextResponse(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="leadflow-leads.csv"'},
    )


@router.get(
    "/analytics",
    response_model=LeadAnalyticsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get CRM lead and qualification analytics",
)
def get_lead_analytics_endpoint(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    source: str | None = Query(default=None),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> LeadAnalyticsResponse:
    """Return tenant-scoped lead counts, conversion rate, follow-up metrics, and AI stats."""
    try:
        data = lead_service.get_lead_analytics(
            db,
            agency_id=ctx.agency.id,
            date_from=date_from,
            date_to=date_to,
            source=source,
        )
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
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> LeadResponse:
    """Retrieve a single tenant-scoped lead by ID or return 404 if not found."""
    try:
        lead = lead_service.get_lead_by_id(db, lead_id, agency_id=ctx.agency.id)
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
    return _serialize_leads(db, [lead])[0]


@router.put(
    "/{lead_id}",
    response_model=LeadResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a lead by ID",
)
def update_lead_endpoint(
    payload: LeadUpdate,
    lead_id: int = Path(..., ge=1, description="Lead ID"),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> LeadResponse:
    """Update an existing tenant-scoped lead by ID or return 404 if not found."""
    try:
        lead = lead_service.update_lead(
            db,
            lead_id,
            payload,
            agency_id=ctx.agency.id,
            actor=f"user:{ctx.user.id}",
        )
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
    return _serialize_leads(db, [lead])[0]


@router.delete(
    "/{lead_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a lead by ID (OWNER or ADMIN)",
)
def delete_lead_endpoint(
    lead_id: int = Path(..., ge=1, description="Lead ID"),
    ctx: AuthContext = Depends(require_roles("OWNER", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, int | str]:
    """Delete an existing tenant-scoped lead by ID (requires OWNER or ADMIN role)."""
    try:
        deleted = lead_service.delete_lead(
            db,
            lead_id,
            agency_id=ctx.agency.id,
            actor_user_id=ctx.user.id,
        )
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
