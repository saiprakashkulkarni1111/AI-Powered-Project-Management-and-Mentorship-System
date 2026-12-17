"""
Flask Blueprint for AETHERIS Risk Assessment & Mitigation Agent.

Endpoints:
- GET    /api/v1/risks/health
- GET    /api/v1/risks/projects/<project_id>
- POST   /api/v1/risks/projects/<project_id>/assess
- POST   /api/v1/risks/projects/<project_id>/monitor
- POST   /api/v1/risks/projects/<project_id>/manual
- GET    /api/v1/risks/<risk_id>
- PATCH  /api/v1/risks/<risk_id>
- PATCH  /api/v1/risks/<risk_id>/checklist
- POST   /api/v1/risks/<risk_id>/reassess
- POST   /api/v1/risks/<risk_id>/create-task
- DELETE /api/v1/risks/<risk_id>

All endpoints enforce session authentication and student/project ownership.
"""

from functools import wraps
import logging
from flask import Blueprint, jsonify, request, session
from pydantic import ValidationError

from schemas.risk_schema import (
    MitigationChecklistUpdateRequest,
    MitigationToTaskRequest,
    RiskAssessRequest,
    RiskManualCreateRequest,
    RiskReassessRequest,
    RiskUpdateRequest,
)
from services.groq_service import (
    GroqAuthError,
    GroqPayloadTooLargeError,
    GroqRateLimitError,
    GroqServiceError,
    GroqTimeoutError,
    GroqUnavailableError,
)
from services.risk_assessment_service import (
    RiskAssessmentService,
    get_risk_health_status,
)
from services.mongodb_service import MONGO_CONNECTIVITY_ERRORS

logger = logging.getLogger("Aetheris.RiskRoute")

risk_bp = Blueprint("risks", __name__, url_prefix="/api/v1/risks")


def _auth_uid() -> str | None:
    uid = session.get("user_id")
    return str(uid) if uid else None


def _handle_risk_errors(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except PermissionError as err:
            return jsonify({"success": False, "error": str(err), "code": "FORBIDDEN"}), 403
        except FileNotFoundError as err:
            return jsonify({"success": False, "error": str(err), "code": "NOT_FOUND"}), 404
        except ValidationError as err:
            return jsonify({
                "success": False,
                "error": "Invalid risk payload.",
                "code": "VALIDATION_ERROR",
                "details": err.errors(),
            }), 400
        except ValueError as err:
            return jsonify({"success": False, "error": str(err), "code": "INVALID_INPUT"}), 400
        except GroqAuthError as err:
            return jsonify({"success": False, "error": str(err), "code": "GROQ_AUTH_ERROR"}), 401
        except GroqPayloadTooLargeError as err:
            return jsonify({"success": False, "error": str(err), "code": "GROQ_PAYLOAD_TOO_LARGE"}), 413
        except GroqRateLimitError as err:
            return jsonify({"success": False, "error": str(err), "code": "GROQ_RATE_LIMIT"}), 429
        except GroqTimeoutError as err:
            return jsonify({"success": False, "error": str(err), "code": "GROQ_TIMEOUT"}), 504
        except GroqUnavailableError as err:
            return jsonify({"success": False, "error": str(err), "code": "GROQ_UNAVAILABLE"}), 503
        except GroqServiceError as err:
            return jsonify({"success": False, "error": str(err), "code": "GROQ_ERROR"}), err.status_code
        except MONGO_CONNECTIVITY_ERRORS as err:
            return jsonify({"success": False, "error": str(err), "code": "DATABASE_UNAVAILABLE"}), 503
        except Exception as exc:
            logger.error("Unexpected risk endpoint error: %s", exc, exc_info=True)
            return jsonify({"success": False, "error": f"Risk operation failed: {exc}"}), 500

    return wrapper


@risk_bp.route("/health", methods=["GET"])
def risk_health():
    status = get_risk_health_status()
    return jsonify(status), (200 if status["mongodb_available"] else 503)


@risk_bp.route("/projects/<project_id>", methods=["GET"])
@_handle_risk_errors
def list_project_risks_route(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    category = request.args.get("category")
    severity = request.args.get("severity")
    status = request.args.get("status")
    res = RiskAssessmentService().list_risks(
        project_id, uid, category=category, severity=severity, status=status
    )
    return jsonify({"success": True, **res}), 200


@risk_bp.route("/projects/<project_id>/assess", methods=["POST"])
@_handle_risk_errors
def assess_project_risks_route(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    req = RiskAssessRequest(**body)
    res = RiskAssessmentService().assess_project_risks(
        project_id,
        uid,
        scenario=req.scenario or "",
        include_progress_context=req.include_progress_context,
    )
    return jsonify({"success": True, **res}), 201


@risk_bp.route("/projects/<project_id>/monitor", methods=["POST"])
@_handle_risk_errors
def monitor_project_risks_route(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    res = RiskAssessmentService().monitor_project_risks(project_id, uid)
    return jsonify({"success": True, **res}), 200


@risk_bp.route("/projects/<project_id>/manual", methods=["POST"])
@_handle_risk_errors
def create_manual_risk_route(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    req = RiskManualCreateRequest(**body)
    res = RiskAssessmentService().create_manual_risk(project_id, uid, req.model_dump())
    return jsonify({"success": True, **res}), 201


@risk_bp.route("/<risk_id>", methods=["GET"])
@_handle_risk_errors
def get_risk_route(risk_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    risk = RiskAssessmentService().get_risk(risk_id, uid)
    return jsonify({"success": True, "risk": risk}), 200


@risk_bp.route("/<risk_id>", methods=["PATCH"])
@_handle_risk_errors
def update_risk_route(risk_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    req = RiskUpdateRequest(**body)
    res = RiskAssessmentService().update_risk(risk_id, uid, req.model_dump())
    return jsonify({"success": True, **res}), 200


@risk_bp.route("/<risk_id>/checklist", methods=["PATCH"])
@_handle_risk_errors
def update_checklist_route(risk_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    req = MitigationChecklistUpdateRequest(**body)
    res = RiskAssessmentService().update_mitigation_checklist(
        risk_id, uid, req.step_index, req.done
    )
    return jsonify({"success": True, **res}), 200


@risk_bp.route("/<risk_id>/reassess", methods=["POST"])
@_handle_risk_errors
def reassess_risk_route(risk_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    req = RiskReassessRequest(**body)
    res = RiskAssessmentService().reassess_risk(
        risk_id, uid, reason=req.reason or "", likelihood=req.likelihood, impact=req.impact
    )
    return jsonify({"success": True, **res}), 200


@risk_bp.route("/<risk_id>/create-task", methods=["POST"])
@_handle_risk_errors
def create_task_from_mitigation_route(risk_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    req = MitigationToTaskRequest(**body)
    res = RiskAssessmentService().create_task_from_mitigation(
        risk_id,
        uid,
        req.step_index,
        confirmed=req.confirmed,
        priority=req.priority,
        due_date=req.due_date,
    )
    status_code = 200 if res.get("requires_confirmation") or res.get("already_created") else 201
    return jsonify({"success": True, **res}), status_code


@risk_bp.route("/<risk_id>", methods=["DELETE"])
@_handle_risk_errors
def delete_risk_route(risk_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    res = RiskAssessmentService().delete_risk(risk_id, uid)
    return jsonify({"success": True, **res}), 200
