from datetime import datetime, timezone
from functools import wraps

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint, current_app, g, jsonify, request

from services.agents.documentation_agent import generate_document
from services.agents.gemini_client import transcribe_audio
from services.agents.mentor_checkin_agent import respond_to_checkin
from services.agents.milestone_planner_agent import plan_milestones
from services.agents.pipeline_orchestrator import (
    generate_project_plan,
    preserve_completed_weeks,
)
from services.agents.usage_tracker import (
    empty_token_usage,
    record_token_usage_entries,
)


project_agents_bp = Blueprint("project_agents", __name__, url_prefix="/api/v1")
MILESTONE_STATUSES = {"pending", "in_progress", "completed", "adjusted"}
DOCUMENT_TYPES = {"synopsis", "methodology", "progress_report"}
MAX_VOICE_UPLOAD_BYTES = 4 * 1024 * 1024
VOICE_UPLOAD_LIMIT = MAX_VOICE_UPLOAD_BYTES + 64 * 1024
VOICE_MIME_TYPES = {
    "audio/mp4",
    "audio/mpeg",
    "audio/ogg",
    "audio/wav",
    "audio/webm",
    "audio/x-wav",
}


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
    except (InvalidId, TypeError, ValueError):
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


def _normalized_token_usage(raw_usage):
    base = empty_token_usage()
    if isinstance(raw_usage, dict):
        for key in base:
            if key in raw_usage and raw_usage[key] is not None:
                base[key] = raw_usage[key]
    return _json_value(base)


def _student_public_profile(owner):
    if not owner:
        return None
    profile = owner.get("profile") or {}
    visibility = profile.get("resume_visibility") or "faculty_only"
    raw_resume_url = (profile.get("resume_url") or "").strip()
    resume_visible = visibility in {"public", "faculty_only"}
    resume_url = raw_resume_url if (resume_visible and raw_resume_url) else None
    role_number = owner.get("role_number")
    created_at = owner.get("created_at")
    return {
        "id": str(owner["_id"]),
        "name": owner.get("name", ""),
        "email": owner.get("email", ""),
        "role_number": role_number,
        "usn": role_number,
        "college_name": profile.get("college_name", ""),
        "department": profile.get("department", ""),
        "program": profile.get("program", ""),
        "semester": profile.get("semester") or profile.get("academic_year") or "",
        "academic_year": profile.get("academic_year", ""),
        "specialization": profile.get("specialization", ""),
        "address": profile.get("address", ""),
        "city": profile.get("city", ""),
        "state": profile.get("state", ""),
        "country": profile.get("country", ""),
        "phone": profile.get("phone", ""),
        "bio": profile.get("bio", ""),
        "avatar_accent": profile.get("avatar_accent", "cyan"),
        "skills": profile.get("skills") or [],
        "interests": profile.get("interests") or [],
        "linkedin_url": profile.get("linkedin_url", ""),
        "github_url": profile.get("github_url", ""),
        "portfolio_url": profile.get("portfolio_url", ""),
        "resume_visibility": visibility,
        "resume_url": resume_url,
        "has_resume": bool(raw_resume_url),
        "created_at": _json_value(created_at),
    }


def _load_owner_map(db, projects):
    owner_ids = list({
        project["owner_id"]
        for project in projects
        if project.get("owner_id") is not None
    })
    if not owner_ids:
        return {}
    owners = db.users.find({"_id": {"$in": owner_ids}})
    return {owner["_id"]: owner for owner in owners}


def _load_latest_checkins(db, project_ids):
    """Fetch the latest check-in per project in a single batched query."""
    if not project_ids:
        return {}
    latest_by_project = {}
    cursor = db.project_checkins.find(
        {"project_id": {"$in": project_ids}}
    ).sort("created_at", -1)
    for checkin in cursor:
        pid = checkin.get("project_id")
        if pid not in latest_by_project:
            latest_by_project[pid] = checkin
    return latest_by_project


def _load_checkins_snapshot(db, project_ids, recent_limit=20):
    """Fetch latest check-in per project and global recent check-ins in 1 query."""
    if not project_ids:
        return {}, []
    latest_by_project = {}
    recent_checkins = []
    cursor = db.project_checkins.find(
        {"project_id": {"$in": project_ids}}
    ).sort("created_at", -1)
    for checkin in cursor:
        pid = checkin.get("project_id")
        if pid not in latest_by_project:
            latest_by_project[pid] = checkin
        if len(recent_checkins) < recent_limit:
            recent_checkins.append(checkin)
        elif len(latest_by_project) == len(project_ids):
            break
    return latest_by_project, recent_checkins


def _is_oversight_role():
    return g.auth_user["role"] in {"faculty", "administrator"}


def _project_summary(project, latest_checkin=None, owner_profile=None):
    weeks = project.get("timeline", {}).get("weeks", [])
    completed = sum(week.get("status") == "completed" for week in weeks)
    progress = round(completed / len(weeks) * 100) if weeks else 0
    feasibility = project.get("feasibility", {})
    risks = project.get("risk_assessment", {}).get("risks", [])
    high_risk_count = sum(
        (risk.get("severity") or "").lower() == "high" for risk in risks
    )
    summary = {
        "id": str(project["_id"]),
        "title": project.get("title", ""),
        "domain": project.get("domain", ""),
        "student_name": project.get("student_name", ""),
        "owner_id": _json_value(project.get("owner_id")),
        "target_duration_weeks": project.get("target_duration_weeks", 0),
        "team_size": project.get("team_size", 0),
        "feasibility_score": feasibility.get("feasibility_score", 0),
        "summary_verdict": feasibility.get("summary_verdict", ""),
        "progress_assessment": project.get("progress_assessment", "On Track"),
        "progress": progress,
        "timeline": {"weeks": weeks},
        "risk_assessment": project.get("risk_assessment", {"risks": []}),
        "risk_count": len(risks),
        "high_risk_count": high_risk_count,
        "token_usage": _normalized_token_usage(project.get("token_usage")),
        "latest_checkin": _json_value(latest_checkin) if latest_checkin else None,
        "created_at": _json_value(project.get("created_at")),
        "updated_at": _json_value(project.get("updated_at")),
    }
    if owner_profile is not None:
        summary["student"] = owner_profile
    return summary


def _read_project(project_id):
    db = current_app.extensions["aetheris_db"]
    access_filter = _project_access_filter(project_id)
    if access_filter is None:
        return None, None
    return db.projects.find_one(access_filter), db


@project_agents_bp.post("/voice/transcribe")
@auth_required
def transcribe_voice_message():
    request.max_content_length = VOICE_UPLOAD_LIMIT
    audio_file = request.files.get("audio")
    if audio_file is None:
        return jsonify(message="Attach an audio recording to transcribe."), 400
    if audio_file.mimetype not in VOICE_MIME_TYPES:
        return jsonify(message="Use a supported audio recording format."), 415

    audio_bytes = audio_file.stream.read(MAX_VOICE_UPLOAD_BYTES + 1)
    if not audio_bytes:
        return jsonify(message="The audio recording is empty."), 400
    if len(audio_bytes) > MAX_VOICE_UPLOAD_BYTES:
        return jsonify(message="Audio recordings must be 4 MB or smaller."), 413

    project = None
    db = None
    project_id = request.form.get("project_id")
    if project_id:
        project, db = _read_project(project_id)
        if project is None:
            return jsonify(message="Project not found."), 404

    try:
        transcript = transcribe_audio(audio_bytes, audio_file.mimetype)
    except RuntimeError as error:
        current_app.logger.exception("Voice transcription agent failed")
        return jsonify(message=str(error)), 502

    response = {"transcript": str(transcript)}
    if project is not None:
        usage_entry = getattr(transcript, "usage_entry", None)
        response["token_usage"] = (
            record_token_usage_entries(db, project["_id"], [usage_entry])
            if usage_entry
            else project.get("token_usage") or empty_token_usage()
        )
    return jsonify(_json_value(response))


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
    duration = body.get("target_duration_weeks")
    team_size = body.get("team_size")
    skills = body.get("student_skills", [])
    if (
        not title
        or not problem_statement
        or not domain
        or type(duration) is not int
        or not 1 <= duration <= 52
        or type(team_size) is not int
        or not 1 <= team_size <= 20
        or not isinstance(skills, list)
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
    except RuntimeError as error:
        current_app.logger.exception("Project planning agent failed")
        return jsonify(message=str(error)), 502

    now = datetime.now(timezone.utc)
    project = {
        **payload,
        **plan,
        "token_usage": empty_token_usage(),
        "owner_id": g.auth_user["_id"],
        "student_name": g.auth_user.get("name", ""),
        "plan_revisions": [],
        "progress_assessment": "On Track",
        "created_at": now,
        "updated_at": now,
    }
    result = current_app.extensions["aetheris_db"].projects.insert_one(project)
    project["_id"] = result.inserted_id
    db = current_app.extensions["aetheris_db"]
    project["token_usage"] = record_token_usage_entries(
        db, project["_id"], getattr(plan, "usage_entries", [])
    )
    _record_event(db, "project_created", project)
    return jsonify(project=_json_value(project)), 201


@project_agents_bp.get("/projects")
@auth_required
def list_projects():
    db = current_app.extensions["aetheris_db"]
    oversight = _is_oversight_role()
    query = {} if oversight else {"owner_id": g.auth_user["_id"]}
    projects = list(db.projects.find(query).sort("updated_at", -1))
    project_ids = [project["_id"] for project in projects]
    owner_map = _load_owner_map(db, projects) if oversight else {}
    latest_checkins = _load_latest_checkins(db, project_ids)
    summaries = []
    for project in projects:
        latest = latest_checkins.get(project["_id"])
        owner_profile = (
            _student_public_profile(owner_map.get(project.get("owner_id")))
            if oversight
            else None
        )
        summaries.append(_project_summary(project, latest, owner_profile))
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
        project=_json_value(
            {
                **project,
                "token_usage": project.get("token_usage") or empty_token_usage(),
            }
        ),
        checkins=_json_value(checkins),
        documents=_json_value(documents),
    )


@project_agents_bp.delete("/projects/<project_id>")
@auth_required
def delete_project(project_id):
    try:
        object_id = ObjectId(project_id)
    except (InvalidId, TypeError, ValueError):
        return jsonify(message="Project not found."), 404

    db = current_app.extensions["aetheris_db"]
    project = db.projects.find_one({"_id": object_id})
    if project is None:
        return jsonify(message="Project not found."), 404

    is_administrator = g.auth_user["role"] == "administrator"
    is_owner = (
        g.auth_user["role"] == "student"
        and project.get("owner_id") == g.auth_user["_id"]
    )
    if not is_administrator and not is_owner:
        return jsonify(message="You do not have permission to delete this project."), 403

    db.project_checkins.delete_many({"project_id": object_id})
    db.project_documents.delete_many({"project_id": object_id})
    db.token_usage_logs.delete_many({"project_id": object_id})
    result = db.projects.delete_one({"_id": object_id})
    if result.deleted_count == 0:
        return jsonify(message="Project not found."), 404

    _record_event(db, "project_deleted", project, "Project and associated data deleted.")
    return jsonify(
        message="Project deleted.",
        deleted_project_id=project_id,
    )


@project_agents_bp.get("/projects/<project_id>/token-usage")
@auth_required
def project_token_usage(project_id):
    project, db = _read_project(project_id)
    if project is None:
        return jsonify(message="Project not found."), 404

    per_agent = list(
        db.token_usage_logs.aggregate(
            [
                {"$match": {"project_id": project["_id"]}},
                {
                    "$group": {
                        "_id": "$agent_name",
                        "prompt_tokens": {"$sum": "$prompt_tokens"},
                        "output_tokens": {"$sum": "$output_tokens"},
                        "total_tokens": {"$sum": "$total_tokens"},
                        "calls_count": {"$sum": 1},
                    }
                },
                {"$sort": {"total_tokens": -1, "_id": 1}},
                {
                    "$project": {
                        "_id": 0,
                        "agent_name": "$_id",
                        "prompt_tokens": 1,
                        "output_tokens": 1,
                        "total_tokens": 1,
                        "calls_count": 1,
                    }
                },
            ]
        )
    )
    return jsonify(
        token_usage=_json_value(
            project.get("token_usage") or empty_token_usage()
        ),
        per_agent=_json_value(per_agent),
    )


@project_agents_bp.patch("/projects/<project_id>/milestones/<int:week_number>")
@auth_required
def update_milestone(project_id, week_number):
    project, db = _read_project(project_id)
    if project is None:
        return jsonify(message="Project not found."), 404
    body = request.get_json(silent=True) or {}
    status = body.get("status")
    if not isinstance(status, str) or status not in MILESTONE_STATUSES:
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

    timeline = project.get("timeline", {})
    timeline["weeks"] = updated_weeks
    revisions = project.get("plan_revisions", [])
    revision = None
    if status == "adjusted":
        try:
            plan = plan_milestones(
                {
                    "title": project["title"],
                    "problem_statement": project["problem_statement"],
                    "domain": project["domain"],
                    "target_duration_weeks": project["target_duration_weeks"],
                    "team_size": project["team_size"],
                    "student_skills": project.get("student_skills", []),
                    "previous_weeks": updated_weeks,
                    "adjusted_week": week_number,
                }
            )
            timeline = preserve_completed_weeks(
                plan, updated_weeks, project["target_duration_weeks"]
            )
        except RuntimeError as error:
            current_app.logger.exception("Milestone replanning agent failed")
            return jsonify(message=str(error)), 502

        revision = {
            "summary": f"Week {week_number} was adjusted and the remaining plan was regenerated.",
            "created_at": datetime.now(timezone.utc),
            "trigger": "milestone_adjustment",
        }
        revisions = [*revisions, revision]

    now = datetime.now(timezone.utc)
    db.projects.update_one(
        {"_id": project["_id"]},
        {
            "$set": {
                "timeline": timeline,
                "plan_revisions": revisions,
                "updated_at": now,
            }
        },
    )
    project["timeline"] = timeline
    project["plan_revisions"] = revisions
    project["updated_at"] = now
    _record_event(db, "milestone_updated", project, f"Week {week_number}: {status}")
    if revision:
        _record_event(db, "plan_revised", project, revision["summary"])
    project["token_usage"] = record_token_usage_entries(
        db, project["_id"], getattr(plan, "usage_entries", []) if revision else []
    )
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
        usage_entries = list(
            getattr(mentor_response, "usage_entries", [])
        )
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
            plan = preserve_completed_weeks(
                plan,
                project.get("timeline", {}).get("weeks", []),
                project["target_duration_weeks"],
            )
            usage_entries.extend(getattr(plan, "usage_entries", []))
            project["timeline"] = plan
            revision = {
                "summary": mentor_response["mentor_reply"],
                "created_at": datetime.now(timezone.utc),
                "trigger": "weekly_checkin",
            }
            project.setdefault("plan_revisions", []).append(revision)
    except RuntimeError as error:
        current_app.logger.exception("Mentor check-in agent failed")
        return jsonify(message=str(error)), 502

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
    project["token_usage"] = record_token_usage_entries(
        db, project["_id"], usage_entries
    )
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
    except RuntimeError as error:
        current_app.logger.exception("Project document agent failed")
        return jsonify(message=str(error)), 502
    usage_entries = getattr(document, "usage_entries", [])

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
    token_usage = record_token_usage_entries(db, project["_id"], usage_entries)
    _record_event(db, "document_generated", project, doc_type)
    return jsonify(
        document=_json_value(document),
        token_usage=_json_value(token_usage),
    ), 201


@project_agents_bp.get("/faculty/students/<student_id>")
@auth_required
def faculty_student_details(student_id):
    if not _is_oversight_role():
        return jsonify(message="Faculty or administrator access is required."), 403
    try:
        object_id = ObjectId(student_id)
    except (InvalidId, TypeError, ValueError):
        return jsonify(message="Student not found."), 404

    db = current_app.extensions["aetheris_db"]
    student = db.users.find_one({"_id": object_id, "role": "student"})
    if student is None:
        return jsonify(message="Student not found."), 404

    student_projects = list(
        db.projects.find({"owner_id": student["_id"]}).sort("updated_at", -1)
    )
    latest_checkins = _load_latest_checkins(
        db, [project["_id"] for project in student_projects]
    )
    owner_profile = _student_public_profile(student)
    project_summaries = []
    total_prompt = 0
    total_output = 0
    total_tokens = 0
    total_calls = 0
    feasibility_scores = []

    for project in student_projects:
        latest = latest_checkins.get(project["_id"])
        summary = _project_summary(project, latest, owner_profile)
        usage = summary["token_usage"]
        total_prompt += usage.get("prompt_tokens", 0) or 0
        total_output += usage.get("output_tokens", 0) or 0
        total_tokens += usage.get("total_tokens", 0) or 0
        total_calls += usage.get("calls_count", 0) or 0
        feasibility_scores.append(summary.get("feasibility_score", 0) or 0)
        project_summaries.append(summary)

    return jsonify(
        student=owner_profile,
        projects=project_summaries,
        token_totals={
            "prompt_tokens": total_prompt,
            "output_tokens": total_output,
            "total_tokens": total_tokens,
            "calls_count": total_calls,
            "project_count": len(project_summaries),
            "average_feasibility": round(sum(feasibility_scores) / len(feasibility_scores), 1)
            if feasibility_scores
            else 0,
        },
    )


@project_agents_bp.get("/dashboard/summary")
@auth_required
def dashboard_summary():
    db = current_app.extensions["aetheris_db"]
    oversight = _is_oversight_role()
    query = {} if oversight else {"owner_id": g.auth_user["_id"]}
    projects = list(db.projects.find(query).sort("updated_at", -1))
    project_ids = [project["_id"] for project in projects]
    owner_map = _load_owner_map(db, projects) if oversight else {}
    latest_checkins, recent_checkins = _load_checkins_snapshot(
        db, project_ids, recent_limit=20
    )
    summaries = []
    all_risks = []
    projects_by_owner = {}
    for project in projects:
        latest = latest_checkins.get(project["_id"])
        owner_profile = (
            _student_public_profile(owner_map.get(project.get("owner_id")))
            if oversight
            else None
        )
        summary = _project_summary(project, latest, owner_profile)
        summaries.append(summary)
        if oversight and project.get("owner_id") is not None:
            owner_key = str(project["owner_id"])
            projects_by_owner.setdefault(owner_key, []).append(summary)
        for risk in project.get("risk_assessment", {}).get("risks", []):
            all_risks.append({**risk, "project_id": str(project["_id"]), "project_title": project.get("title", "")})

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
        "total_tokens_used": sum(
            (project.get("token_usage") or {}).get("total_tokens", 0)
            for project in projects
        ),
    }
    high_risks = [
        {**risk, "project_id": project_id, "project_title": title}
        for risk in all_risks
        if risk.get("severity", "").lower() == "high"
        for project_id, title in [(risk["project_id"], risk["project_title"])]
    ]
    recent_checkins.sort(
        key=lambda item: item.get("created_at") or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    activity_query = {} if oversight else {"actor_id": g.auth_user["_id"]}
    recent_activity = list(db.audit_events.find(activity_query).sort("created_at", -1).limit(50))

    documents = (
        list(
            db.project_documents.find(
                {"project_id": {"$in": project_ids}}
            ).sort("generated_at", -1)
        )
        if project_ids
        else []
    )
    payload = {
        "metrics": metrics,
        "projects": summaries,
        "recent_checkins": _json_value(recent_checkins[:20]),
        "high_risks": high_risks,
        "documents": _json_value(documents),
        "recent_activity": _json_value(recent_activity),
        "domains": [
            {
                "name": domain,
                "count": sum(project.get("domain") == domain for project in projects),
            }
            for domain in sorted({project.get("domain", "Other") for project in projects})
        ],
    }

    if oversight:
        students_docs = list(db.users.find({"role": "student", "status": "active"}))
        seen_student_ids = {str(doc["_id"]) for doc in students_docs}
        for owner_id, owner_doc in owner_map.items():
            if owner_doc.get("role") == "student" and str(owner_id) not in seen_student_ids:
                students_docs.append(owner_doc)

        students_summary = []
        for student_doc in students_docs:
            student_key = str(student_doc["_id"])
            student_projects = projects_by_owner.get(student_key, [])
            student_profile = _student_public_profile(student_doc)
            total_prompt = sum(
                (item.get("token_usage") or {}).get("prompt_tokens", 0) or 0
                for item in student_projects
            )
            total_output = sum(
                (item.get("token_usage") or {}).get("output_tokens", 0) or 0
                for item in student_projects
            )
            total_tokens = sum(
                (item.get("token_usage") or {}).get("total_tokens", 0) or 0
                for item in student_projects
            )
            total_calls = sum(
                (item.get("token_usage") or {}).get("calls_count", 0) or 0
                for item in student_projects
            )
            s_scores = [item.get("feasibility_score", 0) or 0 for item in student_projects]
            students_summary.append(
                {
                    "id": student_key,
                    "name": student_profile["name"],
                    "email": student_profile["email"],
                    "usn": student_profile["usn"],
                    "role_number": student_profile["role_number"],
                    "profile": student_profile,
                    "project_count": len(student_projects),
                    "total_tokens_used": total_tokens,
                    "prompt_tokens": total_prompt,
                    "output_tokens": total_output,
                    "calls_count": total_calls,
                    "average_feasibility": round(sum(s_scores) / len(s_scores), 1)
                    if s_scores
                    else 0,
                    "delayed_projects": sum(
                        item.get("progress_assessment") == "Delayed"
                        for item in student_projects
                    ),
                    "high_risk_projects": sum(
                        (item.get("high_risk_count") or 0) > 0
                        for item in student_projects
                    ),
                    "projects": [
                        {
                            "id": item["id"],
                            "title": item["title"],
                            "domain": item["domain"],
                            "progress": item["progress"],
                            "progress_assessment": item["progress_assessment"],
                            "feasibility_score": item["feasibility_score"],
                            "risk_count": item["risk_count"],
                            "high_risk_count": item["high_risk_count"],
                            "latest_checkin": item["latest_checkin"],
                            "token_usage": item["token_usage"],
                            "updated_at": item["updated_at"],
                        }
                        for item in student_projects
                    ],
                }
            )
        students_summary.sort(
            key=lambda item: (-item["total_tokens_used"], (item["name"] or "").lower())
        )
        payload["students"] = students_summary

    return jsonify(payload)