import logging
import re
import secrets

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.agency import Agency
from app.models.lead_source import LeadSource
from app.models.subscription import AgencySubscription
from app.schemas.workspace import AgencyUpdate
from app.services import audit_service

logger = logging.getLogger("leadflow.workspace_service")

DEFAULT_AGENCY_SLUG = "default"
DEFAULT_AGENCY_NAME = "Leadflow Demo Agency"
DEFAULT_AGENCY_EMAIL = "team@leadflow.local"

DEFAULT_LEAD_SOURCES = (
    ("Hosted Inquiry Form", "hosted_form", "hosted_form", "ACTIVE", {"path": "/submit-inquiry"}),
    ("Website Webhook", "website_webhook", "webhook", "ACTIVE", {"endpoint": "/api/v1/intake"}),
    ("Embedded Inquiry Form", "embedded_form", "embed", "ACTIVE", {"path": "/embed/inquiry"}),
    ("Website", "website", "channel", "ACTIVE", {}),
    ("Webhook", "webhook", "webhook", "ACTIVE", {}),
    ("Telegram Bot", "telegram", "channel", "ACTIVE", {}),
    ("Email Intake", "email", "channel", "ACTIVE", {}),
    ("Meta Lead Ads", "meta_ads", "planned", "PLANNED", {}),
    ("Google Ads Lead Forms", "google_ads", "planned", "PLANNED", {}),
)


class AgencyNotFoundError(Exception):
    """Raised when a requested workspace/agency slug does not exist."""


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug[:64] or "workspace"


def seed_agency_lead_sources(db: Session, agency_id: int) -> None:
    """Ensure standard capture channels exist for a newly created agency."""
    existing_keys = set(
        db.scalars(
            select(LeadSource.source_key).where(LeadSource.agency_id == agency_id)
        ).all()
    )
    for name, key, stype, status_val, meta in DEFAULT_LEAD_SOURCES:
        if key in existing_keys:
            continue
        db.add(
            LeadSource(
                agency_id=agency_id,
                name=name,
                source_key=key,
                source_type=stype,
                status=status_val,
                config_metadata=dict(meta),
            )
        )


def create_agency_for_registration(
    db: Session,
    *,
    name: str,
    contact_email: str,
) -> Agency:
    """Create a new agency with a unique slug and seed its default lead sources."""
    base_slug = _slugify(name)
    candidate = base_slug
    if db.scalar(select(Agency.id).where(Agency.slug == candidate)) is not None:
        candidate = f"{base_slug[:55]}-{secrets.token_hex(3)}"

    agency = Agency(
        name=name.strip(),
        slug=candidate,
        contact_email=contact_email.strip().lower(),
        status="ACTIVE",
    )
    db.add(agency)
    db.flush()
    seed_agency_lead_sources(db, agency.id)
    ensure_agency_subscription(db, agency.id, commit=False)
    return agency


def ensure_agency_subscription(
    db: Session,
    agency_id: int,
    *,
    commit: bool = True,
) -> AgencySubscription:
    """Return or seed default SaaS subscription metadata for an agency."""
    existing = db.scalar(
        select(AgencySubscription).where(AgencySubscription.agency_id == agency_id)
    )
    if existing is not None:
        return existing

    sub = AgencySubscription(
        agency_id=agency_id,
        plan_tier="FREE",
        billing_status="BILLING_DISABLED",
        lead_limit=250,
        member_limit=5,
        integration_limit=5,
        enforcement_enabled=False,
    )
    db.add(sub)
    if commit:
        db.commit()
        db.refresh(sub)
    else:
        db.flush()
    return sub


def get_or_create_default_agency(db: Session) -> Agency:
    """Return the active default workspace, seeding it if missing."""
    agency = db.scalar(select(Agency).where(Agency.slug == DEFAULT_AGENCY_SLUG))
    if agency is not None:
        return agency

    agency = Agency(
        name=DEFAULT_AGENCY_NAME,
        slug=DEFAULT_AGENCY_SLUG,
        contact_email=DEFAULT_AGENCY_EMAIL,
        status="ACTIVE",
    )
    try:
        db.add(agency)
        db.commit()
        db.refresh(agency)
        return agency
    except SQLAlchemyError:
        db.rollback()
        existing = db.scalar(select(Agency).where(Agency.slug == DEFAULT_AGENCY_SLUG))
        if existing is not None:
            return existing
        raise


def resolve_agency(db: Session, slug: str | None = None) -> Agency:
    """Resolve an agency by slug, defaulting safely to the primary workspace."""
    if not slug or slug.strip().lower() == DEFAULT_AGENCY_SLUG:
        return get_or_create_default_agency(db)

    normalized = slug.strip().lower()
    agency = db.scalar(
        select(Agency).where(Agency.slug == normalized, Agency.status == "ACTIVE")
    )
    if agency is None:
        raise AgencyNotFoundError(f"Workspace '{normalized}' was not found.")
    return agency


def update_agency(
    db: Session,
    agency_id: int,
    payload: AgencyUpdate,
    *,
    actor_user_id: int | None = None,
) -> Agency:
    """Update workspace settings and record a safe audit log event."""
    agency = db.get(Agency, agency_id)
    if agency is None:
        raise AgencyNotFoundError(f"Workspace {agency_id} not found.")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return agency

    changed_fields: list[str] = []
    for field, value in updates.items():
        if getattr(agency, field) != value:
            setattr(agency, field, value)
            changed_fields.append(field)

    if not changed_fields:
        return agency

    try:
        audit_service.record_audit_event(
            db,
            agency_id=agency_id,
            user_id=actor_user_id,
            action="WORKSPACE_UPDATED",
            resource_type="agency",
            resource_id=agency_id,
            details={"changed_fields": changed_fields},
        )
        db.commit()
        db.refresh(agency)
        return agency
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Failed to update workspace settings: %s", exc.__class__.__name__)
        raise


def update_default_agency(db: Session, payload: AgencyUpdate) -> Agency:
    """Update business name or contact email on the default workspace."""
    agency = get_or_create_default_agency(db)
    return update_agency(db, agency.id, payload)


def list_lead_sources(db: Session, agency_id: int) -> list[LeadSource]:
    """Return configured and planned lead sources for an agency."""
    stmt = (
        select(LeadSource)
        .where(LeadSource.agency_id == agency_id)
        .order_by(LeadSource.status.asc(), LeadSource.id.asc())
    )
    return list(db.scalars(stmt).all())


def resolve_source_id(db: Session, agency_id: int, source_key: str) -> int | None:
    """Look up matching LeadSource.id for a normalized source key."""
    if not source_key:
        return None
    return db.scalar(
        select(LeadSource.id).where(
            LeadSource.agency_id == agency_id,
            LeadSource.source_key == source_key.strip().lower(),
        )
    )
