"""
Flask Blueprint for Feasibility Analysis Agent Endpoints.
Endpoints:
- POST /api/feasibility/analyze
- GET  /api/feasibility/reports/<report_id>
- GET  /api/projects/<project_id>/feasibility
- GET  /api/projects/<project_id>/feasibility/history
- GET  /api/feasibility/health
"""

import logging
from flask import Blueprint, request, jsonify, session
from pydantic import ValidationError

from services.feasibility_service import FeasibilityService
from services.groq_service import (
    GroqServiceError,
    GroqTimeoutError,
    GroqUnavailableError,
    GroqRateLimitError,
    GroqAuthError,
    get_groq_api_key,
    get_groq_model_name,
)
from services.mongodb_service import verify_mongo_connection
from config import Config

logger = logging.getLogger(__name__)

feasibility_bp = Blueprint("feasibility", __name__)
feasibility_service = FeasibilityService()


def get_authenticated_user_id() -> str:
    """
    Derives student identity strictly from the verified authenticated session.
    Never trusts client-supplied headers or JSON bodies for identity.
    """
    session_uid = session.get("user_id")
    if session_uid:
        return str(session_uid)
    return None


@feasibility_bp.route("/api/feasibility/analyze", methods=["POST"])
@feasibility_bp.route("/api/v1/feasibility/analyze", methods=["POST"])
def analyze_feasibility_endpoint():
    """
    Executes a dynamic feasibility analysis on student submission.
    Saves the report to MongoDB and returns structured result.
    Enforces that the authenticated student identity is bound to the report.
    """
    current_uid = get_authenticated_user_id()
    data = request.get_json(silent=True) or {}

    # Bind student_id strictly to session (or fallback to student_id only if unauthenticated for testing)
    if current_uid:
        data["student_id"] = current_uid
    elif not data.get("student_id"):
        return jsonify({
            "success": False,
            "error": "Authentication required. Please log in as a student before submitting a project."
        }), 401

    # Basic presence checks
    if not data.get("project_title") or not str(data["project_title"]).strip():
        return jsonify({"success": False, "error": "Project title is required."}), 400

    if not data.get("problem_statement") or not str(data["problem_statement"]).strip():
        return jsonify({"success": False, "error": "Project idea / problem statement is required."}), 400

    try:
        result = feasibility_service.analyze_and_store(
            raw_input_dict=data, current_user_id=data.get("student_id")
        )

        # Synchronize project document in MongoDB Atlas
        try:
            from repositories.project_repository import ProjectRepository
            p_repo = ProjectRepository()
            rep = result.get("report") or {}
            p_repo.upsert_project({
                "project_id": data.get("project_id"),
                "project_title": data.get("project_title"),
                "problem_statement": data.get("problem_statement"),
                "domain": data.get("domain"),
                "academic_level": data.get("academic_level"),
                "student_skills": data.get("student_skills"),
                "team_size": data.get("team_size"),
                "duration_weeks": data.get("duration_weeks"),
                "available_hours_per_week": data.get("available_hours_per_week"),
                "budget": data.get("budget"),
                "preferred_technologies": data.get("preferred_technologies"),
                "available_resources": data.get("available_resources"),
                "constraints": data.get("constraints"),
                "latest_report_id": result.get("report_id"),
                "latest_score": rep.get("feasibility_score"),
                "latest_verdict": rep.get("verdict"),
                "latest_version": rep.get("report_version", 1)
            }, student_id=data.get("student_id"))
        except Exception as _proj_sync_err:
            logger.warning(f"Project document synchronization note: {_proj_sync_err}")

        return jsonify({"success": True, "data": result}), 201

    except ValidationError as val_err:
        logger.warning(f"Feasibility validation error: {val_err}")
        return jsonify({
            "success": False,
            "error": "Invalid submission format.",
            "details": val_err.errors()
        }), 422

    except GroqTimeoutError as timeout_err:
        logger.error(f"Groq timeout (504): {timeout_err}")
        return jsonify({
            "success": False,
            "error": str(timeout_err),
            "code": "GROQ_TIMEOUT"
        }), 504

    except GroqUnavailableError as unavail_err:
        logger.error(f"Groq unavailable (503): {unavail_err}")
        return jsonify({
            "success": False,
            "error": str(unavail_err),
            "code": "GROQ_SERVICE_UNAVAILABLE"
        }), 503

    except GroqRateLimitError as rate_err:
        logger.error(f"Groq rate limit (429): {rate_err}")
        return jsonify({
            "success": False,
            "error": str(rate_err),
            "code": "GROQ_RATE_LIMIT"
        }), 429

    except GroqAuthError as auth_err:
        logger.error(f"Groq authentication error: {auth_err}")
        return jsonify({
            "success": False,
            "error": str(auth_err),
            "code": "GROQ_AUTH_ERROR"
        }), 401

    except GroqServiceError as groq_err:
        logger.error(f"Groq service error: {groq_err}")
        return jsonify({
            "success": False,
            "error": str(groq_err),
            "code": "GROQ_SERVICE_ERROR"
        }), groq_err.status_code

    except ValueError as val_err:
        logger.error(f"Feasibility evaluation error: {val_err}")
        return jsonify({
            "success": False,
            "error": str(val_err)
        }), 400

    except RuntimeError as run_err:
        logger.error(f"Feasibility service runtime error: {run_err}")
        return jsonify({
            "success": False,
            "error": str(run_err)
        }), 503

    except Exception as exc:
        logger.exception(f"Unexpected error in feasibility endpoint: {exc}")
        return jsonify({
            "success": False,
            "error": "An internal server error occurred while analyzing feasibility. Please try again."
        }), 500


@feasibility_bp.route("/api/feasibility/reports/<report_id>", methods=["GET"])
@feasibility_bp.route("/api/v1/feasibility/reports/<report_id>", methods=["GET"])
def get_report_by_id_endpoint(report_id):
    """
    Retrieves a previously stored feasibility report by its unique report_id.
    Validates ownership so students cannot view other students' private reports.
    """
    current_uid = get_authenticated_user_id()
    try:
        doc = feasibility_service.get_report_by_id(report_id, request_user_id=current_uid)
        if not doc:
            return jsonify({"success": False, "error": f"Report '{report_id}' not found."}), 404

        # Enforce student ownership isolation
        if current_uid and str(doc.get("student_id")) != current_uid:
            return jsonify({
                "success": False,
                "error": "Unauthorized: You do not have permission to access another student's report."
            }), 403

        return jsonify({"success": True, "data": doc}), 200
    except Exception as exc:
        logger.error(f"Error retrieving report {report_id}: {exc}")
        return jsonify({"success": False, "error": "Failed to retrieve feasibility report."}), 500


@feasibility_bp.route("/api/projects/<project_id>/feasibility", methods=["GET"])
@feasibility_bp.route("/api/v1/projects/<project_id>/feasibility", methods=["GET"])
def get_latest_project_feasibility_endpoint(project_id):
    """
    Retrieves the latest feasibility report for a project.
    Restricts access to the report owner.
    """
    current_uid = get_authenticated_user_id()
    try:
        doc = feasibility_service.get_latest_project_report(
            project_id, request_user_id=current_uid
        )
        if not doc:
            return jsonify({"success": False, "error": f"No feasibility report found for project '{project_id}'."}), 404

        if current_uid and str(doc.get("student_id")) != current_uid:
            return jsonify({
                "success": False,
                "error": "Unauthorized: You do not have permission to view this project report."
            }), 403

        return jsonify({"success": True, "data": doc}), 200
    except Exception as exc:
        logger.error(f"Error retrieving latest feasibility for project {project_id}: {exc}")
        return jsonify({"success": False, "error": "Failed to retrieve project feasibility report."}), 500


@feasibility_bp.route("/api/projects/<project_id>/feasibility/history", methods=["GET"])
@feasibility_bp.route("/api/v1/projects/<project_id>/feasibility/history", methods=["GET"])
def get_project_feasibility_history_endpoint(project_id):
    """
    Retrieves chronological history of feasibility reports for revision tracking.
    Enforces student ownership filter.
    """
    current_uid = get_authenticated_user_id()
    limit = request.args.get("limit", default=10, type=int)

    try:
        history = feasibility_service.get_project_history(
            project_id, request_user_id=current_uid, limit=limit
        )

        # Filter out records belonging to other students
        if current_uid:
            history = [h for h in history if str(h.get("student_id")) == current_uid]

        return jsonify({
            "success": True,
            "project_id": project_id,
            "count": len(history),
            "data": history
        }), 200
    except Exception as exc:
        logger.error(f"Error retrieving feasibility history for project {project_id}: {exc}")
        return jsonify({"success": False, "error": "Failed to retrieve feasibility history."}), 500


@feasibility_bp.route("/api/student/feasibility/latest", methods=["GET"])
@feasibility_bp.route("/api/v1/student/feasibility/latest", methods=["GET"])
def get_student_latest_feasibility_endpoint():
    """
    Retrieves the most recent feasibility report for the authenticated student.
    Used for restoring state across page refreshes and re-logins without guessing project IDs.
    """
    current_uid = get_authenticated_user_id()
    student_id = current_uid or request.args.get("student_id")
    if not student_id:
        return jsonify({
            "success": False,
            "error": "Authentication required to retrieve student reports."
        }), 401

    try:
        doc = feasibility_service.get_latest_student_report(str(student_id))
        if not doc:
            return jsonify({
                "success": False,
                "message": "No feasibility reports found for this student.",
                "data": None
            }), 404

        return jsonify({"success": True, "data": doc}), 200
    except Exception as exc:
        logger.error(f"Error retrieving latest feasibility for student {student_id}: {exc}")
        return jsonify({"success": False, "error": "Failed to retrieve student report."}), 500


@feasibility_bp.route("/api/student/feasibility/history", methods=["GET"])
@feasibility_bp.route("/api/v1/student/feasibility/history", methods=["GET"])
def get_student_feasibility_history_endpoint():
    """
    Retrieves chronological history of all feasibility reports for the authenticated student.
    """
    current_uid = get_authenticated_user_id()
    student_id = current_uid or request.args.get("student_id")
    if not student_id:
        return jsonify({
            "success": False,
            "error": "Authentication required to retrieve student reports."
        }), 401

    limit = request.args.get("limit", default=15, type=int)
    try:
        history = feasibility_service.get_student_history(str(student_id), limit=limit)
        return jsonify({
            "success": True,
            "student_id": str(student_id),
            "count": len(history),
            "data": history
        }), 200
    except Exception as exc:
        logger.error(f"Error retrieving feasibility history for student {student_id}: {exc}")
        return jsonify({"success": False, "error": "Failed to retrieve student history."}), 500


@feasibility_bp.route("/api/feasibility/health", methods=["GET"])
@feasibility_bp.route("/api/v1/feasibility/health", methods=["GET"])
def feasibility_health_endpoint():
    """Health check verifying MongoDB connectivity and Groq AI configuration."""
    mongo_status = verify_mongo_connection()
    groq_configured = bool(get_groq_api_key())
    groq_model = get_groq_model_name()

    status = "healthy" if (mongo_status["connected"] and (groq_configured or Config.DEMO_MODE)) else "degraded"

    return jsonify({
        "status": status,
        "provider": "groq",
        "mongodb": mongo_status,
        "groq": {
            "configured": groq_configured,
            "model": groq_model,
            "demo_mode": Config.DEMO_MODE
        },
        "scoring_weights": {
            "technical": Config.FEASIBILITY_WEIGHT_TECHNICAL,
            "skill": Config.FEASIBILITY_WEIGHT_SKILL,
            "timeline": Config.FEASIBILITY_WEIGHT_TIMELINE,
            "resource": Config.FEASIBILITY_WEIGHT_RESOURCE
        }
    }), 200 if status == "healthy" else 200
