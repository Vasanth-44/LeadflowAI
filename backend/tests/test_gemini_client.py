from types import SimpleNamespace

from pydantic import SecretStr
import pytest

from app.integrations import gemini_client
from app.integrations.gemini_client import (
    GeminiAnalysisError,
    GeminiConfigurationError,
    analyze_lead,
)


def test_analyze_lead_requires_non_empty_api_key(monkeypatch) -> None:
    """Raise GeminiConfigurationError when GEMINI_API_KEY is missing or blank."""
    monkeypatch.setattr(gemini_client.settings, "gemini_api_key", None)
    with pytest.raises(GeminiConfigurationError):
        analyze_lead("Need a CRM")

    monkeypatch.setattr(gemini_client.settings, "gemini_api_key", SecretStr("   "))
    with pytest.raises(GeminiConfigurationError):
        analyze_lead("Need a CRM")


def test_analyze_lead_rejects_empty_requirement(monkeypatch) -> None:
    """Raise ValueError when the customer requirement is blank."""
    monkeypatch.setattr(gemini_client.settings, "gemini_api_key", SecretStr("fake-key"))
    with pytest.raises(ValueError):
        analyze_lead("   ")


def test_analyze_lead_parses_valid_structured_output(monkeypatch) -> None:
    """Parse valid JSON from Gemini Interactions API into LeadAnalysis."""
    monkeypatch.setattr(gemini_client.settings, "gemini_api_key", SecretStr("fake-key"))

    valid_json = (
        '{"industry": "Retail", "business_type": "Boutique", '
        '"project_type": "E-commerce website", "budget_min": 20000, '
        '"budget_max": 30000, "budget_currency": "INR", "timeline": "Two weeks", '
        '"urgency": "high", "intent": "ready_to_purchase", '
        '"buying_signals": ["Specific budget"], "missing_information": [], '
        '"summary": "Boutique needs an e-commerce website in two weeks."}'
    )

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            self.api_key = api_key
            self.interactions = SimpleNamespace(
                create=lambda **kwargs: SimpleNamespace(output_text=valid_json)
            )

    monkeypatch.setattr(gemini_client.genai, "Client", FakeClient)

    result = analyze_lead("Need an e-commerce site in two weeks.")
    assert result.industry == "Retail"
    assert result.urgency == "high"
    assert result.intent == "ready_to_purchase"


def test_analyze_lead_rejects_invalid_structured_output(monkeypatch) -> None:
    """Raise GeminiAnalysisError if Gemini returns malformed JSON."""
    monkeypatch.setattr(gemini_client.settings, "gemini_api_key", SecretStr("fake-key"))

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            self.interactions = SimpleNamespace(
                create=lambda **kwargs: SimpleNamespace(output_text="{invalid-json")
            )

    monkeypatch.setattr(gemini_client.genai, "Client", FakeClient)

    with pytest.raises(GeminiAnalysisError):
        analyze_lead("Need CRM integration.")
