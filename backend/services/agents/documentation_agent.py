from services.agents.gemini_client import run_structured_agent
from services.agents.models import ProjectDocumentOutput


def generate_document(context: dict) -> dict:
    return run_structured_agent(
        "Write the requested academic project document as concise, useful Markdown. "
        "Use the supplied saved project plan and recent check-ins as the source of truth. "
        "Clearly distinguish planned work from completed work, and do not invent results, "
        "references, or measurements.",
        context,
        ProjectDocumentOutput,
        agent_name="documentation",
    )