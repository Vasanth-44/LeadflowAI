from datetime import date, datetime, timedelta, timezone

from tests.conftest import register_and_authenticate


def test_team_invitations_rbac_and_deactivation(client) -> None:
    owner = register_and_authenticate(
        client,
        full_name="Team Owner",
        email="teamowner@teamworks.example",
        password="TeamPass#2026",
        agency_name="TeamWorks",
    )

    invite_res = client.post(
        "/api/v1/team/invitations",
        json={"email": "rep@teamworks.example", "role": "MEMBER"},
    )
    assert invite_res.status_code == 201
    invite_token = invite_res.json()["invite_token"]
    assert invite_token

    # Logout owner, accept invitation as MEMBER
    assert client.post("/api/v1/auth/logout").status_code == 200
    accept_res = client.post(
        "/api/v1/team/invitations/accept",
        json={
            "token": invite_token,
            "full_name": "Sales Rep",
            "password": "RepPassword123!",
        },
    )
    assert accept_res.status_code == 201
    rep = accept_res.json()
    assert rep["role"] == "MEMBER"
    assert rep["agency_id"] == owner["agency_id"]

    # Verify MEMBER RBAC guards (CsrfTestClient forwards leadflow_csrf automatically)
    assert client.get("/api/v1/audit-logs").status_code == 403
    assert client.post("/api/v1/team/invitations", json={"email": "x@y.example", "role": "MEMBER"}).status_code == 403

    # Sign back in as OWNER, promote & deactivate rep
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "teamowner@teamworks.example", "password": "TeamPass#2026"},
        ).status_code
        == 200
    )

    role_res = client.patch(
        f"/api/v1/team/members/{rep['id']}/role",
        json={"role": "ADMIN"},
    )
    assert role_res.status_code == 200
    assert role_res.json()["role"] == "ADMIN"

    # Cannot deactivate last active OWNER
    assert (
        client.post(f"/api/v1/team/members/{owner['id']}/deactivate").status_code
        == 400
    )

    # Deactivate member
    deact_res = client.post(f"/api/v1/team/members/{rep['id']}/deactivate")
    assert deact_res.status_code == 200
    assert deact_res.json()["is_active"] is False

    # Deactivated member cannot log back in
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "rep@teamworks.example", "password": "RepPassword123!"},
        ).status_code
        == 401
    )


def test_integrations_encryption_audit_logs_workspace_and_csv_export(client) -> None:
    owner = register_and_authenticate(client, full_name="Sec Owner", agency_name="SecOps Agency")

    # Workspace expanded settings & subscription plan metadata
    ws = client.get("/api/v1/workspace")
    assert ws.status_code == 200
    assert ws.json()["subscription"]["plan_tier"] == "FREE"
    assert ws.json()["subscription"]["billing_status"] == "BILLING_DISABLED"
    assert ws.json()["subscription"]["enforcement_enabled"] is False

    ws_upd = client.put(
        "/api/v1/workspace",
        json={"website": "https://secops.example", "timezone": "UTC", "default_currency": "USD"},
    )
    assert ws_upd.status_code == 200
    assert ws_upd.json()["website"] == "https://secops.example"
    assert ws_upd.json()["default_currency"] == "USD"

    # Configure integration with secret credential and verify it never leaks
    secret_val = "tg-bot-token-super-secret-123"
    int_res = client.put(
        "/api/v1/integrations/telegram",
        json={
            "display_name": "Sales HOT Alerts",
            "config_metadata": {"chat_id": "-100999888"},
            "credentials": {"bot_token": secret_val},
        },
    )
    assert int_res.status_code == 200
    assert int_res.json()["status"] == "CONNECTED"
    assert int_res.json()["has_credentials"] is True
    assert secret_val not in int_res.text

    verify_res = client.post("/api/v1/integrations/telegram/verify")
    assert verify_res.status_code == 200
    assert verify_res.json()["last_sync_at"] is not None

    disc_res = client.post("/api/v1/integrations/telegram/disconnect")
    assert disc_res.status_code == 200
    assert disc_res.json()["has_credentials"] is False

    # Create leads including CSV injection attempt & WON status for analytics
    l1 = client.post(
        "/api/v1/leads",
        json={
            "name": "=CMD|' /C calc'!A0",
            "email": "safe@client.example",
            "source": "website",
            "requirement": "Need enterprise analytics setup",
            "status": "WON",
        },
    )
    assert l1.status_code == 201
    client.patch(
        f"/api/v1/leads/{l1.json()['id']}/assign",
        json={"assigned_to_user_id": owner["id"]},
    )
    past_due = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    client.post(
        f"/api/v1/leads/{l1.json()['id']}/follow-ups",
        json={"title": "Onboarding check-in", "due_at": past_due},
    )

    # CSV export neutralizes formula prefix
    csv_res = client.get("/api/v1/leads/export")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "'=CMD|' /C calc'!A0" in csv_res.text

    # Enhanced analytics
    today = date.today().isoformat()
    analytics_res = client.get(f"/api/v1/leads/analytics?date_from={today}&date_to={today}")
    assert analytics_res.status_code == 200
    analytics = analytics_res.json()
    assert analytics["total_leads"] == 1
    assert analytics["won_count"] == 1
    assert analytics["conversion_rate"] == 100.0
    assert analytics["follow_ups_pending"] == 1
    assert analytics["follow_ups_overdue"] == 1
    assert analytics["owner_breakdown"][0]["full_name"] == "Sec Owner"

    # Audit logs exist & never leak secret_val
    audit_res = client.get("/api/v1/audit-logs")
    assert audit_res.status_code == 200
    actions = {item["action"] for item in audit_res.json()}
    assert {"WORKSPACE_CREATED", "WORKSPACE_UPDATED", "CREDENTIAL_ROTATED", "LEAD_CREATED"} <= actions
    assert secret_val not in audit_res.text
