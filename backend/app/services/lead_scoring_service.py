
from typing import Any

from app.schemas.lead_analysis import LeadAnalysis


def calculate_lead_score(analysis: LeadAnalysis) -> dict[str, Any]:
    """
    Calculate a deterministic lead score between 0 and 100.

    Gemini extracts information. This function applies business rules.
    """

    breakdown: dict[str, dict[str, Any]] = {}

    # 1. Budget clarity: maximum 25
    if analysis.budget_min is not None and analysis.budget_max is not None:
        budget_score = 25
        budget_reason = "Both budget boundaries are available."
    elif analysis.budget_min is not None or analysis.budget_max is not None:
        budget_score = 15
        budget_reason = "Only one budget boundary is available."
    else:
        budget_score = 0
        budget_reason = "No budget information was provided."

    breakdown["budget_clarity"] = {
        "score": budget_score,
        "max_score": 25,
        "reason": budget_reason,
    }

    # 2. Buying intent: maximum 25
    intent_scores = {
        "ready_to_purchase": 25,
        "considering": 15,
        "researching": 5,
        "unknown": 0,
    }
    intent_score = intent_scores[analysis.intent]

    breakdown["buying_intent"] = {
        "score": intent_score,
        "max_score": 25,
        "reason": f"Detected intent: {analysis.intent}.",
    }

    # 3. Urgency: maximum 20
    urgency_scores = {
        "high": 20,
        "medium": 12,
        "low": 5,
        "unknown": 0,
    }
    urgency_score = urgency_scores[analysis.urgency]

    breakdown["urgency"] = {
        "score": urgency_score,
        "max_score": 20,
        "reason": f"Detected urgency: {analysis.urgency}.",
    }

    # 4. Requirement clarity: maximum 15
    clarity_score = 0
    clarity_reasons = []

    if analysis.project_type:
        clarity_score += 8
        clarity_reasons.append("Project type identified")

    if analysis.industry or analysis.business_type:
        clarity_score += 4
        clarity_reasons.append("Business context identified")

    if analysis.summary.strip():
        clarity_score += 3
        clarity_reasons.append("Requirement summary available")

    breakdown["requirement_clarity"] = {
        "score": clarity_score,
        "max_score": 15,
        "reason": (
            ", ".join(clarity_reasons)
            if clarity_reasons
            else "Insufficient requirement details."
        ),
    }

    # 5. Buying signals: maximum 15
    signal_count = len(analysis.buying_signals)
    signal_score = min(signal_count * 5, 15)

    breakdown["buying_signals"] = {
        "score": signal_score,
        "max_score": 15,
        "signal_count": signal_count,
        "reason": f"{signal_count} buying signals identified.",
    }

    total_score = sum(
        factor["score"] for factor in breakdown.values()
    )

    if total_score >= 80:
        qualification_status = "HOT"
    elif total_score >= 50:
        qualification_status = "WARM"
    else:
        qualification_status = "COLD"

    return {
        "score": total_score,
        "status": qualification_status,
        "breakdown": breakdown,
    }
