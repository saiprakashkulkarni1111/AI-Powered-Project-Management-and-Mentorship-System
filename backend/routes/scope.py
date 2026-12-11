"""
Flask Blueprint for Integrated Academic Scope Definition Agent Endpoints.
Connects student UI & orchestrator to teammate's Reusable AI Scope Agent.

Endpoints:
- POST /api/v1/scope/generate
- POST /api/v1/scope/check
- POST /api/v1/scope/chat
- GET  /api/v1/projects/<project_id>/scope/interactions
- GET  /api/v1/scope/reports/<report_id>
- GET  /api/v1/projects/<project_id>/scope/latest
- GET  /api/v1/projects/<project_id>/scope/history
- GET  /api/v1/scope/health
"""

import logging
from flask import Blueprint, request, jsonify, session
from pydantic import ValidationError

from config import Config
from services.scope_service import ScopeService
from services.groq_service import (
    GroqTimeoutError,
    GroqUnavailableError,
    GroqRateLimitError,
    GroqAuthError,
    GroqServiceError,
    get_groq_model_name,
)

logger = logging.getLogger(__name__)

scope_bp = Blueprint("scope", __name__)
scope_service = ScopeService()


def get_authenticated_user_id():
    """Derives student identity strictly from the verified authenticated session."""
    session_uid = session.get("user_id")
    if session_uid:
        return str(session_uid)
    return None


@scope_bp.route("/api/v1/scope/generate", methods=["POST"])
@scope_bp.route("/api/scope/generate", methods=["POST"])
def generate_scope_endpoint():
    """Executes integrated Academic Scope Definition Agent on validated feasibility inputs."""
    current_uid = get_authenticated_user_id()
    data = request.get_json(silent=True) or {}

    if current_uid:
        data["student_id"] = current_uid
    elif not data.get("student_id"):
        return jsonify({
            "success": False,
            "error": "Authentication required. Please log in as a student."
        }), 401

    if not data.get("project_id"):
        return jsonify({"success": False, "error": "project_id is required."}), 400
    if not data.get("feasibility_report_id"):
        return jsonify({"success": False, "error": "feasibility_report_id is required."}), 400

    try:
        result = scope_service.generate_and_store(
            raw_input_dict=data, current_user_id=data.get("student_id")
        )
        return jsonify({
            "success": True,
            "scope_report_id": result["scope_report_id"],
            "scope_version": result["scope_version"],
            "report": result["report"],
            "metadata": result["metadata"]
        }), 200

    except ValidationError as val_err:
        return jsonify({
            "success": False,
            "error": "Invalid scope generation request payload.",
            "details": val_err.errors()
        }), 422
    except GroqTimeoutError as timeout_err:
        return jsonify({"success": False, "error": str(timeout_err)}), 504
    except GroqRateLimitError as rate_err:
        return jsonify({"success": False, "error": str(rate_err)}), 429
    except GroqUnavailableError as unavail_err:
        return jsonify({"success": False, "error": str(unavail_err)}), 503
    except GroqAuthError as auth_err:
        return jsonify({"success": False, "error": str(auth_err)}), 401
    except GroqServiceError as groq_err:
        return jsonify({"success": False, "error": str(groq_err)}), groq_err.status_code
    except Exception as exc:
        logger.error(f"Scope endpoint error: {exc}", exc_info=True)
        return jsonify({"success": False, "error": f"Scope generation failed: {str(exc)}"}), 500


@scope_bp.route("/api/v1/scope/check", methods=["POST"])
@scope_bp.route("/api/scope/check", methods=["POST"])
def check_project_scope_endpoint():
    """
    Invokes teammate's ScopeClassificationEngine + LangGraph workflow to check
    whether a concept, feature, or question belongs inside the student's project scope.
    """
    current_uid = get_authenticated_user_id()
    if not current_uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    data = request.get_json(silent=True) or {}
    project_id = data.get("project_id")
    question = (data.get("question") or "").strip()

    if not project_id or not question:
        return jsonify({"success": False, "error": "project_id and question are required."}), 400

    try:
        res = scope_service.check_project_scope(
            project_id=str(project_id),
            question=question,
            current_user_id=current_uid,
        )
        return jsonify({"success": True, "data": res}), 200
    except PermissionError as perm_err:
        return jsonify({"success": False, "error": str(perm_err)}), 403
    except ConnectionError as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Scope check error: {exc}", exc_info=True)
        return jsonify({"success": False, "error": "Failed to classify scope query."}), 500


@scope_bp.route("/api/v1/scope/chat", methods=["POST"])
@scope_bp.route("/api/scope/chat", methods=["POST"])
def chat_project_scope_endpoint():
    """
    Invokes teammate's complete ScopeDefinitionAgent.process_query() pipeline
    for interactive project scope Q&A, persisting audit logs & chat messages in Atlas.
    """
    current_uid = get_authenticated_user_id()
    if not current_uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    data = request.get_json(silent=True) or {}
    project_id = data.get("project_id")
    question = (data.get("question") or data.get("message") or "").strip()
    session_id = data.get("session_id")

    if not project_id or not question:
        return jsonify({"success": False, "error": "project_id and question are required."}), 400

    try:
        res = scope_service.chat_with_project_scope(
            project_id=str(project_id),
            question=question,
            current_user_id=current_uid,
            session_id=session_id,
        )
        return jsonify({"success": True, "data": res}), 200
    except PermissionError as perm_err:
        return jsonify({"success": False, "error": str(perm_err)}), 403
    except ConnectionError as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Scope chat error: {exc}", exc_info=True)
        return jsonify({"success": False, "error": "Failed to process scope question."}), 500


@scope_bp.route("/api/v1/projects/<project_id>/scope/interactions", methods=["GET"])
@scope_bp.route("/api/projects/<project_id>/scope/interactions", methods=["GET"])
def get_project_scope_interactions_endpoint(project_id: str):
    """Restores persisted scope Q&A history and classification audit logs for the student's project."""
    current_uid = get_authenticated_user_id()
    if not current_uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    try:
        data = scope_service.get_project_interactions(
            project_id=str(project_id),
            current_user_id=current_uid,
        )
        return jsonify({"success": True, "data": data}), 200
    except PermissionError as perm_err:
        return jsonify({"success": False, "error": str(perm_err)}), 403
    except Exception as exc:
        logger.error(f"Scope interactions fetch error: {exc}")
        return jsonify({"success": False, "error": "Failed to retrieve scope interactions."}), 500


@scope_bp.route("/api/v1/scope/reports/<report_id>", methods=["GET"])
@scope_bp.route("/api/scope/reports/<report_id>", methods=["GET"])
def get_scope_report_endpoint(report_id: str):
    """Retrieves a single scope report by report_id with student isolation."""
    current_uid = get_authenticated_user_id()
    if not current_uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    raw = scope_service.repository.get_report_by_id(report_id)
    if not raw:
        return jsonify({"success": False, "error": "Scope report not found."}), 404
    if str(raw.get("student_id")) != current_uid:
        return jsonify({"success": False, "error": "Unauthorized: access denied."}), 403

    return jsonify({"success": True, "report": raw}), 200


@scope_bp.route("/api/v1/projects/<project_id>/scope/latest", methods=["GET"])
@scope_bp.route("/api/projects/<project_id>/scope/latest", methods=["GET"])
def get_latest_project_scope_endpoint(project_id: str):
    """Retrieves the most recent scope report for a project."""
    current_uid = get_authenticated_user_id()
    report = scope_service.get_latest_by_project(project_id, current_user_id=current_uid)
    if not report:
        return jsonify({
            "success": False,
            "message": "No scope report generated yet for this project."
        }), 404

    return jsonify({"success": True, "report": report}), 200


@scope_bp.route("/api/v1/projects/<project_id>/scope/history", methods=["GET"])
@scope_bp.route("/api/projects/<project_id>/scope/history", methods=["GET"])
def get_project_scope_history_endpoint(project_id: str):
    """Retrieves historical versions of scope reports for a project."""
    current_uid = get_authenticated_user_id()
    history = scope_service.get_history_by_project(project_id, current_user_id=current_uid)
    return jsonify({
        "success": True,
        "count": len(history),
        "history": history
    }), 200


@scope_bp.route("/api/v1/scope/health", methods=["GET"])
def scope_health_endpoint():
    """Health check for Integrated Academic Scope Definition Agent."""
    return jsonify({
        "status": "healthy",
        "provider": "groq",
        "agent": "Integrated Academic Scope Definition Agent (Reusable_AI_Scope_Agent + Groq)",
        "model": get_groq_model_name()
    }), 200
