from services.agents.gemini_client import run_structured_agent
from services.agents.models import RiskAssessmentOutput


def assess_risks(context: dict) -> dict:
    return run_structured_agent(
        "Identify material project execution risks. For each, include severity, category, "
        "probability from 0 to 1, an early warning sign, mitigation steps, and fallback plan.",
        context,
        RiskAssessmentOutput,
    )