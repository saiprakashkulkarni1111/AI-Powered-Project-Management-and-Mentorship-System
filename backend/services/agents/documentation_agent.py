from services.agents.gemini_client import run_structured_agent
from services.agents.models import ProjectDocumentOutput


def generate_document(context: dict) -> dict:
    return run_structured_agent(
        "Write the requested academic project document as complete, useful Markdown. "
        "Ground every claim in the supplied project data and do not invent results.",
        context,
        ProjectDocumentOutput,
    )