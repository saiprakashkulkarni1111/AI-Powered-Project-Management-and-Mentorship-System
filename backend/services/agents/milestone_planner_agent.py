from services.agents.gemini_client import run_structured_agent
from services.agents.models import MilestonePlanOutput


def plan_milestones(context: dict) -> dict:
    return run_structured_agent(
        "Create a week-by-week academic project plan for the requested duration. "
        "Include objectives, deliverables, verification criteria and estimated hours. "
        "For replanning, retain completed work and adapt remaining weeks to the check-in.",
        context,
        MilestonePlanOutput,
    )