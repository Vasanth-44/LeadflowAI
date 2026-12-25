from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import (
    ACCESS_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    AuthContext,
    get_auth_context,
)
from app.core.config import settings
from app.core.rate_limit import enforce_auth_rate_limit
from app.database import get_db
from app.schemas.auth import (
    AuthMessageResponse,
    AuthUserResponse,
    ChangePasswordRequest,
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RegisterRequest,
)
from app.services import auth_service
from app.services.auth_service import (
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidResetTokenError,
    InvalidSessionError,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


def _set_auth_cookies(
    response: Response,
    *,
    raw_access: str,
    raw_refresh: str,
    csrf_token: str,
) -> None:
    access_max_age = settings.access_token_ttl_minutes * 60
    refresh_max_age = settings.refresh_token_ttl_days * 86400

    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=raw_access,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
        max_age=access_max_age,
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_refresh,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/api/v1/auth",
        max_age=refresh_max_age,
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
        max_age=refresh_max_age,
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=ACCESS_COOKIE_NAME, path="/")
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/api/v1/auth")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/")


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else None


@router.post(
    "/register",
    response_model=AuthUserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Register a new agency workspace and owner account",
)
def register_endpoint(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthUserResponse:
    """Create a new workspace + OWNER user and set HTTP-only session cookies."""
    try:
        user, agency, session, raw_access, raw_refresh = (
            auth_service.register_owner_and_agency(
                db,
                payload,
                user_agent=request.headers.get("user-agent"),
                ip_address=_client_ip(request),
            )
        )
    except EmailAlreadyRegisteredError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to register account",
        ) from exc

    _set_auth_cookies(
        response,
        raw_access=raw_access,
        raw_refresh=raw_refresh,
        csrf_token=session.csrf_token,
    )
    return auth_service.build_auth_user_response(user, agency)


@router.post(
    "/login",
    response_model=AuthUserResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Sign in to a CRM workspace",
)
def login_endpoint(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthUserResponse:
    """Authenticate user credentials and issue revocable HTTP-only session cookies."""
    try:
        user, agency, session, raw_access, raw_refresh = auth_service.authenticate_user(
            db,
            payload.email,
            payload.password,
            user_agent=request.headers.get("user-agent"),
            ip_address=_client_ip(request),
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication service error",
        ) from exc

    _set_auth_cookies(
        response,
        raw_access=raw_access,
        raw_refresh=raw_refresh,
        csrf_token=session.csrf_token,
    )
    return auth_service.build_auth_user_response(user, agency)


@router.post(
    "/refresh",
    response_model=AuthUserResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Rotate session access and refresh tokens",
)
def refresh_endpoint(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthUserResponse:
    """Rotate HTTP-only session cookies using the refresh cookie."""
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing",
        )

    try:
        user, agency, session, new_access, new_refresh = auth_service.refresh_user_session(
            db, raw_refresh
        )
    except InvalidSessionError as exc:
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to refresh session",
        ) from exc

    _set_auth_cookies(
        response,
        raw_access=new_access,
        raw_refresh=new_refresh,
        csrf_token=session.csrf_token,
    )
    return auth_service.build_auth_user_response(user, agency)


@router.post(
    "/logout",
    response_model=AuthMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Sign out and revoke current session",
)
def logout_endpoint(
    request: Request,
    response: Response,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> AuthMessageResponse:
    """Revoke the current server-side session and clear browser cookies."""
    auth_service.revoke_session_by_access_token(db, request.cookies.get(ACCESS_COOKIE_NAME))
    _clear_auth_cookies(response)
    return AuthMessageResponse(detail="Signed out successfully")


@router.get(
    "/me",
    response_model=AuthUserResponse,
    status_code=status.HTTP_200_OK,
    summary="Return current authenticated user and workspace",
)
def me_endpoint(ctx: AuthContext = Depends(get_auth_context)) -> AuthUserResponse:
    """Return authenticated user profile and tenant agency context."""
    return auth_service.build_auth_user_response(ctx.user, ctx.agency)


@router.post(
    "/change-password",
    response_model=AuthMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Change password for authenticated user",
)
def change_password_endpoint(
    payload: ChangePasswordRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> AuthMessageResponse:
    """Verify current password, update hash, and revoke other active sessions."""
    try:
        auth_service.change_password(
            db,
            ctx.user,
            payload.current_password,
            payload.new_password,
            keep_session_id=ctx.session.id,
        )
        return AuthMessageResponse(detail="Password updated successfully")
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update password",
        ) from exc


@router.post(
    "/password-reset/request",
    response_model=AuthMessageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Request a password reset email",
)
def request_password_reset_endpoint(
    payload: PasswordResetRequest,
    db: Session = Depends(get_db),
) -> AuthMessageResponse:
    """Generate a reset token and send recovery instructions without leaking email existence."""
    try:
        auth_service.request_password_reset(db, payload.email)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process password reset request",
        ) from exc
    return AuthMessageResponse(
        detail="If an active account matches that email, reset instructions have been sent."
    )


@router.post(
    "/password-reset/confirm",
    response_model=AuthMessageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Complete password reset using single-use token",
)
def confirm_password_reset_endpoint(
    payload: PasswordResetConfirmRequest,
    db: Session = Depends(get_db),
) -> AuthMessageResponse:
    """Validate token, update password, and revoke all existing sessions."""
    try:
        auth_service.confirm_password_reset(db, payload.token, payload.new_password)
        return AuthMessageResponse(detail="Password has been reset. Please sign in.")
    except InvalidResetTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to reset password",
        ) from exc
