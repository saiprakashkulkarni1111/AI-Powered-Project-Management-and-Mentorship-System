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
from services.groq_service import (
    GroqServiceError,
    generate_skill_questions as _default_generate_skill_questions,
    generate_skill_questions_with_usage,
    get_groq_model_name,
)
from services.mongodb_service import get_mongo_db, serialize_mongo_doc
from services.token_usage_service import empty_usage, merge_usage, record_token_usage
from repositories.user_repository import UserRepository
from config import Config

generate_skill_questions = _default_generate_skill_questions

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
        project_id = data.get("project_id")
        all_questions = []
        accumulated_usage = empty_usage()
        last_model = get_groq_model_name()

        for skill in skills:
            if generate_skill_questions is not _default_generate_skill_questions:
                questions = generate_skill_questions(skill, count=10)
                skill_usage = empty_usage()
            else:
                questions, skill_usage, last_model = generate_skill_questions_with_usage(skill, count=10)
            accumulated_usage = merge_usage(accumulated_usage, skill_usage)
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

        db = get_mongo_db()
        if db is not None and accumulated_usage["calls"] > 0:
            record_token_usage(
                db,
                agent="skill_assessment",
                operation="generate_questions",
                model_used=last_model,
                usage=accumulated_usage,
                user_id=str(user_id),
                project_id=str(project_id) if project_id else None,
                metadata={"skills": skills, "question_count": len(all_questions)},
            )

        clean_expired_assessments()
        assessment_id = secrets.token_urlsafe(32)

        TEMP_ASSESSMENTS[assessment_id] = {
            "user_id": str(user_id),
            "project_id": str(project_id) if project_id else None,
            "questions": all_questions,
            "model_used": last_model,
            "token_usage": accumulated_usage,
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
            "questions": public_questions,
            "model_used": last_model,
            "token_usage": accumulated_usage,
        }), 200

    except GroqServiceError as groq_err:
        logger.error(f"Groq skill assessment error ({groq_err.status_code}): {groq_err.message}")
        return jsonify({
            "error": groq_err.message
        }), groq_err.status_code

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
        token_usage = assessment.get("token_usage") or empty_usage()
        doc = {
            "assessment_id": assessment_id,
            "student_id": user_id,
            "project_id": assessment.get("project_id"),
            "skills": selected_skills,
            "total_questions": total,
            "score": score,
            "percentage": percentage,
            "skill_results": skill_results,
            "model_used": assessment.get("model_used"),
            "token_usage": token_usage,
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
            "skill_results": skill_results,
            "token_usage": token_usage,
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
