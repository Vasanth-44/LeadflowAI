from app.integrations.gemini_client import analyze_lead

DEFAULT_REQUIREMENT = """
I own a fashion boutique in Hyderabad.
I need an e-commerce website with product listings,
online enquiries and appointment booking.
My budget is between 20000 and 30000 INR.
I want to launch within two weeks.
"""


def main() -> None:
    """Run a manual Gemini lead-analysis check from the CLI."""
    result = analyze_lead(DEFAULT_REQUIREMENT)
    print("\n--- GEMINI LEAD ANALYSIS ---")
    print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
