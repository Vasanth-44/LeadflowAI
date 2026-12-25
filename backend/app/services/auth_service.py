from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import logging
import smtplib

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    generate_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.agency import Agency
from app.models.password_reset_token import PasswordResetToken
from app.models.user import User
from app.models.user_session import UserSession
from app.schemas.auth import AuthUserResponse, RegisterRequest, UserRole
from app.services import audit_service, workspace_service

logger = logging.getLogger("leadflow.auth_service")

# Pre-computed dummy scrypt hash to keep login timing uniform for unknown emails
_DUMMY_SCRYPT_HASH = hash_password("dummy-constant-time-check-value")


class EmailAlreadyRegisteredError(Exception):
    """Raised when registering an email that already belongs to a user."""


class InvalidCredentialsError(Exception):
    """Raised when email/password verification fails or account is inactive."""


class InvalidSessionError(Exception):
    """Raised when an access or refresh session is expired, revoked, or missing."""


class InvalidResetTokenError(Exception):
    """Raised when a password reset token is invalid, expired, or already used."""


def build_auth_user_response(user: User, agency: Agency) -> AuthUserResponse:
    """Construct AuthUserResponse combining User and Agency fields."""
    return AuthUserResponse(
        id=user.id,
        agency_id=user.agency_id,
        agency_name=agency.name,
        agency_slug=agency.slug,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        email_verified_at=user.email_verified_at,
        created_at=user.created_at,
    )


def _create_session_for_user(
    db: Session,
    user: User,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[UserSession, str, str]:
    now = datetime.now(timezone.utc)
    raw_access = generate_token(32)
    raw_refresh = generate_token(32)
    csrf_token = generate_token(24)

    session = UserSession(
        user_id=user.id,
        agency_id=user.agency_id,
        access_token_hash=hash_token(raw_access),
        refresh_token_hash=hash_token(raw_refresh),
        csrf_token=csrf_token,
        access_expires_at=now + timedelta(minutes=settings.access_token_ttl_minutes),
        refresh_expires_at=now + timedelta(days=settings.refresh_token_ttl_days),
        user_agent=(user_agent or "")[:255] or None,
        ip_address=(ip_address or "")[:64] or None,
    )
    db.add(session)
    return session, raw_access, raw_refresh


def register_owner_and_agency(
    db: Session,
    payload: RegisterRequest,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[User, Agency, UserSession, str, str]:
    """Create a new agency workspace, register its OWNER user, and open a session."""
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise EmailAlreadyRegisteredError("An account with this email already exists.")

    agency_name = payload.agency_name or f"{payload.full_name}'s Workspace"
    try:
        agency = workspace_service.create_agency_for_registration(
            db,
            name=agency_name,
            contact_email=payload.email,
        )
        user = User(
            agency_id=agency.id,
            full_name=payload.full_name,
            email=payload.email,
            password_hash=hash_password(payload.password),
            role=UserRole.OWNER.value,
            is_active=True,
        )
        db.add(user)
        db.flush()

        session, raw_access, raw_refresh = _create_session_for_user(
            db,
            user,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        audit_service.record_audit_event(
            db,
            agency_id=agency.id,
            user_id=user.id,
            action="WORKSPACE_CREATED",
            resource_type="agency",
            resource_id=agency.id,
            details={"slug": agency.slug, "owner_role": user.role},
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(agency)
        db.refresh(user)
        db.refresh(session)
        return user, agency, session, raw_access, raw_refresh
    except IntegrityError as exc:
        db.rollback()
        raise EmailAlreadyRegisteredError("An account with this email already exists.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to register user: %s", exc.__class__.__name__)
        raise


def authenticate_user(
    db: Session,
    email: str,
    password: str,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[User, Agency, UserSession, str, str]:
    """Verify user credentials in constant time and issue a revocable session."""
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        # Run dummy scrypt check to equalize timing on unknown email
        verify_password(password, _DUMMY_SCRYPT_HASH)
        raise InvalidCredentialsError("Invalid email or password.")

    if not verify_password(password, user.password_hash):
        try:
            audit_service.record_audit_event(
                db,
                agency_id=user.agency_id,
                user_id=user.id,
                action="LOGIN_FAILED",
                resource_type="user_session",
                resource_id=user.id,
                details={"reason": "invalid_password"},
                ip_address=ip_address,
                commit=True,
            )
        except SQLAlchemyError:
            db.rollback()
        raise InvalidCredentialsError("Invalid email or password.")

    if not user.is_active:
        raise InvalidCredentialsError("This account has been deactivated.")

    agency = db.get(Agency, user.agency_id)
    if agency is None or agency.status != "ACTIVE":
        raise InvalidCredentialsError("Workspace is inactive or unavailable.")

    try:
        session, raw_access, raw_refresh = _create_session_for_user(
            db,
            user,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        audit_service.record_audit_event(
            db,
            agency_id=agency.id,
            user_id=user.id,
            action="LOGIN_SUCCESS",
            resource_type="user_session",
            resource_id=user.id,
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(session)
        return user, agency, session, raw_access, raw_refresh
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to create session on login: %s", exc.__class__.__name__)
        raise


def get_active_session(
    db: Session,
    raw_access_token: str,
) -> tuple[User, Agency, UserSession] | None:
    """Resolve an active, unrevoked, non-expired UserSession from a raw access token."""
    token_hash = hash_token(raw_access_token)
    now = datetime.now(timezone.utc)
    session = db.scalar(
        select(UserSession).where(
            UserSession.access_token_hash == token_hash,
            UserSession.revoked_at.is_(None),
            UserSession.access_expires_at > now,
        )
    )
    if session is None:
        return None

    user = db.get(User, session.user_id)
    agency = db.get(Agency, session.agency_id)
    if (
        user is None
        or not user.is_active
        or agency is None
        or agency.status != "ACTIVE"
    ):
        return None
    return user, agency, session


def refresh_user_session(
    db: Session,
    raw_refresh_token: str,
) -> tuple[User, Agency, UserSession, str, str]:
    """Rotate access and refresh tokens on an active session."""
    token_hash = hash_token(raw_refresh_token)
    now = datetime.now(timezone.utc)
    session = db.scalar(
        select(UserSession).where(
            UserSession.refresh_token_hash == token_hash,
        )
    )
    if session is None or session.revoked_at is not None or session.refresh_expires_at <= now:
        raise InvalidSessionError("Refresh session is invalid or expired.")

    user = db.get(User, session.user_id)
    agency = db.get(Agency, session.agency_id)
    if (
        user is None
        or not user.is_active
        or agency is None
        or agency.status != "ACTIVE"
    ):
        raise InvalidSessionError("Account or workspace is inactive.")

    raw_access = generate_token(32)
    raw_refresh = generate_token(32)
    session.access_token_hash = hash_token(raw_access)
    session.refresh_token_hash = hash_token(raw_refresh)
    session.csrf_token = generate_token(24)
    session.access_expires_at = now + timedelta(minutes=settings.access_token_ttl_minutes)
    session.refresh_expires_at = now + timedelta(days=settings.refresh_token_ttl_days)
    try:
        db.commit()
        db.refresh(session)
        return user, agency, session, raw_access, raw_refresh
    except SQLAlchemyError:
        db.rollback()
        raise


def revoke_session_by_access_token(db: Session, raw_access_token: str | None) -> None:
    """Revoke a session cleanly on logout."""
    if not raw_access_token:
        return
    token_hash = hash_token(raw_access_token)
    now = datetime.now(timezone.utc)
    try:
        db.execute(
            update(UserSession)
            .where(UserSession.access_token_hash == token_hash, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()


def change_password(
    db: Session,
    user: User,
    current_password: str,
    new_password: str,
    *,
    keep_session_id: int | None = None,
) -> None:
    """Update password after verifying current password and revoke other sessions."""
    if not verify_password(current_password, user.password_hash):
        raise InvalidCredentialsError("Current password is incorrect.")

    user.password_hash = hash_password(new_password)
    now = datetime.now(timezone.utc)
    try:
        stmt = (
            update(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        if keep_session_id is not None:
            stmt = stmt.where(UserSession.id != keep_session_id)
        db.execute(stmt)
        audit_service.record_audit_event(
            db,
            agency_id=user.agency_id,
            user_id=user.id,
            action="PASSWORD_CHANGED",
            resource_type="user",
            resource_id=user.id,
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise


def _send_password_reset_email(recipient: str, reset_url: str) -> None:
    """Dispatch password reset email over configured SMTP (best-effort)."""
    msg = EmailMessage()
    msg["Subject"] = "Reset your LEADFLOW AI password"
    msg["From"] = settings.smtp_from_email
    msg["To"] = recipient
    msg.set_content(
        "Hello,\n\n"
        "A password reset was requested for your LEADFLOW AI account.\n"
        f"Use the link below within 60 minutes:\n{reset_url}\n\n"
        "If you did not request this change, you can safely ignore this email.\n"
    )
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=5) as smtp:
            if settings.smtp_user and settings.smtp_password:
                smtp.starttls()
                smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            smtp.send_message(msg)
    except Exception as exc:
        logger.warning("Password reset email dispatch skipped/failed: %s", exc.__class__.__name__)


def request_password_reset(db: Session, email: str) -> str | None:
    """Create a 1-hour single-use password reset token if the active user exists.

    Returns the raw token only for internal/testing inspection; routes must never
    reveal account existence or return the raw token in HTTP responses.
    """
    user = db.scalar(
        select(User).where(User.email == email.strip().lower(), User.is_active.is_(True))
    )
    if user is None:
        return None

    raw_token = generate_token(32)
    now = datetime.now(timezone.utc)
    record = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        expires_at=now + timedelta(hours=1),
    )
    try:
        db.add(record)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise

    reset_url = f"{settings.app_public_url.rstrip('/')}/reset-password?token={raw_token}"
    _send_password_reset_email(user.email, reset_url)
    return raw_token


def confirm_password_reset(db: Session, raw_token: str, new_password: str) -> None:
    """Validate single-use reset token, update password, and revoke all active sessions."""
    now = datetime.now(timezone.utc)
    record = db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == hash_token(raw_token),
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
    )
    if record is None:
        raise InvalidResetTokenError("Password reset token is invalid or expired.")

    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise InvalidResetTokenError("Account is unavailable.")

    record.used_at = now
    user.password_hash = hash_password(new_password)
    try:
        db.execute(
            update(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        audit_service.record_audit_event(
            db,
            agency_id=user.agency_id,
            user_id=user.id,
            action="PASSWORD_RESET_CONFIRMED",
            resource_type="user",
            resource_id=user.id,
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise
