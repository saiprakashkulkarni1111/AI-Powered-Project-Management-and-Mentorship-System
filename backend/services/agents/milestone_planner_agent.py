from services.agents.gemini_client import run_structured_agent
from services.agents.models import MilestonePlanOutput


def plan_milestones(context: dict) -> dict:
    return run_structured_agent(
        "Create a concise, realistic week-by-week academic project plan for the exact "
        "requested duration. Include measurable objectives, deliverables, verification "
        "criteria, and reasonable estimated hours. When previous weeks and a check-in "
        "are supplied, plan the remaining work around the reported blockers and delays; "
        "do not claim completed work is unfinished. Use only the supplied project context.",
        context,
        MilestonePlanOutput,
        agent_name="milestone_planner",
    )