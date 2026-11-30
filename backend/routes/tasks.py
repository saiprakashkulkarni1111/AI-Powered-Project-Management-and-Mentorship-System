"""
Task Routes for MongoDB Atlas.
Provides endpoints for student tasks, status transitions, and Kanban board synchronization.
"""

import logging
from flask import Blueprint, request, jsonify, session
try:
    from repositories.task_repository import TaskRepository
except ImportError:
    from backend.repositories.task_repository import TaskRepository

logger = logging.getLogger("Aetheris.TasksRoute")

tasks_bp = Blueprint("tasks", __name__, url_prefix="/api/tasks")

@tasks_bp.route("", methods=["GET"])
def get_tasks():
    """Retrieve all tasks for a project or student."""
    project_id = request.args.get("project_id")
    student_id = request.args.get("student_id") or session.get("user_id")

    if project_id:
        tasks = TaskRepository.get_tasks_by_project(project_id)
    elif student_id:
        tasks = TaskRepository.get_tasks_by_student(student_id)
    else:
        tasks = []

    return jsonify({
        "status": 200,
        "success": True,
        "data": tasks,
        "count": len(tasks)
    })

@tasks_bp.route("", methods=["POST"])
def create_task():
    """Create a new task."""
    body = request.get_json() or {}
    title = body.get("title")
    if not title:
        return jsonify({"status": 400, "success": False, "error": "Task title is required"}), 400

    student_id = body.get("student_id") or session.get("user_id") or "student"
    body["student_id"] = student_id
    
    try:
        task = TaskRepository.create_task(body)
        return jsonify({
            "status": 201,
            "success": True,
            "data": task
        }), 201
    except Exception as e:
        logger.error(f"Error creating task: {e}")
        return jsonify({"status": 500, "success": False, "error": str(e)}), 500

@tasks_bp.route("/<task_id>", methods=["PATCH"])
def update_task(task_id):
    """Update task status or attributes."""
    body = request.get_json() or {}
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
    """Delete a task by ID."""
    success = TaskRepository.delete_task(task_id)
    if success:
        return jsonify({"status": 200, "success": True, "message": f"Task {task_id} deleted."})
    return jsonify({"status": 404, "success": False, "error": "Task not found"}), 404
