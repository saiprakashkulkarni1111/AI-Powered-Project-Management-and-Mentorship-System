from services.agents.gemini_client import run_structured_agent
from services.agents.models import TechStackOutput


def recommend_technology(context: dict) -> dict:
    return run_structured_agent(
        "Recommend a practical academic project technology stack. Include the layer, "
        "chosen technology, reasoning, learning curve, and rejected alternatives.",
        context,
        TechStackOutput,
        agent_name="technology_recommendation",
    )