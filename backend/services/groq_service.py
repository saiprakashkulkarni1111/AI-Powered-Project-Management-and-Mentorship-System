
from services.agents.skill_assessment_agent import generate_questions


def generate_skill_questions(skill, count=10):
    if not isinstance(skill, str) or not skill.strip():
        raise ValueError("Skill name is required.")
    return generate_questions(skill.strip(), count)
