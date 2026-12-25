from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import engine, get_db, verify_database_connection
from app.models import Base, Lead


def test_app_imports_and_isolated_test_database() -> None:
    """Verify core imports, pg8000 driver, SQLAlchemy connection, and test DB isolation."""
    import pg8000  # noqa: F401
    import sqlalchemy  # noqa: F401

    assert settings.db_name == "leadflow_test"
    assert verify_database_connection() == 1

    with engine.connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar_one() == 1
        alembic_rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert alembic_rev == "9c54b4359827"


def test_alembic_migration_schema_matches_lead_model() -> None:
    """Verify Alembic created public.leads with expected columns, PK, FKs, and indexes."""
    inspector = inspect(engine)
    assert "leads" in inspector.get_table_names(schema="public")
    assert "leads" in Base.metadata.tables

    columns = {col["name"]: col for col in inspector.get_columns("leads", schema="public")}
    expected_columns = {
        "id",
        "agency_id",
        "source_id",
        "idempotency_key",
        "name",
        "email",
        "phone",
        "company",
        "industry",
        "project_type",
        "source",
        "requirement",
        "budget",
        "budget_currency",
        "timeline",
        "additional_notes",
        "status",
        "assigned_to_user_id",
        "last_contacted_at",
        "next_action",
        "ai_status",
        "created_at",
        "updated_at",
    }
    assert set(columns.keys()) == expected_columns
    assert columns["name"]["nullable"] is False
    assert columns["email"]["nullable"] is True
    assert columns["requirement"]["nullable"] is False
    assert columns["agency_id"]["nullable"] is False

    pk = inspector.get_pk_constraint("leads", schema="public")
    assert pk["constrained_columns"] == ["id"]
    fk_tables = {fk["referred_table"] for fk in inspector.get_foreign_keys("leads", schema="public")}
    assert fk_tables == {"agencies", "lead_sources", "users"}

    indexes = {idx["name"] for idx in inspector.get_indexes("leads", schema="public")}
    assert {"ix_leads_id", "ix_leads_email", "ix_leads_status", "ix_leads_agency_id"}.issubset(indexes)


def test_system_endpoints(client: TestClient) -> None:
    """Verify root, health, Swagger docs, and OpenAPI routes return 200."""
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.json()["status"] == "running"

    health_resp = client.get("/api/v1/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "healthy"

    assert client.get("/docs").status_code == 200

    openapi_resp = client.get("/openapi.json")
    assert openapi_resp.status_code == 200
    paths = openapi_resp.json()["paths"]
    assert "/api/v1/leads" in paths
    assert "/api/v1/leads/{lead_id}" in paths


def test_create_and_retrieve_lead_persists_in_postgres(
    auth_client: TestClient,
    db_session: Session,
) -> None:
    """Create a lead via POST and verify persistence via GET and SQLAlchemy."""
    marker = uuid.uuid4().hex[:8]
    payload = {
        "name": f"  Alice {marker}  ",
        "email": f"Alice.{marker}@Example.COM",
        "phone": " +91-9876543210 ",
        "source": "Website",
        "requirement": "Need CRM automation with AI lead qualification",
        "budget": "25000.50",
    }

    create_resp = auth_client.post("/api/v1/leads", json=payload)
    assert create_resp.status_code == 201
    created = create_resp.json()
    lead_id = created["id"]

    assert created["name"] == f"Alice {marker}"
    assert created["email"] == f"alice.{marker}@example.com"
    assert created["phone"] == "+91-9876543210"
    assert created["source"] == "website"
    assert created["status"] == "NEW"
    assert Decimal(str(created["budget"])) == Decimal("25000.50")

    get_resp = auth_client.get(f"/api/v1/leads/{lead_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == lead_id

    db_lead = db_session.get(Lead, lead_id)
    assert db_lead is not None
    assert db_lead.name == f"Alice {marker}"
    assert db_lead.budget == Decimal("25000.50")


def test_duplicate_lead_prevention_and_multi_enquiry_support(auth_client: TestClient) -> None:
    """Reject identical (email, requirement) submissions with 409, allow new enquiries."""
    payload = {
        "name": "Bob Builder",
        "email": "bob@example.com",
        "requirement": "Build B2B sales pipeline",
    }
    first = auth_client.post("/api/v1/leads", json=payload)
    assert first.status_code == 201

    duplicate = auth_client.post(
        "/api/v1/leads",
        json={
            "name": "Bob Builder",
            "email": "BOB@EXAMPLE.COM",
            "requirement": "  Build B2B sales pipeline  ",
        },
    )
    assert duplicate.status_code == 409

    second_enquiry = auth_client.post(
        "/api/v1/leads",
        json={
            "name": "Bob Builder",
            "email": "bob@example.com",
            "requirement": "Second distinct CRM project",
        },
    )
    assert second_enquiry.status_code == 201


def test_list_pagination_filtering_and_literal_search(auth_client: TestClient) -> None:
    """Verify pagination, status/source filters, search, and literal %/_ escaping."""
    samples = [
        {
            "name": "Filter One 100% Real",
            "email": "one@example.com",
            "source": "website",
            "requirement": "Website inquiry",
            "status": "NEW",
        },
        {
            "name": "Filter Two",
            "email": "two@example.com",
            "source": "telegram",
            "requirement": "Telegram inquiry",
            "status": "QUALIFIED",
        },
        {
            "name": "Filter Three",
            "email": "three@example.com",
            "source": "website",
            "requirement": "Another website inquiry",
            "status": "QUALIFIED",
        },
    ]

    for sample in samples:
        assert auth_client.post("/api/v1/leads", json=sample).status_code == 201

    page1 = auth_client.get("/api/v1/leads", params={"page": 1, "page_size": 2})
    assert page1.status_code == 200
    body1 = page1.json()
    assert body1["total"] == 3
    assert body1["total_pages"] == 2
    assert len(body1["items"]) == 2

    page2 = auth_client.get("/api/v1/leads", params={"page": 2, "page_size": 2})
    assert page2.status_code == 200
    assert len(page2.json()["items"]) == 1

    status_filtered = auth_client.get("/api/v1/leads", params={"status": "qualified"})
    assert status_filtered.status_code == 200
    assert status_filtered.json()["total"] == 2

    # Ensure '%' cannot act as a wildcard in status or search
    wildcard_status = auth_client.get("/api/v1/leads", params={"status": "%"})
    assert wildcard_status.status_code == 200
    assert wildcard_status.json()["total"] == 0

    literal_percent_search = auth_client.get("/api/v1/leads", params={"search": "100%"})
    assert literal_percent_search.status_code == 200
    assert literal_percent_search.json()["total"] == 1
    assert literal_percent_search.json()["items"][0]["email"] == "one@example.com"

    source_filtered = auth_client.get("/api/v1/leads", params={"source": "telegram"})
    assert source_filtered.status_code == 200
    assert source_filtered.json()["total"] == 1


def test_update_clear_nullable_fields_and_delete_lead(auth_client: TestClient) -> None:
    """Verify PUT updates fields, clears nullable fields, and DELETE removes record."""
    create_resp = auth_client.post(
        "/api/v1/leads",
        json={
            "name": "Update Target",
            "email": "target@example.com",
            "phone": "9999999999",
            "budget": "12000.00",
            "requirement": "Initial requirement",
        },
    )
    assert create_resp.status_code == 201
    lead_id = create_resp.json()["id"]

    update_resp = auth_client.put(
        f"/api/v1/leads/{lead_id}",
        json={
            "status": "QUALIFIED",
            "budget": None,
            "phone": None,
            "requirement": "Updated enterprise CRM requirement",
        },
    )
    assert update_resp.status_code == 200
    updated = update_resp.json()
    assert updated["status"] == "QUALIFIED"
    assert updated["budget"] is None
    assert updated["phone"] is None
    assert updated["requirement"] == "Updated enterprise CRM requirement"

    delete_resp = auth_client.delete(f"/api/v1/leads/{lead_id}")
    assert delete_resp.status_code == 200
    assert delete_resp.json()["id"] == lead_id
    assert auth_client.get(f"/api/v1/leads/{lead_id}").status_code == 404


def test_invalid_input_null_required_and_missing_lead_handling(
    auth_client: TestClient,
) -> None:
    """Verify 422 on invalid input/enum/explicit null for required fields, and 404s."""
    invalid_create = auth_client.post(
        "/api/v1/leads",
        json={
            "name": "   ",
            "email": "not-an-email",
            "requirement": "Valid requirement",
            "budget": -100,
            "status": "NOT_A_REAL_STATUS",
        },
    )
    assert invalid_create.status_code == 422

    created = auth_client.post(
        "/api/v1/leads",
        json={
            "name": "Valid Lead",
            "requirement": "Valid requirement",
        },
    )
    assert created.status_code == 201
    lead_id = created.json()["id"]

    null_required_update = auth_client.put(
        f"/api/v1/leads/{lead_id}",
        json={"name": None},
    )
    assert null_required_update.status_code == 422

    invalid_status_update = auth_client.put(
        f"/api/v1/leads/{lead_id}",
        json={"status": "UNKNOWN_STATE"},
    )
    assert invalid_status_update.status_code == 422

    missing_id = 999_999_999
    assert auth_client.get(f"/api/v1/leads/{missing_id}").status_code == 404
    assert (
        auth_client.put(f"/api/v1/leads/{missing_id}", json={"status": "QUALIFIED"}).status_code
        == 404
    )
    assert auth_client.delete(f"/api/v1/leads/{missing_id}").status_code == 404


def test_get_db_rolls_back_uncommitted_changes_on_exception() -> None:
    """Verify get_db() rolls back uncommitted work when an exception occurs."""
    gen = get_db()
    db = next(gen)
    db.add(Lead(name="Rollback Lead", requirement="Should not commit"))
    db.flush()

    with pytest.raises(RuntimeError):
        gen.throw(RuntimeError("Simulated failure before commit"))

    with Session(engine) as check_db:
        count = check_db.query(Lead).filter(Lead.name == "Rollback Lead").count()
        assert count == 0


def test_lead_analytics_aggregates_counts_and_latest_qualifications(
    auth_client: TestClient,
    db_session: Session,
) -> None:
    """Verify GET /api/v1/leads/analytics computes accurate counts and latest AI priority."""
    from app.models.lead_qualification import LeadQualification

    empty = auth_client.get("/api/v1/leads/analytics")
    assert empty.status_code == 200
    assert empty.json() == {
        "total_leads": 0,
        "qualified_leads": 0,
        "average_score": None,
        "won_count": 0,
        "lost_count": 0,
        "conversion_rate": 0.0,
        "follow_ups_pending": 0,
        "follow_ups_completed": 0,
        "follow_ups_overdue": 0,
        "by_status": {},
        "by_priority": {"HOT": 0, "WARM": 0, "COLD": 0},
        "by_source": {},
        "score_distribution": {"80-100": 0, "50-79": 0, "0-49": 0},
        "owner_breakdown": [],
        "recent_activities": [],
    }

    r1 = auth_client.post(
        "/api/v1/leads",
        json={
            "name": "Analytics One",
            "email": "a1@example.com",
            "source": "website",
            "requirement": "CRM project",
            "status": "NEW",
        },
    )
    r2 = auth_client.post(
        "/api/v1/leads",
        json={
            "name": "Analytics Two",
            "email": "a2@example.com",
            "source": "telegram",
            "requirement": "Booking bot",
            "status": "QUALIFIED",
        },
    )
    assert r1.status_code == 201 and r2.status_code == 201
    id1, id2 = r1.json()["id"], r2.json()["id"]

    # Lead 1 qualified twice (WARM then HOT -> latest HOT should count once)
    db_session.add_all(
        [
            LeadQualification(
                lead_id=id1,
                score=60,
                status="WARM",
                summary="First run",
            ),
            LeadQualification(
                lead_id=id1,
                score=90,
                status="HOT",
                summary="Second run",
            ),
            LeadQualification(
                lead_id=id2,
                score=30,
                status="COLD",
                summary="Cold run",
            ),
        ]
    )
    db_session.commit()

    resp = auth_client.get("/api/v1/leads/analytics")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_leads"] == 2
    assert body["qualified_leads"] == 2
    assert body["average_score"] == 60.0
    assert body["by_status"] == {"NEW": 1, "QUALIFIED": 1}
    assert body["by_priority"]["HOT"] == 1
    assert body["by_priority"]["WARM"] == 0
    assert body["by_priority"]["COLD"] == 1
    assert body["by_source"] == {"website": 1, "telegram": 1}
    assert body["score_distribution"] == {"80-100": 1, "50-79": 0, "0-49": 1}
    assert len(body["recent_activities"]) == 2
    assert {item["activity_type"] for item in body["recent_activities"]} == {"LEAD_CREATED"}


def test_list_priority_filter_and_enriched_qualification_fields(
    auth_client: TestClient,
    db_session: Session,
) -> None:
    """Verify server-side priority filtering and latest qualification fields on LeadResponse."""
    from app.models.lead_qualification import LeadQualification

    hot_resp = auth_client.post(
        "/api/v1/leads",
        json={
            "name": "Hot Lead",
            "email": "hot@example.com",
            "source": "website",
            "requirement": "Urgent enterprise build",
        },
    )
    unqual_resp = auth_client.post(
        "/api/v1/leads",
        json={
            "name": "Unqualified Lead",
            "email": "unqual@example.com",
            "source": "email",
            "requirement": "General inquiry",
        },
    )
    assert hot_resp.status_code == 201 and unqual_resp.status_code == 201
    hot_id = hot_resp.json()["id"]
    unqual_id = unqual_resp.json()["id"]

    db_session.add(
        LeadQualification(
            lead_id=hot_id,
            score=88,
            status="HOT",
            summary="Strong fit",
        )
    )
    db_session.commit()

    hot_list = auth_client.get("/api/v1/leads?priority=HOT")
    assert hot_list.status_code == 200
    assert hot_list.json()["total"] == 1
    assert hot_list.json()["items"][0]["id"] == hot_id
    assert hot_list.json()["items"][0]["latest_qualification_score"] == 88
    assert hot_list.json()["items"][0]["latest_qualification_status"] == "HOT"

    unqual_list = auth_client.get("/api/v1/leads?priority=UNQUALIFIED")
    assert unqual_list.status_code == 200
    assert unqual_list.json()["total"] == 1
    assert unqual_list.json()["items"][0]["id"] == unqual_id
    assert unqual_list.json()["items"][0]["latest_qualification_score"] is None
    assert unqual_list.json()["items"][0]["latest_qualification_status"] is None

    single_hot = auth_client.get(f"/api/v1/leads/{hot_id}")
    assert single_hot.status_code == 200
    assert single_hot.json()["latest_qualification_score"] == 88
    assert single_hot.json()["latest_qualification_status"] == "HOT"
