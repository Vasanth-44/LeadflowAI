from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_roles
from app.api.routes.auth import _client_ip, _set_auth_cookies
from app.database import get_db
from app.schemas.auth import AuthUserResponse
from app.schemas.team import (
    AcceptInviteRequest,
    RoleUpdateRequest,
    TeamInviteRequest,
    TeamInviteResponse,
    TeamMemberResponse,
)
from app.services import auth_service, team_service
from app.services.auth_service import EmailAlreadyRegisteredError
from app.services.team_service import InvalidInvitationError, TeamOperationError

router = APIRouter(prefix="/api/v1/team", tags=["Team Management"])


@router.get(
    "/members",
    response_model=list[TeamMemberResponse],
    status_code=status.HTTP_200_OK,
    summary="List members in the authenticated workspace",
)
def list_team_members_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[TeamMemberResponse]:
    members = team_service.list_team_members(db, ctx.agency.id)
    return [TeamMemberResponse.model_validate(m) for m in members]


@router.get(
    "/invitations",
    response_model=list[TeamInviteResponse],
    status_code=status.HTTP_200_OK,
    summary="List pending and past workspace invitations (OWNER/ADMIN)",
)
def list_invitations_endpoint(
    ctx: AuthContext = Depends(require_roles("OWNER", "ADMIN")),
    db: Session = Depends(get_db),
) -> list[TeamInviteResponse]:
    invites = team_service.list_invitations(db, ctx.agency.id)
    return [TeamInviteResponse.model_validate(inv) for inv in invites]


@router.post(
    "/invitations",
    response_model=TeamInviteResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Invite a team member into the workspace (OWNER/ADMIN)",
)
def create_invitation_endpoint(
    payload: TeamInviteRequest,
    ctx: AuthContext = Depends(require_roles("OWNER", "ADMIN")),
    db: Session = Depends(get_db),
) -> TeamInviteResponse:
    try:
        invite, raw_token = team_service.create_invitation(
            db,
            agency_id=ctx.agency.id,
            invited_by_user_id=ctx.user.id,
            email=payload.email,
            role=payload.role,
        )
        resp = TeamInviteResponse.model_validate(invite)
        return resp.model_copy(update={"invite_token": raw_token})
    except EmailAlreadyRegisteredError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create team invitation",
        ) from exc


@router.post(
    "/invitations/accept",
    response_model=AuthUserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Accept a workspace invitation and sign in",
)
def accept_invitation_endpoint(
    payload: AcceptInviteRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthUserResponse:
    try:
        user, agency, session, raw_access, raw_refresh = team_service.accept_invitation(
            db,
            raw_token=payload.token,
            full_name=payload.full_name,
            password=payload.password,
            user_agent=request.headers.get("user-agent"),
            ip_address=_client_ip(request),
        )
    except InvalidInvitationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except EmailAlreadyRegisteredError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to accept invitation",
        ) from exc

    _set_auth_cookies(
        response,
        raw_access=raw_access,
        raw_refresh=raw_refresh,
        csrf_token=session.csrf_token,
    )
    return auth_service.build_auth_user_response(user, agency)


@router.patch(
    "/members/{member_id}/role",
    response_model=TeamMemberResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a team member's role (OWNER only)",
)
def update_member_role_endpoint(
    member_id: int,
    payload: RoleUpdateRequest,
    ctx: AuthContext = Depends(require_roles("OWNER")),
    db: Session = Depends(get_db),
) -> TeamMemberResponse:
    try:
        member = team_service.update_member_role(
            db,
            agency_id=ctx.agency.id,
            actor_user_id=ctx.user.id,
            member_id=member_id,
            new_role=payload.role,
        )
    except TeamOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    return TeamMemberResponse.model_validate(member)


@router.post(
    "/members/{member_id}/deactivate",
    response_model=TeamMemberResponse,
    status_code=status.HTTP_200_OK,
    summary="Deactivate a team member and revoke sessions (OWNER/ADMIN)",
)
def deactivate_member_endpoint(
    member_id: int,
    ctx: AuthContext = Depends(require_roles("OWNER", "ADMIN")),
    db: Session = Depends(get_db),
) -> TeamMemberResponse:
    try:
        member = team_service.deactivate_member(
            db,
            agency_id=ctx.agency.id,
            actor_user_id=ctx.user.id,
            member_id=member_id,
        )
    except TeamOperationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    return TeamMemberResponse.model_validate(member)
