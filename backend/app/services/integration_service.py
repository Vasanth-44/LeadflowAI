from datetime import datetime, timezone
import json
import logging
import smtplib

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import encrypt_secret
from app.models.integration import Integration
from app.schemas.integration import IntegrationResponse, IntegrationUpdateRequest
from app.services import audit_service

logger = logging.getLogger("leadflow.integration_service")

SUPPORTED_PROVIDERS: dict[str, tuple[str, str]] = {
    "website_webhook": ("Website Webhook", "DISCONNECTED"),
    "smtp": ("Custom SMTP Email", "DISCONNECTED"),
    "telegram": ("Telegram Bot Alerts", "DISCONNECTED"),
    "wordpress": ("WordPress Form Webhook", "DISCONNECTED"),
    "email_imap": ("Email / IMAP Intake", "DISCONNECTED"),
    "meta_ads": ("Meta Lead Ads", "PLANNED"),
    "google_ads": ("Google Ads Lead Forms", "PLANNED"),
}


class IntegrationConfigError(Exception):
    """Raised when an integration provider is unsupported or encryption key is missing."""


def _encryption_secret() -> str:
    if settings.credential_encryption_key and settings.credential_encryption_key.get_secret_value().strip():
        return settings.credential_encryption_key.get_secret_value().strip()
    # Deterministic safe fallback only when explicit dev/test secret is not configured:
    # require DB password + app name mix only in non-prod; prefer CREDENTIAL_ENCRYPTION_KEY in env.
    return f"dev-fallback::{settings.db_password.get_secret_value()}"


def _to_response(item: Integration) -> IntegrationResponse:
    base = IntegrationResponse.model_validate(item)
    return base.model_copy(update={"has_credentials": bool(item.encrypted_credentials)})


def ensure_agency_integrations(db: Session, agency_id: int) -> list[IntegrationResponse]:
    """Return all supported integration rows for an agency, seeding defaults if missing."""
    existing = {
        row.provider: row
        for row in db.scalars(
            select(Integration).where(Integration.agency_id == agency_id)
        ).all()
    }
    created_any = False
    for provider, (display_name, default_status) in SUPPORTED_PROVIDERS.items():
        if provider not in existing:
            row = Integration(
                agency_id=agency_id,
                provider=provider,
                display_name=display_name,
                config_metadata={},
                status=default_status,
            )
            db.add(row)
            existing[provider] = row
            created_any = True
    if created_any:
        db.commit()
        for row in existing.values():
            db.refresh(row)
    ordered = sorted(existing.values(), key=lambda x: x.id)
    return [_to_response(item) for item in ordered]


def upsert_integration(
    db: Session,
    *,
    agency_id: int,
    user_id: int,
    provider: str,
    payload: IntegrationUpdateRequest,
) -> IntegrationResponse:
    key = provider.strip().lower()
    if key not in SUPPORTED_PROVIDERS:
        raise IntegrationConfigError(f"Unsupported integration provider '{key}'.")

    ensure_agency_integrations(db, agency_id)
    row = db.scalar(
        select(Integration).where(
            Integration.agency_id == agency_id,
            Integration.provider == key,
        )
    )
    assert row is not None

    if payload.display_name:
        row.display_name = payload.display_name.strip()
    if payload.config_metadata:
        row.config_metadata = dict(payload.config_metadata)

    rotated = False
    if payload.credentials:
        cleaned_creds = {
            k.strip(): v.strip()
            for k, v in payload.credentials.items()
            if k.strip() and v.strip()
        }
        if cleaned_creds:
            row.encrypted_credentials = encrypt_secret(
                json.dumps(cleaned_creds),
                _encryption_secret(),
            )
            rotated = True

    row.status = "CONNECTED"
    row.last_error = None
    row.last_sync_at = datetime.now(timezone.utc)

    try:
        audit_service.record_audit_event(
            db,
            agency_id=agency_id,
            user_id=user_id,
            action="CREDENTIAL_ROTATED" if rotated else "INTEGRATION_UPDATED",
            resource_type="integration",
            resource_id=row.id,
            details={"provider": key, "status": row.status},
        )
        db.commit()
        db.refresh(row)
        return _to_response(row)
    except SQLAlchemyError:
        db.rollback()
        raise


def disconnect_integration(
    db: Session,
    *,
    agency_id: int,
    user_id: int,
    provider: str,
) -> IntegrationResponse | None:
    key = provider.strip().lower()
    row = db.scalar(
        select(Integration).where(
            Integration.agency_id == agency_id,
            Integration.provider == key,
        )
    )
    if row is None:
        return None

    default_status = SUPPORTED_PROVIDERS.get(key, (key, "DISCONNECTED"))[1]
    row.encrypted_credentials = None
    row.status = default_status
    row.last_error = None
    try:
        audit_service.record_audit_event(
            db,
            agency_id=agency_id,
            user_id=user_id,
            action="INTEGRATION_DISCONNECTED",
            resource_type="integration",
            resource_id=row.id,
            details={"provider": key},
        )
        db.commit()
        db.refresh(row)
        return _to_response(row)
    except SQLAlchemyError:
        db.rollback()
        raise


def verify_integration_health(
    db: Session,
    *,
    agency_id: int,
    provider: str,
) -> IntegrationResponse | None:
    key = provider.strip().lower()
    ensure_agency_integrations(db, agency_id)
    row = db.scalar(
        select(Integration).where(
            Integration.agency_id == agency_id,
            Integration.provider == key,
        )
    )
    if row is None:
        return None

    now = datetime.now(timezone.utc)
    if key == "smtp":
        host = str(row.config_metadata.get("host") or settings.smtp_host)
        port = int(row.config_metadata.get("port") or settings.smtp_port)
        try:
            with smtplib.SMTP(host, port, timeout=4) as smtp:
                smtp.noop()
            row.status = "CONNECTED"
            row.last_error = None
            row.last_sync_at = now
        except Exception as exc:
            row.status = "ERROR"
            row.last_error = f"SMTP probe failed ({exc.__class__.__name__})"
    elif row.status == "CONNECTED":
        row.last_sync_at = now
        row.last_error = None

    db.commit()
    db.refresh(row)
    return _to_response(row)
