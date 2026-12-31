from services.agents.gemini_client import run_structured_agent
from services.agents.models import RiskAssessmentOutput


def assess_risks(context: dict) -> dict:
    return run_structured_agent(
        "Identify concrete academic project blockers and execution risks from the "
        "supplied context. Return only risks supported by that context. For each risk, "
        "provide a concise title, category, low/medium/high severity, probability from "
        "0 to 1, an observable early warning sign, ordered actionable mitigation steps, "
        "and a practical fallback plan. Do not invent resources or claim completed work.",
        context,
        RiskAssessmentOutput,
        agent_name="risk_assessment",
    )
