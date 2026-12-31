from services.agents.gemini_client import run_structured_agent
from services.agents.models import FeasibilityOutput, ScopeOutput


def assess_feasibility(context: dict) -> dict:
    return run_structured_agent(
        "Evaluate technical, time, and resource feasibility for an academic project. "
        "Give a 0-100 feasibility score, a concise summary_verdict (under 80 characters), "
        "and keep each feasibility field to 1-2 short sentences.",
        context,
        FeasibilityOutput,
        agent_name="feasibility_assessment",
    )


def define_scope(context: dict) -> dict:
    return run_structured_agent(
        "Define one measurable project objective, a bounded list of in-scope work, "
        "and a bounded list of out-of-scope work.",
        context,
        ScopeOutput,
        agent_name="scope_definition",
    )