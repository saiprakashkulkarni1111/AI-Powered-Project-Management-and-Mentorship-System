"""
Task Routes for MongoDB Atlas.
Provides authenticated endpoints for Kanban tasks, subtask toggling, priority/milestone updates,
activity logs, and milestone progress synchronization.
"""

import logging
from flask import Blueprint, request, jsonify, session
from repositories.task_repository import TaskRepository
from services.milestone_service import ValidationError
from services.mongodb_service import MONGO_CONNECTIVITY_ERRORS

logger = logging.getLogger("Aetheris.TasksRoute")

tasks_bp = Blueprint("tasks", __name__, url_prefix="/api/tasks")


def _auth_uid():
    uid = session.get("user_id")
    return str(uid) if uid else None


@tasks_bp.route("", methods=["GET"])
def get_tasks():
    """Retrieve all tasks for a project or student, strictly isolated by session user."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    project_id = request.args.get("project_id")
    status_filter = request.args.get("status")
    priority_filter = request.args.get("priority")
    milestone_filter = request.args.get("milestone")

    try:
        if project_id:
            tasks = TaskRepository.get_tasks_by_project(project_id, student_id=uid)
        else:
            tasks = TaskRepository.get_tasks_by_student(uid)

        if status_filter and status_filter != "all":
            tasks = [t for t in tasks if t.get("status") == status_filter]
        if priority_filter and priority_filter != "all":
            tasks = [t for t in tasks if t.get("priority") == priority_filter]
        if milestone_filter and milestone_filter != "all":
            tasks = [t for t in tasks if t.get("milestone") == milestone_filter]

        return jsonify({
            "status": 200,
            "success": True,
            "data": tasks,
            "count": len(tasks)
        }), 200
    except MONGO_CONNECTIVITY_ERRORS as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Error listing tasks: {exc}")
        return jsonify({"success": False, "error": "Failed to retrieve tasks."}), 500


@tasks_bp.route("", methods=["POST"])
def create_task():
    """Create a new task in MongoDB Atlas."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    title = (body.get("title") or "").strip()
    if not title:
        return jsonify({"status": 400, "success": False, "error": "Task title is required."}), 400
    if not body.get("project_id"):
        return jsonify({"status": 400, "success": False, "error": "project_id is required."}), 400

    body["student_id"] = uid  # Always enforce authenticated session student_id

    try:
        task = TaskRepository.create_task(body)
        return jsonify({
            "status": 201,
            "success": True,
            "data": task
        }), 201
    except (ValueError, ValidationError) as val_err:
        return jsonify({"status": 400, "success": False, "error": str(val_err)}), 400
    except MONGO_CONNECTIVITY_ERRORS as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as e:
        logger.error(f"Error creating task: {e}")
        return jsonify({"status": 500, "success": False, "error": str(e)}), 500


@tasks_bp.route("/<task_id>", methods=["PATCH"])
def update_task(task_id):
    """Update task status, subtasks, priority, milestone, or details."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    try:
        updated = TaskRepository.update_task(task_id, body, student_id=uid)
        if updated:
            return jsonify({
                "status": 200,
                "success": True,
                "data": updated
            }), 200
        return jsonify({"status": 404, "success": False, "error": "Task not found or unauthorized."}), 404
    except (ValueError, ValidationError) as val_err:
        return jsonify({"status": 400, "success": False, "error": str(val_err)}), 400
    except MONGO_CONNECTIVITY_ERRORS as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503


@tasks_bp.route("/<task_id>", methods=["DELETE"])
def delete_task(task_id):
    """Delete a task by ID with student ownership check."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    try:
        success = TaskRepository.delete_task(task_id, student_id=uid)
        if success:
            return jsonify({"status": 200, "success": True, "message": f"Task {task_id} deleted."}), 200
        return jsonify({"status": 404, "success": False, "error": "Task not found or unauthorized."}), 404
    except MONGO_CONNECTIVITY_ERRORS as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503


@tasks_bp.route("/<task_id>/activity", methods=["GET"])
def get_task_activity(task_id):
    """Retrieve task activity logs for a single task."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    logs = TaskRepository.get_activity_by_task(task_id, student_id=uid)
    return jsonify({"success": True, "data": logs}), 200


@tasks_bp.route("/project/<project_id>/activity", methods=["GET"])
def get_project_task_activity(project_id):
    """Retrieve chronological task activity logs across a project."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    logs = TaskRepository.get_activity_by_project(project_id, student_id=uid)
    return jsonify({"success": True, "data": logs}), 200
