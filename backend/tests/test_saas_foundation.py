from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rate_limit import intake_rate_limiter
from app.models.lead import Lead
from app.models.lead_activity import LeadActivity


def test_workspace_and_lead_sources_endpoints(auth_client: TestClient) -> None:
    """Verify authenticated agency retrieval/update and seeded lead sources."""
    ws_resp = auth_client.get("/api/v1/workspace")
    assert ws_resp.status_code == 200
    ws = ws_resp.json()
    assert ws["slug"] == "test-agency"
    assert ws["auth_mode"] == "session_rbac"

    upd_resp = auth_client.put(
        "/api/v1/workspace",
        json={"name": "Acme Growth Agency", "contact_email": "hello@acme.example"},
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["name"] == "Acme Growth Agency"
    assert upd_resp.json()["contact_email"] == "hello@acme.example"

    sources_resp = auth_client.get("/api/v1/lead-sources")
    assert sources_resp.status_code == 200
    keys = {item["source_key"]: item["status"] for item in sources_resp.json()}
    assert keys["hosted_form"] == "ACTIVE"
    assert keys["website_webhook"] == "ACTIVE"
    assert keys["embedded_form"] == "ACTIVE"
    assert keys["meta_ads"] == "PLANNED"


def test_idempotent_lead_creation_prevents_duplicates(
    auth_client: TestClient,
    db_session: Session,
) -> None:
    """Verify repeated submissions sharing idempotency_key replay cleanly without duplicates."""
    payload = {
        "name": "Idempotent Client",
        "email": "idem@example.com",
        "company": "Northstar Labs",
        "source": "hosted_form",
        "requirement": "Need B2B SaaS website redesign",
        "budget": "120000",
        "budget_currency": "INR",
        "timeline": "Within 30 days",
        "idempotency_key": "req-abc-123",
    }

    first = auth_client.post("/api/v1/leads", json=payload)
    assert first.status_code == 201
    lead_id = first.json()["id"]
    assert first.json()["agency_id"] >= 1
    assert first.json()["company"] == "Northstar Labs"
    assert first.json()["source_id"] is not None

    replay = auth_client.post("/api/v1/leads", json=payload)
    assert replay.status_code == 200
    assert replay.headers.get("X-Idempotent-Replay") == "true"
    assert replay.json()["id"] == lead_id

    lead_count = db_session.scalar(select(func.count()).select_from(Lead))
    act_count = db_session.scalar(
        select(func.count()).select_from(LeadActivity).where(LeadActivity.lead_id == lead_id)
    )
    assert lead_count == 1
    assert act_count == 1


def test_external_intake_auth_spam_tenant_and_rate_limit(
    client: TestClient,
    monkeypatch,
) -> None:
    """Verify /api/v1/intake security: secret auth, honeypot guard, unknown tenant, and rate limit."""
    intake_rate_limiter.reset()
    monkeypatch.setattr(settings, "intake_webhook_secret", SecretStr("top-secret-intake"))

    unauth = client.post(
        "/api/v1/intake",
        json={"name": "Test", "requirement": "Need site"},
    )
    assert unauth.status_code == 401

    spam = client.post(
        "/api/v1/intake",
        headers={"X-Intake-Secret": "top-secret-intake"},
        json={
            "name": "Bot User",
            "requirement": "Spam offer",
            "website_url_confirm": "http://spam.example",
        },
    )
    assert spam.status_code == 400

    bad_tenant = client.post(
        "/api/v1/intake",
        headers={"X-Intake-Secret": "top-secret-intake"},
        json={
            "name": "Valid User",
            "requirement": "Need landing page",
            "agency_slug": "nonexistent-tenant",
        },
    )
    assert bad_tenant.status_code == 404

    ok = client.post(
        "/api/v1/intake",
        headers={"X-Intake-Secret": "top-secret-intake"},
        json={
            "name": "Real Website Lead",
            "email": "real@example.com",
            "phone": "+91 9811122233",
            "company": "FinEdge",
            "industry": "Finance & Fintech",
            "project_type": "CRM & Workflow Automation",
            "source": "hosted_form",
            "message": "Need custom CRM dashboard",
            "budget": "150000",
            "budget_currency": "INR",
            "timeline": "2 weeks",
            "additional_notes": "Prefer weekly demos",
            "idempotency_key": "web-101",
        },
    )
    assert ok.status_code == 201
    created = ok.json()
    assert created["source"] == "hosted_form"
    assert created["company"] == "FinEdge"
    assert created["industry"] == "Finance & Fintech"
    assert created["project_type"] == "CRM & Workflow Automation"
    assert created["additional_notes"] == "Prefer weekly demos"

    # Idempotent replay returns 200 without creating a second row
    replay = client.post(
        "/api/v1/intake",
        headers={"X-Intake-Secret": "top-secret-intake"},
        json={
            "name": "Real Website Lead",
            "email": "real@example.com",
            "source": "hosted_form",
            "message": "Need custom CRM dashboard",
            "idempotency_key": "web-101",
        },
    )
    assert replay.status_code == 200
    assert replay.headers.get("X-Idempotent-Replay") == "true"
    assert replay.json()["id"] == created["id"]

    # Same email + requirement with a different idempotency_key triggers 409 duplicate
    dup = client.post(
        "/api/v1/intake",
        headers={"X-Intake-Secret": "top-secret-intake"},
        json={
            "name": "Real Website Lead",
            "email": "real@example.com",
            "source": "hosted_form",
            "message": "Need custom CRM dashboard",
            "idempotency_key": "web-102",
        },
    )
    assert dup.status_code == 409

    monkeypatch.setattr(intake_rate_limiter, "max_requests", 1)
    intake_rate_limiter.reset()
    assert (
        client.post(
            "/api/v1/intake",
            headers={"X-Intake-Secret": "top-secret-intake"},
            json={"name": "First", "requirement": "First req"},
        ).status_code
        == 201
    )
    rate_limited = client.post(
        "/api/v1/intake",
        headers={"X-Intake-Secret": "top-secret-intake"},
        json={"name": "Second", "requirement": "Second req"},
    )
    assert rate_limited.status_code == 429
    intake_rate_limiter.reset()


def test_notification_idempotency_retry_and_audit(auth_client: TestClient) -> None:
    """Verify customer email notifications prevent duplicate sends after SENT and allow retry after FAILED."""
    lead_resp = auth_client.post(
        "/api/v1/leads",
        json={
            "name": "Email Test Lead",
            "email": "notify@example.com",
            "source": "hosted_form",
            "requirement": "Need mobile app",
        },
    )
    assert lead_resp.status_code == 201
    lead_id = lead_resp.json()["id"]

    prep1 = auth_client.post(
        f"/api/v1/leads/{lead_id}/notifications/prepare",
        json={
            "channel": "email",
            "notification_type": "CUSTOMER_CONFIRMATION",
            "recipient": "notify@example.com",
            "idempotency_key": f"customer_confirm:{lead_id}",
        },
    )
    assert prep1.status_code == 200
    assert prep1.json()["should_send"] is True
    notif_id = prep1.json()["notification"]["id"]

    # Simulate initial SMTP failure -> lead stays intact, retry remains permitted
    fail_resp = auth_client.patch(
        f"/api/v1/notifications/{notif_id}",
        json={"status": "FAILED", "last_error": "SMTP connection timed out"},
    )
    assert fail_resp.status_code == 200
    assert fail_resp.json()["status"] == "FAILED"
    assert fail_resp.json()["attempts"] == 1

    prep_retry = auth_client.post(
        f"/api/v1/leads/{lead_id}/notifications/prepare",
        json={
            "channel": "email",
            "notification_type": "CUSTOMER_CONFIRMATION",
            "recipient": "notify@example.com",
            "idempotency_key": f"customer_confirm:{lead_id}",
        },
    )
    assert prep_retry.status_code == 200
    assert prep_retry.json()["should_send"] is True

    sent_resp = auth_client.patch(
        f"/api/v1/notifications/{notif_id}",
        json={"status": "SENT"},
    )
    assert sent_resp.status_code == 200
    assert sent_resp.json()["status"] == "SENT"
    assert sent_resp.json()["attempts"] == 2
    assert sent_resp.json()["sent_at"] is not None

    # Replay must NOT re-send
    prep_after_sent = auth_client.post(
        f"/api/v1/leads/{lead_id}/notifications/prepare",
        json={
            "channel": "email",
            "notification_type": "CUSTOMER_CONFIRMATION",
            "recipient": "notify@example.com",
            "idempotency_key": f"customer_confirm:{lead_id}",
        },
    )
    assert prep_after_sent.status_code == 200
    assert prep_after_sent.json()["should_send"] is False

    list_resp = auth_client.get(f"/api/v1/leads/{lead_id}/notifications")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
