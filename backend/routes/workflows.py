"""
Flask Blueprint for Multi-Agent Workflow Orchestrator Endpoints.
Endpoints:
- POST /api/v1/workflows/start
- GET  /api/v1/workflows/<workflow_id>
- GET  /api/v1/projects/<project_id>/workflows
- GET  /api/v1/projects/<project_id>/workflows/latest
- POST /api/v1/workflows/<workflow_id>/clarifications
- POST /api/v1/workflows/<workflow_id>/confirm
- POST /api/v1/workflows/<workflow_id>/retry
- POST /api/v1/workflows/<workflow_id>/resume
- GET  /api/v1/workflows/<workflow_id>/results
- GET  /api/v1/agents/registry
"""

import logging
from flask import Blueprint, request, jsonify, session

from agents.orchestrator_agent import OrchestratorAgent
from agents.agent_registry import AgentRegistry
from services.workflow_runner import workflow_runner
from repositories.workflow_repository import WorkflowRepository
from repositories.project_repository import ProjectRepository
from services.feasibility_service import FeasibilityService
from services.scope_service import ScopeService

logger = logging.getLogger(__name__)

workflows_bp = Blueprint("workflows", __name__)
orchestrator = OrchestratorAgent()
workflow_repo = WorkflowRepository()
project_repo = ProjectRepository()
feasibility_service = FeasibilityService()
scope_service = ScopeService()


def get_authenticated_user_id():
    """Derives student identity strictly from the verified authenticated session."""
    session_uid = session.get("user_id")
    if session_uid:
        return str(session_uid)
    return None


@workflows_bp.route("/api/v1/workflows/start", methods=["POST"])
@workflows_bp.route("/api/workflows/start", methods=["POST"])
def start_workflow_endpoint():
    """
    Initiates or resumes an orchestrator workflow for an authenticated student.
    Returns immediately with workflow_id and initial state (< 200ms).
    Launches execution in background thread pool.
    """
    current_uid = get_authenticated_user_id()
    data = request.get_json(silent=True) or {}

    if current_uid:
        data["student_id"] = current_uid
    elif not data.get("student_id"):
        return jsonify({
            "success": False,
            "error": "Authentication required. Please log in before initiating project analysis."
        }), 401

    project_id = data.get("project_id")
    if not project_id:
        return jsonify({"success": False, "error": "project_id is required."}), 400

    student_id = data["student_id"]

    # Verify project ownership if project already exists
    existing_proj = project_repo.get_project_by_id(project_id, student_id=student_id)
    if not existing_proj:
        # Create or sync project in repository
        proj_payload = {
            "project_id": project_id,
            "project_title": data.get("project_title", "Academic Project"),
            "problem_statement": data.get("problem_statement", ""),
            "domain": data.get("domain", "General"),
            "academic_level": data.get("academic_level", "Undergraduate"),
            "student_skills": data.get("student_skills", []),
            "team_size": data.get("team_size", 1),
            "duration_weeks": data.get("duration_weeks", 12),
            "available_hours_per_week": data.get("available_hours_per_week", 15.0),
            "budget": data.get("budget"),
            "preferred_technologies": data.get("preferred_technologies", []),
            "available_resources": data.get("available_resources", []),
            "constraints": data.get("constraints", []),
        }
        project_repo.upsert_project(proj_payload, student_id=student_id)

    # Initialize or resume workflow document
    wf = orchestrator.start_or_resume_workflow(
        student_id=student_id,
        project_id=project_id,
        initial_context=data
    )
    workflow_id = wf["workflow_id"]

    # Dispatch to background runner (non-blocking)
    # Check if workflow is already completed or waiting for student
    if wf.get("workflow_status") in ["pending", "running"]:
        workflow_runner.submit_execution(workflow_id)

    return jsonify({
        "success": True,
        "workflow_id": workflow_id,
        "workflow": wf,
        "message": "Workflow started successfully in background."
    }), 200


@workflows_bp.route("/api/v1/workflows/<workflow_id>", methods=["GET"])
@workflows_bp.route("/api/workflows/<workflow_id>", methods=["GET"])
def get_workflow_status_endpoint(workflow_id: str):
    """
    Returns real-time workflow state for frontend polling.
    Enforces student ownership.
    """
    current_uid = get_authenticated_user_id()
    wf = workflow_repo.get_workflow(workflow_id)
    if not wf:
        return jsonify({"success": False, "error": "Workflow not found."}), 404

    if current_uid and wf.get("student_id") != current_uid:
        return jsonify({
            "success": False,
            "error": "Access denied: cannot view another student's workflow."
        }), 403

    # Include recent execution logs
    executions = workflow_repo.get_executions_for_workflow(workflow_id)

    return jsonify({
        "success": True,
        "workflow": wf,
        "executions": executions
    }), 200


@workflows_bp.route("/api/v1/projects/<project_id>/workflows/latest", methods=["GET"])
@workflows_bp.route("/api/projects/<project_id>/workflows/latest", methods=["GET"])
def get_latest_project_workflow_endpoint(project_id: str):
    """Retrieves the latest workflow state for a given project."""
    current_uid = get_authenticated_user_id()
    wf = workflow_repo.get_latest_for_project(project_id, student_id=current_uid)
    if not wf:
        return jsonify({
            "success": False,
            "message": "No workflow found for this project."
        }), 404

    executions = workflow_repo.get_executions_for_workflow(wf["workflow_id"])
    return jsonify({
        "success": True,
        "workflow": wf,
        "executions": executions
    }), 200


@workflows_bp.route("/api/v1/projects/<project_id>/workflows", methods=["GET"])
@workflows_bp.route("/api/projects/<project_id>/workflows", methods=["GET"])
def get_project_workflows_endpoint(project_id: str):
    """Retrieves all workflows for a given project."""
    current_uid = get_authenticated_user_id()
    workflows = workflow_repo.get_workflows_for_project(project_id, student_id=current_uid)
    return jsonify({
        "success": True,
        "count": len(workflows),
        "workflows": workflows
    }), 200


@workflows_bp.route("/api/v1/workflows/<workflow_id>/clarifications", methods=["POST"])
@workflows_bp.route("/api/workflows/<workflow_id>/clarifications", methods=["POST"])
def submit_clarifications_endpoint(workflow_id: str):
    """
    Accepts student answers to clarification questions.
    Resumes feasibility re-analysis with prior context in background.
    """
    current_uid = get_authenticated_user_id()
    data = request.get_json(silent=True) or {}
    answers = data.get("answers") or {}

    wf = workflow_repo.get_workflow(workflow_id)
    if not wf:
        return jsonify({"success": False, "error": "Workflow not found."}), 404

    student_id = current_uid or wf.get("student_id")
    if current_uid and wf.get("student_id") != current_uid:
        return jsonify({"success": False, "error": "Unauthorized."}), 403

    try:
        updated_wf = orchestrator.submit_clarifications(workflow_id, student_id, answers)
        return jsonify({
            "success": True,
            "message": "Clarifications submitted successfully.",
            "workflow": updated_wf
        }), 200
    except Exception as exc:
        logger.error(f"Error submitting clarifications: {exc}")
        return jsonify({"success": False, "error": str(exc)}), 500


@workflows_bp.route("/api/v1/workflows/<workflow_id>/confirm", methods=["POST"])
@workflows_bp.route("/api/workflows/<workflow_id>/confirm", methods=["POST"])
def confirm_workflow_endpoint(workflow_id: str):
    """
    Handles student approval or statement revision for 'feasible_with_changes' verdict.
    """
    current_uid = get_authenticated_user_id()
    data = request.get_json(silent=True) or {}
    action = data.get("action", "approve")  # 'approve' | 'revise'
    revised_statement = data.get("revised_statement")

    wf = workflow_repo.get_workflow(workflow_id)
    if not wf:
        return jsonify({"success": False, "error": "Workflow not found."}), 404

    student_id = current_uid or wf.get("student_id")
    if current_uid and wf.get("student_id") != current_uid:
        return jsonify({"success": False, "error": "Unauthorized."}), 403

    try:
        updated_wf = orchestrator.confirm_recommendations(
            workflow_id=workflow_id,
            student_id=student_id,
            action=action,
            revised_statement=revised_statement
        )
        return jsonify({
            "success": True,
            "message": "Confirmation processed successfully.",
            "workflow": updated_wf
        }), 200
    except Exception as exc:
        logger.error(f"Error processing workflow confirmation: {exc}")
        return jsonify({"success": False, "error": str(exc)}), 500


@workflows_bp.route("/api/v1/workflows/<workflow_id>/retry", methods=["POST"])
@workflows_bp.route("/api/workflows/<workflow_id>/retry", methods=["POST"])
def retry_workflow_endpoint(workflow_id: str):
    """
    Retries a failed stage in the workflow without rerunning completed stages.
    """
    current_uid = get_authenticated_user_id()
    data = request.get_json(silent=True) or {}
    stage_name = data.get("stage_name")

    wf = workflow_repo.get_workflow(workflow_id)
    if not wf:
        return jsonify({"success": False, "error": "Workflow not found."}), 404

    student_id = current_uid or wf.get("student_id")
    if current_uid and wf.get("student_id") != current_uid:
        return jsonify({"success": False, "error": "Unauthorized."}), 403

    try:
        updated_wf = orchestrator.retry_stage(workflow_id, student_id, stage_name)
        return jsonify({
            "success": True,
            "message": "Stage retry triggered successfully.",
            "workflow": updated_wf
        }), 200
    except Exception as exc:
        logger.error(f"Error retrying workflow: {exc}")
        return jsonify({"success": False, "error": str(exc)}), 500


@workflows_bp.route("/api/v1/workflows/<workflow_id>/resume", methods=["POST"])
@workflows_bp.route("/api/workflows/<workflow_id>/resume", methods=["POST"])
def resume_workflow_endpoint(workflow_id: str):
    """Resumes an interrupted or paused workflow."""
    current_uid = get_authenticated_user_id()
    wf = workflow_repo.get_workflow(workflow_id)
    if not wf:
        return jsonify({"success": False, "error": "Workflow not found."}), 404

    student_id = current_uid or wf.get("student_id")
    if current_uid and wf.get("student_id") != current_uid:
        return jsonify({"success": False, "error": "Unauthorized."}), 403

    try:
        updated_wf = orchestrator.resume_workflow(workflow_id, student_id)
        return jsonify({
            "success": True,
            "message": "Workflow resumed.",
            "workflow": updated_wf
        }), 200
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 500


@workflows_bp.route("/api/v1/workflows/<workflow_id>/results", methods=["GET"])
@workflows_bp.route("/api/workflows/<workflow_id>/results", methods=["GET"])
def get_workflow_results_endpoint(workflow_id: str):
    """
    Returns the complete aggregated result payload for a workflow:
    - Workflow state
    - Feasibility report (if completed)
    - Scope report (if completed)
    - Execution audit trail
    """
    current_uid = get_authenticated_user_id()
    wf = workflow_repo.get_workflow(workflow_id)
    if not wf:
        return jsonify({"success": False, "error": "Workflow not found."}), 404

    if current_uid and wf.get("student_id") != current_uid:
        return jsonify({"success": False, "error": "Unauthorized."}), 403

    feasibility_report = None
    if wf.get("feasibility_report_id"):
        feasibility_report = feasibility_service.repository.get_report_by_id(
            wf["feasibility_report_id"]
        )

    scope_report = None
    if wf.get("scope_report_id"):
        scope_report = scope_service.get_report_by_id(
            wf["scope_report_id"], current_user_id=current_uid
        )

    executions = workflow_repo.get_executions_for_workflow(workflow_id)

    return jsonify({
        "success": True,
        "workflow": wf,
        "feasibility_report": feasibility_report,
        "scope_report": scope_report,
        "executions": executions
    }), 200


@workflows_bp.route("/api/v1/workflows/<workflow_id>/milestones/plan", methods=["POST"])
@workflows_bp.route("/api/workflows/<workflow_id>/milestones/plan", methods=["POST"])
def trigger_milestone_stage_endpoint(workflow_id: str):
    """Triggers Milestone & Timeline Planning stage on an existing workflow."""
    current_uid = get_authenticated_user_id()
    wf = workflow_repo.get_workflow(workflow_id)
    if not wf:
        return jsonify({"success": False, "error": "Workflow not found."}), 404

    student_id = current_uid or wf.get("student_id")
    if current_uid and wf.get("student_id") != current_uid:
        return jsonify({"success": False, "error": "Unauthorized."}), 403

    try:
        updated_wf = orchestrator.run_milestone_stage(workflow_id, student_id)
        return jsonify({
            "success": True,
            "message": "Milestone and timeline plan generated from workflow context.",
            "workflow": updated_wf,
        }), 200
    except Exception as exc:
        logger.error(f"Error executing workflow milestone stage: {exc}")
        return jsonify({"success": False, "error": str(exc)}), 500


@workflows_bp.route("/api/v1/agents/registry", methods=["GET"])
def get_agents_registry_endpoint():
    """Returns metadata of all agents in the pipeline and their availability."""
    agents = AgentRegistry.get_all_agents()
    return jsonify({
        "success": True,
        "agents": agents
    }), 200
