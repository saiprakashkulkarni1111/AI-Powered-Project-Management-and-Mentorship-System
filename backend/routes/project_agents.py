from datetime import datetime, timezone
from functools import wraps

from bson import ObjectId
from flask import Blueprint, current_app, g, jsonify, request

from services.agents.documentation_agent import generate_document
from services.agents.mentor_checkin_agent import respond_to_checkin
from services.agents.milestone_planner_agent import plan_milestones
from services.agents.pipeline_orchestrator import generate_project_plan


project_agents_bp = Blueprint("project_agents", __name__, url_prefix="/api/v1")
MILESTONE_STATUSES = {"pending", "in_progress", "completed", "adjusted"}
DOCUMENT_TYPES = {"synopsis", "methodology", "progress_report"}


def auth_required(handler):
    @wraps(handler)
    def wrapped(*args, **kwargs):
        return current_app.extensions["auth_required"](handler)(*args, **kwargs)

    return wrapped


def _json_value(value):
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        result = {
            key: _json_value(item)
            for key, item in value.items()
            if key != "_id"
        }
        if "_id" in value:
            result["id"] = str(value["_id"])
        return result
    return value


def _project_access_filter(project_id):
    try:
        object_id = ObjectId(project_id)
    except (TypeError, ValueError):
        return None

    query = {"_id": object_id}
    if g.auth_user["role"] == "student":
        query["owner_id"] = g.auth_user["_id"]
    return query


def _record_event(db, action, project, details=""):
    db.audit_events.insert_one(
        {
            "action": action,
            "project_id": project["_id"],
            "project_title": project.get("title", ""),
            "actor_id": g.auth_user["_id"],
            "actor_name": g.auth_user.get("name", ""),
            "actor_role": g.auth_user.get("role", ""),
            "details": details,
            "created_at": datetime.now(timezone.utc),
        }
    )


def _project_summary(project, latest_checkin=None):
    weeks = project.get("timeline", {}).get("weeks", [])
    completed = sum(week.get("status") == "completed" for week in weeks)
    progress = round(completed / len(weeks) * 100) if weeks else 0
    feasibility = project.get("feasibility", {})
    return {
        "id": str(project["_id"]),
        "title": project.get("title", ""),
        "domain": project.get("domain", ""),
        "student_name": project.get("student_name", ""),
        "target_duration_weeks": project.get("target_duration_weeks", 0),
        "team_size": project.get("team_size", 0),
        "feasibility_score": feasibility.get("feasibility_score", 0),
        "summary_verdict": feasibility.get("summary_verdict", ""),
        "progress_assessment": project.get("progress_assessment", "On Track"),
        "progress": progress,
        "timeline": {"weeks": weeks},
        "risk_assessment": project.get("risk_assessment", {"risks": []}),
        "latest_checkin": _json_value(latest_checkin) if latest_checkin else None,
        "created_at": _json_value(project.get("created_at")),
        "updated_at": _json_value(project.get("updated_at")),
    }


def _read_project(project_id):
    db = current_app.extensions["aetheris_db"]
    access_filter = _project_access_filter(project_id)
    if access_filter is None:
        return None, None
    return db.projects.find_one(access_filter), db


@project_agents_bp.get("/projects/seed-samples")
@auth_required
def seed_samples():
    return jsonify(
        samples=[
            {
                "title": "Campus energy usage forecasting",
                "domain": "Sustainable computing",
                "problem_statement": "Help campus facilities identify buildings with unusual energy use. Use historical meter readings to forecast demand and surface explainable anomalies.",
            },
            {
                "title": "Accessible course material assistant",
                "domain": "Applied AI",
                "problem_statement": "Make course documents easier to navigate for students. Build a retrieval-based assistant that cites source passages and supports accessibility needs.",
            },
            {
                "title": "Community traffic safety dashboard",
                "domain": "Civic technology",
                "problem_statement": "Help local planners prioritize road safety improvements. Combine public incident data with transparent visual summaries and documented limitations.",
            },
        ]
    )


@project_agents_bp.post("/projects/bootstrap")
@auth_required
def bootstrap_project():
    body = request.get_json(silent=True) or {}
    title = str(body.get("title", "")).strip()
    problem_statement = str(body.get("problem_statement", "")).strip()
    domain = str(body.get("domain", "")).strip()
    skills = body.get("student_skills", [])
    if isinstance(skills, str):
        skills = [s.strip() for s in skills.split(",") if s.strip()]

    try:
        duration = int(body.get("target_duration_weeks"))
        team_size = int(body.get("team_size"))
    except (TypeError, ValueError):
        return jsonify(message="Target duration and team size must be valid numbers."), 400

    if (
        not title
        or not problem_statement
        or not domain
        or not 1 <= duration <= 52
        or not 1 <= team_size <= 20
        or not isinstance(skills, list)
        or not skills
        or not all(isinstance(skill, str) and skill.strip() for skill in skills)
    ):
        return jsonify(message="Provide a title, problem statement, domain, valid duration, team size, and student skills."), 400

    payload = {
        "title": title,
        "problem_statement": problem_statement,
        "domain": domain,
        "target_duration_weeks": duration,
        "team_size": team_size,
        "student_skills": [skill.strip() for skill in skills],
    }
    try:
        plan = generate_project_plan(payload)
    except Exception as error:
        current_app.logger.exception("Project planning agent failed")
        return jsonify(message=f"{type(error).__name__}: {error}"), 502

    now = datetime.now(timezone.utc)
    project = {
        **payload,
        **plan,
        "owner_id": g.auth_user["_id"],
        "student_name": g.auth_user.get("name", ""),
        "plan_revisions": [],
        "progress_assessment": "On Track",
        "created_at": now,
        "updated_at": now,
    }
    result = current_app.extensions["aetheris_db"].projects.insert_one(project)
    project["_id"] = result.inserted_id
    _record_event(current_app.extensions["aetheris_db"], "project_created", project)
    return jsonify(project=_json_value(project)), 201


@project_agents_bp.get("/projects")
@auth_required
def list_projects():
    db = current_app.extensions["aetheris_db"]
    query = {"owner_id": g.auth_user["_id"]} if g.auth_user["role"] == "student" else {}
    projects = list(db.projects.find(query).sort("updated_at", -1))
    summaries = []
    for project in projects:
        latest = db.project_checkins.find_one(
            {"project_id": project["_id"]}, sort=[("created_at", -1)]
        )
        summaries.append(_project_summary(project, latest))
    return jsonify(projects=summaries)


@project_agents_bp.get("/projects/<project_id>")
@auth_required
def project_details(project_id):
    project, db = _read_project(project_id)
    if project is None:
        return jsonify(message="Project not found."), 404
    checkins = list(
        db.project_checkins.find({"project_id": project["_id"]}).sort("created_at", -1)
    )
    documents = list(
        db.project_documents.find({"project_id": project["_id"]}).sort("generated_at", -1)
    )
    return jsonify(
        project=_json_value(project),
        checkins=_json_value(checkins),
        documents=_json_value(documents),
    )


@project_agents_bp.patch("/projects/<project_id>/milestones/<int:week_number>")
@auth_required
def update_milestone(project_id, week_number):
    project, db = _read_project(project_id)
    if project is None:
        return jsonify(message="Project not found."), 404
    body = request.get_json(silent=True) or {}
    status = body.get("status")
    if status not in MILESTONE_STATUSES:
        return jsonify(message="Milestone status must be pending, in_progress, completed, or adjusted."), 400
    deliverables = body.get("deliverables")
    if deliverables is not None and (
        not isinstance(deliverables, list)
        or not all(isinstance(item, str) and item.strip() for item in deliverables)
    ):
        return jsonify(message="Milestone deliverables must be a list of non-empty strings."), 400

    weeks = project.get("timeline", {}).get("weeks", [])
    updated_weeks = []
    found = False
    for week in weeks:
        updated = dict(week)
        if updated.get("week_number") == week_number:
            updated["status"] = status
            if deliverables is not None:
                updated["deliverables"] = [item.strip() for item in deliverables]
            found = True
        updated_weeks.append(updated)
    if not found:
        return jsonify(message="Milestone week not found."), 404

    now = datetime.now(timezone.utc)
    db.projects.update_one(
        {"_id": project["_id"]},
        {"$set": {"timeline.weeks": updated_weeks, "updated_at": now}},
    )
    project["timeline"]["weeks"] = updated_weeks
    project["updated_at"] = now
    _record_event(db, "milestone_updated", project, f"Week {week_number}: {status}")
    return jsonify(project=_json_value(project))


@project_agents_bp.post("/projects/<project_id>/checkin")
@auth_required
def submit_checkin(project_id):
    project, db = _read_project(project_id)
    if project is None:
        return jsonify(message="Project not found."), 404
    body = request.get_json(silent=True) or {}
    completed_tasks = body.get("completed_tasks", [])
    blockers = body.get("blockers", [])
    delay_days = body.get("delay_days", 0)
    student_message = str(body.get("student_message", "")).strip()
    if (
        not isinstance(completed_tasks, list)
        or not all(isinstance(item, str) for item in completed_tasks)
        or not isinstance(blockers, list)
        or not all(isinstance(item, str) for item in blockers)
        or type(delay_days) is not int
        or delay_days < 0
        or not student_message
    ):
        return jsonify(message="Provide completed tasks, blockers, a non-negative delay, and a message."), 400

    checkin_data = {
        "completed_tasks": completed_tasks,
        "blockers": blockers,
        "delay_days": delay_days,
        "student_message": student_message,
    }
    context = {
        "project": _json_value(project),
        "checkin": checkin_data,
        "student": g.auth_user.get("name", ""),
    }
    try:
        mentor_response = respond_to_checkin(context)
        revision = None
        if mentor_response["requires_plan_adjustment"]:
            plan = plan_milestones(
                {
                    "title": project["title"],
                    "problem_statement": project["problem_statement"],
                    "domain": project["domain"],
                    "target_duration_weeks": project["target_duration_weeks"],
                    "team_size": project["team_size"],
                    "student_skills": project.get("student_skills", []),
                    "previous_weeks": project.get("timeline", {}).get("weeks", []),
                    "checkin": checkin_data,
                }
            )
            if len(plan["weeks"]) != project["target_duration_weeks"]:
                raise RuntimeError(
                    "The milestone planner did not return the requested number of weeks. Please retry."
                )
            for week_number, week in enumerate(plan["weeks"], start=1):
                week["week_number"] = week_number
            previous = {
                week["week_number"]: week
                for week in project.get("timeline", {}).get("weeks", [])
                if week.get("status") == "completed"
            }
            plan["weeks"] = [
                {**week, "status": "completed"}
                if week["week_number"] in previous
                else week
                for week in plan["weeks"]
            ]
            project["timeline"] = plan
            revision = {
                "summary": mentor_response["mentor_reply"],
                "created_at": datetime.now(timezone.utc),
                "trigger": "weekly_checkin",
            }
            project.setdefault("plan_revisions", []).insert(0, revision)
    except Exception as error:
        current_app.logger.exception("Mentor check-in agent failed")
        return jsonify(message=f"{type(error).__name__}: {error}"), 502

    now = datetime.now(timezone.utc)
    checkin = {
        **checkin_data,
        "project_id": project["_id"],
        "student_name": g.auth_user.get("name", ""),
        "mentor_response": mentor_response,
        "progress_assessment": mentor_response["progress_assessment"],
        "action_items": mentor_response["action_items"],
        "created_at": now,
    }
    checkin_result = db.project_checkins.insert_one(checkin)
    checkin["_id"] = checkin_result.inserted_id
    project["progress_assessment"] = mentor_response["progress_assessment"]
    project["updated_at"] = now
    db.projects.update_one(
        {"_id": project["_id"]},
        {
            "$set": {
                "timeline": project["timeline"],
                "plan_revisions": project.get("plan_revisions", []),
                "progress_assessment": project["progress_assessment"],
                "updated_at": now,
            }
        },
    )
    _record_event(db, "checkin_submitted", project, student_message[:240])
    if revision:
        _record_event(db, "plan_revised", project, revision["summary"][:240])
    return jsonify(
        checkin=_json_value(checkin),
        project=_json_value(project),
        plan_revision=_json_value(revision) if revision else None,
    ), 201


@project_agents_bp.post("/projects/<project_id>/documents")
@auth_required
def create_document(project_id):
    project, db = _read_project(project_id)
    if project is None:
        return jsonify(message="Project not found."), 404
    body = request.get_json(silent=True) or {}
    doc_type = body.get("doc_type")
    if doc_type not in DOCUMENT_TYPES:
        return jsonify(message="Document type must be synopsis, methodology, or progress_report."), 400

    checkins = list(
        db.project_checkins.find({"project_id": project["_id"]}).sort("created_at", -1).limit(10)
    )
    try:
        document = generate_document(
            {
                "doc_type": doc_type,
                "project": _json_value(project),
                "recent_checkins": _json_value(checkins),
            }
        )
    except Exception as error:
        current_app.logger.exception("Project document agent failed")
        return jsonify(message=f"{type(error).__name__}: {error}"), 502

    now = datetime.now(timezone.utc)
    document.update(
        {
            "doc_type": doc_type,
            "project_id": project["_id"],
            "owner_id": project["owner_id"],
            "generated_at": now,
        }
    )
    result = db.project_documents.insert_one(document)
    document["_id"] = result.inserted_id
    project["updated_at"] = now
    db.projects.update_one({"_id": project["_id"]}, {"$set": {"updated_at": now}})
    _record_event(db, "document_generated", project, doc_type)
    return jsonify(document=_json_value(document)), 201


@project_agents_bp.get("/dashboard/summary")
@auth_required
def dashboard_summary():
    db = current_app.extensions["aetheris_db"]
    query = {"owner_id": g.auth_user["_id"]} if g.auth_user["role"] == "student" else {}
    projects = list(db.projects.find(query).sort("updated_at", -1))
    summaries = []
    all_risks = []
    recent_checkins = []
    for project in projects:
        latest = db.project_checkins.find_one(
            {"project_id": project["_id"]}, sort=[("created_at", -1)]
        )
        summary = _project_summary(project, latest)
        summaries.append(summary)
        for risk in project.get("risk_assessment", {}).get("risks", []):
            all_risks.append({**risk, "project_id": str(project["_id"]), "project_title": project.get("title", "")})
        recent_checkins.extend(
            list(
                db.project_checkins.find({"project_id": project["_id"]})
                .sort("created_at", -1)
                .limit(5)
            )
        )

    feasibility_scores = [
        project.get("feasibility", {}).get("feasibility_score", 0)
        for project in projects
    ]
    metrics = {
        "institution_users": db.users.count_documents({}),
        "total_projects": len(projects),
        "average_feasibility": round(sum(feasibility_scores) / len(feasibility_scores), 1)
        if feasibility_scores
        else 0,
        "delayed_projects": sum(
            project.get("progress_assessment") == "Delayed" for project in projects
        ),
        "high_risk_projects": sum(
            any(
                risk.get("severity", "").lower() == "high"
                for risk in project.get("risk_assessment", {}).get("risks", [])
            )
            for project in projects
        ),
    }
    high_risks = [
        {**risk, "project_id": project_id, "project_title": title}
        for risk in all_risks
        if risk.get("severity", "").lower() == "high"
        for project_id, title in [(risk["project_id"], risk["project_title"])]
    ]
    recent_checkins.sort(key=lambda item: item.get("created_at", datetime.min), reverse=True)
    activity_query = {} if g.auth_user["role"] != "student" else {"actor_id": g.auth_user["_id"]}
    recent_activity = list(db.audit_events.find(activity_query).sort("created_at", -1).limit(50))
    return jsonify(
        metrics=metrics,
        projects=summaries,
        recent_checkins=_json_value(recent_checkins[:20]),
        high_risks=high_risks,
        documents=_json_value(
            list(
                db.project_documents.find(
                    {"project_id": {"$in": [project["_id"] for project in projects]}}
                ).sort("generated_at", -1)
            )
        ),
        recent_activity=_json_value(recent_activity),
        domains=[
            {
                "name": domain,
                "count": sum(project.get("domain") == domain for project in projects),
            }
            for domain in sorted({project.get("domain", "Other") for project in projects})
        ],
    )
