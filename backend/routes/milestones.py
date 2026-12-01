"""
Milestone Timeline REST API Blueprint.
Manages project-specific milestones stored in MongoDB Atlas.
"""

import logging
from flask import Blueprint, request, jsonify, session
from repositories.milestone_repository import MilestoneRepository

logger = logging.getLogger("Aetheris.MilestonesRoute")

milestones_bp = Blueprint("milestones", __name__)


def _auth_uid():
    uid = session.get("user_id")
    return str(uid) if uid else None


@milestones_bp.route("/api/v1/projects/<project_id>/milestones", methods=["GET"])
@milestones_bp.route("/api/projects/<project_id>/milestones", methods=["GET"])
def list_project_milestones(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    try:
        items = MilestoneRepository.get_milestones_by_project(project_id, student_id=uid)
        overall = round(sum(m.get("progress", 0) for m in items) / len(items)) if items else 0
        return jsonify({
            "success": True,
            "count": len(items),
            "overall_progress": overall,
            "data": items,
        }), 200
    except ConnectionError as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Error listing milestones for {project_id}: {exc}")
        return jsonify({"success": False, "error": "Failed to retrieve milestones."}), 500


@milestones_bp.route("/api/v1/milestones", methods=["POST"])
@milestones_bp.route("/api/milestones", methods=["POST"])
def create_milestone_endpoint():
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    if not body.get("title") or not body.get("project_id"):
        return jsonify({"success": False, "error": "title and project_id are required."}), 400

    body["student_id"] = uid
    body["source"] = "manual"
    try:
        created = MilestoneRepository.create_milestone(body)
        MilestoneRepository.recalculate_project_milestones(body["project_id"], uid)
        return jsonify({"success": True, "data": created}), 201
    except ConnectionError as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Error creating milestone: {exc}")
        return jsonify({"success": False, "error": "Failed to create milestone."}), 500


@milestones_bp.route("/api/v1/milestones/<milestone_id>", methods=["PATCH"])
@milestones_bp.route("/api/milestones/<milestone_id>", methods=["PATCH"])
def update_milestone_endpoint(milestone_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    try:
        updated = MilestoneRepository.update_milestone(milestone_id, uid, body)
        if not updated:
            return jsonify({"success": False, "error": "Milestone not found or unauthorized."}), 404
        return jsonify({"success": True, "data": updated}), 200
    except ConnectionError as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Error updating milestone {milestone_id}: {exc}")
        return jsonify({"success": False, "error": "Failed to update milestone."}), 500


@milestones_bp.route("/api/v1/milestones/<milestone_id>", methods=["DELETE"])
@milestones_bp.route("/api/milestones/<milestone_id>", methods=["DELETE"])
def delete_milestone_endpoint(milestone_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    try:
        ok = MilestoneRepository.delete_milestone(milestone_id, uid)
        if not ok:
            return jsonify({"success": False, "error": "Milestone not found or unauthorized."}), 404
        return jsonify({"success": True, "message": "Milestone deleted."}), 200
    except ConnectionError as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Error deleting milestone {milestone_id}: {exc}")
        return jsonify({"success": False, "error": "Failed to delete milestone."}), 500
