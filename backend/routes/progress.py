"""
Flask Blueprint for Progress Tracking Agent Endpoints.

Provides deterministic progress calculation, task/milestone status transitions,
blocker management, timeline adjustment proposals & approvals, audit history,
and weekly/progress reports.
"""

from __future__ import annotations

from functools import wraps
import logging

from flask import Blueprint, jsonify, request, session

from services.milestone_service import AuthError, ForbiddenError, NotFoundError, ServiceError, ValidationError
from services.mongodb_service import MONGO_CONNECTIVITY_ERRORS
from services.progress_tracking_service import ProgressTrackingService

logger = logging.getLogger("Aetheris.ProgressRoute")

progress_bp = Blueprint("progress", __name__)


def _auth_uid() -> str | None:
    uid = session.get("user_id")
    return str(uid) if uid else None


def _handle_progress_errors(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except AuthError as e:
            return jsonify({"success": False, "error": e.message}), 401
        except (ForbiddenError, PermissionError) as e:
            msg = e.message if isinstance(e, ServiceError) else str(e)
            return jsonify({"success": False, "error": msg}), 403
        except NotFoundError as e:
            return jsonify({"success": False, "error": e.message}), 404
        except ValidationError as e:
            return jsonify({"success": False, "error": e.message}), 400
        except MONGO_CONNECTIVITY_ERRORS as e:
            return jsonify({"success": False, "error": str(e)}), 503
        except Exception as exc:
            logger.error("Progress route error: %s", exc, exc_info=True)
            return jsonify({"success": False, "error": "Progress tracking service failed."}), 500

    return wrapper


@progress_bp.route("/api/v1/progress/projects/<project_id>", methods=["GET"])
@progress_bp.route("/api/progress/projects/<project_id>", methods=["GET"])
@_handle_progress_errors
def get_project_progress(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    trigger_orch = str(request.args.get("orchestrate") or "").lower() in ("true", "1", "yes")
    data = ProgressTrackingService().get_project_progress_overview(
        project_id, uid, trigger_orchestration=trigger_orch
    )
    return jsonify({"success": True, "data": data}), 200


@progress_bp.route("/api/v1/progress/projects/<project_id>/evaluate", methods=["POST"])
@progress_bp.route("/api/progress/projects/<project_id>/evaluate", methods=["POST"])
@_handle_progress_errors
def evaluate_project_progress(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    data = ProgressTrackingService().get_project_progress_overview(
        project_id, uid, trigger_orchestration=True, persist_snapshot=True
    )
    return jsonify({"success": True, "data": data}), 200


@progress_bp.route("/api/v1/progress/projects/<project_id>/tasks/<task_id>/status", methods=["PATCH"])
@progress_bp.route("/api/progress/projects/<project_id>/tasks/<task_id>/status", methods=["PATCH"])
@_handle_progress_errors
def patch_task_status(project_id: str, task_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    new_status = (body.get("status") or "").strip()
    if not new_status:
        return jsonify({"success": False, "error": "status is required."}), 400

    res = ProgressTrackingService().update_task_status(
        project_id,
        uid,
        task_id,
        new_status,
        reason=body.get("reason") or "Updated from Progress Tracker",
        expected_updated_at=body.get("expected_updated_at"),
        completion_evidence=body.get("completion_evidence"),
    )
    return jsonify({"success": True, "data": res}), 200


@progress_bp.route("/api/v1/progress/projects/<project_id>/milestones/<milestone_id>/status", methods=["PATCH"])
@progress_bp.route("/api/progress/projects/<project_id>/milestones/<milestone_id>/status", methods=["PATCH"])
@_handle_progress_errors
def patch_milestone_status(project_id: str, milestone_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    res = ProgressTrackingService().update_milestone_status(
        project_id,
        uid,
        milestone_id,
        new_status=body.get("status"),
        new_deadline=body.get("deadline"),
        override=bool(body.get("override")),
        override_reason=body.get("override_reason") or "",
    )
    return jsonify({"success": True, "data": res}), 200


@progress_bp.route("/api/v1/progress/projects/<project_id>/blockers", methods=["GET"])
@progress_bp.route("/api/progress/projects/<project_id>/blockers", methods=["GET"])
@_handle_progress_errors
def get_blockers(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    include_resolved = str(request.args.get("include_resolved") or "").lower() in ("true", "1")
    items = ProgressTrackingService().list_blockers(project_id, uid, include_resolved=include_resolved)
    return jsonify({"success": True, "blockers": items, "count": len(items)}), 200


@progress_bp.route("/api/v1/progress/projects/<project_id>/blockers", methods=["POST"])
@progress_bp.route("/api/progress/projects/<project_id>/blockers", methods=["POST"])
@_handle_progress_errors
def create_blocker(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    res = ProgressTrackingService().report_blocker(
        project_id,
        uid,
        title=body.get("title") or "",
        description=body.get("description") or "",
        severity=body.get("severity") or "medium",
        affected_task_id=body.get("affected_task_id"),
        affected_milestone_id=body.get("affected_milestone_id"),
        mitigation_steps=body.get("mitigation_steps") or [],
    )
    return jsonify({"success": True, "data": res}), 201


@progress_bp.route("/api/v1/progress/projects/<project_id>/blockers/<blocker_id>/resolve", methods=["PATCH"])
@progress_bp.route("/api/progress/projects/<project_id>/blockers/<blocker_id>/resolve", methods=["PATCH"])
@_handle_progress_errors
def resolve_blocker(project_id: str, blocker_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    res = ProgressTrackingService().resolve_blocker(
        project_id,
        uid,
        blocker_id,
        resolution_notes=body.get("resolution_notes") or "",
    )
    return jsonify({"success": True, "data": res}), 200


@progress_bp.route("/api/v1/progress/projects/<project_id>/timeline-adjustments/propose", methods=["POST"])
@progress_bp.route("/api/progress/projects/<project_id>/timeline-adjustments/propose", methods=["POST"])
@_handle_progress_errors
def propose_timeline_adjustment(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    ext_days = body.get("requested_extension_days")
    if ext_days is not None:
        try:
            ext_days = int(ext_days)
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "requested_extension_days must be an integer."}), 400
    proposal = ProgressTrackingService().propose_timeline_adjustment(
        project_id,
        uid,
        reason=body.get("reason") or "Schedule recovery & blocker mitigation",
        requested_extension_days=ext_days,
    )
    return jsonify({"success": True, "proposal": proposal}), 201


@progress_bp.route("/api/v1/progress/projects/<project_id>/timeline-adjustments/<adjustment_id>/approve", methods=["POST"])
@progress_bp.route("/api/progress/projects/<project_id>/timeline-adjustments/<adjustment_id>/approve", methods=["POST"])
@_handle_progress_errors
def approve_timeline_adjustment(project_id: str, adjustment_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    res = ProgressTrackingService().approve_timeline_adjustment(
        project_id,
        uid,
        adjustment_id,
        authorize_final_deadline_extension=bool(body.get("authorize_final_deadline_extension")),
    )
    return jsonify({"success": True, "data": res}), 200


@progress_bp.route("/api/v1/progress/projects/<project_id>/timeline-adjustments/<adjustment_id>/reject", methods=["POST"])
@progress_bp.route("/api/progress/projects/<project_id>/timeline-adjustments/<adjustment_id>/reject", methods=["POST"])
@_handle_progress_errors
def reject_timeline_adjustment(project_id: str, adjustment_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    adj = ProgressTrackingService().reject_timeline_adjustment(
        project_id,
        uid,
        adjustment_id,
        reason=body.get("reason") or "Rejected by student",
    )
    return jsonify({"success": True, "adjustment": adj}), 200


@progress_bp.route("/api/v1/progress/projects/<project_id>/history", methods=["GET"])
@progress_bp.route("/api/progress/projects/<project_id>/history", methods=["GET"])
@_handle_progress_errors
def get_progress_history(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    items = ProgressTrackingService().get_progress_history(project_id, uid)
    return jsonify({"success": True, "history": items, "count": len(items)}), 200


@progress_bp.route("/api/v1/progress/projects/<project_id>/reports/generate", methods=["POST"])
@progress_bp.route("/api/progress/projects/<project_id>/reports/generate", methods=["POST"])
@_handle_progress_errors
def generate_progress_report_endpoint(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    rep = ProgressTrackingService().generate_progress_report(
        project_id,
        uid,
        report_type=body.get("report_type") or "weekly",
        week_number=body.get("week_number"),
    )
    return jsonify({"success": True, "report": rep}), 201


@progress_bp.route("/api/v1/progress/projects/<project_id>/simulate", methods=["POST"])
@progress_bp.route("/api/progress/projects/<project_id>/simulate", methods=["POST"])
@_handle_progress_errors
def simulate_delay_endpoint(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    task_id = str(body.get("task_id") or "").strip()
    if not task_id:
        return jsonify({"success": False, "error": "task_id is required."}), 400
    try:
        delay_days = int(body.get("delay_days", 0))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "delay_days must be an integer."}), 400
    simulation = ProgressTrackingService().simulate_delay(
        project_id,
        uid,
        task_id=task_id,
        delay_days=delay_days,
    )
    return jsonify({"success": True, "simulation": simulation}), 200


@progress_bp.route("/api/v1/progress/projects/<project_id>/tasks/<task_id>/dependencies", methods=["PATCH"])
@progress_bp.route("/api/progress/projects/<project_id>/tasks/<task_id>/dependencies", methods=["PATCH"])
@_handle_progress_errors
def update_task_dependencies_endpoint(project_id: str, task_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    deps = body.get("dependencies")
    if not isinstance(deps, list):
        return jsonify({"success": False, "error": "dependencies array is required."}), 400
    data = ProgressTrackingService().update_task_dependencies(
        project_id, uid, task_id, deps
    )
    return jsonify({"success": True, "data": data}), 200


@progress_bp.route("/api/v1/progress/projects/<project_id>/activity-feed", methods=["GET"])
@progress_bp.route("/api/progress/projects/<project_id>/activity-feed", methods=["GET"])
@_handle_progress_errors
def get_activity_feed_endpoint(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    try:
        limit = min(50, max(1, int(request.args.get("limit", 30))))
    except (TypeError, ValueError):
        limit = 30
    feed = ProgressTrackingService().get_activity_feed(project_id, uid, limit=limit)
    return jsonify({"success": True, "events": feed, "count": len(feed)}), 200


@progress_bp.route("/api/v1/progress/projects/<project_id>/insights", methods=["POST"])
@progress_bp.route("/api/progress/projects/<project_id>/insights", methods=["POST"])
@_handle_progress_errors
def generate_progress_insights_endpoint(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    res = ProgressTrackingService().generate_ai_insights(project_id, uid)
    return jsonify({"success": True, "data": res}), 200
