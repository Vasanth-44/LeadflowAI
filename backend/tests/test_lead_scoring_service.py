
from app.schemas.lead_analysis import LeadAnalysis
from app.services.lead_scoring_service import calculate_lead_score


def test_high_intent_lead_gets_hot_score():
    analysis = LeadAnalysis(
        industry="Fashion",
        business_type="Boutique",
        project_type="E-commerce website",
        budget_min=20000,
        budget_max=30000,
        budget_currency="INR",
        timeline="Two weeks",
        urgency="high",
        intent="ready_to_purchase",
        buying_signals=[
            "Specific budget",
            "Clear requirements",
            "Urgent timeline",
        ],
        missing_information=["Payment gateway"],
        summary="Wants an e-commerce website.",
    )

    result = calculate_lead_score(analysis)

    assert result["score"] == 100
    assert result["status"] == "HOT"


def test_researching_lead_gets_cold_score():
    analysis = LeadAnalysis(
        industry=None,
        business_type=None,
        project_type=None,
        budget_min=None,
        budget_max=None,
        budget_currency=None,
        timeline=None,
        urgency="unknown",
        intent="researching",
        buying_signals=[],
        missing_information=["Budget", "Timeline"],
        summary="The lead is researching available services.",
    )

    result = calculate_lead_score(analysis)

    assert result["score"] == 8
    assert result["status"] == "COLD"


def test_score_never_exceeds_100():
    analysis = LeadAnalysis(
        industry="Technology",
        business_type="Startup",
        project_type="Software development",
        budget_min=10000,
        budget_max=50000,
        budget_currency="INR",
        timeline="Immediately",
        urgency="high",
        intent="ready_to_purchase",
        buying_signals=["A", "B", "C", "D", "E"],
        missing_information=[],
        summary="Ready to purchase.",
    )

    result = calculate_lead_score(analysis)

    assert 0 <= result["score"] <= 100
