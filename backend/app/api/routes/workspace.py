from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_roles
from app.database import get_db
from app.schemas.workspace import (
    AgencyResponse,
    AgencyUpdate,
    LeadSourceResponse,
    SubscriptionResponse,
)
from app.services import workspace_service

router = APIRouter(prefix="/api/v1", tags=["Workspace & Sources"])


@router.get(
    "/workspace",
    response_model=AgencyResponse,
    status_code=status.HTTP_200_OK,
    summary="Get authenticated workspace details",
)
def get_workspace_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> AgencyResponse:
    """Return the authenticated user's agency workspace configuration and plan limits."""
    sub = workspace_service.ensure_agency_subscription(db, ctx.agency.id)
    resp = AgencyResponse.model_validate(ctx.agency)
    return resp.model_copy(
        update={
            "auth_mode": "session_rbac",
            "subscription": SubscriptionResponse.model_validate(sub),
        }
    )


@router.put(
    "/workspace",
    response_model=AgencyResponse,
    status_code=status.HTTP_200_OK,
    summary="Update workspace settings (OWNER only)",
)
def update_workspace_endpoint(
    payload: AgencyUpdate,
    ctx: AuthContext = Depends(require_roles("OWNER")),
    db: Session = Depends(get_db),
) -> AgencyResponse:
    """Update profile settings on the authenticated user's workspace."""
    try:
        agency = workspace_service.update_agency(
            db,
            ctx.agency.id,
            payload,
            actor_user_id=ctx.user.id,
        )
        sub = workspace_service.ensure_agency_subscription(db, agency.id)
        resp = AgencyResponse.model_validate(agency)
        return resp.model_copy(
            update={
                "auth_mode": "session_rbac",
                "subscription": SubscriptionResponse.model_validate(sub),
            }
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update workspace settings",
        ) from exc


@router.get(
    "/lead-sources",
    response_model=list[LeadSourceResponse],
    status_code=status.HTTP_200_OK,
    summary="List configured and planned lead sources",
)
def list_lead_sources_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[LeadSourceResponse]:
    """Return lead capture channels scoped to the authenticated user's agency."""
    try:
        sources = workspace_service.list_lead_sources(db, ctx.agency.id)
        return [LeadSourceResponse.model_validate(item) for item in sources]
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve lead sources",
        ) from exc
