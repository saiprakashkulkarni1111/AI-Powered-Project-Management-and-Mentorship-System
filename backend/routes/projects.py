"""
Flask Blueprint for Student Project Management Endpoints & Dynamic Dashboard Aggregation.
Endpoints:
- GET    /api/projects
- POST   /api/projects
- GET    /api/projects/<project_id>
- DELETE /api/projects/<project_id>
- GET    /api/projects/<project_id>/dashboard-summary
"""

import logging
from flask import Blueprint, request, jsonify, session
from config import Config
from repositories.project_repository import ProjectRepository
from repositories.feasibility_repository import FeasibilityRepository
from repositories.scope_repository import ScopeRepository
from repositories.workflow_repository import WorkflowRepository
from repositories.task_repository import TaskRepository
from repositories.milestone_repository import MilestoneRepository
from repositories.document_repository import DocumentRepository
from repositories.user_repository import UserRepository
from services.mongodb_service import MONGO_CONNECTIVITY_ERRORS, get_mongo_db, serialize_mongo_doc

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
    """Returns all projects belonging strictly to the authenticated student."""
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
    except MONGO_CONNECTIVITY_ERRORS as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Error fetching projects for student {uid}: {exc}")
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
        # Persist selected project preference on user profile
        try:
            UserRepository().update_profile(uid, {"last_selected_project_id": saved_project["project_id"]})
        except Exception:
            pass
        return jsonify({
            "success": True,
            "message": "Project saved successfully to MongoDB Atlas.",
            "data": saved_project
        }), 201
    except PermissionError as perm_err:
        return jsonify({"success": False, "error": str(perm_err)}), 403
    except MONGO_CONNECTIVITY_ERRORS as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Error saving project for student {uid}: {exc}")
        return jsonify({"success": False, "error": "Failed to save project."}), 500


@projects_bp.route("/api/projects/<project_id>", methods=["GET"])
@projects_bp.route("/api/v1/projects/<project_id>", methods=["GET"])
def get_student_project(project_id):
    """Retrieves a single project, verifying student ownership isolation."""
    uid = get_authenticated_user_id()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    try:
        project = project_repo.get_project_by_id(project_id, student_id=uid)
        if not project:
            return jsonify({
                "success": False,
                "error": f"Project '{project_id}' not found or unauthorized."
            }), 404

        return jsonify({"success": True, "data": project}), 200
    except MONGO_CONNECTIVITY_ERRORS as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Error fetching project {project_id}: {exc}")
        return jsonify({"success": False, "error": "Failed to retrieve project."}), 500


@projects_bp.route("/api/projects/<project_id>", methods=["PATCH"])
@projects_bp.route("/api/v1/projects/<project_id>", methods=["PATCH"])
def patch_student_project(project_id):
    """Updates partial fields (e.g. selected_technologies, technology_stack) on a student's project."""
    uid = get_authenticated_user_id()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    try:
        existing = project_repo.get_project_by_id(project_id, student_id=uid)
    except MONGO_CONNECTIVITY_ERRORS as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Error loading project {project_id} for update: {exc}")
        return jsonify({"success": False, "error": "Failed to retrieve project."}), 500

    if not existing:
        return jsonify({"success": False, "error": f"Project '{project_id}' not found or unauthorized."}), 404

    data = request.get_json(silent=True) or {}
    merged = {**existing, **data, "project_id": existing.get("project_id") or project_id}
    if "selected_technologies" in data and "preferred_technologies" not in data:
        merged["preferred_technologies"] = data["selected_technologies"]
    if "selected_technologies" in data and "technology_stack" not in data:
        merged["technology_stack"] = data["selected_technologies"]

    try:
        updated = project_repo.upsert_project(merged, student_id=uid)
        return jsonify({"success": True, "message": "Project updated.", "data": updated}), 200
    except PermissionError as perm_err:
        return jsonify({"success": False, "error": str(perm_err)}), 403
    except MONGO_CONNECTIVITY_ERRORS as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Error patching project {project_id}: {exc}")
        return jsonify({"success": False, "error": "Failed to update project."}), 500


@projects_bp.route("/api/projects/<project_id>/team", methods=["GET", "PUT", "PATCH"])
@projects_bp.route("/api/v1/projects/<project_id>/team", methods=["GET", "PUT", "PATCH"])
def project_team_profiles(project_id):
    """Get or update descriptive team member profiles (`team_profiles`) for an owned project."""
    uid = get_authenticated_user_id()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    try:
        from services.milestone_service import (
            ValidationError as MsValidationError,
            _resolve_project_members,
            get_authenticated_user,
            update_project_team,
        )

        db = get_mongo_db()
        if db is None:
            return jsonify({"success": False, "error": "MongoDB Atlas unavailable."}), 503

        existing = project_repo.get_project_by_id(project_id, student_id=uid)
        if not existing:
            any_proj = project_repo.get_project_by_id(project_id, student_id=None)
            if any_proj:
                return jsonify({"success": False, "error": "Unauthorized: you do not own this project."}), 403
            return jsonify({"success": False, "error": f"Project '{project_id}' not found."}), 404

        raw_proj = db[Config.MONGODB_COLLECTION_PROJECTS].find_one(
            {"$or": [{"project_id": str(existing.get("project_id") or project_id)}, {"id": str(project_id)}]}
        ) or existing
        user_doc = get_authenticated_user(db, uid)

        if request.method == "GET":
            members = _resolve_project_members(db, raw_proj)
            return jsonify({
                "success": True,
                "data": {
                    "project_id": existing.get("project_id") or project_id,
                    "members": members,
                    "team_size": len(members),
                    "has_team_profiles": bool(raw_proj.get("team_profiles")),
                },
            }), 200

        body = request.get_json(silent=True) or {}
        try:
            updated_members = update_project_team(db, raw_proj, user_doc, body)
        except MsValidationError as val_err:
            return jsonify({"success": False, "error": val_err.message}), 400

        return jsonify({
            "success": True,
            "data": {
                "project_id": existing.get("project_id") or project_id,
                "members": updated_members,
                "team_size": len(updated_members),
                "has_team_profiles": True,
            },
        }), 200
    except MONGO_CONNECTIVITY_ERRORS as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Error managing project team for {project_id}: {exc}", exc_info=True)
        return jsonify({"success": False, "error": "Failed to manage project team."}), 500


@projects_bp.route("/api/projects/<project_id>", methods=["DELETE"])
@projects_bp.route("/api/v1/projects/<project_id>", methods=["DELETE"])
def delete_student_project(project_id):
    """Deletes a student project."""
    uid = get_authenticated_user_id()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    try:
        deleted = project_repo.delete_project(project_id, student_id=uid)
        if not deleted:
            return jsonify({"success": False, "error": "Project not found or not owned by student."}), 404

        return jsonify({"success": True, "message": f"Project '{project_id}' deleted."}), 200
    except Exception as exc:
        logger.error(f"Error deleting project {project_id}: {exc}")
        return jsonify({"success": False, "error": "Failed to delete project."}), 500


@projects_bp.route("/api/projects/<project_id>/dashboard-summary", methods=["GET"])
@projects_bp.route("/api/v1/projects/<project_id>/dashboard-summary", methods=["GET"])
def get_project_dashboard_summary(project_id):
    """
    Aggregates real-time dashboard metrics exclusively from MongoDB Atlas records:
    - Student profile, selected project
    - Latest feasibility & scope reports
    - Active workflow & agent stage statuses
    - Total / pending (backlog) / in-progress / completed tasks
    - Milestone completion progress
    - Recent documents & project activity
    """
    uid = get_authenticated_user_id()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    try:
        project = project_repo.get_project_by_id(project_id, student_id=uid)
        if not project:
            return jsonify({"success": False, "error": "Project not found or unauthorized."}), 404

        db = get_mongo_db()
        tasks = TaskRepository.get_tasks_by_project(project_id, student_id=uid, db=db)
        milestones = MilestoneRepository.get_milestones_by_project(project_id, student_id=uid, db=db)
        docs = DocumentRepository.get_documents_by_project(project_id, student_id=uid, db=db)
        feas_doc = FeasibilityRepository(db=db).get_latest_by_project(project_id)
        if feas_doc and str(feas_doc.get("student_id")) != uid:
            feas_doc = None
        scope_doc = ScopeRepository(db=db).get_latest_by_project(project_id, student_id=uid)
        wf_doc = WorkflowRepository(db=db).get_latest_for_project(project_id, student_id=uid)

        total_tasks = len(tasks)
        pending_tasks = sum(1 for t in tasks if t.get("status") == "backlog")
        in_progress_tasks = sum(1 for t in tasks if t.get("status") in ("in_progress", "in_review"))
        completed_tasks = sum(1 for t in tasks if t.get("status") == "completed")
        delayed_tasks = sum(1 for t in tasks if t.get("is_delayed") or str(t.get("status", "")).lower() == "delayed")
        task_completion_pct = round((completed_tasks / total_tasks) * 100.0, 1) if total_tasks else 0.0

        total_milestones = len(milestones)
        completed_milestones = sum(1 for m in milestones if m.get("status") == "completed")
        milestone_completion_pct = (
            round((completed_milestones / total_milestones) * 100.0, 1) if total_milestones else 0.0
        )
        milestone_avg_progress = (
            round(sum(m.get("progress", 0) for m in milestones) / total_milestones)
            if total_milestones
            else round(task_completion_pct)
        )
        # Canonical overall completion matches ProgressTrackingAgent & MilestoneService
        overall_completion_pct = task_completion_pct if total_tasks > 0 else milestone_completion_pct
        calculation_mode = (
            "unweighted_task_ratio"
            if total_tasks > 0
            else ("milestone_ratio" if total_milestones > 0 else "zero_tasks")
        )

        # Combine recent task activity + agent executions into chronological activity feed
        task_acts = TaskRepository.get_activity_by_project(project_id, student_id=uid, limit=10, db=db)
        exec_logs = []
        if wf_doc and wf_doc.get("workflow_id"):
            exec_logs = WorkflowRepository(db=db).get_executions_for_workflow(wf_doc["workflow_id"])

        activity = []
        for ta in task_acts:
            activity.append({
                "id": ta.get("log_id"),
                "type": ta.get("action"),
                "title": ta.get("task_title") or "Task Activity",
                "details": ta.get("details"),
                "timestamp": ta.get("timestamp"),
            })
        for ex in exec_logs:
            activity.append({
                "id": ex.get("execution_id"),
                "type": f"AGENT_{str(ex.get('execution_status') or '').upper()}",
                "title": ex.get("agent_name"),
                "details": f"Status: {ex.get('execution_status')} ({ex.get('duration_ms') or 0} ms)",
                "timestamp": ex.get("completed_at") or ex.get("started_at"),
            })
        activity.sort(key=lambda x: str(x.get("timestamp") or ""), reverse=True)

        generated_reps = list(
            db[Config.MONGODB_COLLECTION_GENERATED_REPORTS]
            .find({"project_id": str(project_id), "student_id": uid})
            .sort("created_at", -1)
            .limit(10)
        )
        weekly_reps_count = db[Config.MONGODB_COLLECTION_WEEKLY_REPORTS].count_documents(
            {"project_id": {"$in": [str(project_id), project.get("_id")]}}
        )

        return jsonify({
            "success": True,
            "data": {
                "project": project,
                "overall_completion_pct": overall_completion_pct,
                "calculation_mode": calculation_mode,
                "task_counts": {
                    "total": total_tasks,
                    "pending": pending_tasks,
                    "in_progress": in_progress_tasks,
                    "completed": completed_tasks,
                    "delayed": delayed_tasks,
                    "completion_pct": task_completion_pct,
                },
                "milestone_stats": {
                    "total": total_milestones,
                    "completed": completed_milestones,
                    "completion_pct": milestone_completion_pct,
                    "avg_progress": milestone_avg_progress,
                    "progress": milestone_avg_progress,
                },
                "latest_feasibility": feas_doc,
                "latest_scope": scope_doc,
                "latest_workflow": wf_doc,
                "recent_documents": docs[:5],
                "generated_reports_count": len(generated_reps),
                "weekly_reports_count": weekly_reps_count,
                "recent_activity": activity[:12],
            }
        }), 200
    except MONGO_CONNECTIVITY_ERRORS as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Dashboard summary error for {project_id}: {exc}", exc_info=True)
        return jsonify({"success": False, "error": "Failed to compute dashboard summary."}), 500
