"""Flask Blueprint for the Milestone and Timeline Planning Agent."""

from io import BytesIO
from functools import wraps

from flask import Blueprint, jsonify, request, send_file, session
from pymongo.errors import PyMongoError

from db.mongo import (
    MongoConfigError,
    format_mongo_error_message,
    get_db,
    is_mongo_connection_error,
)
from services.milestone_service import (
    ServiceError,
    _canonical_project_str,
    acknowledge_alert,
    compute_progress_snapshot,
    create_milestone,
    create_project_for_user,
    create_weekly_task,
    delete_milestone,
    delete_weekly_task,
    enrich_project_with_upstream_context,
    generate_weekly_plan,
    generate_weekly_report,
    get_authenticated_user,
    get_deadlines_overview,
    get_project_context,
    get_team_allocation,
    get_weekly_plan_view,
    get_weekly_report_by_id,
    list_accessible_projects,
    list_milestones,
    list_weekly_reports,
    reschedule_weekly_task,
    sync_deadlines,
    update_milestone,
    update_project_details,
    update_project_schedule_window,
    update_project_team,
    update_weekly_task,
)
from services.pdf_report_service import build_weekly_report_pdf
from services.planning_agent_service import (
    approve_ai_proposal,
    ask_planning_assistant,
    generate_adaptive_recommendations,
    generate_ai_project_plan,
    list_ai_proposals,
    reject_ai_proposal,
)

milestone_timeline_bp = Blueprint(
    "milestone_timeline",
    __name__,
    url_prefix="/api/v1/milestone-agent",
)


def handle_agent_errors(fn):
    """Consistent error-handling wrapper for Milestone & Timeline endpoints."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ServiceError as err:
            return jsonify({"error": err.message}), err.status_code
        except MongoConfigError as err:
            return jsonify({"error": str(err)}), 503
        except PyMongoError as err:
            if is_mongo_connection_error(err):
                return jsonify({"error": format_mongo_error_message(err)}), 503
            return jsonify({"error": f"Database operation failed: {err}"}), 500
        except Exception as err:
            return jsonify({"error": f"Unexpected server error: {err}"}), 500

    return wrapper


def _require_authenticated_user(db):
    return get_authenticated_user(
        db,
        session.get("user_id"),
        session_email=session.get("email") or session.get("user_email"),
    )


def _require_project_context(project_id: str):
    db = get_db()
    user_doc = _require_authenticated_user(db)
    project_doc, members, member_map = get_project_context(db, project_id, user_doc)
    return db, user_doc, project_doc, members, member_map


@milestone_timeline_bp.route("/projects", methods=["GET"])
@handle_agent_errors
def list_projects():
    db = get_db()
    user_doc = _require_authenticated_user(db)
    projects = list_accessible_projects(db, user_doc)
    return (
        jsonify(
            {
                "user": {
                    "id": user_doc["id"],
                    "name": user_doc["name"],
                    "email": user_doc["email"],
                    "role": user_doc["role"],
                },
                "projects": projects,
            }
        ),
        200,
    )


@milestone_timeline_bp.route("/projects", methods=["POST"])
@handle_agent_errors
def create_project():
    db = get_db()
    user_doc = _require_authenticated_user(db)
    data = request.get_json(silent=True) or {}
    created = create_project_for_user(db, user_doc, data)
    return (
        jsonify(
            {
                "message": "Project created successfully.",
                "project_id": created["id"],
                "project": created,
            }
        ),
        201,
    )


@milestone_timeline_bp.route("/projects/<project_id>/overview", methods=["GET"])
@handle_agent_errors
def get_project_overview(project_id: str):
    db, _user, project_doc, members, member_map = _require_project_context(project_id)
    upstream = enrich_project_with_upstream_context(db, project_doc)
    milestones = list_milestones(db, project_doc)
    weekly_plan = get_weekly_plan_view(db, project_doc, member_map)
    allocation = get_team_allocation(db, project_doc, members, member_map)
    progress = compute_progress_snapshot(db, project_doc)
    deadlines = get_deadlines_overview(db, project_doc, member_map)
    reports = list_weekly_reports(db, project_doc)
    ai_proposals = list_ai_proposals(db, project_doc)

    return (
        jsonify(
            {
                "project": {
                    "id": _canonical_project_str(project_doc),
                    "mongo_id": str(project_doc["_id"]),
                    "code": project_doc.get("code", ""),
                    "title": upstream.get("title") or project_doc.get("title") or project_doc.get("project_title") or "Untitled Project",
                    "description": upstream.get("description") or "",
                    "domain": upstream.get("domain") or "",
                    "academic_level": upstream.get("academic_level") or "",
                    "objectives": upstream.get("objectives") or [],
                    "expected_outcome": upstream.get("expected_outcome") or "",
                    "technology_stack": upstream.get("technology_stack") or [],
                    "student_skills": upstream.get("student_skills") or [],
                    "constraints": upstream.get("constraints") or [],
                    "available_resources": upstream.get("available_resources") or [],
                    "feasibility_context": upstream.get("feasibility_context"),
                    "scope_context": upstream.get("scope_context"),
                    "department": project_doc.get("department") or upstream.get("domain") or "",
                    "start_date": weekly_plan["start_date"],
                    "deadline": weekly_plan["deadline"],
                    "total_weeks": project_doc.get("total_weeks")
                    or project_doc.get("duration_weeks")
                    or weekly_plan.get("total_weeks")
                    or upstream.get("total_weeks")
                    or 6,
                    "members": members,
                },
                "milestones": milestones,
                "weekly_plan": weekly_plan,
                "team_allocation": allocation,
                "progress": progress,
                "deadlines": deadlines,
                "reports": reports,
                "ai_proposals": ai_proposals,
            }
        ),
        200,
    )


@milestone_timeline_bp.route("/projects/<project_id>/details", methods=["PATCH"])
@handle_agent_errors
def patch_project_details(project_id: str):
    db, _user, project_doc, _members, _member_map = _require_project_context(project_id)
    data = request.get_json(silent=True) or {}
    updated = update_project_details(db, project_doc, data)
    return jsonify({"message": "Project details saved.", "project": updated}), 200


@milestone_timeline_bp.route("/projects/<project_id>/team", methods=["PUT"])
@handle_agent_errors
def put_project_team(project_id: str):
    db, user_doc, project_doc, _members, _member_map = _require_project_context(project_id)
    data = request.get_json(silent=True) or {}
    members = update_project_team(db, project_doc, user_doc, data)
    return jsonify({"message": "Team details saved.", "members": members}), 200


@milestone_timeline_bp.route("/projects/<project_id>/schedule", methods=["PATCH"])
@handle_agent_errors
def update_project_schedule(project_id: str):
    db, _user, project_doc, _members, _member_map = _require_project_context(project_id)
    data = request.get_json(silent=True) or {}
    updated = update_project_schedule_window(
        db,
        project_doc,
        data.get("start_date"),
        data.get("deadline"),
    )
    return jsonify({"message": "Project schedule window updated.", "project": updated}), 200


@milestone_timeline_bp.route("/projects/<project_id>/members", methods=["GET"])
@handle_agent_errors
def get_members(project_id: str):
    _db, _user, _project_doc, members, _member_map = _require_project_context(project_id)
    return jsonify({"members": members}), 200


# ==========================================
# FEATURE 1: MILESTONE DEFINITION
# ==========================================


@milestone_timeline_bp.route("/projects/<project_id>/milestones", methods=["GET"])
@handle_agent_errors
def get_milestones(project_id: str):
    db, _user, project_doc, _members, _member_map = _require_project_context(project_id)
    milestones = list_milestones(db, project_doc)
    return jsonify({"milestones": milestones}), 200


@milestone_timeline_bp.route("/projects/<project_id>/milestones", methods=["POST"])
@handle_agent_errors
def post_milestone(project_id: str):
    db, user_doc, project_doc, _members, _member_map = _require_project_context(project_id)
    data = request.get_json(silent=True) or {}
    created = create_milestone(db, project_doc, user_doc, data)
    progress = compute_progress_snapshot(db, project_doc)
    return (
        jsonify(
            {
                "message": "Milestone created successfully.",
                "milestone": created,
                "progress": progress,
            }
        ),
        201,
    )


@milestone_timeline_bp.route("/projects/<project_id>/milestones/<milestone_id>", methods=["PATCH"])
@handle_agent_errors
def patch_milestone(project_id: str, milestone_id: str):
    db, _user, project_doc, _members, _member_map = _require_project_context(project_id)
    data = request.get_json(silent=True) or {}
    updated = update_milestone(db, project_doc, milestone_id, data)
    progress = compute_progress_snapshot(db, project_doc)
    return (
        jsonify(
            {
                "message": "Milestone updated successfully.",
                "milestone": updated,
                "progress": progress,
            }
        ),
        200,
    )


@milestone_timeline_bp.route("/projects/<project_id>/milestones/<milestone_id>", methods=["DELETE"])
@handle_agent_errors
def remove_milestone(project_id: str, milestone_id: str):
    db, _user, project_doc, _members, _member_map = _require_project_context(project_id)
    delete_milestone(db, project_doc, milestone_id)
    progress = compute_progress_snapshot(db, project_doc)
    return jsonify({"message": "Milestone deleted successfully.", "progress": progress}), 200


# ==========================================
# FEATURE 2: WEEK-WISE EXECUTION PLANNING
# ==========================================


@milestone_timeline_bp.route("/projects/<project_id>/weekly-plan/generate", methods=["POST"])
@handle_agent_errors
def post_generate_weekly_plan(project_id: str):
    db, user_doc, project_doc, _members, member_map = _require_project_context(project_id)
    data = request.get_json(silent=True) or {}
    generate_weekly_plan(
        db,
        project_doc,
        user_doc,
        start_date_override=data.get("start_date"),
        deadline_override=data.get("deadline"),
    )
    updated_project = db["projects"].find_one({"_id": project_doc["_id"]})
    weekly_plan = get_weekly_plan_view(db, updated_project, member_map)
    return (
        jsonify(
            {
                "message": "Week-wise execution plan generated successfully.",
                "weekly_plan": weekly_plan,
            }
        ),
        201,
    )


@milestone_timeline_bp.route("/projects/<project_id>/weekly-plan", methods=["GET"])
@handle_agent_errors
def get_weekly_plan(project_id: str):
    db, _user, project_doc, _members, member_map = _require_project_context(project_id)
    weekly_plan = get_weekly_plan_view(db, project_doc, member_map)
    return jsonify({"weekly_plan": weekly_plan}), 200


@milestone_timeline_bp.route("/projects/<project_id>/tasks", methods=["POST"])
@handle_agent_errors
def post_task(project_id: str):
    db, user_doc, project_doc, _members, member_map = _require_project_context(project_id)
    data = request.get_json(silent=True) or {}
    created = create_weekly_task(db, project_doc, user_doc, member_map, data)
    progress = compute_progress_snapshot(db, project_doc)
    return (
        jsonify(
            {
                "message": "Weekly task created successfully.",
                "task": created,
                "progress": progress,
            }
        ),
        201,
    )


@milestone_timeline_bp.route("/projects/<project_id>/tasks/<task_id>", methods=["PATCH"])
@handle_agent_errors
def patch_task(project_id: str, task_id: str):
    db, _user, project_doc, _members, member_map = _require_project_context(project_id)
    data = request.get_json(silent=True) or {}
    updated = update_weekly_task(db, project_doc, task_id, member_map, data)
    progress = compute_progress_snapshot(db, project_doc)
    return (
        jsonify(
            {
                "message": "Task updated successfully.",
                "task": updated,
                "progress": progress,
            }
        ),
        200,
    )


@milestone_timeline_bp.route("/projects/<project_id>/tasks/<task_id>/reschedule", methods=["PATCH"])
@handle_agent_errors
def patch_reschedule_task(project_id: str, task_id: str):
    db, _user, project_doc, _members, member_map = _require_project_context(project_id)
    data = request.get_json(silent=True) or {}
    updated = reschedule_weekly_task(db, project_doc, task_id, member_map, data)
    progress = compute_progress_snapshot(db, project_doc)
    return (
        jsonify(
            {
                "message": "Task rescheduled successfully.",
                "task": updated,
                "progress": progress,
            }
        ),
        200,
    )


@milestone_timeline_bp.route("/projects/<project_id>/tasks/<task_id>", methods=["DELETE"])
@handle_agent_errors
def remove_task(project_id: str, task_id: str):
    db, _user, project_doc, _members, _member_map = _require_project_context(project_id)
    delete_weekly_task(db, project_doc, task_id)
    progress = compute_progress_snapshot(db, project_doc)
    return jsonify({"message": "Task deleted successfully.", "progress": progress}), 200


# ==========================================
# FEATURE 3: TEAM TASK ALLOCATION
# ==========================================


@milestone_timeline_bp.route("/projects/<project_id>/team-allocation", methods=["GET"])
@handle_agent_errors
def get_allocation(project_id: str):
    db, _user, project_doc, members, member_map = _require_project_context(project_id)
    allocation = get_team_allocation(db, project_doc, members, member_map)
    return jsonify(allocation), 200


# ==========================================
# FEATURE 4: PROGRESS TRACKING
# ==========================================


@milestone_timeline_bp.route("/projects/<project_id>/progress", methods=["GET"])
@handle_agent_errors
def get_progress(project_id: str):
    db, _user, project_doc, _members, _member_map = _require_project_context(project_id)
    progress = compute_progress_snapshot(db, project_doc)
    return jsonify({"progress": progress}), 200


# ==========================================
# FEATURE 5: DEADLINE MANAGEMENT
# ==========================================


@milestone_timeline_bp.route("/projects/<project_id>/deadlines", methods=["GET"])
@handle_agent_errors
def get_deadlines(project_id: str):
    db, _user, project_doc, _members, member_map = _require_project_context(project_id)
    deadlines = get_deadlines_overview(db, project_doc, member_map)
    return jsonify(deadlines), 200


@milestone_timeline_bp.route("/projects/<project_id>/deadlines/sync", methods=["POST"])
@handle_agent_errors
def post_sync_deadlines(project_id: str):
    db, _user, project_doc, _members, member_map = _require_project_context(project_id)
    sync_deadlines(db, project_doc)
    deadlines = get_deadlines_overview(db, project_doc, member_map)
    return jsonify({"message": "Deadline statuses synchronized.", **deadlines}), 200


@milestone_timeline_bp.route("/projects/<project_id>/alerts/<alert_id>/acknowledge", methods=["PATCH"])
@handle_agent_errors
def patch_acknowledge_alert(project_id: str, alert_id: str):
    db, user_doc, project_doc, _members, _member_map = _require_project_context(project_id)
    alert = acknowledge_alert(db, project_doc, alert_id, user_doc)
    return jsonify({"message": "Alert acknowledged.", "alert": alert}), 200


# ==========================================
# FEATURE 6: WEEKLY MILESTONE REPORTS & PDF
# ==========================================


@milestone_timeline_bp.route("/projects/<project_id>/reports", methods=["GET"])
@handle_agent_errors
def get_reports(project_id: str):
    db, _user, project_doc, _members, _member_map = _require_project_context(project_id)
    reports = list_weekly_reports(db, project_doc)
    return jsonify({"reports": reports}), 200


@milestone_timeline_bp.route("/projects/<project_id>/reports/generate", methods=["POST"])
@handle_agent_errors
def post_generate_report(project_id: str):
    db, user_doc, project_doc, members, member_map = _require_project_context(project_id)
    data = request.get_json(silent=True) or {}
    week_number = data.get("week_number")
    if week_number is not None:
        try:
            week_number = int(week_number)
        except (TypeError, ValueError):
            return jsonify({"error": "week_number must be an integer."}), 400
    report = generate_weekly_report(
        db, project_doc, user_doc, members, member_map, week_number=week_number
    )
    return (
        jsonify({"message": "Weekly progress report generated.", "report": report}),
        201,
    )


@milestone_timeline_bp.route("/projects/<project_id>/reports/<report_id>", methods=["GET"])
@handle_agent_errors
def get_report(project_id: str, report_id: str):
    db, _user, project_doc, _members, _member_map = _require_project_context(project_id)
    report = get_weekly_report_by_id(db, project_doc, report_id)
    return jsonify({"report": report}), 200


@milestone_timeline_bp.route("/projects/<project_id>/reports/<report_id>/pdf", methods=["GET"])
@handle_agent_errors
def download_report_pdf(project_id: str, report_id: str):
    db, _user, project_doc, _members, _member_map = _require_project_context(project_id)
    report = get_weekly_report_by_id(db, project_doc, report_id)
    pdf_bytes = build_weekly_report_pdf(report)
    filename = f"weekly_report_week_{report.get('week_number', '1')}.pdf"
    return send_file(
        BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )


# ==========================================
# FEATURE 7: AI PROJECT PLANNING AGENT
# ==========================================


@milestone_timeline_bp.route("/projects/<project_id>/ai/proposals", methods=["GET"])
@handle_agent_errors
def get_ai_proposals(project_id: str):
    db, _user, project_doc, _members, _member_map = _require_project_context(project_id)
    proposals = list_ai_proposals(db, project_doc)
    return jsonify({"proposals": proposals}), 200


@milestone_timeline_bp.route("/projects/<project_id>/ai/plan", methods=["POST"])
@handle_agent_errors
def post_ai_project_plan(project_id: str):
    db, user_doc, project_doc, members, member_map = _require_project_context(project_id)
    data = request.get_json(silent=True) or {}
    proposal = generate_ai_project_plan(
        db, project_doc, user_doc, members, member_map, data
    )
    return (
        jsonify(
            {
                "message": "AI project plan generated and staged for your review.",
                "model_used": proposal.get("model_used"),
                "fallback_used": proposal.get("fallback_used", False),
                "token_usage": proposal.get("token_usage"),
                "proposal": proposal,
            }
        ),
        201,
    )


@milestone_timeline_bp.route("/projects/<project_id>/ai/adaptive-plan", methods=["POST"])
@handle_agent_errors
def post_ai_adaptive_plan(project_id: str):
    db, user_doc, project_doc, members, member_map = _require_project_context(project_id)
    data = request.get_json(silent=True) or {}
    proposal = generate_adaptive_recommendations(
        db, project_doc, user_doc, members, member_map, data
    )
    return (
        jsonify(
            {
                "message": "Adaptive schedule recommendations staged for your review.",
                "model_used": proposal.get("model_used"),
                "fallback_used": proposal.get("fallback_used", False),
                "token_usage": proposal.get("token_usage"),
                "proposal": proposal,
            }
        ),
        201,
    )


@milestone_timeline_bp.route("/projects/<project_id>/ai/assistant", methods=["POST"])
@handle_agent_errors
def post_ai_assistant(project_id: str):
    db, user_doc, project_doc, members, member_map = _require_project_context(project_id)
    data = request.get_json(silent=True) or {}
    answer = ask_planning_assistant(
        db,
        project_doc,
        members,
        member_map,
        question=data.get("question", ""),
        proposal_id=data.get("proposal_id"),
        user_doc=user_doc,
    )
    return jsonify(answer), 200


@milestone_timeline_bp.route("/projects/<project_id>/ai/proposals/<proposal_id>/approve", methods=["POST"])
@handle_agent_errors
def post_approve_ai_proposal(project_id: str, proposal_id: str):
    db, user_doc, project_doc, _members, member_map = _require_project_context(project_id)
    data = request.get_json(silent=True) or {}
    result = approve_ai_proposal(
        db,
        project_doc,
        user_doc,
        member_map,
        proposal_id,
        selection=data.get("selection"),
    )
    return (
        jsonify(
            {
                "message": "Approved AI recommendations applied to your project plan.",
                **result,
            }
        ),
        200,
    )


@milestone_timeline_bp.route("/projects/<project_id>/ai/proposals/<proposal_id>/reject", methods=["POST"])
@handle_agent_errors
def post_reject_ai_proposal(project_id: str, proposal_id: str):
    db, user_doc, project_doc, _members, _member_map = _require_project_context(project_id)
    proposal = reject_ai_proposal(db, project_doc, user_doc, proposal_id)
    return (
        jsonify(
            {
                "message": "AI proposal discarded without modifying saved plans.",
                "proposal": proposal,
            }
        ),
        200,
    )
