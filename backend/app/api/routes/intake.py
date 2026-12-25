import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rate_limit import enforce_intake_rate_limit
from app.database import get_db
from app.schemas.lead import ExternalIntakeRequest, LeadCreate, LeadResponse
from app.services import lead_service
from app.services.lead_service import DuplicateLeadError
from app.services.workspace_service import AgencyNotFoundError

router = APIRouter(prefix="/api/v1", tags=["External Intake"])


def _verify_intake_secret(provided_secret: str | None) -> None:
    """Enforce X-Intake-Secret when INTAKE_WEBHOOK_SECRET is configured."""
    if not settings.intake_webhook_secret:
        return
    expected = settings.intake_webhook_secret.get_secret_value().strip()
    if not expected:
        return
    if not provided_secret or not hmac.compare_digest(provided_secret.strip(), expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing intake authentication header",
        )


@router.post(
    "/intake",
    response_model=LeadResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_intake_rate_limit)],
    summary="Authenticated website/external form lead intake",
)
def external_intake_endpoint(
    payload: ExternalIntakeRequest,
    response: Response,
    x_intake_secret: str | None = Header(default=None, alias="X-Intake-Secret"),
    db: Session = Depends(get_db),
) -> LeadResponse:
    """Normalize, rate-limit, spam-check, and idempotently ingest an external website lead."""
    _verify_intake_secret(x_intake_secret)

    # Reject automated spam bots that populate hidden honeypot field
    if payload.website_url_confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid submission",
        )

    lead_payload = LeadCreate(
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        company=payload.company,
        industry=payload.industry,
        project_type=payload.project_type,
        source=payload.source,
        requirement=payload.requirement,
        budget=payload.budget,
        budget_currency=payload.budget_currency,
        timeline=payload.timeline,
        additional_notes=payload.additional_notes,
        idempotency_key=payload.idempotency_key,
        agency_slug=payload.agency_slug,
    )

    try:
        lead, is_replay = lead_service.create_lead_with_idempotency(
            db,
            lead_payload,
            actor="intake_webhook",
        )
        if is_replay:
            response.status_code = status.HTTP_200_OK
            response.headers["X-Idempotent-Replay"] = "true"
        return LeadResponse.model_validate(lead)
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
            detail="Failed to persist lead intake",
        ) from exc
