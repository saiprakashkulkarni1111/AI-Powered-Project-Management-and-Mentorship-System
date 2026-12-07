"""
Flask Blueprint for Student Project Management Endpoints.
Endpoints:
- GET    /api/projects               (List authenticated student's projects)
- POST   /api/projects               (Create or update project owned by authenticated student)
- GET    /api/projects/<project_id>  (Get single project with strict ownership isolation)
- DELETE /api/projects/<project_id>  (Delete project owned by authenticated student)
"""

import logging
from flask import Blueprint, request, jsonify, session
from config import sanitize_sensitive_text
from repositories.project_repository import ProjectRepository

logger = logging.getLogger(__name__)

projects_bp = Blueprint("projects", __name__)
project_repo = ProjectRepository()


def get_authenticated_user_id():
    """Derives student identity strictly from the verified authenticated session."""
    session_uid = session.get("user_id")
    if session_uid:
        return str(session_uid)
    return None


@projects_bp.route("/api/projects", methods=["GET"])
@projects_bp.route("/api/v1/projects", methods=["GET"])
def list_student_projects():
    """Returns all projects belonging to the authenticated student."""
    uid = get_authenticated_user_id()
    if not uid:
        return jsonify({
            "success": False,
            "error": "Authentication required. Please log in to view your projects."
        }), 401

    try:
        projects = project_repo.get_projects_by_student(uid)
        return jsonify({
            "success": True,
            "count": len(projects),
            "data": projects
        }), 200
    except Exception as exc:
        logger.error(f"Error fetching projects for student {uid}: {sanitize_sensitive_text(str(exc))}")
        return jsonify({"success": False, "error": "Failed to retrieve student projects."}), 500


@projects_bp.route("/api/projects", methods=["POST"])
@projects_bp.route("/api/v1/projects", methods=["POST"])
def save_student_project():
    """Creates or updates a project document in MongoDB Atlas."""
    uid = get_authenticated_user_id()
    if not uid:
        return jsonify({
            "success": False,
            "error": "Authentication required. Please log in before creating a project."
        }), 401

    data = request.get_json(silent=True) or {}
    if not data.get("project_title") and not data.get("title"):
        return jsonify({"success": False, "error": "Project title is required."}), 400

    try:
        saved_project = project_repo.upsert_project(data, student_id=uid)
        return jsonify({
            "success": True,
            "message": "Project saved successfully to MongoDB Atlas.",
            "data": saved_project
        }), 201
    except PermissionError as perm_err:
        return jsonify({"success": False, "error": str(perm_err)}), 403
    except Exception as exc:
        logger.error(f"Error saving project for student {uid}: {sanitize_sensitive_text(str(exc))}")
        return jsonify({"success": False, "error": "Failed to save project."}), 500


@projects_bp.route("/api/projects/<project_id>", methods=["GET"])
@projects_bp.route("/api/v1/projects/<project_id>", methods=["GET"])
def get_student_project(project_id):
    """Retrieves a single project, verifying student ownership isolation."""
    uid = get_authenticated_user_id()
    if not uid:
        return jsonify({
            "success": False,
            "error": "Authentication required."
        }), 401

    try:
        project = project_repo.get_project_by_id(project_id)
        if not project:
            return jsonify({
                "success": False,
                "error": f"Project '{project_id}' not found."
            }), 404

        if str(project.get("student_id")) != uid:
            return jsonify({
                "success": False,
                "error": "Unauthorized: You do not have permission to view this project."
            }), 403

        return jsonify({"success": True, "data": project}), 200
    except Exception as exc:
        logger.error(f"Error fetching project {project_id}: {sanitize_sensitive_text(str(exc))}")
        return jsonify({"success": False, "error": "Failed to retrieve project."}), 500


@projects_bp.route("/api/projects/<project_id>", methods=["DELETE"])
@projects_bp.route("/api/v1/projects/<project_id>", methods=["DELETE"])
def delete_student_project(project_id):
    """Deletes a student project."""
    uid = get_authenticated_user_id()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    try:
        existing = project_repo.get_project_by_id(project_id)
        if not existing:
            return jsonify({"success": False, "error": "Project not found."}), 404
        if str(existing.get("student_id")) != uid:
            return jsonify({"success": False, "error": "Unauthorized: Cannot delete another student's project."}), 403

        deleted = project_repo.delete_project(project_id, student_id=uid)
        if not deleted:
            return jsonify({"success": False, "error": "Project not found or not owned by student."}), 404

        return jsonify({"success": True, "message": f"Project '{project_id}' deleted."}), 200
    except Exception as exc:
        logger.error(f"Error deleting project {project_id}: {sanitize_sensitive_text(str(exc))}")
        return jsonify({"success": False, "error": "Failed to delete project."}), 500
