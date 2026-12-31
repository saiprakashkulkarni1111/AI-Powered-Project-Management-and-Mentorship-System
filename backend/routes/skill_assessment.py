from datetime import datetime, timedelta, timezone
from functools import wraps

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint, current_app, g, jsonify, request

from services.agents.skill_assessment_agent import generate_questions


skill_assessment_bp = Blueprint(
    "skill_assessment", __name__, url_prefix="/api/v1/skill-assessment"
)


def auth_required(handler):
    @wraps(handler)
    def wrapped(*args, **kwargs):
        return current_app.extensions["auth_required"](handler)(*args, **kwargs)

    return wrapped


def _clean_expired(db):
    db.skill_assessments.delete_many(
        {"expires_at": {"$lte": datetime.now(timezone.utc)}, "completed": False}
    )


@skill_assessment_bp.post("/generate")
@auth_required
def generate_questions_route():
    body = request.get_json(silent=True) or {}
    skills = body.get("skills")
    if (
        not isinstance(skills, list)
        or not 1 <= len(skills) <= 5
        or not all(isinstance(skill, str) and skill.strip() for skill in skills)
    ):
        return jsonify(message="Select between one and five valid skills."), 400

    db = current_app.extensions["aetheris_db"]
    _clean_expired(db)
    questions = []
    try:
        for skill in dict.fromkeys(item.strip() for item in skills):
            generated = generate_questions(skill, count=10)
            first_question_id = len(questions) + 1
            questions.extend(
                {
                    "id": first_question_id + index,
                    "skill": skill,
                    "q": item["q"],
                    "o": item["o"],
                    "d": item["d"],
                    "a": item["a"],
                    "explanation": item["explanation"],
                }
                for index, item in enumerate(generated)
            )
    except RuntimeError as error:
        current_app.logger.exception("Skill assessment generation failed")
        return jsonify(message=str(error)), 502

    assessment_id = ObjectId()
    db.skill_assessments.insert_one(
        {
            "_id": assessment_id,
            "user_id": g.auth_user["_id"],
            "questions": questions,
            "created_at": datetime.now(timezone.utc),
            "expires_at": datetime.now(timezone.utc) + timedelta(minutes=30),
            "completed": False,
        }
    )
    public_questions = [
        {key: question[key] for key in ("id", "skill", "q", "o", "d")}
        for question in questions
    ]
    return jsonify(
        assessment_id=str(assessment_id),
        total_questions=len(public_questions),
        questions=public_questions,
    )


@skill_assessment_bp.post("/submit")
@auth_required
def submit_assessment():
    body = request.get_json(silent=True) or {}
    assessment_id = body.get("assessment_id")
    answers = body.get("answers")
    if not isinstance(assessment_id, str) or not isinstance(answers, dict):
        return jsonify(message="Provide an assessment ID and answers."), 400
    try:
        object_id = ObjectId(assessment_id)
    except InvalidId:
        return jsonify(message="Assessment not found or expired."), 404

    db = current_app.extensions["aetheris_db"]
    _clean_expired(db)
    assessment = db.skill_assessments.find_one(
        {
            "_id": object_id,
            "user_id": g.auth_user["_id"],
            "completed": False,
            "expires_at": {"$gt": datetime.now(timezone.utc)},
        }
    )
    if not assessment:
        return jsonify(message="Assessment not found or expired."), 404

    questions = assessment["questions"]
    question_ids = {str(question["id"]) for question in questions}
    if set(answers) != question_ids:
        return jsonify(message="Answer every question before submitting."), 400

    score = 0
    skill_results = {}
    for question in questions:
        answer = answers[str(question["id"])]
        if type(answer) is not int or answer not in range(4):
            return jsonify(message="An answer option is invalid."), 400
        result = skill_results.setdefault(
            question["skill"], {"correct": 0, "total": 0}
        )
        result["total"] += 1
        if answer == question["a"]:
            score += 1
            result["correct"] += 1

    total = len(questions)
    percentage = round(score / total * 100, 2) if total else 0
    completed_at = datetime.now(timezone.utc)
    db.skill_assessment_results.insert_one(
        {
            "user_id": g.auth_user["_id"],
            "skills": list(skill_results),
            "total_questions": total,
            "score": score,
            "percentage": percentage,
            "skill_results": skill_results,
            "created_at": completed_at,
        }
    )
    db.skill_assessments.update_one(
        {"_id": object_id}, {"$set": {"completed": True, "completed_at": completed_at}}
    )
    return jsonify(
        score=score,
        total_questions=total,
        percentage=percentage,
        skill_results=skill_results,
    )
