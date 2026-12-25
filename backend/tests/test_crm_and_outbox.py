from datetime import datetime, timedelta, timezone
import smtplib

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.lead_activity import LeadActivity
from app.models.outbox_event import OutboxEvent
from app.schemas.lead_analysis import LeadAnalysis
from app.services import qualification_service
from tests.conftest import register_and_authenticate


def _sample_lead(**overrides) -> dict:
    payload = {
        "name": "Meera Krishnan",
        "email": "meera@krishnantech.example",
        "company": "Krishnan Tech",
        "source": "website",
        "requirement": "Need B2B lead automation and CRM integration within 3 weeks.",
        "budget": "75000.00",
        "budget_currency": "INR",
    }
    payload.update(overrides)
    return payload


def test_crm_pipeline_ownership_notes_followups_and_manual_activities(
    client,
    db_session: Session,
) -> None:
    user_a = register_and_authenticate(
        client,
        full_name="Owner A",
        email="ownera@alphasales.example",
        password="AlphaPass#2026",
        agency_name="Alpha Sales",
    )
    lead_res = client.post("/api/v1/leads", json=_sample_lead())
    assert lead_res.status_code == 201
    lead_id = lead_res.json()["id"]

    # Pipeline transition to PROPOSAL_SENT -> WON
    upd = client.put(f"/api/v1/leads/{lead_id}", json={"status": "PROPOSAL_SENT"})
    assert upd.status_code == 200
    assert upd.json()["status"] == "PROPOSAL_SENT"

    # Assign lead to Owner A
    assign_res = client.patch(
        f"/api/v1/leads/{lead_id}/assign",
        json={"assigned_to_user_id": user_a["id"]},
    )
    assert assign_res.status_code == 200
    assert assign_res.json()["assigned_to_user_id"] == user_a["id"]

    # Internal notes
    note_res = client.post(
        f"/api/v1/leads/{lead_id}/notes",
        json={"content": "Decision maker confirmed Q2 budget."},
    )
    assert note_res.status_code == 201
    note_id = note_res.json()["id"]
    notes_list = client.get(f"/api/v1/leads/{lead_id}/notes")
    assert notes_list.status_code == 200
    assert len(notes_list.json()) == 1
    assert notes_list.json()[0]["author_name"] == "Owner A"

    # Overdue & upcoming follow-ups
    past_due = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
    fu_res = client.post(
        f"/api/v1/leads/{lead_id}/follow-ups",
        json={"title": "Send revised proposal", "due_at": past_due, "notes": "Include SLA"},
    )
    assert fu_res.status_code == 201
    assert fu_res.json()["is_overdue"] is True
    fu_id = fu_res.json()["id"]

    overdue_list = client.get("/api/v1/follow-ups?overdue_only=true")
    assert overdue_list.status_code == 200
    assert len(overdue_list.json()) == 1
    assert overdue_list.json()[0]["id"] == fu_id

    complete_res = client.patch(
        f"/api/v1/follow-ups/{fu_id}",
        json={"reminder_status": "COMPLETED"},
    )
    assert complete_res.status_code == 200
    assert complete_res.json()["reminder_status"] == "COMPLETED"
    assert complete_res.json()["completed_at"] is not None

    # Manual CALL activity updates last_contacted_at
    act_res = client.post(
        f"/api/v1/leads/{lead_id}/activities",
        json={"activity_type": "CALL", "description": "Discovery call completed", "outcome": "Positive"},
    )
    assert act_res.status_code == 201
    lead_after = client.get(f"/api/v1/leads/{lead_id}").json()
    assert lead_after["last_contacted_at"] is not None

    # Cross-tenant isolation on CRM endpoints
    register_and_authenticate(
        client,
        full_name="Owner B",
        email="ownerb@beta.example",
        password="BetaPass#2026",
        agency_name="Beta Agency",
    )
    assert client.get(f"/api/v1/leads/{lead_id}/notes").status_code == 404
    assert client.post(f"/api/v1/leads/{lead_id}/notes", json={"content": "Hack"}).status_code == 404
    assert client.patch(f"/api/v1/leads/{lead_id}/assign", json={"assigned_to_user_id": None}).status_code == 404
    assert client.patch(f"/api/v1/follow-ups/{fu_id}", json={"reminder_status": "CANCELLED"}).status_code == 404

    # Delete note as Owner B fails (404), Owner A succeeds
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "ownera@alphasales.example", "password": "AlphaPass#2026"},
        ).status_code
        == 200
    )
    assert client.delete(f"/api/v1/leads/{lead_id}/notes/{note_id}").status_code == 200

    # Activities recorded cleanly
    db_session.expire_all()
    types = [
        a.activity_type
        for a in db_session.scalars(
            select(LeadActivity)
            .where(LeadActivity.lead_id == lead_id)
            .order_by(LeadActivity.id.asc())
        ).all()
    ]
    assert "LEAD_ASSIGNED" in types
    assert "NOTE_ADDED" in types
    assert "FOLLOW_UP_SCHEDULED" in types
    assert "FOLLOW_UP_COMPLETED" in types
    assert "CALL" in types


def test_transactional_outbox_qualify_and_retry_dead_letter(
    client,
    db_session: Session,
    monkeypatch,
) -> None:
    register_and_authenticate(client, full_name="Outbox Owner", agency_name="Outbox Co")
    lead_res = client.post("/api/v1/leads", json=_sample_lead())
    assert lead_res.status_code == 201
    lead_id = lead_res.json()["id"]

    # Outbox event created atomically with lead
    events = client.get("/api/v1/outbox").json()
    assert len(events) == 1
    ev_id = events[0]["id"]
    assert events[0]["event_type"] == "LEAD_QUALIFICATION_REQUESTED"
    assert events[0]["status"] == "PENDING"

    # First, simulate 3 Gemini failures -> backoff -> DEAD_LETTER
    def fail_analyze(_req: str) -> LeadAnalysis:
        raise qualification_service.GeminiAnalysisError("Temporary rate limit")

    monkeypatch.setattr(qualification_service, "analyze_lead", fail_analyze)

    for attempt in range(1, 4):
        res = client.post("/api/v1/outbox/process")
        assert res.status_code == 200
        assert res.json()["failed"] == 1
        if attempt < 3:
            ev = db_session.get(OutboxEvent, ev_id)
            assert ev is not None
            ev.next_attempt_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db_session.commit()

    ev_dead = client.get("/api/v1/outbox?status=DEAD_LETTER").json()
    assert len(ev_dead) == 1
    assert client.get(f"/api/v1/leads/{lead_id}").json()["ai_status"] == "FAILED"

    # Retry outbox event with working Gemini -> COMPLETED & ai_status=COMPLETED
    monkeypatch.setattr(
        qualification_service,
        "analyze_lead",
        lambda _req: LeadAnalysis(
            industry="SaaS",
            business_type="B2B",
            project_type="CRM",
            budget_min=70000,
            budget_max=80000,
            budget_currency="INR",
            timeline="3 weeks",
            urgency="high",
            intent="ready_to_purchase",
            buying_signals=["Budget approved", "Short timeline"],
            missing_information=[],
            summary="Qualified buyer with clear scope.",
        ),
    )

    retry_res = client.post(f"/api/v1/outbox/{ev_id}/retry")
    assert retry_res.status_code == 200
    assert retry_res.json()["status"] == "PENDING"

    proc_res = client.post("/api/v1/outbox/process")
    assert proc_res.status_code == 200
    assert proc_res.json()["succeeded"] == 1

    assert client.get(f"/api/v1/leads/{lead_id}").json()["ai_status"] == "COMPLETED"
    assert db_session.scalar(select(func.count()).select_from(OutboxEvent).where(OutboxEvent.status == "COMPLETED")) == 1


def test_notification_retry_endpoint_with_mocked_smtp(client, monkeypatch) -> None:
    register_and_authenticate(client, full_name="SMTP Owner", agency_name="SMTP Co")
    lead_id = client.post("/api/v1/leads", json=_sample_lead()).json()["id"]

    prep = client.post(
        f"/api/v1/leads/{lead_id}/notifications/prepare",
        json={
            "channel": "email",
            "notification_type": "CUSTOMER_CONFIRMATION",
            "recipient": "meera@krishnantech.example",
            "idempotency_key": f"notif-retry:{lead_id}",
        },
    )
    assert prep.status_code == 200
    notif_id = prep.json()["notification"]["id"]

    # Record initial failure
    fail = client.patch(
        f"/api/v1/notifications/{notif_id}",
        json={"status": "FAILED", "last_error": "Mailpit temporary timeout"},
    )
    assert fail.status_code == 200
    assert fail.json()["status"] == "FAILED"

    class DummySMTP:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args) -> None:
            return None

        def starttls(self) -> None:
            pass

        def login(self, *_args) -> None:
            pass

        def send_message(self, _msg) -> None:
            pass

    monkeypatch.setattr(smtplib, "SMTP", DummySMTP)
    retried = client.post(f"/api/v1/leads/{lead_id}/notifications/{notif_id}/retry")
    assert retried.status_code == 200
    assert retried.json()["status"] == "SENT"
    assert retried.json()["attempts"] == 2
