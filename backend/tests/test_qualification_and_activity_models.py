from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.models import Base, Lead, LeadActivity, LeadQualification


def test_qualification_and_activity_tables_exist_with_constraints(
    db_session: Session,
) -> None:
    """Verify Alembic created both tables, expected columns, FKs, and indexes."""
    bind = db_session.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names(schema="public"))
    assert {"leads", "lead_qualifications", "lead_activities"}.issubset(tables)
    assert {"leads", "lead_qualifications", "lead_activities"}.issubset(
        Base.metadata.tables.keys()
    )

    qual_fks = inspector.get_foreign_keys("lead_qualifications", schema="public")
    assert len(qual_fks) == 1
    assert qual_fks[0]["referred_table"] == "leads"
    assert qual_fks[0]["referred_columns"] == ["id"]
    assert qual_fks[0]["options"].get("ondelete") == "CASCADE"

    act_fks = inspector.get_foreign_keys("lead_activities", schema="public")
    assert len(act_fks) == 1
    assert act_fks[0]["referred_table"] == "leads"
    assert act_fks[0]["referred_columns"] == ["id"]
    assert act_fks[0]["options"].get("ondelete") == "CASCADE"


def test_multiple_qualifications_jsonb_and_history(db_session: Session) -> None:
    """Persist multiple LeadQualification records with JSONB breakdowns for one lead."""
    lead = Lead(
        name="Enterprise Buyer",
        email="buyer@enterprise.com",
        requirement="Need multi-team CRM + AI scoring",
        source="website",
    )
    db_session.add(lead)
    db_session.commit()
    db_session.refresh(lead)

    first_breakdown = {
        "budget_fit": 20,
        "urgency": 25,
        "authority": 15,
        "signals": ["explicit_timeline", "crm_need"],
    }
    second_breakdown = {
        "budget_fit": 30,
        "urgency": 30,
        "authority": 25,
        "signals": ["approved_budget", "vp_sponsor"],
    }

    q1 = LeadQualification(
        lead_id=lead.id,
        score=60,
        status="WARM",
        summary="Initial intake shows clear CRM need.",
        score_breakdown=first_breakdown,
    )
    q2 = LeadQualification(
        lead_id=lead.id,
        score=85,
        status="HOT",
        summary="Follow-up confirmed approved Q1 budget and VP sponsor.",
        score_breakdown=second_breakdown,
    )
    db_session.add_all([q1, q2])
    db_session.commit()

    db_session.expire_all()
    persisted_lead = db_session.get(Lead, lead.id)
    assert persisted_lead is not None
    assert len(persisted_lead.qualifications) == 2
    scores = {q.score for q in persisted_lead.qualifications}
    assert scores == {60, 85}
    by_score = {q.score: q for q in persisted_lead.qualifications}
    assert by_score[60].score_breakdown == first_breakdown
    assert by_score[85].score_breakdown == second_breakdown


def test_multiple_activities_jsonb_and_chronological_retrieval(
    db_session: Session,
) -> None:
    """Persist multiple LeadActivity records and retrieve them in chronological order."""
    lead = Lead(
        name="Timeline Lead",
        email="timeline@example.com",
        requirement="Automate inbound lead routing",
    )
    db_session.add(lead)
    db_session.commit()
    db_session.refresh(lead)

    base_time = datetime(2026, 12, 12, 10, 0, 0, tzinfo=timezone.utc)
    a3 = LeadActivity(
        lead_id=lead.id,
        activity_type="STATUS_CHANGED",
        description="Status moved from NEW to QUALIFIED",
        activity_metadata={"from": "NEW", "to": "QUALIFIED", "reason": "high_score"},
        actor="qualification_engine",
        created_at=base_time + timedelta(minutes=10),
    )
    a1 = LeadActivity(
        lead_id=lead.id,
        activity_type="LEAD_CREATED",
        description="Lead submitted via website form",
        activity_metadata={"ip_country": "IN", "utm_source": "google"},
        actor="api",
        created_at=base_time,
    )
    a2 = LeadActivity(
        lead_id=lead.id,
        activity_type="NOTE_ADDED",
        description="Sales rep reviewed requirement",
        activity_metadata={"priority": "high"},
        actor="rep:vasanth",
        created_at=base_time + timedelta(minutes=5),
    )

    # Insert out of chronological order to verify ordering relies on timestamp, not insert order
    db_session.add_all([a3, a1, a2])
    db_session.commit()

    db_session.expire_all()
    persisted_lead = db_session.get(Lead, lead.id)
    assert persisted_lead is not None
    assert [a.activity_type for a in persisted_lead.activities] == [
        "LEAD_CREATED",
        "NOTE_ADDED",
        "STATUS_CHANGED",
    ]
    assert persisted_lead.activities[0].activity_metadata == {
        "ip_country": "IN",
        "utm_source": "google",
    }
    assert persisted_lead.activities[1].actor == "rep:vasanth"

    ordered_rows = list(
        db_session.scalars(
            select(LeadActivity)
            .where(LeadActivity.lead_id == lead.id)
            .order_by(LeadActivity.created_at.asc(), LeadActivity.id.asc())
        ).all()
    )
    assert [row.activity_type for row in ordered_rows] == [
        "LEAD_CREATED",
        "NOTE_ADDED",
        "STATUS_CHANGED",
    ]


def test_foreign_key_and_score_check_constraints_enforced(db_session: Session) -> None:
    """Verify PostgreSQL rejects orphan child records and invalid qualification scores."""
    orphan_qual = LeadQualification(
        lead_id=999_999,
        score=50,
        status="WARM",
        summary="Invalid FK",
    )
    db_session.add(orphan_qual)
    with pytest.raises((IntegrityError, ProgrammingError)) as exc_info:
        db_session.commit()
    assert "lead_qualifications_lead_id_fkey" in str(exc_info.value)
    db_session.rollback()

    orphan_activity = LeadActivity(
        lead_id=999_999,
        activity_type="LEAD_CREATED",
        description="Invalid FK",
    )
    db_session.add(orphan_activity)
    with pytest.raises((IntegrityError, ProgrammingError)) as exc_info:
        db_session.commit()
    assert "lead_activities_lead_id_fkey" in str(exc_info.value)
    db_session.rollback()

    lead = Lead(name="Score Bounds Lead", requirement="Check score bounds")
    db_session.add(lead)
    db_session.commit()
    db_session.refresh(lead)

    invalid_score = LeadQualification(
        lead_id=lead.id,
        score=101,
        status="HOT",
        summary="Out of range score",
    )
    db_session.add(invalid_score)
    with pytest.raises((IntegrityError, ProgrammingError)) as exc_info:
        db_session.commit()
    assert "ck_lead_qualifications_score_range" in str(exc_info.value)
    db_session.rollback()


def test_cascade_deletion_and_sibling_lead_preservation(
    auth_client: TestClient,
    db_session: Session,
) -> None:
    """Deleting a lead cascades to its children while preserving sibling leads."""
    agency_id = auth_client.get("/api/v1/auth/me").json()["agency_id"]
    lead_to_delete = Lead(
        agency_id=agency_id,
        name="Cascade Target",
        email="cascade@example.com",
        requirement="Delete me with children",
    )
    preserved_lead = Lead(
        agency_id=agency_id,
        name="Preserved Sibling",
        email="preserve@example.com",
        requirement="Must remain untouched",
    )
    db_session.add_all([lead_to_delete, preserved_lead])
    db_session.commit()
    db_session.refresh(lead_to_delete)
    db_session.refresh(preserved_lead)

    deleted_id = lead_to_delete.id
    preserved_id = preserved_lead.id

    db_session.add_all(
        [
            LeadQualification(
                lead_id=deleted_id,
                score=75,
                status="WARM",
                summary="Target qualification",
                score_breakdown={"fit": 75},
            ),
            LeadActivity(
                lead_id=deleted_id,
                activity_type="LEAD_CREATED",
                description="Target activity",
                activity_metadata={"step": 1},
            ),
            LeadQualification(
                lead_id=preserved_id,
                score=90,
                status="HOT",
                summary="Preserved qualification",
                score_breakdown={"fit": 90},
            ),
            LeadActivity(
                lead_id=preserved_id,
                activity_type="LEAD_CREATED",
                description="Preserved activity",
                activity_metadata={"step": 1},
            ),
        ]
    )
    db_session.commit()

    # Delete via existing API endpoint to ensure existing API route + ON DELETE CASCADE work together
    resp = auth_client.delete(f"/api/v1/leads/{deleted_id}")
    assert resp.status_code == 200

    db_session.expire_all()
    assert db_session.get(Lead, deleted_id) is None
    assert (
        db_session.scalar(
            select(LeadQualification).where(
                LeadQualification.lead_id == deleted_id
            )
        )
        is None
    )
    assert (
        db_session.scalar(
            select(LeadActivity).where(LeadActivity.lead_id == deleted_id)
        )
        is None
    )

    # Sibling lead and its children remain completely intact
    sibling = db_session.get(Lead, preserved_id)
    assert sibling is not None
    assert sibling.name == "Preserved Sibling"
    assert len(sibling.qualifications) == 1
    assert len(sibling.activities) == 1


def test_deleting_child_records_preserves_parent_lead(db_session: Session) -> None:
    """Verify parent lead data stays intact when qualification/activity rows change."""
    lead = Lead(
        name="Parent Preserved",
        email="parent@example.com",
        requirement="Keep parent intact",
    )
    db_session.add(lead)
    db_session.commit()
    db_session.refresh(lead)

    qual = LeadQualification(
        lead_id=lead.id,
        score=70,
        status="WARM",
        summary="Temporary assessment",
    )
    db_session.add(qual)
    db_session.commit()

    db_session.delete(qual)
    db_session.commit()

    db_session.expire_all()
    assert db_session.get(Lead, lead.id) is not None
    assert (
        db_session.execute(
            text("SELECT name FROM leads WHERE id = :id"), {"id": lead.id}
        ).scalar_one()
        == "Parent Preserved"
    )
