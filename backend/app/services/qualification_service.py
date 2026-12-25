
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
    *,
    agency_id: int | None = None,
) -> LeadQualification:
    """
    Analyze a lead, calculate its score, and persist qualification history.

    Gemini analysis runs outside the database write transaction.
    Qualification and activity records are committed atomically.
    """

    # STEP 1: Fetch lead context needed for AI extraction (tenant-scoped when agency_id set).
    stmt = select(
        Lead.id,
        Lead.name,
        Lead.requirement,
        Lead.company,
        Lead.industry,
        Lead.project_type,
        Lead.budget,
        Lead.budget_currency,
        Lead.timeline,
        Lead.additional_notes,
    ).where(Lead.id == lead_id)
    if agency_id is not None:
        stmt = stmt.where(Lead.agency_id == agency_id)

    lead_data = db.execute(stmt).one_or_none()

    if lead_data is None:
        db.rollback()
        raise LeadNotFoundError(
            f"Lead with id {lead_id} not found."
        )

    lead_name = lead_data.name
    context_parts = [lead_data.requirement]
    extra_lines: list[str] = []
    if lead_data.company:
        extra_lines.append(f"Company: {lead_data.company}")
    if lead_data.industry:
        extra_lines.append(f"Industry: {lead_data.industry}")
    if lead_data.project_type:
        extra_lines.append(f"Project type: {lead_data.project_type}")
    if lead_data.budget is not None:
        currency = lead_data.budget_currency or "INR"
        extra_lines.append(f"Estimated budget: {currency} {lead_data.budget}")
    if lead_data.timeline:
        extra_lines.append(f"Expected timeline: {lead_data.timeline}")
    if lead_data.additional_notes:
        extra_lines.append(f"Additional details: {lead_data.additional_notes}")

    requirement = (
        f"{lead_data.requirement}\n\nAdditional structured context:\n" + "\n".join(extra_lines)
        if extra_lines
        else lead_data.requirement
    )

    # STEP 2: Close the read transaction and mark ai_status PENDING before calling Gemini.
    lead_ref = db.get(Lead, lead_id)
    if lead_ref is not None:
        lead_ref.ai_status = "PENDING"
        db.commit()
    else:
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
        try:
            failed_lead = db.get(Lead, lead_id)
            if failed_lead is not None:
                failed_lead.ai_status = "FAILED"
                db.commit()
        except SQLAlchemyError:
            db.rollback()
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

        lead.ai_status = "COMPLETED"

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


def _ensure_lead_exists(
    db: Session,
    lead_id: int,
    *,
    agency_id: int | None = None,
) -> None:
    """Verify a lead exists (and belongs to agency_id when scoped)."""
    stmt = select(Lead.id).where(Lead.id == lead_id)
    if agency_id is not None:
        stmt = stmt.where(Lead.agency_id == agency_id)
    exists = db.scalar(stmt)
    if exists is None:
        raise LeadNotFoundError(f"Lead with id {lead_id} not found.")


def get_lead_qualifications(
    db: Session,
    lead_id: int,
    *,
    agency_id: int | None = None,
) -> list[LeadQualification]:
    """Return all qualification records for a lead, newest first."""
    _ensure_lead_exists(db, lead_id, agency_id=agency_id)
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
    *,
    agency_id: int | None = None,
) -> list[LeadActivity]:
    """Return all activity records for a lead in chronological order."""
    _ensure_lead_exists(db, lead_id, agency_id=agency_id)
    stmt = (
        select(LeadActivity)
        .where(LeadActivity.lead_id == lead_id)
        .order_by(
            LeadActivity.created_at.asc(),
            LeadActivity.id.asc(),
        )
    )
    return list(db.scalars(stmt).all())
