
import logging

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.integrations.gemini_client import (
    GeminiAnalysisError,
    GeminiConfigurationError,
    analyze_lead,
)
from app.models.lead import Lead
from app.models.lead_activity import LeadActivity
from app.models.lead_qualification import LeadQualification
from app.services.lead_scoring_service import calculate_lead_score

logger = logging.getLogger("leadflow.qualification_service")


class LeadNotFoundError(Exception):
    """Raised when the requested lead does not exist."""


class QualificationAnalysisError(Exception):
    """Raised when AI analysis cannot be completed."""


def qualify_lead(
    db: Session,
    lead_id: int,
) -> LeadQualification:
    """
    Analyze a lead, calculate its score, and persist qualification history.

    Gemini analysis runs outside the database write transaction.
    Qualification and activity records are committed atomically.
    """

    # STEP 1: Fetch only the required lead information.
    lead_data = db.execute(
        select(Lead.id, Lead.name, Lead.requirement).where(
            Lead.id == lead_id
        )
    ).one_or_none()

    if lead_data is None:
        db.rollback()
        raise LeadNotFoundError(
            f"Lead with id {lead_id} not found."
        )

    lead_name = lead_data.name
    requirement = lead_data.requirement

    # STEP 2: Close the read transaction before calling Gemini.
    db.rollback()

    # STEP 3: Extract structured information using Gemini.
    try:
        analysis = analyze_lead(requirement)

    except (
        GeminiAnalysisError,
        GeminiConfigurationError,
        ValueError,
    ) as exc:
        logger.warning(
            "Qualification analysis failed for lead %s: %s",
            lead_id,
            exc.__class__.__name__,
        )
        raise QualificationAnalysisError(
            "Unable to analyze this lead. Please try again later."
        ) from exc

    # STEP 4: Calculate the deterministic Python score.
    scoring_result = calculate_lead_score(analysis)

    # Keep both AI extraction and Python scoring transparent.
    stored_breakdown = {
        "analysis": analysis.model_dump(mode="json"),
        "scoring": scoring_result["breakdown"],
    }

    # STEP 5: Start the database write transaction.
    try:
        # Recheck the lead because it may have been deleted
        # while Gemini was processing the requirement.
        lead = db.get(Lead, lead_id)

        if lead is None:
            db.rollback()
            raise LeadNotFoundError(
                f"Lead with id {lead_id} no longer exists."
            )

        qualification = LeadQualification(
            lead_id=lead_id,
            score=scoring_result["score"],
            status=scoring_result["status"],
            summary=analysis.summary,
            score_breakdown=stored_breakdown,
        )

        db.add(qualification)

        # Generate qualification ID before creating activity metadata.
        db.flush()

        activity = LeadActivity(
            lead_id=lead_id,
            activity_type="LEAD_QUALIFIED",
            description=(
                f"Lead '{lead_name}' was analyzed successfully. "
                f"AI priority: {scoring_result['status']} "
                f"({scoring_result['score']}/100)."
            ),
            activity_metadata={
                "qualification_id": qualification.id,
                "score": scoring_result["score"],
                "status": scoring_result["status"],
            },
            actor="system",
        )

        db.add(activity)

        # Both records succeed together or fail together.
        db.commit()

        db.refresh(qualification)

        logger.info(
            "Lead %s qualified: %s (%s/100)",
            lead_id,
            qualification.status,
            qualification.score,
        )

        return qualification

    except SQLAlchemyError:
        db.rollback()

        logger.exception(
            "Database persistence failed for lead %s",
            lead_id,
        )
        raise


def _ensure_lead_exists(db: Session, lead_id: int) -> None:
    """Verify a lead exists without loading unnecessary columns or relationships."""
    exists = db.scalar(select(Lead.id).where(Lead.id == lead_id))
    if exists is None:
        raise LeadNotFoundError(f"Lead with id {lead_id} not found.")


def get_lead_qualifications(
    db: Session,
    lead_id: int,
) -> list[LeadQualification]:
    """Return all qualification records for a lead, newest first."""
    _ensure_lead_exists(db, lead_id)
    stmt = (
        select(LeadQualification)
        .where(LeadQualification.lead_id == lead_id)
        .order_by(
            LeadQualification.created_at.desc(),
            LeadQualification.id.desc(),
        )
    )
    return list(db.scalars(stmt).all())


def get_lead_activities(
    db: Session,
    lead_id: int,
) -> list[LeadActivity]:
    """Return all activity records for a lead in chronological order."""
    _ensure_lead_exists(db, lead_id)
    stmt = (
        select(LeadActivity)
        .where(LeadActivity.lead_id == lead_id)
        .order_by(
            LeadActivity.created_at.asc(),
            LeadActivity.id.asc(),
        )
    )
    return list(db.scalars(stmt).all())
