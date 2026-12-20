
import pytest

from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError

from app.integrations.gemini_client import GeminiAnalysisError
from app.models.lead import Lead
from app.models.lead_activity import LeadActivity
from app.models.lead_qualification import LeadQualification
from app.schemas.lead_analysis import LeadAnalysis
from app.services import qualification_service


@pytest.fixture
def sample_lead(db_session):
    lead = Lead(
        name="Test Agency Client",
        email="client@example.com",
        source="website",
        requirement=(
            "I need an e-commerce website for my retail business. "
            "My budget is INR 50000 to 80000. "
            "I want to start within two weeks."
        ),
        status="NEW",
    )

    db_session.add(lead)
    db_session.commit()
    db_session.refresh(lead)

    return lead


@pytest.fixture
def sample_analysis():
    return LeadAnalysis(
        industry="Retail",
        business_type="Retailer",
        project_type="E-commerce website",
        budget_min=50000,
        budget_max=80000,
        budget_currency="INR",
        timeline="Two weeks",
        urgency="high",
        intent="ready_to_purchase",
        buying_signals=[
            "Specific budget provided",
            "Ready to start soon",
        ],
        missing_information=[],
        summary="Customer needs an e-commerce website.",
    )


def test_qualify_lead_persists_qualification_and_activity(
    db_session,
    sample_lead,
    sample_analysis,
    monkeypatch,
):
    monkeypatch.setattr(
        qualification_service,
        "analyze_lead",
        lambda requirement: sample_analysis,
    )

    result = qualification_service.qualify_lead(
        db_session,
        sample_lead.id,
    )

    assert result.lead_id == sample_lead.id
    assert result.score == 95
    assert result.status == "HOT"

    assert result.score_breakdown["analysis"]["industry"] == "Retail"
    assert "scoring" in result.score_breakdown

    activity = db_session.scalar(
        select(LeadActivity).where(
            LeadActivity.lead_id == sample_lead.id
        )
    )

    assert activity is not None
    assert activity.activity_type == "LEAD_QUALIFIED"
    assert activity.activity_metadata["qualification_id"] == result.id

    # AI priority must not change the sales lifecycle.
    db_session.refresh(sample_lead)
    assert sample_lead.status == "NEW"


def test_gemini_failure_does_not_create_records(
    db_session,
    sample_lead,
    monkeypatch,
):
    def fail_analysis(requirement):
        raise GeminiAnalysisError("Simulated Gemini failure")

    monkeypatch.setattr(
        qualification_service,
        "analyze_lead",
        fail_analysis,
    )

    with pytest.raises(
        qualification_service.QualificationAnalysisError
    ):
        qualification_service.qualify_lead(
            db_session,
            sample_lead.id,
        )

    qualification_count = db_session.scalar(
        select(func.count())
        .select_from(LeadQualification)
        .where(LeadQualification.lead_id == sample_lead.id)
    )

    activity_count = db_session.scalar(
        select(func.count())
        .select_from(LeadActivity)
        .where(LeadActivity.lead_id == sample_lead.id)
    )

    assert qualification_count == 0
    assert activity_count == 0


def test_missing_lead_raises_error(db_session, monkeypatch):
    with pytest.raises(qualification_service.LeadNotFoundError):
        qualification_service.qualify_lead(db_session, 999999)


def test_database_failure_rolls_back_both_records(
    db_session,
    sample_lead,
    sample_analysis,
    monkeypatch,
):
    monkeypatch.setattr(
        qualification_service,
        "analyze_lead",
        lambda requirement: sample_analysis,
    )

    def fail_commit():
        raise SQLAlchemyError("Simulated database failure")

    monkeypatch.setattr(db_session, "commit", fail_commit)

    with pytest.raises(SQLAlchemyError):
        qualification_service.qualify_lead(
            db_session,
            sample_lead.id,
        )

    # The service must have rolled back both inserts.
    assert db_session.scalar(
        select(func.count())
        .select_from(LeadQualification)
        .where(LeadQualification.lead_id == sample_lead.id)
    ) == 0

    assert db_session.scalar(
        select(func.count())
        .select_from(LeadActivity)
        .where(LeadActivity.lead_id == sample_lead.id)
    ) == 0
