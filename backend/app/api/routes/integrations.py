from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_roles
from app.database import get_db
from app.schemas.integration import IntegrationResponse, IntegrationUpdateRequest
from app.services import integration_service
from app.services.integration_service import IntegrationConfigError

router = APIRouter(prefix="/api/v1/integrations", tags=["Integrations"])


@router.get(
    "",
    response_model=list[IntegrationResponse],
    status_code=status.HTTP_200_OK,
    summary="List agency integrations without exposing secrets",
)
def list_integrations_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[IntegrationResponse]:
    try:
        return integration_service.ensure_agency_integrations(db, ctx.agency.id)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve integrations",
        ) from exc


@router.put(
    "/{provider}",
    response_model=IntegrationResponse,
    status_code=status.HTTP_200_OK,
    summary="Configure or rotate integration credentials (OWNER/ADMIN)",
)
def upsert_integration_endpoint(
    provider: str,
    payload: IntegrationUpdateRequest,
    ctx: AuthContext = Depends(require_roles("OWNER", "ADMIN")),
    db: Session = Depends(get_db),
) -> IntegrationResponse:
    try:
        return integration_service.upsert_integration(
            db,
            agency_id=ctx.agency.id,
            user_id=ctx.user.id,
            provider=provider,
            payload=payload,
        )
    except IntegrationConfigError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update integration",
        ) from exc


@router.post(
    "/{provider}/verify",
    response_model=IntegrationResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify live health of an integration channel (OWNER/ADMIN)",
)
def verify_integration_endpoint(
    provider: str,
    ctx: AuthContext = Depends(require_roles("OWNER", "ADMIN")),
    db: Session = Depends(get_db),
) -> IntegrationResponse:
    result = integration_service.verify_integration_health(
        db,
        agency_id=ctx.agency.id,
        provider=provider,
    )
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found")
    return result


@router.post(
    "/{provider}/disconnect",
    response_model=IntegrationResponse,
    status_code=status.HTTP_200_OK,
    summary="Disconnect and purge stored integration credentials (OWNER/ADMIN)",
)
def disconnect_integration_endpoint(
    provider: str,
    ctx: AuthContext = Depends(require_roles("OWNER", "ADMIN")),
    db: Session = Depends(get_db),
) -> IntegrationResponse:
    result = integration_service.disconnect_integration(
        db,
        agency_id=ctx.agency.id,
        user_id=ctx.user.id,
        provider=provider,
    )
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found")
    return result
