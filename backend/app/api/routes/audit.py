from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_roles
from app.database import get_db
from app.schemas.audit import AuditLogResponse
from app.services import audit_service

router = APIRouter(prefix="/api/v1/audit-logs", tags=["Audit Logs"])


@router.get(
    "",
    response_model=list[AuditLogResponse],
    status_code=status.HTTP_200_OK,
    summary="List security and workspace audit logs (OWNER/ADMIN)",
)
def list_audit_logs_endpoint(
    action: str | None = Query(default=None, max_length=60),
    limit: int = Query(default=100, ge=1, le=250),
    ctx: AuthContext = Depends(require_roles("OWNER", "ADMIN")),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    """Return newest audit events scoped to the authenticated agency."""
    try:
        rows = audit_service.list_audit_logs(
            db,
            agency_id=ctx.agency.id,
            limit=limit,
            action=action,
        )
        return [AuditLogResponse.model_validate(item) for item in rows]
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve audit logs",
        ) from exc
