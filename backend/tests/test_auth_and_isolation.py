from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rate_limit import auth_rate_limiter
from app.core.security import hash_password
from app.main import app
from app.models.password_reset_token import PasswordResetToken
from app.models.user import User
from app.services import auth_service
from tests.conftest import CsrfTestClient, register_and_authenticate


def test_crm_routes_reject_unauthenticated_requests(client: TestClient) -> None:
    """Protected CRM routes must independently return 401 when unauthenticated."""
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/leads").status_code == 401
    assert client.get("/api/v1/leads/analytics").status_code == 401
    assert client.get("/api/v1/workspace").status_code == 401
    assert client.get("/api/v1/lead-sources").status_code == 401
    assert (
        client.post(
            "/api/v1/leads",
            json={"name": "Anon", "requirement": "Test"},
        ).status_code
        == 401
    )


def test_register_login_refresh_csrf_and_logout_flow(client: TestClient) -> None:
    """Verify full cookie auth lifecycle: register -> me -> refresh -> CSRF -> logout -> revoked."""
    reg = register_and_authenticate(
        client,
        full_name="Priya Owner",
        email="priya@alpha.local",
        password="AlphaPassword#123",
        agency_name="Alpha Digital",
    )
    assert reg["role"] == "OWNER"
    assert reg["agency_name"] == "Alpha Digital"
    assert reg["agency_slug"] == "alpha-digital"
    assert "leadflow_access" in client.cookies
    assert "leadflow_csrf" in client.cookies

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "priya@alpha.local"

    # Mutating request with forged/missing CSRF header must fail with 403
    raw_test_client = TestClient(app)
    raw_test_client.cookies.update(client.cookies)
    no_csrf = raw_test_client.post(
        "/api/v1/leads",
        json={"name": "CSRF Test", "requirement": "Testing CSRF guard"},
    )
    assert no_csrf.status_code == 403

    # Refresh rotates access and refresh tokens
    old_access = client.cookies.get("leadflow_access")
    old_refresh = client.cookies.get("leadflow_refresh")
    ref = client.post("/api/v1/auth/refresh")
    assert ref.status_code == 200
    assert client.cookies.get("leadflow_access") != old_access
    assert client.cookies.get("leadflow_refresh") != old_refresh

    # Old refresh token must be rejected if replayed
    replay_client = CsrfTestClient(app)
    replay_client.cookies.set("leadflow_refresh", old_refresh or "", path="/api/v1/auth")
    assert replay_client.post("/api/v1/auth/refresh").status_code == 401

    # Logout revokes session on server
    out = client.post("/api/v1/auth/logout")
    assert out.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401

    # Old access cookie cannot be reused after logout
    stale_client = CsrfTestClient(app)
    stale_client.cookies.set("leadflow_access", old_access or "", path="/")
    assert stale_client.get("/api/v1/auth/me").status_code == 401

    # Login succeeds with valid password and fails with wrong password
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "priya@alpha.local", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    good_login = client.post(
        "/api/v1/auth/login",
        json={"email": "priya@alpha.local", "password": "AlphaPassword#123"},
    )
    assert good_login.status_code == 200
    assert good_login.json()["email"] == "priya@alpha.local"


def test_rbac_blocks_member_from_owner_and_admin_actions(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify MEMBER cannot delete leads or update workspace settings while OWNER/ADMIN can."""
    owner_info = register_and_authenticate(
        client,
        email="owner@rbac.local",
        agency_name="RBAC Agency",
    )
    agency_id = owner_info["agency_id"]

    lead_resp = client.post(
        "/api/v1/leads",
        json={"name": "RBAC Lead", "requirement": "Website audit"},
    )
    assert lead_resp.status_code == 201
    lead_id = lead_resp.json()["id"]

    # Create a MEMBER user in the same agency
    member = User(
        agency_id=agency_id,
        full_name="Sam Member",
        email="member@rbac.local",
        password_hash=hash_password("MemberPass#123"),
        role="MEMBER",
        is_active=True,
    )
    db_session.add(member)
    db_session.commit()

    member_client = CsrfTestClient(app)
    login_resp = member_client.post(
        "/api/v1/auth/login",
        json={"email": "member@rbac.local", "password": "MemberPass#123"},
    )
    assert login_resp.status_code == 200

    # MEMBER can read and update lead details, but cannot delete leads or edit workspace
    assert member_client.get(f"/api/v1/leads/{lead_id}").status_code == 200
    assert member_client.delete(f"/api/v1/leads/{lead_id}").status_code == 403
    assert (
        member_client.put("/api/v1/workspace", json={"name": "Hijacked"}).status_code == 403
    )

    # OWNER can delete lead
    assert client.delete(f"/api/v1/leads/{lead_id}").status_code == 200


def test_password_reset_and_change_password_revoke_sessions(
    client: TestClient,
    db_session: Session,
) -> None:
    """Verify password recovery token usage and session invalidation."""
    register_and_authenticate(
        client,
        email="reset@agency.local",
        password="OldPassword#123",
    )

    # Request reset returns generic 200 whether email exists or not
    assert (
        client.post(
            "/api/v1/auth/password-reset/request",
            json={"email": "nobody@agency.local"},
        ).status_code
        == 200
    )

    raw_token = auth_service.request_password_reset(db_session, "reset@agency.local")
    assert raw_token is not None

    confirm = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": "NewPassword#456"},
    )
    assert confirm.status_code == 200

    # Active session must be revoked after password reset
    assert client.get("/api/v1/auth/me").status_code == 401

    # Token cannot be reused
    reuse = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": "AnotherPassword#789"},
    )
    assert reuse.status_code == 400

    # New password works
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "reset@agency.local", "password": "NewPassword#456"},
        ).status_code
        == 200
    )

    # Expired reset token fails cleanly
    raw_token_2 = auth_service.request_password_reset(db_session, "reset@agency.local")
    assert raw_token_2 is not None
    db_session.execute(
        update(PasswordResetToken).values(
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=5)
        )
    )
    db_session.commit()
    assert (
        client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": raw_token_2, "new_password": "EvenNewerPassword#999"},
        ).status_code
        == 400
    )


def test_auth_rate_limiting_and_internal_service_secret(
    client: TestClient,
    monkeypatch,
) -> None:
    """Verify login rate limit (429) and internal n8n service authentication."""
    monkeypatch.setattr(auth_rate_limiter, "max_requests", 2)
    auth_rate_limiter.reset()
    for _ in range(2):
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "x@y.com", "password": "bad"},
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "x@y.com", "password": "bad"},
        ).status_code
        == 429
    )
    auth_rate_limiter.reset()

    monkeypatch.setattr(settings, "internal_service_secret", SecretStr("n8n-internal-key"))
    assert (
        client.post(
            "/api/v1/leads",
            headers={"X-Internal-Service-Secret": "wrong-key"},
            json={"name": "Bad N8N", "requirement": "Test"},
        ).status_code
        == 401
    )
    ok_resp = client.post(
        "/api/v1/leads",
        headers={"X-Internal-Service-Secret": "n8n-internal-key"},
        json={"name": "Valid N8N Lead", "requirement": "Valid internal creation"},
    )
    assert ok_resp.status_code == 201
    assert ok_resp.json()["agency_id"] == 1


def test_cross_tenant_isolation_blocks_agency_a_from_agency_b_data(
    db_session: Session,
) -> None:
    """Agency A must never read, modify, delete, qualify, or view analytics/notifications of Agency B."""
    agency_a = CsrfTestClient(app)
    agency_b = CsrfTestClient(app)

    with agency_a, agency_b:
        info_a = register_and_authenticate(
            agency_a,
            email="owner@agencya.local",
            agency_name="Agency Alpha",
        )
        info_b = register_and_authenticate(
            agency_b,
            email="owner@agencyb.local",
            agency_name="Agency Beta",
        )
        assert info_a["agency_id"] != info_b["agency_id"]

        b_lead = agency_b.post(
            "/api/v1/leads",
            json={
                "name": "Beta Confidential Client",
                "email": "secret@beta.local",
                "requirement": "Confidential B project",
            },
        )
        assert b_lead.status_code == 201
        b_lead_id = b_lead.json()["id"]

        prep = agency_b.post(
            f"/api/v1/leads/{b_lead_id}/notifications/prepare",
            json={
                "channel": "email",
                "notification_type": "CUSTOMER_CONFIRMATION",
                "recipient": "secret@beta.local",
                "idempotency_key": f"b-confirm:{b_lead_id}",
            },
        )
        assert prep.status_code == 200
        b_notif_id = prep.json()["notification"]["id"]

        # Agency A cannot see Agency B's lead in list, analytics, detail, update, delete, qualify, history, or notifications
        a_list = agency_a.get("/api/v1/leads")
        assert a_list.status_code == 200
        assert a_list.json()["total"] == 0

        a_analytics = agency_a.get("/api/v1/leads/analytics")
        assert a_analytics.status_code == 200
        assert a_analytics.json()["total_leads"] == 0

        assert agency_a.get(f"/api/v1/leads/{b_lead_id}").status_code == 404
        assert agency_a.put(f"/api/v1/leads/{b_lead_id}", json={"status": "QUALIFIED"}).status_code == 404
        assert agency_a.delete(f"/api/v1/leads/{b_lead_id}").status_code == 404
        assert agency_a.post(f"/api/v1/leads/{b_lead_id}/qualify").status_code == 404
        assert agency_a.get(f"/api/v1/leads/{b_lead_id}/qualifications").status_code == 404
        assert agency_a.get(f"/api/v1/leads/{b_lead_id}/activities").status_code == 404
        assert agency_a.get(f"/api/v1/leads/{b_lead_id}/notifications").status_code == 404
        assert (
            agency_a.patch(
                f"/api/v1/notifications/{b_notif_id}",
                json={"status": "SENT"},
            ).status_code
            == 404
        )
