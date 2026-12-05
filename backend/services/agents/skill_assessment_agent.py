from services.agents.gemini_client import run_structured_agent
from services.agents.models import SkillQuestionsOutput


def generate_questions(skill: str, count: int = 10) -> list[dict]:
    result = run_structured_agent(
        f"Generate exactly {count} original multiple-choice questions about {skill}. "
        "Use Beginner, Intermediate, or Advanced difficulty; each question must have "
        "exactly four options and a correct answer index from 0 to 3.",
        {"skill": skill, "count": count},
        SkillQuestionsOutput,
    )
    questions = result["questions"]
    if len(questions) != count:
        raise RuntimeError(f"Gemini returned {len(questions)} questions; expected {count}.")
    return questions