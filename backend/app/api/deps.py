from dataclasses import dataclass
import hmac

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.models.agency import Agency
from app.models.user import User
from app.models.user_session import UserSession
from app.services import auth_service, workspace_service
from app.services.workspace_service import AgencyNotFoundError

ACCESS_COOKIE_NAME = "leadflow_access"
REFRESH_COOKIE_NAME = "leadflow_refresh"
CSRF_COOKIE_NAME = "leadflow_csrf"
_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@dataclass(slots=True)
class AuthContext:
    user: User
    agency: Agency
    session: UserSession


@dataclass(slots=True)
class RequestPrincipal:
    agency_id: int
    user: User | None = None
    session: UserSession | None = None
    is_internal_service: bool = False


def _enforce_csrf(request: Request, session: UserSession) -> None:
    if not settings.csrf_protection_enabled:
        return
    if request.method.upper() not in _MUTATING_METHODS:
        return
    header_token = (request.headers.get("x-csrf-token") or "").strip()
    if not header_token or not hmac.compare_digest(header_token, session.csrf_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing or invalid CSRF token",
        )


def get_auth_context(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthContext:
    """Authenticate the current user from HTTP-only session cookie and enforce CSRF."""
    raw_access = request.cookies.get(ACCESS_COOKIE_NAME)
    if not raw_access:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    resolved = auth_service.get_active_session(db, raw_access)
    if resolved is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid",
        )

    user, agency, session = resolved
    _enforce_csrf(request, session)
    return AuthContext(user=user, agency=agency, session=session)


def get_current_user(ctx: AuthContext = Depends(get_auth_context)) -> User:
    """Return the authenticated User from the verified session context."""
    return ctx.user


def require_roles(*allowed_roles: str):
    """Build a FastAPI dependency enforcing RBAC roles on the current user."""
    normalized = {role.upper() for role in allowed_roles}

    def _dependency(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if ctx.user.role.upper() not in normalized:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action",
            )
        return ctx

    return _dependency


def require_user_or_internal_service(
    request: Request,
    db: Session = Depends(get_db),
) -> RequestPrincipal:
    """Allow either an authenticated CRM session or a verified internal n8n service call."""
    provided_secret = (request.headers.get("x-internal-service-secret") or "").strip()
    configured_secret = (
        settings.internal_service_secret.get_secret_value().strip()
        if settings.internal_service_secret
        else ""
    )
    if configured_secret and provided_secret:
        if hmac.compare_digest(provided_secret, configured_secret):
            agency_slug = (request.headers.get("x-agency-slug") or "").strip() or None
            try:
                agency = workspace_service.resolve_agency(db, agency_slug)
            except AgencyNotFoundError as exc:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=str(exc),
                ) from exc
            return RequestPrincipal(
                agency_id=agency.id,
                is_internal_service=True,
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid internal service credential",
        )

    ctx = get_auth_context(request, db)
    return RequestPrincipal(
        agency_id=ctx.agency.id,
        user=ctx.user,
        session=ctx.session,
        is_internal_service=False,
    )
