from services.agents.gemini_client import run_structured_agent
from services.agents.models import MentorCheckinOutput


def respond_to_checkin(context: dict) -> dict:
    return run_structured_agent(
        "Respond as a supportive academic project mentor. Analyze the supplied completed "
        "tasks, blockers, delay days, and student message against the saved project plan. "
        "Write mentor_reply as natural, concise prose that sounds clear when read aloud: "
        "use short sentences, avoid markdown symbols, code blocks, and long lists, and "
        "address the student directly. Give specific next actions in action_items, "
        "accurately assess progress, and set requires_plan_adjustment to true only when "
        "the remaining timeline needs revision. Do not invent project results or dismiss "
        "a reported blocker.",
        context,
        MentorCheckinOutput,
        agent_name="mentor_checkin",
    )