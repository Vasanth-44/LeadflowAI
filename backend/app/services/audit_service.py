from datetime import datetime
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog

logger = logging.getLogger("leadflow.audit_service")

_SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "token",
    "access_token",
    "refresh_token",
    "secret",
    "api_key",
    "encrypted_credentials",
    "credentials",
}


def _sanitize_details(details: dict[str, Any] | None) -> dict[str, Any]:
    if not details:
        return {}
    clean: dict[str, Any] = {}
    for k, v in details.items():
        if any(s in k.lower() for s in _SENSITIVE_KEYS):
            clean[k] = "[REDACTED]"
        else:
            clean[k] = v
    return clean


def record_audit_event(
    db: Session,
    *,
    agency_id: int | None,
    user_id: int | None,
    action: str,
    resource_type: str,
    resource_id: str | int | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
    commit: bool = False,
) -> AuditLog:
    """Append a sanitized security/workspace event to audit_logs."""
    entry = AuditLog(
        agency_id=agency_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        details=_sanitize_details(details),
        ip_address=(ip_address or "")[:64] or None,
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    return entry


def list_audit_logs(
    db: Session,
    *,
    agency_id: int,
    limit: int = 100,
    action: str | None = None,
) -> list[AuditLog]:
    """Retrieve newest audit log entries scoped to an agency."""
    stmt = select(AuditLog).where(AuditLog.agency_id == agency_id)
    if action and action.strip():
        stmt = stmt.where(AuditLog.action == action.strip().upper())
    stmt = stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit)
    return list(db.scalars(stmt).all())


def serialize_created_at(dt: datetime) -> str:
    return dt.isoformat()
