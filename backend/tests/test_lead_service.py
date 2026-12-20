from decimal import Decimal
import json

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.lead import Lead
from app.models.lead_activity import LeadActivity
from app.models.lead_qualification import LeadQualification
from app.schemas.lead import LeadCreate, LeadStatus, LeadUpdate
from app.schemas.lead_analysis import LeadAnalysis
from app.services import lead_service, qualification_service


def _make_lead_payload(**overrides) -> LeadCreate:
    data = {
        "name": "Aarav Sharma",
        "email": "aarav@sharma.io",
        "phone": "+91-9811112233",
        "source": "telegram",
        "requirement": "Need CRM automation for inbound sales",
        "budget": Decimal("45000.00"),
    }
    data.update(overrides)
    return LeadCreate(**data)


# --- Lead creation tests (1-4) ---


def test_create_lead_creates_single_lead_created_activity(db_session: Session) -> None:
    """Creating a lead creates the lead and exactly one LEAD_CREATED activity."""
    lead = lead_service.create_lead(db_session, _make_lead_payload())

    # Verify in an independent session that both rows are genuinely committed
    with SessionLocal() as verify_db:
        persisted_lead = verify_db.get(Lead, lead.id)
        assert persisted_lead is not None
        assert persisted_lead.name == "Aarav Sharma"

        activities = list(
            verify_db.scalars(
                select(LeadActivity).where(LeadActivity.lead_id == lead.id)
            ).all()
        )
        assert len(activities) == 1
        activity = activities[0]
        assert activity.lead_id == lead.id
        assert activity.activity_type == "LEAD_CREATED"
        assert activity.actor == "system"
        assert activity.activity_metadata["source"] == "telegram"
        assert activity.activity_metadata["initial_status"] == "NEW"
        assert activity.created_at is not None


# --- Lead status update tests (5-8) ---


def test_status_change_creates_status_changed_activity(db_session: Session) -> None:
    """Changing status logs STATUS_CHANGED with old_status and new_status."""
    lead = lead_service.create_lead(db_session, _make_lead_payload())

    updated = lead_service.update_lead(
        db_session,
        lead.id,
        LeadUpdate(status=LeadStatus.QUALIFIED),
    )
    assert updated is not None
    assert updated.status == "QUALIFIED"

    activities = qualification_service.get_lead_activities(db_session, lead.id)
    assert [a.activity_type for a in activities] == ["LEAD_CREATED", "STATUS_CHANGED"]

    status_event = activities[1]
    assert status_event.activity_metadata == {
        "old_status": "NEW",
        "new_status": "QUALIFIED",
    }
    assert status_event.actor == "system"


def test_updating_lead_without_status_change_does_not_create_status_changed(
    db_session: Session,
) -> None:
    """Updating details while keeping status identical must not emit STATUS_CHANGED."""
    lead = lead_service.create_lead(db_session, _make_lead_payload())

    lead_service.update_lead(
        db_session,
        lead.id,
        LeadUpdate(status=LeadStatus.NEW, phone="+91-9999988888"),
    )

    activities = qualification_service.get_lead_activities(db_session, lead.id)
    assert [a.activity_type for a in activities] == ["LEAD_CREATED", "LEAD_UPDATED"]
    assert activities[1].activity_metadata == {"changed_fields": ["phone"]}


# --- Lead detail update tests (9-12) ---


def test_updating_requirement_creates_lead_updated(db_session: Session) -> None:
    """Updating requirement logs LEAD_UPDATED with 'requirement' in changed_fields."""
    lead = lead_service.create_lead(db_session, _make_lead_payload())

    lead_service.update_lead(
        db_session,
        lead.id,
        LeadUpdate(requirement="Need full CRM + WhatsApp + AI scoring"),
    )

    activities = qualification_service.get_lead_activities(db_session, lead.id)
    assert [a.activity_type for a in activities] == ["LEAD_CREATED", "LEAD_UPDATED"]
    assert activities[1].activity_metadata == {"changed_fields": ["requirement"]}


def test_updating_multiple_fields_records_changed_field_names(
    db_session: Session,
) -> None:
    """Updating status and multiple detail fields records both cleanly."""
    lead = lead_service.create_lead(db_session, _make_lead_payload())

    lead_service.update_lead(
        db_session,
        lead.id,
        LeadUpdate(
            status=LeadStatus.CONTACTED,
            budget=Decimal("75000.00"),
            requirement="Expanded multi-region CRM scope",
            source="website",
        ),
    )

    activities = qualification_service.get_lead_activities(db_session, lead.id)
    assert [a.activity_type for a in activities] == [
        "LEAD_CREATED",
        "STATUS_CHANGED",
        "LEAD_UPDATED",
    ]
    assert activities[1].activity_metadata == {
        "old_status": "NEW",
        "new_status": "CONTACTED",
    }
    assert activities[2].activity_metadata == {
        "changed_fields": ["budget", "requirement", "source"]
    }


def test_updating_with_identical_values_creates_no_extra_activity(
    db_session: Session,
) -> None:
    """No-op updates with identical values must not create duplicate activities."""
    lead = lead_service.create_lead(db_session, _make_lead_payload())

    lead_service.update_lead(
        db_session,
        lead.id,
        LeadUpdate(
            name="Aarav Sharma",
            email="aarav@sharma.io",
            phone="+91-9811112233",
            source="telegram",
            requirement="Need CRM automation for inbound sales",
            budget=Decimal("45000"),
            status=LeadStatus.NEW,
        ),
    )
    # Empty partial update is also a no-op
    lead_service.update_lead(db_session, lead.id, LeadUpdate())

    activities = qualification_service.get_lead_activities(db_session, lead.id)
    assert len(activities) == 1
    assert activities[0].activity_type == "LEAD_CREATED"


def test_activity_metadata_excludes_sensitive_and_personal_values(
    db_session: Session,
) -> None:
    """Activity metadata must not leak PII, secrets, or raw requirement payloads."""
    secret_like_req = "API_KEY_SECRET_SHOULD_NOT_BE_IN_METADATA"
    lead = lead_service.create_lead(
        db_session,
        _make_lead_payload(
            email="private.person@secret-domain.in",
            phone="+91-9123456789",
            requirement=secret_like_req,
        ),
    )
    lead_service.update_lead(
        db_session,
        lead.id,
        LeadUpdate(
            email="updated.private@secret-domain.in",
            phone="+91-9000000000",
            requirement="Updated secret requirement text",
            status=LeadStatus.QUALIFIED,
        ),
    )

    activities = qualification_service.get_lead_activities(db_session, lead.id)
    assert len(activities) == 3

    for activity in activities:
        serialized = json.dumps(activity.activity_metadata)
        assert "private.person" not in serialized
        assert "updated.private" not in serialized
        assert "9123456789" not in serialized
        assert "9000000000" not in serialized
        assert "API_KEY_SECRET" not in serialized
        assert "Updated secret requirement" not in serialized


# --- Transaction integrity & integration tests (13-15) ---


def test_create_lead_rolls_back_when_activity_persistence_fails(
    db_session: Session,
    monkeypatch,
) -> None:
    """If activity persistence fails during create_lead, the lead row must roll back."""

    def fail_commit():
        raise SQLAlchemyError("Simulated commit failure on activity")

    monkeypatch.setattr(db_session, "commit", fail_commit)

    with pytest.raises(SQLAlchemyError):
        lead_service.create_lead(db_session, _make_lead_payload())

    with SessionLocal() as verify_db:
        assert verify_db.scalar(select(func.count()).select_from(Lead)) == 0
        assert verify_db.scalar(select(func.count()).select_from(LeadActivity)) == 0


def test_update_lead_rolls_back_when_activity_persistence_fails(
    db_session: Session,
    monkeypatch,
) -> None:
    """If activity persistence fails during update_lead, the lead update rolls back."""
    lead = lead_service.create_lead(db_session, _make_lead_payload())
    lead_id = lead.id

    def fail_commit():
        raise SQLAlchemyError("Simulated commit failure on update")

    monkeypatch.setattr(db_session, "commit", fail_commit)

    with pytest.raises(SQLAlchemyError):
        lead_service.update_lead(
            db_session,
            lead_id,
            LeadUpdate(status=LeadStatus.QUALIFIED, budget=Decimal("99000.00")),
        )

    with SessionLocal() as verify_db:
        persisted = verify_db.get(Lead, lead_id)
        assert persisted is not None
        assert persisted.status == "NEW"
        assert persisted.budget == Decimal("45000.00")

        activities = list(
            verify_db.scalars(
                select(LeadActivity).where(LeadActivity.lead_id == lead_id)
            ).all()
        )
        assert [a.activity_type for a in activities] == ["LEAD_CREATED"]


def test_existing_qualification_and_activity_workflow_works_together(
    db_session: Session,
    monkeypatch,
) -> None:
    """Create -> Qualify (mocked Gemini) -> Status change preserves complete history."""
    lead = lead_service.create_lead(db_session, _make_lead_payload())

    mocked_analysis = LeadAnalysis(
        industry="SaaS",
        business_type="Startup",
        project_type="CRM Automation",
        budget_min=40000,
        budget_max=50000,
        budget_currency="INR",
        timeline="1 month",
        urgency="high",
        intent="ready_to_purchase",
        buying_signals=["Defined budget", "Urgent timeline"],
        missing_information=[],
        summary="Startup needs CRM automation within 1 month.",
    )
    monkeypatch.setattr(
        qualification_service,
        "analyze_lead",
        lambda requirement: mocked_analysis,
    )

    qualification = qualification_service.qualify_lead(db_session, lead.id)
    assert qualification.score == 95
    assert qualification.status == "HOT"

    lead_service.update_lead(
        db_session,
        lead.id,
        LeadUpdate(status=LeadStatus.CONTACTED),
    )

    activities = qualification_service.get_lead_activities(db_session, lead.id)
    assert [a.activity_type for a in activities] == [
        "LEAD_CREATED",
        "LEAD_QUALIFIED",
        "STATUS_CHANGED",
    ]
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(LeadQualification)
            .where(LeadQualification.lead_id == lead.id)
        )
        == 1
    )
