"""
Skill Assessment Blueprint (Milestone 4 Enhanced).
Exclusively backed by MongoDB Atlas ('skill_assessments', 'skill_assessment_sessions', and 'users').
Preserves backward compatibility with Milestone 3 skill assessment & token tracking contracts while
adding dynamic question allocation, resumable MongoDB sessions, deterministic proficiency scoring,
idempotent submission, assessment history with deltas, and mandatory onboarding completion.
"""

import logging
import time
from flask import Blueprint, request, jsonify, session

from config import Config
from repositories.user_repository import UserRepository
from services.groq_service import (
    GroqServiceError,
    generate_skill_questions as _default_generate_skill_questions,
)
from services.mongodb_service import get_mongo_db, serialize_mongo_doc
from services.onboarding_guard import get_onboarding_snapshot, is_onboarding_complete
from services.skill_assessment_service import (
    QUESTION_COUNT_BY_TECH_COUNT,
    build_student_skill_context,
    create_assessment_session,
    evaluate_and_persist_assessment,
    get_active_session,
    get_skill_history_and_profile,
    save_draft_progress,
)

generate_skill_questions = _default_generate_skill_questions

logger = logging.getLogger(__name__)

skill_assessment_bp = Blueprint(
    "skill_assessment",
    __name__,
    url_prefix="/api/v1/skill-assessment",
)

# Retained strictly for legacy test compatibility when MongoDB session fallback is needed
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


@skill_assessment_bp.route("/config", methods=["GET"])
def get_assessment_config():
    """Return dynamic question count schedule and configurable proficiency thresholds."""
    return jsonify({
        "success": True,
        "max_technologies": int(getattr(Config, "SKILL_ASSESSMENT_MAX_TECHS", 5)),
        "foundational_question_count": int(getattr(Config, "SKILL_ASSESSMENT_FOUNDATIONAL_COUNT", 10)),
        "question_count_schedule": {str(k): v for k, v in QUESTION_COUNT_BY_TECH_COUNT.items()},
        "min_coverage_per_technology": int(getattr(Config, "SKILL_ASSESSMENT_MIN_COVERAGE_PER_TECH", 2)),
        "proficiency_thresholds": {
            "beginner": f"Below {Config.SKILL_PROFICIENCY_INTERMEDIATE_THRESHOLD:g}%",
            "intermediate": f"{Config.SKILL_PROFICIENCY_INTERMEDIATE_THRESHOLD:g}% to below {Config.SKILL_PROFICIENCY_ADVANCED_THRESHOLD:g}%",
            "advanced": f"{Config.SKILL_PROFICIENCY_ADVANCED_THRESHOLD:g}% and above",
            "intermediate_min": float(Config.SKILL_PROFICIENCY_INTERMEDIATE_THRESHOLD),
            "advanced_min": float(Config.SKILL_PROFICIENCY_ADVANCED_THRESHOLD),
        },
        "note": "Proficiency levels are preliminary assessment-based estimates.",
    }), 200


@skill_assessment_bp.route("/generate", methods=["POST"])
def generate_questions():
    try:
        user_id = session.get("user_id")
        if not user_id:
            return jsonify({"error": "Please log in first."}), 401

        uid = str(user_id)
        data = request.get_json(silent=True) or {}

        no_prior_knowledge = bool(data.get("no_prior_knowledge", False))
        raw_technologies = data.get("selected_technologies")
        is_modern_payload = (
            "selected_technologies" in data
            or "no_prior_knowledge" in data
            or "mode" in data
            or bool(data.get("dynamic_count"))
        )
        if raw_technologies is None:
            raw_technologies = data.get("skills", [])

        requested_mode = str(data.get("mode") or "standalone").strip().lower()
        if requested_mode not in ("onboarding", "reassessment", "standalone"):
            requested_mode = "standalone"

        db = get_mongo_db()
        if db is not None:
            user_doc = UserRepository(db=db).find_by_id(uid)
            # Never let an already-completed student re-enter onboarding mode and accidentally revert status
            if requested_mode == "onboarding" and user_doc and is_onboarding_complete(user_doc):
                requested_mode = "reassessment"

        legacy_per_skill_count = None
        if not is_modern_payload and not no_prior_knowledge:
            # Preserve exact Milestone 3 `/generate` contract when called with `{"skills": [...]}`
            legacy_per_skill_count = 10

        legacy_fn = (
            generate_skill_questions
            if generate_skill_questions is not _default_generate_skill_questions
            else None
        )

        result = create_assessment_session(
            db,
            student_id=uid,
            raw_technologies=raw_technologies,
            no_prior_knowledge=no_prior_knowledge,
            mode=requested_mode,
            project_id=data.get("project_id"),
            legacy_per_skill_count=legacy_per_skill_count,
            legacy_generator_fn=legacy_fn,
        )

        clean_expired_assessments()
        return jsonify({
            "message": "Questions generated successfully.",
            **result,
        }), 200

    except ValueError as val_err:
        return jsonify({"error": str(val_err)}), 400

    except GroqServiceError as groq_err:
        logger.error("Groq skill assessment error (%s): %s", groq_err.status_code, groq_err.message)
        return jsonify({"error": groq_err.message, "retryable": bool(groq_err.retryable)}), groq_err.status_code

    except Exception as error:
        logger.error("Skill assessment error: %s", error, exc_info=True)
        return jsonify({"error": "Unable to generate questions. Please try again.", "retryable": True}), 500


@skill_assessment_bp.route("/active", methods=["GET"])
def get_active_assessment():
    """Return the authenticated student's active resumable assessment session (no answer keys)."""
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Please log in first."}), 401

    db = get_mongo_db()
    if db is None:
        return jsonify({"error": "Database unavailable."}), 503

    mode = (request.args.get("mode") or "").strip().lower() or None
    active = get_active_session(db, str(user_id), mode=mode)
    return jsonify({
        "success": True,
        "has_active_session": bool(active),
        "session": active,
    }), 200


@skill_assessment_bp.route("/sessions/<assessment_id>/progress", methods=["PATCH", "POST"])
def save_assessment_progress(assessment_id: str):
    """Persist draft answers and current question index to MongoDB for reload recovery."""
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Please log in first."}), 401

    db = get_mongo_db()
    if db is None:
        return jsonify({"error": "Database unavailable."}), 503

    data = request.get_json(silent=True) or {}
    draft_answers = data.get("answers") or data.get("draft_answers") or {}
    current_idx = data.get("current_question_index", 0)
    try:
        res = save_draft_progress(
            db,
            student_id=str(user_id),
            assessment_id=assessment_id,
            draft_answers=draft_answers,
            current_question_index=current_idx,
        )
        return jsonify({"success": True, **res}), 200
    except FileNotFoundError as exc:
        return jsonify({"error": str(exc)}), 404
    except TimeoutError as exc:
        return jsonify({"error": str(exc), "code": "SESSION_EXPIRED"}), 410
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        logger.error("Draft progress save error: %s", exc)
        return jsonify({"error": "Unable to save assessment progress."}), 500


@skill_assessment_bp.route("/submit", methods=["POST"])
def submit_assessment():
    try:
        user_id = session.get("user_id")
        if not user_id:
            return jsonify({"error": "Please log in first."}), 401

        uid = str(user_id)
        data = request.get_json(silent=True) or {}
        assessment_id = data.get("assessment_id")
        answers = data.get("answers")

        if not isinstance(assessment_id, str) or not assessment_id:
            return jsonify({"error": "Assessment ID is required."}), 400
        if not isinstance(answers, dict):
            return jsonify({"error": "Answers must be provided."}), 400

        db = get_mongo_db()
        if db is None:
            return jsonify({"error": "Database unavailable: MongoDB Atlas connection failed."}), 503

        clean_expired_assessments()
        mem_fallback = TEMP_ASSESSMENTS.get(assessment_id)

        result, was_duplicate = evaluate_and_persist_assessment(
            db,
            student_id=uid,
            assessment_id=assessment_id,
            answers=answers,
            fallback_memory_session=mem_fallback,
        )

        if assessment_id in TEMP_ASSESSMENTS:
            del TEMP_ASSESSMENTS[assessment_id]

        user_doc = UserRepository(db=db).find_by_id(uid)
        snap = get_onboarding_snapshot(user_doc) if user_doc else {}

        return jsonify({
            "message": (
                "Assessment already submitted. Returning saved results."
                if was_duplicate
                else "Assessment evaluated and saved to MongoDB Atlas."
            ),
            "duplicate": was_duplicate,
            **result,
            "onboarding_completed": snap.get("onboarding_completed", result.get("onboarding_completed")),
            "onboarding_status": snap.get("onboarding_status", result.get("onboarding_status")),
        }), 200

    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 404
    except FileNotFoundError as exc:
        return jsonify({"error": str(exc)}), 404
    except TimeoutError as exc:
        return jsonify({"error": str(exc), "code": "SESSION_EXPIRED"}), 410
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 409
    except Exception as error:
        logger.error("Assessment evaluation error: %s", error, exc_info=True)
        return jsonify({"error": "Unable to evaluate assessment. Your answers were not lost — please retry."}), 500


@skill_assessment_bp.route("/complete-onboarding", methods=["POST"])
def complete_onboarding():
    """Verify a valid completed onboarding assessment exists before returning completion confirmation.

    Students cannot use this endpoint to bypass onboarding without submitting an onboarding assessment.
    """
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Please log in first."}), 401

    db = get_mongo_db()
    if db is None:
        return jsonify({"error": "Database unavailable."}), 503

    uid = str(user_id)
    user_doc = UserRepository(db=db).find_by_id(uid)
    if not user_doc:
        return jsonify({"error": "User not found."}), 404

    if is_onboarding_complete(user_doc):
        return jsonify({
            "success": True,
            "onboarding_completed": True,
            "onboarding_status": "completed",
            "onboarding_assessment_id": user_doc.get("onboarding_assessment_id"),
        }), 200

    # Check if an onboarding assessment result already exists in MongoDB (partial-failure recovery)
    existing_onb = db[Config.MONGODB_COLLECTION_SKILL_ASSESSMENTS].find_one(
        {"student_id": uid, "mode": "onboarding"},
        sort=[("created_at", -1)],
    )
    if not existing_onb:
        return jsonify({
            "success": False,
            "code": "ONBOARDING_ASSESSMENT_REQUIRED",
            "error": "You must complete the onboarding skill assessment before finishing onboarding.",
        }), 403

    now_iso = existing_onb.get("completed_at") or existing_onb.get("created_at")
    updated = UserRepository(db=db).update_onboarding_and_skills_server(
        uid,
        {
            "onboarding_completed": True,
            "onboarding_status": "completed",
            "onboarding_completed_at": now_iso,
            "onboarding_assessment_id": existing_onb["assessment_id"],
        },
    )
    return jsonify({
        "success": True,
        "onboarding_completed": True,
        "onboarding_status": "completed",
        "onboarding_assessment_id": existing_onb["assessment_id"],
        "skill_profile": dict((updated or {}).get("skill_profile") or {}),
    }), 200


@skill_assessment_bp.route("/history", methods=["GET"])
def get_assessment_history():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Please log in first."}), 401

    db = get_mongo_db()
    if db is None:
        return jsonify({"error": "Database unavailable."}), 503

    bundle = get_skill_history_and_profile(db, str(user_id), limit=30)
    return jsonify({
        "success": True,
        "data": bundle["history"],
        "skill_profile": bundle["skill_profile"],
        "selected_technologies": bundle["selected_technologies"],
        "improvements": bundle["improvements"],
        "is_preliminary_estimate": True,
    }), 200


@skill_assessment_bp.route("/profile", methods=["GET"])
def get_skill_profile():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Please log in first."}), 401

    db = get_mongo_db()
    if db is None:
        return jsonify({"error": "Database unavailable."}), 503

    ctx = build_student_skill_context(db, str(user_id))
    user_doc = UserRepository(db=db).find_by_id(str(user_id))
    return jsonify({
        "success": True,
        "skill_context": ctx,
        "skill_profile": dict((user_doc or {}).get("skill_profile") or {}),
        "selected_technologies": list((user_doc or {}).get("selected_technologies") or (user_doc or {}).get("skills") or []),
        "is_preliminary_estimate": True,
    }), 200
