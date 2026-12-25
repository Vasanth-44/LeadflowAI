from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.gemini_client import GeminiAnalysisError
from app.models.lead import Lead
from app.models.lead_activity import LeadActivity
from app.models.lead_qualification import LeadQualification
from app.schemas.lead_analysis import LeadAnalysis
from app.services import qualification_service


def _create_sample_lead(client: TestClient) -> dict:
    resp = client.post(
        "/api/v1/leads",
        json={
            "name": "Priya Boutique",
            "email": "priya@boutique.in",
            "phone": "+91-9876500001",
            "source": "website",
            "requirement": (
                "Need an e-commerce store with online booking, budget INR 50000-75000, "
                "launch in two weeks."
            ),
            "budget": "60000.00",
        },
    )
    assert resp.status_code == 201
    return resp.json()


def test_qualify_lead_endpoint_persists_and_returns_qualification(
    auth_client: TestClient,
    db_session: Session,
    monkeypatch,
) -> None:
    """POST /api/v1/leads/{id}/qualify runs mocked Gemini + scoring and persists history."""
    lead = _create_sample_lead(auth_client)
    lead_id = lead["id"]

    mocked_analysis = LeadAnalysis(
        industry="Retail",
        business_type="Boutique",
        project_type="E-commerce website",
        budget_min=50000,
        budget_max=75000,
        budget_currency="INR",
        timeline="Two weeks",
        urgency="high",
        intent="ready_to_purchase",
        buying_signals=["Explicit budget", "Launch deadline"],
        missing_information=[],
        summary="Boutique needs an e-commerce website within two weeks.",
    )
    monkeypatch.setattr(
        qualification_service,
        "analyze_lead",
        lambda requirement: mocked_analysis,
    )

    resp = auth_client.post(f"/api/v1/leads/{lead_id}/qualify")
    assert resp.status_code == 201
    body = resp.json()

    assert body["lead_id"] == lead_id
    assert body["score"] == 95
    assert body["status"] == "HOT"
    assert body["summary"] == mocked_analysis.summary
    assert body["score_breakdown"]["analysis"]["industry"] == "Retail"
    assert "scoring" in body["score_breakdown"]
    assert body["created_at"]

    # Sales lifecycle status remains decoupled from AI priority
    lead_resp = auth_client.get(f"/api/v1/leads/{lead_id}")
    assert lead_resp.status_code == 200
    assert lead_resp.json()["status"] == "NEW"

    persisted_qual = db_session.get(LeadQualification, body["id"])
    assert persisted_qual is not None
    assert persisted_qual.score == 95

    persisted_activity = db_session.scalar(
        select(LeadActivity).where(
            LeadActivity.lead_id == lead_id,
            LeadActivity.activity_type == "LEAD_QUALIFIED",
        )
    )
    assert persisted_activity is not None
    assert persisted_activity.activity_metadata["qualification_id"] == body["id"]


def test_get_lead_qualifications_empty_and_newest_first(
    auth_client: TestClient,
    db_session: Session,
) -> None:
    """GET /api/v1/leads/{id}/qualifications returns [] when empty and newest-first otherwise."""
    lead = _create_sample_lead(auth_client)
    lead_id = lead["id"]

    empty_resp = auth_client.get(f"/api/v1/leads/{lead_id}/qualifications")
    assert empty_resp.status_code == 200
    assert empty_resp.json() == []

    t0 = datetime(2026, 12, 18, 9, 0, 0, tzinfo=timezone.utc)
    older = LeadQualification(
        lead_id=lead_id,
        score=55,
        status="WARM",
        summary="Older qualification run",
        score_breakdown={"scoring": {"total": 55}},
        created_at=t0,
    )
    newer = LeadQualification(
        lead_id=lead_id,
        score=90,
        status="HOT",
        summary="Newer qualification run",
        score_breakdown={"scoring": {"total": 90}},
        created_at=t0 + timedelta(minutes=15),
    )
    db_session.add_all([older, newer])
    db_session.commit()

    history_resp = auth_client.get(f"/api/v1/leads/{lead_id}/qualifications")
    assert history_resp.status_code == 200
    items = history_resp.json()
    assert len(items) == 2
    assert [item["status"] for item in items] == ["HOT", "WARM"]
    assert [item["score"] for item in items] == [90, 55]
    assert items[0]["summary"] == "Newer qualification run"
    assert items[0]["score_breakdown"] == {"scoring": {"total": 90}}
    assert "created_at" in items[0]


def test_get_lead_activities_empty_and_chronological_order(
    auth_client: TestClient,
    db_session: Session,
) -> None:
    """GET /api/v1/leads/{id}/activities returns [] when empty and chronological order otherwise."""
    agency_id = auth_client.get("/api/v1/auth/me").json()["agency_id"]
    # Insert a bare Lead directly in the authenticated agency so it starts with zero activity rows
    lead = Lead(
        agency_id=agency_id,
        name="Bare Lead",
        email="bare@boutique.in",
        requirement="Verify empty and chronological activity history",
    )
    db_session.add(lead)
    db_session.commit()
    db_session.refresh(lead)
    lead_id = lead.id

    empty_resp = auth_client.get(f"/api/v1/leads/{lead_id}/activities")
    assert empty_resp.status_code == 200
    assert empty_resp.json() == []

    t0 = datetime(2026, 12, 18, 10, 0, 0, tzinfo=timezone.utc)
    second = LeadActivity(
        lead_id=lead_id,
        activity_type="LEAD_QUALIFIED",
        description="Qualified at 85/100",
        activity_metadata={"score": 85, "status": "HOT"},
        actor="system",
        created_at=t0 + timedelta(minutes=5),
    )
    first = LeadActivity(
        lead_id=lead_id,
        activity_type="LEAD_CREATED",
        description="Lead captured from website",
        activity_metadata={"source": "website"},
        actor="api",
        created_at=t0,
    )
    # Insert out of order to ensure SQL ORDER BY drives output
    db_session.add_all([second, first])
    db_session.commit()

    activities_resp = auth_client.get(f"/api/v1/leads/{lead_id}/activities")
    assert activities_resp.status_code == 200
    items = activities_resp.json()
    assert len(items) == 2
    assert [item["activity_type"] for item in items] == [
        "LEAD_CREATED",
        "LEAD_QUALIFIED",
    ]
    assert items[0]["metadata"] == {"source": "website"}
    assert items[0]["actor"] == "api"
    assert items[1]["metadata"] == {"score": 85, "status": "HOT"}
    assert "created_at" in items[0]


def test_missing_lead_returns_404_for_all_phase2_endpoints(
    auth_client: TestClient,
    monkeypatch,
) -> None:
    """All three qualification/activity endpoints return 404 for nonexistent leads."""
    called = False

    def fail_if_called(requirement: str):
        nonlocal called
        called = True
        raise AssertionError("Gemini should not be called for a missing lead")

    monkeypatch.setattr(qualification_service, "analyze_lead", fail_if_called)

    assert auth_client.post("/api/v1/leads/999999/qualify").status_code == 404
    assert called is False
    assert auth_client.get("/api/v1/leads/999999/qualifications").status_code == 404
    assert auth_client.get("/api/v1/leads/999999/activities").status_code == 404


def test_gemini_failure_returns_502_without_leaking_details(
    auth_client: TestClient,
    db_session: Session,
    monkeypatch,
) -> None:
    """Gemini failures return a safe 502 error and leave qualification/activity empty."""
    lead = _create_sample_lead(auth_client)
    lead_id = lead["id"]

    def fail_gemini(requirement: str):
        raise GeminiAnalysisError("Sensitive upstream failure AIzaFakeKey123")

    monkeypatch.setattr(qualification_service, "analyze_lead", fail_gemini)

    resp = auth_client.post(f"/api/v1/leads/{lead_id}/qualify")
    assert resp.status_code == 502
    detail = resp.json()["detail"]
    assert "AIzaFakeKey123" not in detail
    assert "Sensitive" not in detail

    assert (
        db_session.scalar(
            select(LeadQualification).where(LeadQualification.lead_id == lead_id)
        )
        is None
    )
    assert (
        db_session.scalar(
            select(LeadActivity).where(
                LeadActivity.lead_id == lead_id,
                LeadActivity.activity_type == "LEAD_QUALIFIED",
            )
        )
        is None
    )


def test_openapi_documents_all_phase2_routes(client: TestClient) -> None:
    """Verify Swagger /docs and /openapi.json expose all three Phase 2 endpoints."""
    assert client.get("/docs").status_code == 200
    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    paths = openapi.json()["paths"]
    assert "/api/v1/leads/{lead_id}/qualify" in paths
    assert "post" in paths["/api/v1/leads/{lead_id}/qualify"]
    assert "/api/v1/leads/{lead_id}/qualifications" in paths
    assert "get" in paths["/api/v1/leads/{lead_id}/qualifications"]
    assert "/api/v1/leads/{lead_id}/activities" in paths
    assert "get" in paths["/api/v1/leads/{lead_id}/activities"]
