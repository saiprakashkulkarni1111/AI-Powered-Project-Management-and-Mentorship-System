"""
Task Routes for MongoDB Atlas.
Provides endpoints for student tasks, status transitions, and Kanban board synchronization
with strict authenticated session ownership enforcement.
"""

import logging
from flask import Blueprint, request, jsonify, session
try:
    from repositories.task_repository import TaskRepository
    from repositories.project_repository import ProjectRepository
    from config import sanitize_sensitive_text
except ImportError:
    from backend.repositories.task_repository import TaskRepository
    from backend.repositories.project_repository import ProjectRepository
    from backend.config import sanitize_sensitive_text

logger = logging.getLogger("Aetheris.TasksRoute")

tasks_bp = Blueprint("tasks", __name__, url_prefix="/api/tasks")


def _get_authenticated_user_id():
    uid = session.get("user_id")
    return str(uid) if uid else None


@tasks_bp.route("", methods=["GET"])
def get_tasks():
    """Retrieve all tasks for the authenticated student or their project."""
    uid = _get_authenticated_user_id()
    if not uid:
        return jsonify({"status": 401, "success": False, "error": "Authentication required."}), 401

    project_id = request.args.get("project_id")

    if project_id:
        try:
            proj = ProjectRepository().get_project_by_id(project_id)
            if proj and str(proj.get("student_id")) != uid:
                return jsonify({
                    "status": 403,
                    "success": False,
                    "error": "Unauthorized: You do not have permission to view tasks for this project."
                }), 403
        except Exception as e:
            logger.debug("Project ownership check skipped: %s", sanitize_sensitive_text(str(e)))

        tasks = TaskRepository.get_tasks_by_project(project_id, student_id=uid)
    else:
        tasks = TaskRepository.get_tasks_by_student(uid)

    return jsonify({
        "status": 200,
        "success": True,
        "data": tasks,
        "count": len(tasks)
    })


@tasks_bp.route("", methods=["POST"])
def create_task():
    """Create a new task bound strictly to the authenticated student."""
    uid = _get_authenticated_user_id()
    if not uid:
        return jsonify({"status": 401, "success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    title = body.get("title")
    if not title:
        return jsonify({"status": 400, "success": False, "error": "Task title is required"}), 400

    project_id = body.get("project_id")
    if project_id:
        try:
            proj = ProjectRepository().get_project_by_id(project_id)
            if proj and str(proj.get("student_id")) != uid:
                return jsonify({
                    "status": 403,
                    "success": False,
                    "error": "Unauthorized: Cannot create task under another student's project."
                }), 403
        except Exception as e:
            logger.debug("Project ownership check skipped: %s", sanitize_sensitive_text(str(e)))

    body["student_id"] = uid

    try:
        task = TaskRepository.create_task(body)
        return jsonify({
            "status": 201,
            "success": True,
            "data": task
        }), 201
    except Exception as e:
        logger.error(f"Error creating task: {sanitize_sensitive_text(str(e))}")
        return jsonify({"status": 500, "success": False, "error": "Failed to create task."}), 500


@tasks_bp.route("/<task_id>", methods=["PATCH"])
def update_task(task_id):
    """Update task status or attributes (owner only)."""
    uid = _get_authenticated_user_id()
    if not uid:
        return jsonify({"status": 401, "success": False, "error": "Authentication required."}), 401

    existing = TaskRepository.get_task_by_id(task_id)
    if not existing:
        return jsonify({"status": 404, "success": False, "error": "Task not found"}), 404
    if str(existing.get("student_id")) != uid:
        return jsonify({"status": 403, "success": False, "error": "Unauthorized: Cannot modify another student's task."}), 403

    body = request.get_json(silent=True) or {}
    # Prevent ownership reassignment via PATCH
    body.pop("student_id", None)
    body.pop("id", None)

    updated = TaskRepository.update_task(task_id, body)
    if updated:
        return jsonify({
            "status": 200,
            "success": True,
            "data": updated
        })
    return jsonify({"status": 404, "success": False, "error": "Task not found"}), 404


@tasks_bp.route("/<task_id>", methods=["DELETE"])
def delete_task(task_id):
    """Delete a task owned by the authenticated student."""
    uid = _get_authenticated_user_id()
    if not uid:
        return jsonify({"status": 401, "success": False, "error": "Authentication required."}), 401

    existing = TaskRepository.get_task_by_id(task_id)
    if not existing:
        return jsonify({"status": 404, "success": False, "error": "Task not found"}), 404
    if str(existing.get("student_id")) != uid:
        return jsonify({"status": 403, "success": False, "error": "Unauthorized: Cannot delete another student's task."}), 403

    success = TaskRepository.delete_task(task_id)
    if success:
        return jsonify({"status": 200, "success": True, "message": f"Task {task_id} deleted."})
    return jsonify({"status": 404, "success": False, "error": "Task not found"}), 404
