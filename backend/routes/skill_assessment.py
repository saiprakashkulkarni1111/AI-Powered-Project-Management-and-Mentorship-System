"""
Skill Assessment Blueprint.
Exclusively backed by MongoDB Atlas ('skill_assessments' and 'users' collections).
Eliminates MySQL dependency and preserves existing assessment flow.
"""

import time
import secrets
import logging
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, session
from services.gemini_service import generate_skill_questions
from services.mongodb_service import get_mongo_db, serialize_mongo_doc
from repositories.user_repository import UserRepository
from config import Config

logger = logging.getLogger(__name__)

skill_assessment_bp = Blueprint(
    "skill_assessment",
    __name__,
    url_prefix="/api/v1/skill-assessment"
)

# Short-lived in-memory quiz challenge tokens (before graded submission to MongoDB Atlas)
TEMP_ASSESSMENTS = {}
ASSESSMENT_EXPIRY = 30 * 60


def clean_expired_assessments():
    current_time = time.time()
    expired_ids = [
        assessment_id
        for assessment_id, assessment in TEMP_ASSESSMENTS.items()
        if current_time - assessment["created_at"] > ASSESSMENT_EXPIRY
    ]
    for assessment_id in expired_ids:
        del TEMP_ASSESSMENTS[assessment_id]


@skill_assessment_bp.route("/generate", methods=["POST"])
def generate_questions():
    try:
        user_id = session.get("user_id")
        if not user_id:
            return jsonify({"error": "Please log in first."}), 401

        data = request.get_json(silent=True) or {}
        skills = data.get("skills", [])

        if not isinstance(skills, list) or not skills:
            return jsonify({"error": "Please select at least one skill."}), 400
        if len(skills) > 5:
            return jsonify({"error": "Maximum 5 skills allowed."}), 400
        if not all(isinstance(skill, str) and skill.strip() for skill in skills):
            return jsonify({"error": "Invalid skill selection."}), 400

        skills = list(dict.fromkeys(skill.strip() for skill in skills))
        all_questions = []

        for skill in skills:
            questions = generate_skill_questions(skill, count=10)
            for question in questions:
                all_questions.append({
                    "id": len(all_questions) + 1,
                    "skill": skill,
                    "q": question["q"],
                    "o": question["o"],
                    "d": question["d"],
                    "a": question["a"],
                    "explanation": question["explanation"]
                })

        clean_expired_assessments()
        assessment_id = secrets.token_urlsafe(32)

        TEMP_ASSESSMENTS[assessment_id] = {
            "user_id": str(user_id),
            "questions": all_questions,
            "created_at": time.time()
        }

        public_questions = [
            {
                "id": q["id"],
                "skill": q["skill"],
                "q": q["q"],
                "o": q["o"],
                "d": q["d"]
            }
            for q in all_questions
        ]

        return jsonify({
            "message": "Questions generated successfully.",
            "assessment_id": assessment_id,
            "total_questions": len(public_questions),
            "questions": public_questions
        }), 200

    except Exception as error:
        logger.error(f"Skill assessment error: {error}")
        return jsonify({
            "error": "Unable to generate questions. Please try again."
        }), 500


@skill_assessment_bp.route("/submit", methods=["POST"])
def submit_assessment():
    try:
        user_id = session.get("user_id")
        if not user_id:
            return jsonify({"error": "Please log in first."}), 401

        user_id = str(user_id)
        data = request.get_json(silent=True) or {}
        assessment_id = data.get("assessment_id")
        answers = data.get("answers")

        if not isinstance(assessment_id, str) or not assessment_id:
            return jsonify({"error": "Assessment ID is required."}), 400
        if not isinstance(answers, dict):
            return jsonify({"error": "Answers must be provided."}), 400

        clean_expired_assessments()
        assessment = TEMP_ASSESSMENTS.get(assessment_id)
        if not assessment or str(assessment["user_id"]) != user_id:
            return jsonify({"error": "Assessment not found or expired."}), 404

        questions = assessment["questions"]
        question_ids = {str(q["id"]) for q in questions}
        if set(answers.keys()) != question_ids:
            return jsonify({"error": "Please answer all questions."}), 400

        score = 0
        total = len(questions)
        skill_results = {}

        for question in questions:
            question_id = str(question["id"])
            selected_answer = answers[question_id]

            if type(selected_answer) is not int or selected_answer not in range(4):
                return jsonify({"error": "Invalid answer option."}), 400

            skill = question["skill"]
            if skill not in skill_results:
                skill_results[skill] = {"correct": 0, "total": 0}
            skill_results[skill]["total"] += 1

            if selected_answer == question["a"]:
                score += 1
                skill_results[skill]["correct"] += 1

        percentage = round((score / total) * 100, 2) if total else 0.0
        selected_skills = list(skill_results.keys())

        db = get_mongo_db()
        if db is None:
            return jsonify({"error": "Database unavailable: MongoDB Atlas connection failed."}), 503

        now_iso = datetime.now(timezone.utc).isoformat()
        doc = {
            "assessment_id": assessment_id,
            "student_id": user_id,
            "skills": selected_skills,
            "total_questions": total,
            "score": score,
            "percentage": percentage,
            "skill_results": skill_results,
            "created_at": now_iso,
        }
        db[Config.MONGODB_COLLECTION_SKILL_ASSESSMENTS].insert_one(doc)

        # Also merge evaluated skills into student's user profile in Atlas
        try:
            u_repo = UserRepository(db=db)
            existing_user = u_repo.find_by_id(user_id)
            existing_skills = list(existing_user.get("skills") or []) if existing_user else []
            merged_skills = list(dict.fromkeys(existing_skills + selected_skills))
            u_repo.update_profile(user_id, {"skills": merged_skills})
        except Exception as prof_err:
            logger.debug(f"Skill profile merge skipped: {prof_err}")

        del TEMP_ASSESSMENTS[assessment_id]

        return jsonify({
            "message": "Assessment evaluated and saved to MongoDB Atlas.",
            "score": score,
            "total_questions": total,
            "percentage": percentage,
            "skill_results": skill_results
        }), 200

    except Exception as error:
        logger.error(f"Assessment evaluation error: {error}")
        return jsonify({"error": "Unable to evaluate assessment."}), 500


@skill_assessment_bp.route("/history", methods=["GET"])
def get_assessment_history():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Please log in first."}), 401

    db = get_mongo_db()
    if db is None:
        return jsonify({"error": "Database unavailable."}), 503

    docs = list(
        db[Config.MONGODB_COLLECTION_SKILL_ASSESSMENTS]
        .find({"student_id": str(user_id)})
        .sort("created_at", -1)
        .limit(20)
    )
    return jsonify({
        "success": True,
        "data": [serialize_mongo_doc(d) for d in docs]
    }), 200
