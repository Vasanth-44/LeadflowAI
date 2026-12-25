from datetime import datetime, timedelta, timezone
import logging

from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import generate_token, hash_password, hash_token
from app.models.agency import Agency
from app.models.team_invitation import TeamInvitation
from app.models.user import User
from app.models.user_session import UserSession
from app.schemas.auth import UserRole
from app.services import audit_service
from app.services.auth_service import EmailAlreadyRegisteredError, _create_session_for_user

logger = logging.getLogger("leadflow.team_service")


class TeamOperationError(Exception):
    """Raised when a team management invariant would be violated."""


class InvalidInvitationError(Exception):
    """Raised when a team invitation token is missing, expired, or already accepted."""


def list_team_members(db: Session, agency_id: int) -> list[User]:
    stmt = (
        select(User)
        .where(User.agency_id == agency_id)
        .order_by(User.created_at.asc(), User.id.asc())
    )
    return list(db.scalars(stmt).all())


def list_invitations(db: Session, agency_id: int) -> list[TeamInvitation]:
    stmt = (
        select(TeamInvitation)
        .where(TeamInvitation.agency_id == agency_id)
        .order_by(TeamInvitation.created_at.desc(), TeamInvitation.id.desc())
    )
    return list(db.scalars(stmt).all())


def create_invitation(
    db: Session,
    *,
    agency_id: int,
    invited_by_user_id: int,
    email: str,
    role: UserRole,
) -> tuple[TeamInvitation, str]:
    normalized_email = email.strip().lower()
    if db.scalar(select(User.id).where(User.email == normalized_email)) is not None:
        raise EmailAlreadyRegisteredError("A user with this email already exists.")

    raw_token = generate_token(32)
    invitation = TeamInvitation(
        agency_id=agency_id,
        email=normalized_email,
        role=role.value,
        token_hash=hash_token(raw_token),
        invited_by_user_id=invited_by_user_id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    try:
        db.add(invitation)
        db.flush()
        audit_service.record_audit_event(
            db,
            agency_id=agency_id,
            user_id=invited_by_user_id,
            action="TEAM_INVITED",
            resource_type="team_invitation",
            resource_id=invitation.id,
            details={"invited_email": normalized_email, "role": role.value},
        )
        db.commit()
        db.refresh(invitation)
        return invitation, raw_token
    except SQLAlchemyError:
        db.rollback()
        raise


def accept_invitation(
    db: Session,
    *,
    raw_token: str,
    full_name: str,
    password: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[User, Agency, UserSession, str, str]:
    now = datetime.now(timezone.utc)
    invite = db.scalar(
        select(TeamInvitation).where(
            TeamInvitation.token_hash == hash_token(raw_token),
            TeamInvitation.accepted_at.is_(None),
            TeamInvitation.expires_at > now,
        )
    )
    if invite is None:
        raise InvalidInvitationError("Invitation token is invalid or expired.")

    if db.scalar(select(User.id).where(User.email == invite.email)) is not None:
        raise EmailAlreadyRegisteredError("An account with this email already exists.")

    agency = db.get(Agency, invite.agency_id)
    if agency is None or agency.status != "ACTIVE":
        raise InvalidInvitationError("Workspace is no longer active.")

    try:
        user = User(
            agency_id=invite.agency_id,
            full_name=full_name.strip(),
            email=invite.email,
            password_hash=hash_password(password),
            role=invite.role,
            is_active=True,
        )
        db.add(user)
        db.flush()
        invite.accepted_at = now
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
            action="TEAM_INVITE_ACCEPTED",
            resource_type="user",
            resource_id=user.id,
            details={"role": user.role},
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(user)
        db.refresh(session)
        return user, agency, session, raw_access, raw_refresh
    except SQLAlchemyError:
        db.rollback()
        raise


def update_member_role(
    db: Session,
    *,
    agency_id: int,
    actor_user_id: int,
    member_id: int,
    new_role: UserRole,
) -> User | None:
    member = db.scalar(
        select(User).where(User.id == member_id, User.agency_id == agency_id)
    )
    if member is None:
        return None

    if member.role == UserRole.OWNER.value and new_role != UserRole.OWNER:
        owner_count = int(
            db.scalar(
                select(func.count())
                .select_from(User)
                .where(
                    User.agency_id == agency_id,
                    User.role == UserRole.OWNER.value,
                    User.is_active.is_(True),
                )
            )
            or 0
        )
        if owner_count <= 1:
            raise TeamOperationError("Workspace must retain at least one active OWNER.")

    old_role = member.role
    member.role = new_role.value
    try:
        audit_service.record_audit_event(
            db,
            agency_id=agency_id,
            user_id=actor_user_id,
            action="ROLE_CHANGED",
            resource_type="user",
            resource_id=member.id,
            details={"old_role": old_role, "new_role": new_role.value},
        )
        db.commit()
        db.refresh(member)
        return member
    except SQLAlchemyError:
        db.rollback()
        raise


def deactivate_member(
    db: Session,
    *,
    agency_id: int,
    actor_user_id: int,
    member_id: int,
) -> User | None:
    member = db.scalar(
        select(User).where(User.id == member_id, User.agency_id == agency_id)
    )
    if member is None:
        return None
    if member.id == actor_user_id:
        raise TeamOperationError("You cannot deactivate your own account.")
    if member.role == UserRole.OWNER.value:
        owner_count = int(
            db.scalar(
                select(func.count())
                .select_from(User)
                .where(
                    User.agency_id == agency_id,
                    User.role == UserRole.OWNER.value,
                    User.is_active.is_(True),
                )
            )
            or 0
        )
        if owner_count <= 1:
            raise TeamOperationError("Cannot deactivate the only active OWNER.")

    member.is_active = False
    now = datetime.now(timezone.utc)
    try:
        db.execute(
            update(UserSession)
            .where(UserSession.user_id == member.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        audit_service.record_audit_event(
            db,
            agency_id=agency_id,
            user_id=actor_user_id,
            action="MEMBER_DEACTIVATED",
            resource_type="user",
            resource_id=member.id,
            details={"email": member.email},
        )
        db.commit()
        db.refresh(member)
        return member
    except SQLAlchemyError:
        db.rollback()
        raise
