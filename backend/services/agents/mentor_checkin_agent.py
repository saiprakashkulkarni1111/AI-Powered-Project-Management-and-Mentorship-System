from services.agents.gemini_client import run_structured_agent
from services.agents.models import MentorCheckinOutput


def respond_to_checkin(context: dict) -> dict:
    return run_structured_agent(
        "Respond as a supportive academic project mentor to this weekly check-in. "
        "Assess progress, give concrete action items, and set requires_plan_adjustment "
        "to true only when the project timeline should change.",
        context,
        MentorCheckinOutput,
    )