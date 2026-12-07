"""
Flask Blueprint for Feasibility Analysis Agent Endpoints.
Endpoints:
- POST /api/feasibility/analyze
- GET  /api/feasibility/reports/<report_id>
- GET  /api/projects/<project_id>/feasibility
- GET  /api/projects/<project_id>/feasibility/history
- GET  /api/student/feasibility/latest
- GET  /api/student/feasibility/history
- GET  /api/feasibility/health
"""

import logging
from typing import Optional
from flask import Blueprint, request, jsonify, session
from pydantic import ValidationError

from services.feasibility_service import FeasibilityService
from services.gemini_service import (
    GeminiServiceError,
    GeminiTimeoutError,
    GeminiUnavailableError,
    GeminiRateLimitError,
    GeminiAuthError,
)
from services.mongodb_service import verify_mongo_connection
from repositories.project_repository import ProjectRepository
from config import Config, sanitize_sensitive_text

logger = logging.getLogger(__name__)

feasibility_bp = Blueprint("feasibility", __name__)
feasibility_service = FeasibilityService()


def get_authenticated_user_id() -> Optional[str]:
    """
    Derives student identity strictly from the verified authenticated session.
    Never trusts client-supplied headers, query params, or JSON bodies for identity.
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
    Strictly requires an authenticated session and enforces ownership.
    """
    current_uid = get_authenticated_user_id()
    if not current_uid:
        return jsonify({
            "success": False,
            "error": "Authentication required. Please log in as a student before submitting a project."
        }), 401

    data = request.get_json(silent=True) or {}
    # Bind student_id strictly to authenticated session (ignore client-supplied student_id)
    data["student_id"] = current_uid

    # Basic presence checks
    if not data.get("project_title") or not str(data["project_title"]).strip():
        return jsonify({"success": False, "error": "Project title is required."}), 400

    if not data.get("problem_statement") or not str(data["problem_statement"]).strip():
        return jsonify({"success": False, "error": "Project idea / problem statement is required."}), 400

    # Verify ownership if referencing an existing project_id
    target_project_id = data.get("project_id")
    if target_project_id:
        try:
            existing_proj = ProjectRepository().get_project_by_id(str(target_project_id))
            if existing_proj and str(existing_proj.get("student_id")) != current_uid:
                return jsonify({
                    "success": False,
                    "error": "Unauthorized: You do not have permission to analyze another student's project."
                }), 403
        except Exception as _own_err:
            logger.debug("Project ownership pre-check skipped: %s", sanitize_sensitive_text(str(_own_err)))

        try:
            existing_rep = feasibility_service.get_latest_project_report(str(target_project_id))
            if existing_rep and str(existing_rep.get("student_id")) != current_uid:
                return jsonify({
                    "success": False,
                    "error": "Unauthorized: You do not have permission to analyze another student's project."
                }), 403
        except Exception as _rep_err:
            logger.debug("Report ownership pre-check skipped: %s", sanitize_sensitive_text(str(_rep_err)))

    try:
        result = feasibility_service.analyze_and_store(
            raw_input_dict=data, current_user_id=current_uid
        )

        # Synchronize project document in MongoDB Atlas
        try:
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
            }, student_id=current_uid)
        except PermissionError:
            return jsonify({
                "success": False,
                "error": "Unauthorized: Cannot modify a project belonging to another student."
            }), 403
        except Exception as _proj_sync_err:
            logger.warning(f"Project document synchronization note: {sanitize_sensitive_text(str(_proj_sync_err))}")

        return jsonify({"success": True, "data": result}), 201

    except ValidationError as val_err:
        logger.warning(f"Feasibility validation error: {sanitize_sensitive_text(str(val_err))}")
        return jsonify({
            "success": False,
            "error": "Invalid submission format.",
            "details": val_err.errors()
        }), 422

    except GeminiTimeoutError as timeout_err:
        logger.error(f"Gemini timeout (504): {sanitize_sensitive_text(str(timeout_err))}")
        return jsonify({
            "success": False,
            "error": sanitize_sensitive_text(str(timeout_err)),
            "code": "GEMINI_TIMEOUT"
        }), 504

    except GeminiUnavailableError as unavail_err:
        logger.error(f"Gemini unavailable (503): {sanitize_sensitive_text(str(unavail_err))}")
        return jsonify({
            "success": False,
            "error": sanitize_sensitive_text(str(unavail_err)),
            "code": "GEMINI_SERVICE_UNAVAILABLE"
        }), 503

    except GeminiRateLimitError as rate_err:
        logger.error(f"Gemini rate limit (429): {sanitize_sensitive_text(str(rate_err))}")
        return jsonify({
            "success": False,
            "error": sanitize_sensitive_text(str(rate_err)),
            "code": "GEMINI_RATE_LIMIT"
        }), 429

    except GeminiAuthError as auth_err:
        logger.error(f"Gemini authentication error: {sanitize_sensitive_text(str(auth_err))}")
        return jsonify({
            "success": False,
            "error": "AI service authentication failed. Please contact the system administrator.",
            "code": "GEMINI_AUTH_ERROR"
        }), 401

    except GeminiServiceError as gemini_err:
        logger.error(f"Gemini service error: {sanitize_sensitive_text(str(gemini_err))}")
        return jsonify({
            "success": False,
            "error": sanitize_sensitive_text(str(gemini_err)),
            "code": "GEMINI_SERVICE_ERROR"
        }), gemini_err.status_code

    except ValueError as val_err:
        logger.error(f"Feasibility evaluation error: {sanitize_sensitive_text(str(val_err))}")
        return jsonify({
            "success": False,
            "error": sanitize_sensitive_text(str(val_err))
        }), 400

    except RuntimeError as run_err:
        logger.error(f"Feasibility service runtime error: {sanitize_sensitive_text(str(run_err))}")
        return jsonify({
            "success": False,
            "error": "Database persistence service is temporarily unavailable."
        }), 503

    except Exception as exc:
        logger.error(f"Unexpected error in feasibility endpoint: {sanitize_sensitive_text(str(exc))}")
        return jsonify({
            "success": False,
            "error": "An internal server error occurred while analyzing feasibility. Please try again."
        }), 500


@feasibility_bp.route("/api/feasibility/reports/<report_id>", methods=["GET"])
@feasibility_bp.route("/api/v1/feasibility/reports/<report_id>", methods=["GET"])
def get_report_by_id_endpoint(report_id):
    """
    Retrieves a previously stored feasibility report by its unique report_id.
    Requires authenticated session and validates ownership.
    """
    current_uid = get_authenticated_user_id()
    if not current_uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    try:
        doc = feasibility_service.get_report_by_id(report_id, request_user_id=current_uid)
        if not doc:
            return jsonify({"success": False, "error": f"Report '{report_id}' not found."}), 404

        if str(doc.get("student_id")) != current_uid:
            return jsonify({
                "success": False,
                "error": "Unauthorized: You do not have permission to access another student's report."
            }), 403

        return jsonify({"success": True, "data": doc}), 200
    except Exception as exc:
        logger.error(f"Error retrieving report {report_id}: {sanitize_sensitive_text(str(exc))}")
        return jsonify({"success": False, "error": "Failed to retrieve feasibility report."}), 500


@feasibility_bp.route("/api/projects/<project_id>/feasibility", methods=["GET"])
@feasibility_bp.route("/api/v1/projects/<project_id>/feasibility", methods=["GET"])
def get_latest_project_feasibility_endpoint(project_id):
    """
    Retrieves the latest feasibility report for a project.
    Requires authenticated session and restricts access to the report owner.
    """
    current_uid = get_authenticated_user_id()
    if not current_uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    try:
        doc = feasibility_service.get_latest_project_report(
            project_id, request_user_id=current_uid
        )
        if not doc:
            return jsonify({"success": False, "error": f"No feasibility report found for project '{project_id}'."}), 404

        if str(doc.get("student_id")) != current_uid:
            return jsonify({
                "success": False,
                "error": "Unauthorized: You do not have permission to view this project report."
            }), 403

        return jsonify({"success": True, "data": doc}), 200
    except Exception as exc:
        logger.error(f"Error retrieving latest feasibility for project {project_id}: {sanitize_sensitive_text(str(exc))}")
        return jsonify({"success": False, "error": "Failed to retrieve project feasibility report."}), 500


@feasibility_bp.route("/api/projects/<project_id>/feasibility/history", methods=["GET"])
@feasibility_bp.route("/api/v1/projects/<project_id>/feasibility/history", methods=["GET"])
def get_project_feasibility_history_endpoint(project_id):
    """
    Retrieves chronological history of feasibility reports for revision tracking.
    Requires authenticated session and enforces student ownership.
    """
    current_uid = get_authenticated_user_id()
    if not current_uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    limit = request.args.get("limit", default=10, type=int)

    try:
        history = feasibility_service.get_project_history(
            project_id, request_user_id=current_uid, limit=limit
        )

        # If project reports exist but belong to another student, return 403 Forbidden
        if history and any(str(h.get("student_id")) != current_uid for h in history):
            owned_only = [h for h in history if str(h.get("student_id")) == current_uid]
            if not owned_only:
                return jsonify({
                    "success": False,
                    "error": "Unauthorized: You do not have permission to view this project's history."
                }), 403
            history = owned_only

        return jsonify({
            "success": True,
            "project_id": project_id,
            "count": len(history),
            "data": history
        }), 200
    except Exception as exc:
        logger.error(f"Error retrieving feasibility history for project {project_id}: {sanitize_sensitive_text(str(exc))}")
        return jsonify({"success": False, "error": "Failed to retrieve feasibility history."}), 500


@feasibility_bp.route("/api/student/feasibility/latest", methods=["GET"])
@feasibility_bp.route("/api/v1/student/feasibility/latest", methods=["GET"])
def get_student_latest_feasibility_endpoint():
    """
    Retrieves the most recent feasibility report for the authenticated student.
    Strictly derives student identity from the authenticated session.
    """
    current_uid = get_authenticated_user_id()
    if not current_uid:
        return jsonify({
            "success": False,
            "error": "Authentication required to retrieve student reports."
        }), 401

    try:
        doc = feasibility_service.get_latest_student_report(current_uid)
        if not doc:
            return jsonify({
                "success": False,
                "message": "No feasibility reports found for this student.",
                "data": None
            }), 404

        return jsonify({"success": True, "data": doc}), 200
    except Exception as exc:
        logger.error(f"Error retrieving latest feasibility for student {current_uid}: {sanitize_sensitive_text(str(exc))}")
        return jsonify({"success": False, "error": "Failed to retrieve student report."}), 500


@feasibility_bp.route("/api/student/feasibility/history", methods=["GET"])
@feasibility_bp.route("/api/v1/student/feasibility/history", methods=["GET"])
def get_student_feasibility_history_endpoint():
    """
    Retrieves chronological history of all feasibility reports for the authenticated student.
    Strictly derives student identity from the authenticated session.
    """
    current_uid = get_authenticated_user_id()
    if not current_uid:
        return jsonify({
            "success": False,
            "error": "Authentication required to retrieve student reports."
        }), 401

    limit = request.args.get("limit", default=15, type=int)
    try:
        history = feasibility_service.get_student_history(current_uid, limit=limit)
        return jsonify({
            "success": True,
            "student_id": current_uid,
            "count": len(history),
            "data": history
        }), 200
    except Exception as exc:
        logger.error(f"Error retrieving feasibility history for student {current_uid}: {sanitize_sensitive_text(str(exc))}")
        return jsonify({"success": False, "error": "Failed to retrieve student history."}), 500


@feasibility_bp.route("/api/feasibility/health", methods=["GET"])
@feasibility_bp.route("/api/v1/feasibility/health", methods=["GET"])
def feasibility_health_endpoint():
    """Health check verifying MongoDB connectivity and Gemini configuration."""
    mongo_status = verify_mongo_connection()
    gemini_configured = bool(Config.GEMINI_API_KEY)

    status = "healthy" if (mongo_status["connected"] and (gemini_configured or Config.DEMO_MODE)) else "degraded"

    return jsonify({
        "status": status,
        "mongodb": mongo_status,
        "gemini": {
            "configured": gemini_configured,
            "model": Config.GEMINI_MODEL,
            "demo_mode": Config.DEMO_MODE
        },
        "scoring_weights": {
            "technical": Config.FEASIBILITY_WEIGHT_TECHNICAL,
            "skill": Config.FEASIBILITY_WEIGHT_SKILL,
            "timeline": Config.FEASIBILITY_WEIGHT_TIMELINE,
            "resource": Config.FEASIBILITY_WEIGHT_RESOURCE
        }
    }), 200
