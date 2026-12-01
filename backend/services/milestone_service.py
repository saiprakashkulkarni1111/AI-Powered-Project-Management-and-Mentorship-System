"""Business logic and MongoDB operations for Milestone & Timeline Planning Agent."""

from datetime import date, datetime, timedelta, timezone
from typing import Any

from bson import ObjectId

from db.mongo import id_match_candidates, parse_object_id, serialize_doc, serialize_docs

MILESTONE_STATUSES = ("Not Started", "In Progress", "Completed", "Delayed")
TASK_STATUSES = ("Pending", "In Progress", "Completed", "Delayed")
VALID_PRIORITIES = ("Low", "Medium", "High", "Critical", "P0", "P1", "P2")


class ServiceError(Exception):
    """Base domain error with HTTP status code."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ValidationError(ServiceError):
    def __init__(self, message: str):
        super().__init__(message, 400)


class AuthError(ServiceError):
    def __init__(self, message: str = "Authentication required."):
        super().__init__(message, 401)


class ForbiddenError(ServiceError):
    def __init__(self, message: str = "You do not have access to this project."):
        super().__init__(message, 403)


class NotFoundError(ServiceError):
    def __init__(self, message: str = "Resource not found."):
        super().__init__(message, 404)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def today_utc(reference_date: date | None = None) -> date:
    if reference_date is not None:
        return reference_date
    return datetime.now(timezone.utc).date()


def parse_date_value(value: Any, field_name: str) -> date:
    """Parse YYYY-MM-DD, ISO datetime string, date, or datetime into a date."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} is required in YYYY-MM-DD format.")
    text = value.strip()
    try:
        return date.fromisoformat(text[:10])
    except ValueError as exc:
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
        except ValueError:
            raise ValidationError(f"Invalid date format for {field_name}. Expected YYYY-MM-DD.") from exc


def format_date(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str) and value.strip():
        return value.strip()[:10]
    return None


def _normalize_id_key(value: Any) -> str:
    return str(value) if value is not None else ""


def get_authenticated_user(
    db,
    session_user_id: Any,
    session_email: str | None = None,
) -> dict[str, Any]:
    """Resolve authenticated user from shared MongoDB `users` collection.

    Supports canonical MongoDB ObjectId strings as well as legacy integer/string
    user identifiers (`id`, `legacy_id`, `mysql_id`) or session email during
    coordinated cross-module migration.
    """
    if not session_user_id and not session_email:
        raise AuthError("Please log in first.")

    or_clauses: list[dict[str, Any]] = []
    if session_user_id is not None and str(session_user_id).strip():
        candidates = id_match_candidates(session_user_id)
        if candidates:
            or_clauses.extend(
                [
                    {"_id": {"$in": candidates}},
                    {"id": {"$in": candidates}},
                    {"legacy_id": {"$in": candidates}},
                    {"mysql_id": {"$in": candidates}},
                ]
            )
    if session_email and isinstance(session_email, str) and session_email.strip():
        or_clauses.append({"email": session_email.strip().lower()})

    if not or_clauses:
        raise AuthError("Please log in first.")

    user = db["users"].find_one({"$or": or_clauses})
    if not user:
        raise AuthError("Authenticated user account was not found in MongoDB users.")

    legacy_id = user.get("legacy_id")
    if legacy_id is None:
        legacy_id = user.get("mysql_id")
    if legacy_id is None and user.get("id") != str(user["_id"]):
        legacy_id = user.get("id")

    user_role = (user.get("role") or "student").lower()
    if user_role not in ("student", "mentor", "admin"):
        raise ForbiddenError("Your account role does not have access to this workspace.")

    return {
        "raw_id": user["_id"],
        "id": str(user["_id"]),
        "legacy_id": legacy_id,
        "name": user.get("name", "Team Member"),
        "email": user.get("email", ""),
        "role": user_role,
    }


def _collect_project_member_ids(db, project_doc: dict[str, Any]) -> list[Any]:
    """Collect distinct user IDs linked to a project directly or via its team."""
    collected: list[Any] = []
    seen_keys: set[str] = set()

    def add_id(raw_id: Any) -> None:
        if raw_id is None:
            return
        if isinstance(raw_id, dict):
            raw_id = raw_id.get("user_id") or raw_id.get("id") or raw_id.get("_id")
        if raw_id is None:
            return
        key = str(raw_id)
        if key and key not in seen_keys:
            seen_keys.add(key)
            collected.extend(id_match_candidates(raw_id))

    for field in ("owner_id", "lead_id", "mentor_id", "created_by"):
        add_id(project_doc.get(field))

    for field in ("member_ids", "members", "team_member_ids"):
        items = project_doc.get(field) or []
        if isinstance(items, list):
            for item in items:
                add_id(item)

    team_ids = []
    if project_doc.get("team_id") is not None:
        team_ids.extend(id_match_candidates(project_doc["team_id"]))

    team_query_clauses = []
    if team_ids:
        team_query_clauses.append({"_id": {"$in": team_ids}})
    project_id_candidates = id_match_candidates(project_doc["_id"])
    if project_id_candidates:
        team_query_clauses.append({"project_id": {"$in": project_id_candidates}})

    if team_query_clauses:
        for team_doc in db["teams"].find({"$or": team_query_clauses}):
            for field in ("lead_id", "mentor_id", "owner_id"):
                add_id(team_doc.get(field))
            for item in team_doc.get("member_ids") or team_doc.get("members") or []:
                add_id(item)

    return collected


def _normalize_str_list(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    if isinstance(raw, str):
        return [s.strip("- •\t ") for s in raw.replace("\n", ",").split(",") if s.strip("- •\t ")]
    return []


def _resolve_project_members(db, project_doc: dict[str, Any]) -> list[dict[str, Any]]:
    """Load real team member profiles from shared `users`, enriched with `project.team_profiles`."""
    candidate_ids = _collect_project_member_ids(db, project_doc)
    profile_map: dict[str, dict[str, Any]] = {}
    ordered_profiles: list[dict[str, Any]] = []
    for prof in project_doc.get("team_profiles") or []:
        if not isinstance(prof, dict):
            continue
        pid = str(prof.get("id") or prof.get("user_id") or "").strip()
        if pid:
            profile_map[pid] = prof
        ordered_profiles.append(prof)

    members: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    if candidate_ids:
        users_cursor = db["users"].find(
            {
                "$or": [
                    {"_id": {"$in": candidate_ids}},
                    {"id": {"$in": candidate_ids}},
                    {"legacy_id": {"$in": candidate_ids}},
                    {"mysql_id": {"$in": candidate_ids}},
                ]
            },
            {"password_hash": 0},
        )
        for user in users_cursor:
            uid = str(user["_id"])
            if uid in seen_ids:
                continue
            seen_ids.add(uid)
            override = profile_map.get(uid, {})
            user_skills = [
                str(s.get("name")).strip()
                for s in (user.get("technical_skills") or [])
                if isinstance(s, dict) and s.get("name")
            ]
            override_skills = _normalize_str_list(override.get("skills"))
            members.append(
                {
                    "id": uid,
                    "name": (override.get("name") or user.get("name") or "Unnamed Member").strip(),
                    "email": user.get("email", ""),
                    "role": (override.get("role") or user.get("role") or "student").strip(),
                    "skills": override_skills or user_skills,
                    "responsibility": (override.get("responsibility") or "").strip(),
                    "is_account_user": True,
                }
            )

    # Append project-scoped team entries that are not linked to separate `users` docs
    for idx, prof in enumerate(ordered_profiles):
        pid = str(prof.get("id") or "").strip()
        if not pid or pid in seen_ids:
            continue
        name = (prof.get("name") or "").strip()
        if not name:
            continue
        seen_ids.add(pid)
        members.append(
            {
                "id": pid,
                "name": name,
                "email": (prof.get("email") or "").strip(),
                "role": (prof.get("role") or "team member").strip(),
                "skills": _normalize_str_list(prof.get("skills")),
                "responsibility": (prof.get("responsibility") or "").strip(),
                "is_account_user": False,
            }
        )

    members.sort(key=lambda m: m["name"].lower())
    return members


def _user_can_access_project(db, project_doc: dict[str, Any], user_doc: dict[str, Any]) -> bool:
    if user_doc["role"] == "admin":
        return True
    user_candidates = set(str(c) for c in id_match_candidates(user_doc["raw_id"]))
    if user_doc.get("legacy_id") is not None:
        user_candidates.update(str(c) for c in id_match_candidates(user_doc["legacy_id"]))
    member_candidates = set(str(c) for c in _collect_project_member_ids(db, project_doc))
    return bool(user_candidates.intersection(member_candidates))


def list_accessible_projects(db, user_doc: dict[str, Any], reference_date: date | None = None) -> list[dict[str, Any]]:
    """Return projects from MongoDB `projects` collection accessible to the authenticated user."""
    all_projects = list(db["projects"].find({}).sort("created_at", -1))
    accessible = []
    for proj in all_projects:
        if not _user_can_access_project(db, proj, user_doc):
            continue
        members = _resolve_project_members(db, proj)
        progress = compute_progress_snapshot(db, proj["_id"], reference_date=reference_date)
        serialized = serialize_doc(proj)
        serialized["start_date"] = format_date(proj.get("start_date"))
        serialized["deadline"] = format_date(proj.get("deadline"))
        serialized["members"] = members
        serialized["progress"] = progress
        accessible.append(serialized)
    return accessible


def get_project_context(db, project_id: str, user_doc: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Validate project existence and user access; return project doc, members list, and member map."""
    candidates = id_match_candidates(project_id)
    project_doc = db["projects"].find_one(
        {"$or": [{"_id": {"$in": candidates}}, {"id": {"$in": candidates}}, {"code": project_id}]}
    )
    if not project_doc:
        raise NotFoundError("Project not found.")
    if not _user_can_access_project(db, project_doc, user_doc):
        raise ForbiddenError("You are not authorized to access this project.")

    members = _resolve_project_members(db, project_doc)
    member_map = {m["id"]: m for m in members}
    return project_doc, members, member_map


def update_project_schedule_window(
    db,
    project_doc: dict[str, Any],
    start_date_val: Any,
    deadline_val: Any,
) -> dict[str, Any]:
    """Set or update start_date and deadline on an existing project document."""
    start_d = parse_date_value(start_date_val, "start_date")
    end_d = parse_date_value(deadline_val, "deadline")
    if start_d >= end_d:
        raise ValidationError("Project deadline must be after the start date.")

    total_weeks = max(1, min(52, ((end_d - start_d).days + 6) // 7))
    db["projects"].update_one(
        {"_id": project_doc["_id"]},
        {
            "$set": {
                "start_date": start_d.isoformat(),
                "deadline": end_d.isoformat(),
                "duration_weeks": total_weeks,
                "total_weeks": total_weeks,
                "updated_at": utc_now(),
            }
        },
    )
    updated = db["projects"].find_one({"_id": project_doc["_id"]})
    res = serialize_doc(updated)
    res["start_date"] = format_date(updated.get("start_date"))
    res["deadline"] = format_date(updated.get("deadline"))
    return res


def _extract_project_details_fields(
    payload: dict[str, Any],
    existing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    title = (payload.get("title") if "title" in payload else (existing or {}).get("title") or "").strip()
    description = (
        payload.get("description") if "description" in payload else (existing or {}).get("description") or ""
    ).strip()
    expected_outcome = (
        payload.get("expected_outcome")
        if "expected_outcome" in payload
        else (existing or {}).get("expected_outcome") or ""
    ).strip()

    if not title:
        raise ValidationError("Project title is required.")
    if not description:
        raise ValidationError("Project description is required.")

    raw_objectives = (
        payload.get("objectives") if "objectives" in payload else (existing or {}).get("objectives") or []
    )
    if isinstance(raw_objectives, list):
        objectives = [str(o).strip() for o in raw_objectives if str(o).strip()]
    else:
        objectives = [line.strip("- •\t ") for line in str(raw_objectives).splitlines() if line.strip()]

    raw_stack = (
        payload.get("technology_stack")
        if "technology_stack" in payload
        else payload.get("preferred_stack")
        if "preferred_stack" in payload
        else (existing or {}).get("technology_stack") or []
    )
    technology_stack = _normalize_str_list(raw_stack)

    raw_start = payload.get("start_date") or (existing or {}).get("start_date") or today_utc().isoformat()
    start_d = parse_date_value(raw_start, "start_date")

    raw_deadline = payload.get("deadline")
    raw_weeks = payload.get("total_weeks") if "total_weeks" in payload else payload.get("duration_weeks")

    if raw_deadline:
        deadline_d = parse_date_value(raw_deadline, "deadline")
        if deadline_d <= start_d:
            raise ValidationError("Final project deadline must be after the start date.")
        total_weeks = max(1, min(52, ((deadline_d - start_d).days + 6) // 7))
        if raw_weeks not in (None, ""):
            try:
                explicit_weeks = int(raw_weeks)
                if 1 <= explicit_weeks <= 52:
                    total_weeks = explicit_weeks
            except (TypeError, ValueError):
                pass
    elif raw_weeks not in (None, ""):
        try:
            total_weeks = int(raw_weeks)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Total available weeks must be an integer between 1 and 52.") from exc
        if total_weeks < 1 or total_weeks > 52:
            raise ValidationError("Total available weeks must be between 1 and 52.")
        deadline_d = start_d + timedelta(days=(total_weeks * 7) - 1)
    elif existing and existing.get("deadline"):
        deadline_d = parse_date_value(existing["deadline"], "deadline")
        total_weeks = int(existing.get("total_weeks") or existing.get("duration_weeks") or max(1, ((deadline_d - start_d).days + 6) // 7))
    else:
        total_weeks = 6
        deadline_d = start_d + timedelta(days=(total_weeks * 7) - 1)

    return {
        "title": title,
        "description": description,
        "objectives": objectives,
        "expected_outcome": expected_outcome,
        "technology_stack": technology_stack,
        "start_date": start_d.isoformat(),
        "deadline": deadline_d.isoformat(),
        "duration_weeks": total_weeks,
        "total_weeks": total_weeks,
        "updated_at": utc_now(),
    }


def _sanitize_team_profiles(
    raw_profiles: Any,
    fallback_owner: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    profiles: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    if isinstance(raw_profiles, list):
        for idx, item in enumerate(raw_profiles):
            if not isinstance(item, dict):
                continue
            name = (item.get("name") or "").strip()
            if not name:
                continue
            pid = str(item.get("id") or f"member-{idx + 1}-{ObjectId().binary.hex()[:4]}").strip()
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            profiles.append(
                {
                    "id": pid,
                    "name": name,
                    "email": (item.get("email") or "").strip(),
                    "role": (item.get("role") or "team member").strip(),
                    "skills": _normalize_str_list(item.get("skills")),
                    "responsibility": (item.get("responsibility") or "").strip(),
                }
            )
    if not profiles and fallback_owner is not None:
        profiles.append(
            {
                "id": fallback_owner["id"],
                "name": fallback_owner["name"],
                "email": fallback_owner.get("email", ""),
                "role": fallback_owner.get("role", "student"),
                "skills": [],
                "responsibility": "Project Lead & Developer",
            }
        )
    return profiles


def create_project_for_user(db, user_doc: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Create a project record in shared MongoDB `projects` linked to the authenticated user."""
    fields = _extract_project_details_fields(payload)
    team_profiles = _sanitize_team_profiles(payload.get("team_members") or payload.get("team_profiles"), fallback_owner=user_doc)
    now = utc_now()
    doc = {
        **fields,
        "code": f"PROJ-{ObjectId().binary.hex()[:6].upper()}",
        "department": payload.get("department") or "Academic Project",
        "owner_id": user_doc["raw_id"],
        "member_ids": [user_doc["raw_id"]],
        "team_profiles": team_profiles,
        "status": "active",
        "created_at": now,
    }
    res = db["projects"].insert_one(doc)
    saved = db["projects"].find_one({"_id": res.inserted_id})
    out = serialize_doc(saved)
    out["members"] = _resolve_project_members(db, saved)
    return out


def update_project_details(db, project_doc: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Update project details fields on an existing MongoDB project."""
    fields = _extract_project_details_fields(payload, existing=project_doc)
    db["projects"].update_one({"_id": project_doc["_id"]}, {"$set": fields})
    updated = db["projects"].find_one({"_id": project_doc["_id"]})
    out = serialize_doc(updated)
    out["start_date"] = format_date(updated.get("start_date"))
    out["deadline"] = format_date(updated.get("deadline"))
    out["members"] = _resolve_project_members(db, updated)
    return out


def update_project_team(
    db,
    project_doc: dict[str, Any],
    user_doc: dict[str, Any],
    payload: dict[str, Any],
) -> list[dict[str, Any]]:
    """Save team member names, skills, and responsibilities (1-member solo or multi-member)."""
    raw_members = payload.get("team_members") if "team_members" in payload else payload.get("members")
    if not isinstance(raw_members, list) or len(raw_members) == 0:
        raise ValidationError("At least one team member (solo or multi-member) is required.")

    profiles = _sanitize_team_profiles(raw_members)
    if not profiles:
        raise ValidationError("Each team member must have a valid name.")

    db["projects"].update_one(
        {"_id": project_doc["_id"]},
        {"$set": {"team_profiles": profiles, "updated_at": utc_now()}},
    )
    updated = db["projects"].find_one({"_id": project_doc["_id"]})
    return _resolve_project_members(db, updated)


def _upsert_alert(
    db,
    project_oid: Any,
    entity_type: str,
    entity_oid: Any,
    severity: str,
    message: str,
    due_date_str: str,
    title: str,
) -> None:
    now = utc_now()
    db["deadline_alerts"].update_one(
        {
            "project_id": project_oid,
            "entity_type": entity_type,
            "entity_id": entity_oid,
            "severity": severity,
        },
        {
            "$set": {
                "title": title,
                "message": message,
                "due_date": due_date_str,
                "resolved": False,
                "updated_at": now,
            },
            "$setOnInsert": {
                "acknowledged_by": [],
                "created_at": now,
            },
        },
        upsert=True,
    )


def sync_deadlines(
    db,
    project_oid: Any,
    reference_date: date | None = None,
    approaching_days: int = 3,
) -> dict[str, Any]:
    """Detect approaching/overdue items, auto-mark overdue incomplete items as Delayed, and sync alerts."""
    today = today_utc(reference_date)
    now = utc_now()
    active_keys: set[tuple[str, str, str]] = set()
    auto_delayed_tasks = 0
    auto_delayed_milestones = 0

    # 1. Sync tasks
    tasks = list(db["tasks"].find({"project_id": project_oid}))
    for task in tasks:
        status = task.get("status", "Pending")
        if status == "Completed":
            continue
        due_str = format_date(task.get("due_date"))
        if not due_str:
            continue
        due_d = parse_date_value(due_str, "due_date")
        days_left = (due_d - today).days

        if days_left < 0:
            if status != "Delayed":
                db["tasks"].update_one(
                    {"_id": task["_id"]},
                    {"$set": {"status": "Delayed", "updated_at": now}},
                )
                auto_delayed_tasks += 1
            overdue_days = abs(days_left)
            _upsert_alert(
                db,
                project_oid,
                "task",
                task["_id"],
                "overdue",
                f"Task '{task.get('title')}' is overdue by {overdue_days} day(s) (due {due_str}).",
                due_str,
                task.get("title", "Task"),
            )
            active_keys.add(("task", str(task["_id"]), "overdue"))
        elif 0 <= days_left <= approaching_days:
            _upsert_alert(
                db,
                project_oid,
                "task",
                task["_id"],
                "approaching",
                f"Task '{task.get('title')}' is due in {days_left} day(s) ({due_str}).",
                due_str,
                task.get("title", "Task"),
            )
            active_keys.add(("task", str(task["_id"]), "approaching"))

    # 2. Sync milestones
    milestones = list(db["milestones"].find({"project_id": project_oid}))
    for milestone in milestones:
        status = milestone.get("status", "Not Started")
        if status == "Completed":
            continue
        deadline_str = format_date(milestone.get("deadline"))
        if not deadline_str:
            continue
        deadline_d = parse_date_value(deadline_str, "deadline")
        days_left = (deadline_d - today).days

        if days_left < 0:
            if status != "Delayed":
                db["milestones"].update_one(
                    {"_id": milestone["_id"]},
                    {"$set": {"status": "Delayed", "updated_at": now}},
                )
                auto_delayed_milestones += 1
            overdue_days = abs(days_left)
            _upsert_alert(
                db,
                project_oid,
                "milestone",
                milestone["_id"],
                "overdue",
                f"Milestone '{milestone.get('title')}' missed its deadline by {overdue_days} day(s) ({deadline_str}).",
                deadline_str,
                milestone.get("title", "Milestone"),
            )
            active_keys.add(("milestone", str(milestone["_id"]), "overdue"))
        elif 0 <= days_left <= approaching_days:
            _upsert_alert(
                db,
                project_oid,
                "milestone",
                milestone["_id"],
                "approaching",
                f"Milestone '{milestone.get('title')}' deadline is in {days_left} day(s) ({deadline_str}).",
                deadline_str,
                milestone.get("title", "Milestone"),
            )
            active_keys.add(("milestone", str(milestone["_id"]), "approaching"))

    # 3. Resolve stale alerts no longer active
    for alert in db["deadline_alerts"].find({"project_id": project_oid, "resolved": False}):
        key = (
            alert.get("entity_type", ""),
            str(alert.get("entity_id", "")),
            alert.get("severity", ""),
        )
        if key not in active_keys:
            db["deadline_alerts"].update_one(
                {"_id": alert["_id"]},
                {"$set": {"resolved": True, "updated_at": now}},
            )

    return {
        "auto_delayed_tasks": auto_delayed_tasks,
        "auto_delayed_milestones": auto_delayed_milestones,
        "active_alerts_count": len(active_keys),
    }


def list_milestones(db, project_oid: Any, reference_date: date | None = None) -> list[dict[str, Any]]:
    """Return all milestones for a project sorted chronologically, with task-derived progress."""
    sync_deadlines(db, project_oid, reference_date=reference_date)
    milestones = list(
        db["milestones"]
        .find({"project_id": project_oid})
        .sort([("start_date", 1), ("deadline", 1), ("created_at", 1)])
    )
    tasks = list(db["tasks"].find({"project_id": project_oid}))
    tasks_by_milestone: dict[str, list[dict[str, Any]]] = {}
    for task in tasks:
        m_id = task.get("milestone_id")
        if m_id is not None:
            tasks_by_milestone.setdefault(str(m_id), []).append(task)

    result = []
    for milestone in milestones:
        mid = str(milestone["_id"])
        linked_tasks = tasks_by_milestone.get(mid, [])
        total_tasks = len(linked_tasks)
        completed_tasks = sum(1 for t in linked_tasks if t.get("status") == "Completed")
        if total_tasks > 0:
            progress_pct = round((completed_tasks / total_tasks) * 100, 1)
        elif milestone.get("status") == "Completed":
            progress_pct = 100.0
        elif milestone.get("status") == "In Progress":
            progress_pct = 50.0
        else:
            progress_pct = 0.0

        doc = serialize_doc(milestone)
        doc["total_tasks"] = total_tasks
        doc["completed_tasks"] = completed_tasks
        doc["progress_pct"] = progress_pct
        result.append(doc)
    return result


def create_milestone(
    db,
    project_oid: Any,
    user_doc: dict[str, Any],
    payload: dict[str, Any],
    reference_date: date | None = None,
) -> dict[str, Any]:
    title = (payload.get("title") or "").strip()
    description = (payload.get("description") or "").strip()
    priority = (payload.get("priority") or "Medium").strip()
    status = (payload.get("status") or "Not Started").strip()

    if not title:
        raise ValidationError("Milestone title is required.")
    if priority not in VALID_PRIORITIES:
        raise ValidationError(f"Priority must be one of: {', '.join(VALID_PRIORITIES)}.")
    if status not in MILESTONE_STATUSES:
        raise ValidationError(f"Status must be one of: {', '.join(MILESTONE_STATUSES)}.")

    start_d = parse_date_value(payload.get("start_date"), "start_date")
    deadline_d = parse_date_value(payload.get("deadline"), "deadline")
    if start_d > deadline_d:
        raise ValidationError("Milestone deadline cannot be earlier than start date.")

    now = utc_now()
    deliverables = _normalize_str_list(payload.get("deliverables"))
    completion_criteria = (payload.get("completion_criteria") or "").strip()
    doc = {
        "project_id": project_oid,
        "title": title,
        "description": description,
        "deliverables": deliverables,
        "completion_criteria": completion_criteria,
        "start_date": start_d.isoformat(),
        "deadline": deadline_d.isoformat(),
        "priority": priority,
        "status": status,
        "ai_rationale": (payload.get("ai_rationale") or "").strip() or None,
        "created_by": user_doc["raw_id"],
        "created_at": now,
        "updated_at": now,
    }
    insert_res = db["milestones"].insert_one(doc)
    sync_deadlines(db, project_oid, reference_date=reference_date)
    saved = db["milestones"].find_one({"_id": insert_res.inserted_id})
    serialized = serialize_doc(saved)
    serialized["total_tasks"] = 0
    serialized["completed_tasks"] = 0
    serialized["progress_pct"] = 100.0 if serialized["status"] == "Completed" else 0.0
    return serialized


def update_milestone(
    db,
    project_oid: Any,
    milestone_id: str,
    payload: dict[str, Any],
    reference_date: date | None = None,
) -> dict[str, Any]:
    m_oid = parse_object_id(milestone_id)
    if not m_oid:
        raise ValidationError("Invalid milestone ID.")
    existing = db["milestones"].find_one({"_id": m_oid, "project_id": project_oid})
    if not existing:
        raise NotFoundError("Milestone not found.")

    updates: dict[str, Any] = {"updated_at": utc_now()}
    if "title" in payload:
        title = (payload.get("title") or "").strip()
        if not title:
            raise ValidationError("Milestone title cannot be empty.")
        updates["title"] = title
    if "description" in payload:
        updates["description"] = (payload.get("description") or "").strip()
    if "deliverables" in payload:
        updates["deliverables"] = _normalize_str_list(payload.get("deliverables"))
    if "completion_criteria" in payload:
        updates["completion_criteria"] = (payload.get("completion_criteria") or "").strip()
    if "priority" in payload:
        priority = (payload.get("priority") or "").strip()
        if priority not in VALID_PRIORITIES:
            raise ValidationError(f"Priority must be one of: {', '.join(VALID_PRIORITIES)}.")
        updates["priority"] = priority
    if "status" in payload:
        status = (payload.get("status") or "").strip()
        if status not in MILESTONE_STATUSES:
            raise ValidationError(f"Status must be one of: {', '.join(MILESTONE_STATUSES)}.")
        updates["status"] = status

    start_d = parse_date_value(
        payload.get("start_date", existing.get("start_date")), "start_date"
    )
    deadline_d = parse_date_value(
        payload.get("deadline", existing.get("deadline")), "deadline"
    )
    if start_d > deadline_d:
        raise ValidationError("Milestone deadline cannot be earlier than start date.")
    updates["start_date"] = start_d.isoformat()
    updates["deadline"] = deadline_d.isoformat()

    # If user rescheduled a delayed milestone to today/future without specifying status, recover status
    if (
        "status" not in payload
        and existing.get("status") == "Delayed"
        and deadline_d >= today_utc(reference_date)
    ):
        updates["status"] = "In Progress"

    db["milestones"].update_one({"_id": m_oid}, {"$set": updates})
    milestones = list_milestones(db, project_oid, reference_date=reference_date)
    updated_doc = next((m for m in milestones if m["id"] == str(m_oid)), None)
    return updated_doc


def delete_milestone(db, project_oid: Any, milestone_id: str) -> None:
    m_oid = parse_object_id(milestone_id)
    if not m_oid:
        raise ValidationError("Invalid milestone ID.")
    res = db["milestones"].delete_one({"_id": m_oid, "project_id": project_oid})
    if res.deleted_count == 0:
        raise NotFoundError("Milestone not found.")
    db["tasks"].update_many(
        {"project_id": project_oid, "milestone_id": m_oid},
        {"$set": {"milestone_id": None, "updated_at": utc_now()}},
    )
    db["deadline_alerts"].update_many(
        {"project_id": project_oid, "entity_type": "milestone", "entity_id": m_oid},
        {"$set": {"resolved": True, "updated_at": utc_now()}},
    )


def generate_weekly_plan(
    db,
    project_doc: dict[str, Any],
    user_doc: dict[str, Any],
    start_date_override: Any = None,
    deadline_override: Any = None,
) -> list[dict[str, Any]]:
    """Generate sequential week buckets from project start_date to deadline."""
    raw_start = start_date_override or project_doc.get("start_date")
    raw_end = deadline_override or project_doc.get("deadline")
    if not raw_start or not raw_end:
        raise ValidationError(
            "Project start_date and deadline are required to generate a week-wise execution plan."
        )

    start_d = parse_date_value(raw_start, "start_date")
    end_d = parse_date_value(raw_end, "deadline")
    if start_d >= end_d:
        raise ValidationError("Project deadline must be after project start date.")

    if start_date_override or deadline_override:
        db["projects"].update_one(
            {"_id": project_doc["_id"]},
            {
                "$set": {
                    "start_date": start_d.isoformat(),
                    "deadline": end_d.isoformat(),
                    "updated_at": utc_now(),
                }
            },
        )

    now = utc_now()
    weeks: list[dict[str, Any]] = []
    cursor_d = start_d
    week_num = 1
    while cursor_d <= end_d:
        week_end = min(cursor_d + timedelta(days=6), end_d)
        db["weekly_plans"].update_one(
            {"project_id": project_doc["_id"], "week_number": week_num},
            {
                "$set": {
                    "label": f"Week {week_num}",
                    "start_date": cursor_d.isoformat(),
                    "end_date": week_end.isoformat(),
                    "updated_at": now,
                },
                "$setOnInsert": {
                    "created_by": user_doc["raw_id"],
                    "created_at": now,
                },
            },
            upsert=True,
        )
        weeks.append(week_num)
        cursor_d = week_end + timedelta(days=1)
        week_num += 1

    max_week = len(weeks)
    db["weekly_plans"].delete_many(
        {"project_id": project_doc["_id"], "week_number": {"$gt": max_week}}
    )
    db["tasks"].update_many(
        {"project_id": project_doc["_id"], "week_number": {"$gt": max_week}},
        {"$set": {"week_number": max_week, "updated_at": now}},
    )

    docs = list(
        db["weekly_plans"].find({"project_id": project_doc["_id"]}).sort("week_number", 1)
    )
    return serialize_docs(docs)


def _resolve_week_number(
    db,
    project_oid: Any,
    due_d: date,
    explicit_week: Any = None,
) -> int | None:
    weeks = list(db["weekly_plans"].find({"project_id": project_oid}).sort("week_number", 1))
    if not weeks:
        return int(explicit_week) if explicit_week is not None else 1

    if explicit_week is not None:
        try:
            wk = int(explicit_week)
        except (TypeError, ValueError) as exc:
            raise ValidationError("week_number must be an integer.") from exc
        if any(w["week_number"] == wk for w in weeks):
            return wk
        raise ValidationError(f"Week {wk} does not exist in this project's weekly plan.")

    for week in weeks:
        w_start = parse_date_value(week["start_date"], "week.start_date")
        w_end = parse_date_value(week["end_date"], "week.end_date")
        if w_start <= due_d <= w_end:
            return week["week_number"]

    first_start = parse_date_value(weeks[0]["start_date"], "week.start_date")
    if due_d < first_start:
        return weeks[0]["week_number"]
    return weeks[-1]["week_number"]


def _enrich_tasks(
    tasks: list[dict[str, Any]],
    member_map: dict[str, dict[str, Any]],
    milestone_map: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    enriched = []
    for task in tasks:
        doc = serialize_doc(task)
        assignee_id = doc.get("assigned_to")
        assignee_info = member_map.get(assignee_id) if assignee_id else None
        doc["assigned_member"] = assignee_info
        m_id = doc.get("milestone_id")
        milestone_info = milestone_map.get(m_id) if m_id else None
        doc["milestone_title"] = milestone_info["title"] if milestone_info else None
        enriched.append(doc)
    return enriched


def get_weekly_plan_view(
    db,
    project_doc: dict[str, Any],
    member_map: dict[str, dict[str, Any]],
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Return chronological weekly plan buckets populated with tasks and milestones."""
    project_oid = project_doc["_id"]
    sync_deadlines(db, project_oid, reference_date=reference_date)

    weeks = list(db["weekly_plans"].find({"project_id": project_oid}).sort("week_number", 1))
    milestones = list(
        db["milestones"].find({"project_id": project_oid}).sort([("start_date", 1), ("deadline", 1)])
    )
    tasks = list(
        db["tasks"].find({"project_id": project_oid}).sort([("due_date", 1), ("created_at", 1)])
    )

    milestone_map = {str(m["_id"]): serialize_doc(m) for m in milestones}
    enriched_tasks = _enrich_tasks(tasks, member_map, milestone_map)

    week_buckets = []
    assigned_task_ids: set[str] = set()
    for week in weeks:
        wk_num = week["week_number"]
        w_start = parse_date_value(week["start_date"], "start_date")
        w_end = parse_date_value(week["end_date"], "end_date")

        wk_tasks = [t for t in enriched_tasks if t.get("week_number") == wk_num]
        for t in wk_tasks:
            assigned_task_ids.add(t["id"])

        wk_milestones = []
        for m in milestone_map.values():
            m_start = parse_date_value(m["start_date"], "m.start_date")
            m_end = parse_date_value(m["deadline"], "m.deadline")
            if m_start <= w_end and m_end >= w_start:
                wk_milestones.append(m)

        completed_count = sum(1 for t in wk_tasks if t.get("status") == "Completed")
        total_count = len(wk_tasks)
        completion_pct = round((completed_count / total_count) * 100, 1) if total_count else 0.0

        wk_doc = serialize_doc(week)
        wk_doc["tasks"] = wk_tasks
        wk_doc["milestones"] = wk_milestones
        wk_doc["total_tasks"] = total_count
        wk_doc["completed_tasks"] = completed_count
        wk_doc["completion_pct"] = completion_pct
        week_buckets.append(wk_doc)

    unscheduled_tasks = [t for t in enriched_tasks if t["id"] not in assigned_task_ids]
    return {
        "project_id": str(project_oid),
        "start_date": format_date(project_doc.get("start_date")),
        "deadline": format_date(project_doc.get("deadline")),
        "total_weeks": len(week_buckets),
        "weeks": week_buckets,
        "unscheduled_tasks": unscheduled_tasks,
    }


def _validate_assignee(db, member_map: dict[str, dict[str, Any]], raw_assignee: Any) -> Any:
    if not raw_assignee:
        raise ValidationError("assigned_to (team member) is required.")
    assignee_str = str(raw_assignee).strip()
    if assignee_str not in member_map:
        raise ValidationError(
            "Cannot assign task: specified user does not exist or is not a member of this project team."
        )
    oid = parse_object_id(assignee_str)
    if oid is not None:
        return oid
    # Support project-scoped team member entries (e.g. solo/custom teammates without separate auth accounts)
    if not member_map[assignee_str].get("is_account_user", True):
        return assignee_str
    user = db["users"].find_one({"_id": raw_assignee})
    if not user:
        raise ValidationError("Assigned user does not exist.")
    return user["_id"]


def create_weekly_task(
    db,
    project_doc: dict[str, Any],
    user_doc: dict[str, Any],
    member_map: dict[str, dict[str, Any]],
    payload: dict[str, Any],
    reference_date: date | None = None,
) -> dict[str, Any]:
    project_oid = project_doc["_id"]
    title = (payload.get("title") or "").strip()
    description = (payload.get("description") or "").strip()
    status = (payload.get("status") or "Pending").strip()
    priority = (payload.get("priority") or "Medium").strip()

    if not title:
        raise ValidationError("Task title is required.")
    if status not in TASK_STATUSES:
        raise ValidationError(f"Task status must be one of: {', '.join(TASK_STATUSES)}.")
    if priority not in VALID_PRIORITIES:
        raise ValidationError(f"Priority must be one of: {', '.join(VALID_PRIORITIES)}.")

    assignee_oid = _validate_assignee(db, member_map, payload.get("assigned_to"))
    start_d = parse_date_value(payload.get("start_date"), "start_date")
    due_d = parse_date_value(payload.get("due_date"), "due_date")
    if start_d > due_d:
        raise ValidationError("Task due date cannot be earlier than start date.")

    milestone_oid = None
    if payload.get("milestone_id"):
        milestone_oid = parse_object_id(payload.get("milestone_id"))
        if not milestone_oid:
            raise ValidationError("Invalid milestone_id.")
        milestone_doc = db["milestones"].find_one({"_id": milestone_oid, "project_id": project_oid})
        if not milestone_doc:
            raise ValidationError("Selected milestone does not belong to this project.")

    week_number = _resolve_week_number(db, project_oid, due_d, payload.get("week_number"))
    now = utc_now()
    dependencies = payload.get("dependencies")
    if not isinstance(dependencies, list):
        dependencies = []
    dependencies = [str(d).strip() for d in dependencies if str(d).strip()]

    estimated_hours = payload.get("estimated_hours")
    duration_days = payload.get("duration_days")

    task_doc = {
        "project_id": project_oid,
        "milestone_id": milestone_oid,
        "week_number": week_number,
        "title": title,
        "description": description,
        "assigned_to": assignee_oid,
        "start_date": start_d.isoformat(),
        "due_date": due_d.isoformat(),
        "priority": priority,
        "status": status,
        "task_type": (payload.get("task_type") or "development").strip().lower(),
        "estimated_hours": float(estimated_hours) if estimated_hours is not None else None,
        "duration_days": int(duration_days) if duration_days is not None else None,
        "dependencies": dependencies,
        "ai_rationale": (payload.get("ai_rationale") or "").strip() or None,
        "completed_at": now if status == "Completed" else None,
        "created_by": user_doc["raw_id"],
        "created_at": now,
        "updated_at": now,
    }
    res = db["tasks"].insert_one(task_doc)
    sync_deadlines(db, project_oid, reference_date=reference_date)
    saved = db["tasks"].find_one({"_id": res.inserted_id})
    milestone_map = {
        str(m["_id"]): serialize_doc(m)
        for m in db["milestones"].find({"project_id": project_oid})
    }
    return _enrich_tasks([saved], member_map, milestone_map)[0]


def update_weekly_task(
    db,
    project_doc: dict[str, Any],
    task_id: str,
    member_map: dict[str, dict[str, Any]],
    payload: dict[str, Any],
    reference_date: date | None = None,
) -> dict[str, Any]:
    project_oid = project_doc["_id"]
    t_oid = parse_object_id(task_id)
    if not t_oid:
        raise ValidationError("Invalid task ID.")
    existing = db["tasks"].find_one({"_id": t_oid, "project_id": project_oid})
    if not existing:
        raise NotFoundError("Task not found.")

    now = utc_now()
    updates: dict[str, Any] = {"updated_at": now}

    if "title" in payload:
        title = (payload.get("title") or "").strip()
        if not title:
            raise ValidationError("Task title cannot be empty.")
        updates["title"] = title
    if "description" in payload:
        updates["description"] = (payload.get("description") or "").strip()
    if "deliverables" in payload:
        updates["deliverables"] = _normalize_str_list(payload.get("deliverables"))
    if "completion_criteria" in payload:
        updates["completion_criteria"] = (payload.get("completion_criteria") or "").strip()
    if "priority" in payload:
        priority = (payload.get("priority") or "").strip()
        if priority not in VALID_PRIORITIES:
            raise ValidationError(f"Priority must be one of: {', '.join(VALID_PRIORITIES)}.")
        updates["priority"] = priority
    if "assigned_to" in payload:
        updates["assigned_to"] = _validate_assignee(db, member_map, payload.get("assigned_to"))
    if "milestone_id" in payload:
        if payload.get("milestone_id"):
            m_oid = parse_object_id(payload.get("milestone_id"))
            if not m_oid or not db["milestones"].find_one({"_id": m_oid, "project_id": project_oid}):
                raise ValidationError("Selected milestone does not belong to this project.")
            updates["milestone_id"] = m_oid
        else:
            updates["milestone_id"] = None

    if "status" in payload:
        status = (payload.get("status") or "").strip()
        if status not in TASK_STATUSES:
            raise ValidationError(f"Task status must be one of: {', '.join(TASK_STATUSES)}.")
        updates["status"] = status
        updates["completed_at"] = now if status == "Completed" else None

    start_d = parse_date_value(payload.get("start_date", existing.get("start_date")), "start_date")
    due_d = parse_date_value(payload.get("due_date", existing.get("due_date")), "due_date")
    if start_d > due_d:
        raise ValidationError("Task due date cannot be earlier than start date.")
    updates["start_date"] = start_d.isoformat()
    updates["due_date"] = due_d.isoformat()

    if "week_number" in payload or "due_date" in payload:
        updates["week_number"] = _resolve_week_number(
            db, project_oid, due_d, payload.get("week_number")
        )

    if (
        "status" not in payload
        and existing.get("status") == "Delayed"
        and due_d >= today_utc(reference_date)
    ):
        updates["status"] = "In Progress"

    db["tasks"].update_one({"_id": t_oid}, {"$set": updates})
    sync_deadlines(db, project_oid, reference_date=reference_date)
    saved = db["tasks"].find_one({"_id": t_oid})
    milestone_map = {
        str(m["_id"]): serialize_doc(m)
        for m in db["milestones"].find({"project_id": project_oid})
    }
    return _enrich_tasks([saved], member_map, milestone_map)[0]


def reschedule_weekly_task(
    db,
    project_doc: dict[str, Any],
    task_id: str,
    member_map: dict[str, dict[str, Any]],
    payload: dict[str, Any],
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Reschedule a task by new dates or target week_number and update timeline/delayed status."""
    project_oid = project_doc["_id"]
    t_oid = parse_object_id(task_id)
    if not t_oid:
        raise ValidationError("Invalid task ID.")
    existing = db["tasks"].find_one({"_id": t_oid, "project_id": project_oid})
    if not existing:
        raise NotFoundError("Task not found.")

    reschedule_payload = {}
    if payload.get("week_number") is not None and not payload.get("due_date"):
        wk_num = int(payload["week_number"])
        week_doc = db["weekly_plans"].find_one({"project_id": project_oid, "week_number": wk_num})
        if not week_doc:
            raise ValidationError(f"Week {wk_num} does not exist in the weekly plan.")
        reschedule_payload["week_number"] = wk_num
        reschedule_payload["start_date"] = week_doc["start_date"]
        reschedule_payload["due_date"] = week_doc["end_date"]
    else:
        if "start_date" in payload:
            reschedule_payload["start_date"] = payload["start_date"]
        if "due_date" in payload:
            reschedule_payload["due_date"] = payload["due_date"]
        if "week_number" in payload:
            reschedule_payload["week_number"] = payload["week_number"]

    if "status" in payload:
        reschedule_payload["status"] = payload["status"]

    return update_weekly_task(
        db,
        project_doc,
        task_id,
        member_map,
        reschedule_payload,
        reference_date=reference_date,
    )


def delete_weekly_task(db, project_oid: Any, task_id: str) -> None:
    t_oid = parse_object_id(task_id)
    if not t_oid:
        raise ValidationError("Invalid task ID.")
    res = db["tasks"].delete_one({"_id": t_oid, "project_id": project_oid})
    if res.deleted_count == 0:
        raise NotFoundError("Task not found.")
    db["deadline_alerts"].update_many(
        {"project_id": project_oid, "entity_type": "task", "entity_id": t_oid},
        {"$set": {"resolved": True, "updated_at": utc_now()}},
    )


def get_team_allocation(
    db,
    project_doc: dict[str, Any],
    members: list[dict[str, Any]],
    member_map: dict[str, dict[str, Any]],
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Return task allocation grouped by valid project team members."""
    project_oid = project_doc["_id"]
    sync_deadlines(db, project_oid, reference_date=reference_date)

    tasks = list(
        db["tasks"].find({"project_id": project_oid}).sort([("due_date", 1), ("created_at", 1)])
    )
    milestone_map = {
        str(m["_id"]): serialize_doc(m)
        for m in db["milestones"].find({"project_id": project_oid})
    }
    enriched_tasks = _enrich_tasks(tasks, member_map, milestone_map)

    grouped: dict[str, list[dict[str, Any]]] = {m["id"]: [] for m in members}
    for task in enriched_tasks:
        assignee_id = task.get("assigned_to")
        if assignee_id in grouped:
            grouped[assignee_id].append(task)

    member_allocations = []
    for member in members:
        m_tasks = grouped.get(member["id"], [])
        total = len(m_tasks)
        completed = sum(1 for t in m_tasks if t["status"] == "Completed")
        pending = sum(1 for t in m_tasks if t["status"] == "Pending")
        in_progress = sum(1 for t in m_tasks if t["status"] == "In Progress")
        delayed = sum(1 for t in m_tasks if t["status"] == "Delayed")
        completion_pct = round((completed / total) * 100, 1) if total else 0.0
        member_allocations.append(
            {
                "member": member,
                "counts": {
                    "total": total,
                    "completed": completed,
                    "pending": pending,
                    "in_progress": in_progress,
                    "delayed": delayed,
                },
                "completion_pct": completion_pct,
                "tasks": m_tasks,
            }
        )

    return {
        "project_id": str(project_oid),
        "total_members": len(members),
        "allocations": member_allocations,
    }


def compute_progress_snapshot(
    db,
    project_oid: Any,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Dynamically calculate overall project progress, task counts, and chart breakdowns."""
    sync_deadlines(db, project_oid, reference_date=reference_date)
    tasks = list(db["tasks"].find({"project_id": project_oid}))
    milestones = list(
        db["milestones"]
        .find({"project_id": project_oid})
        .sort([("start_date", 1), ("deadline", 1)])
    )
    weeks = list(db["weekly_plans"].find({"project_id": project_oid}).sort("week_number", 1))

    total_tasks = len(tasks)
    completed_tasks = sum(1 for t in tasks if t.get("status") == "Completed")
    pending_tasks = sum(1 for t in tasks if t.get("status") == "Pending")
    in_progress_tasks = sum(1 for t in tasks if t.get("status") == "In Progress")
    delayed_tasks = sum(1 for t in tasks if t.get("status") == "Delayed")
    task_completion_pct = round((completed_tasks / total_tasks) * 100, 1) if total_tasks else 0.0

    total_milestones = len(milestones)
    completed_milestones = sum(1 for m in milestones if m.get("status") == "Completed")
    in_progress_milestones = sum(1 for m in milestones if m.get("status") == "In Progress")
    not_started_milestones = sum(1 for m in milestones if m.get("status") == "Not Started")
    delayed_milestones = sum(1 for m in milestones if m.get("status") == "Delayed")
    milestone_completion_pct = (
        round((completed_milestones / total_milestones) * 100, 1) if total_milestones else 0.0
    )

    overall_completion_pct = task_completion_pct if total_tasks > 0 else milestone_completion_pct

    weekly_chart = []
    for week in weeks:
        wk_num = week["week_number"]
        wk_tasks = [t for t in tasks if t.get("week_number") == wk_num]
        wk_total = len(wk_tasks)
        wk_completed = sum(1 for t in wk_tasks if t.get("status") == "Completed")
        wk_in_progress = sum(1 for t in wk_tasks if t.get("status") == "In Progress")
        wk_pending = sum(1 for t in wk_tasks if t.get("status") == "Pending")
        wk_delayed = sum(1 for t in wk_tasks if t.get("status") == "Delayed")
        weekly_chart.append(
            {
                "week_number": wk_num,
                "label": week.get("label", f"Week {wk_num}"),
                "total": wk_total,
                "completed": wk_completed,
                "in_progress": wk_in_progress,
                "pending": wk_pending,
                "delayed": wk_delayed,
                "completion_pct": round((wk_completed / wk_total) * 100, 1) if wk_total else 0.0,
            }
        )

    milestone_breakdown = []
    for m in milestones:
        mid = m["_id"]
        m_tasks = [t for t in tasks if t.get("milestone_id") == mid]
        m_total = len(m_tasks)
        m_done = sum(1 for t in m_tasks if t.get("status") == "Completed")
        if m_total > 0:
            m_pct = round((m_done / m_total) * 100, 1)
        elif m.get("status") == "Completed":
            m_pct = 100.0
        elif m.get("status") == "In Progress":
            m_pct = 50.0
        else:
            m_pct = 0.0
        milestone_breakdown.append(
            {
                "id": str(mid),
                "title": m.get("title"),
                "status": m.get("status"),
                "priority": m.get("priority"),
                "deadline": format_date(m.get("deadline")),
                "total_tasks": m_total,
                "completed_tasks": m_done,
                "progress_pct": m_pct,
            }
        )

    return {
        "overall_completion_pct": overall_completion_pct,
        "task_stats": {
            "total": total_tasks,
            "completed": completed_tasks,
            "pending": pending_tasks,
            "in_progress": in_progress_tasks,
            "delayed": delayed_tasks,
            "completion_pct": task_completion_pct,
        },
        "milestone_stats": {
            "total": total_milestones,
            "completed": completed_milestones,
            "in_progress": in_progress_milestones,
            "not_started": not_started_milestones,
            "delayed": delayed_milestones,
            "completion_pct": milestone_completion_pct,
        },
        "weekly_chart": weekly_chart,
        "milestone_chart": milestone_breakdown,
    }


def get_deadlines_overview(
    db,
    project_doc: dict[str, Any],
    member_map: dict[str, dict[str, Any]],
    reference_date: date | None = None,
    approaching_days: int = 3,
) -> dict[str, Any]:
    """Return upcoming deadlines, overdue/delayed items, and persistent deadline alerts."""
    project_oid = project_doc["_id"]
    today = today_utc(reference_date)
    sync_summary = sync_deadlines(
        db, project_oid, reference_date=today, approaching_days=approaching_days
    )

    milestone_map = {
        str(m["_id"]): serialize_doc(m)
        for m in db["milestones"].find({"project_id": project_oid})
    }
    tasks = _enrich_tasks(
        list(db["tasks"].find({"project_id": project_oid}).sort("due_date", 1)),
        member_map,
        milestone_map,
    )

    approaching_tasks = []
    overdue_tasks = []
    for task in tasks:
        if task["status"] == "Completed" or not task.get("due_date"):
            continue
        due_d = parse_date_value(task["due_date"], "due_date")
        days_left = (due_d - today).days
        item = {**task, "days_remaining": days_left}
        if days_left < 0 or task["status"] == "Delayed":
            overdue_tasks.append(item)
        elif 0 <= days_left <= approaching_days:
            approaching_tasks.append(item)

    approaching_milestones = []
    overdue_milestones = []
    for milestone in milestone_map.values():
        if milestone["status"] == "Completed" or not milestone.get("deadline"):
            continue
        dl_d = parse_date_value(milestone["deadline"], "deadline")
        days_left = (dl_d - today).days
        item = {**milestone, "days_remaining": days_left}
        if days_left < 0 or milestone["status"] == "Delayed":
            overdue_milestones.append(item)
        elif 0 <= days_left <= approaching_days:
            approaching_milestones.append(item)

    alerts = serialize_docs(
        list(
            db["deadline_alerts"]
            .find({"project_id": project_oid, "resolved": False})
            .sort([("severity", -1), ("due_date", 1)])
        )
    )

    return {
        "sync_summary": sync_summary,
        "approaching_tasks": approaching_tasks,
        "overdue_tasks": overdue_tasks,
        "approaching_milestones": approaching_milestones,
        "overdue_milestones": overdue_milestones,
        "alerts": alerts,
    }


def acknowledge_alert(db, project_oid: Any, alert_id: str, user_doc: dict[str, Any]) -> dict[str, Any]:
    a_oid = parse_object_id(alert_id)
    if not a_oid:
        raise ValidationError("Invalid alert ID.")
    alert = db["deadline_alerts"].find_one({"_id": a_oid, "project_id": project_oid})
    if not alert:
        raise NotFoundError("Deadline alert not found.")
    db["deadline_alerts"].update_one(
        {"_id": a_oid},
        {"$addToSet": {"acknowledged_by": user_doc["raw_id"]}, "$set": {"updated_at": utc_now()}},
    )
    return serialize_doc(db["deadline_alerts"].find_one({"_id": a_oid}))


def generate_weekly_report(
    db,
    project_doc: dict[str, Any],
    user_doc: dict[str, Any],
    members: list[dict[str, Any]],
    member_map: dict[str, dict[str, Any]],
    week_number: int | None = None,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Generate and persist a real-data weekly progress report in `weekly_reports`."""
    project_oid = project_doc["_id"]
    today = today_utc(reference_date)
    sync_deadlines(db, project_oid, reference_date=today)

    weeks = list(db["weekly_plans"].find({"project_id": project_oid}).sort("week_number", 1))
    selected_week_doc = None
    if week_number is not None:
        selected_week_doc = next(
            (w for w in weeks if w["week_number"] == int(week_number)), None
        )
        if not selected_week_doc and weeks:
            raise ValidationError(f"Week {week_number} was not found in this project's weekly plan.")
    elif weeks:
        for w in weeks:
            if parse_date_value(w["start_date"], "start_date") <= today <= parse_date_value(w["end_date"], "end_date"):
                selected_week_doc = w
                break
        if selected_week_doc is None:
            selected_week_doc = weeks[-1]

    resolved_week_num = selected_week_doc["week_number"] if selected_week_doc else (week_number or 1)
    week_start = selected_week_doc["start_date"] if selected_week_doc else format_date(project_doc.get("start_date"))
    week_end = selected_week_doc["end_date"] if selected_week_doc else format_date(project_doc.get("deadline"))

    progress = compute_progress_snapshot(db, project_oid, reference_date=today)
    all_tasks = _enrich_tasks(
        list(db["tasks"].find({"project_id": project_oid}).sort("due_date", 1)),
        member_map,
        {str(m["_id"]): serialize_doc(m) for m in db["milestones"].find({"project_id": project_oid})},
    )
    all_milestones = list_milestones(db, project_oid, reference_date=today)

    milestones_achieved = [
        {
            "id": m["id"],
            "title": m["title"],
            "deadline": m["deadline"],
            "priority": m["priority"],
        }
        for m in all_milestones
        if m["status"] == "Completed"
    ]

    allocation = get_team_allocation(db, project_doc, members, member_map, reference_date=today)
    member_contributions = [
        {
            "user_id": item["member"]["id"],
            "name": item["member"]["name"],
            "email": item["member"]["email"],
            "role": item["member"]["role"],
            "total_assigned": item["counts"]["total"],
            "completed": item["counts"]["completed"],
            "in_progress": item["counts"]["in_progress"],
            "pending": item["counts"]["pending"],
            "delayed": item["counts"]["delayed"],
            "completion_pct": item["completion_pct"],
        }
        for item in allocation["allocations"]
    ]

    next_week_num = resolved_week_num + 1
    next_week_doc = next((w for w in weeks if w["week_number"] == next_week_num), None)
    upcoming_tasks = [
        {
            "id": t["id"],
            "title": t["title"],
            "assigned_to_name": t["assigned_member"]["name"] if t.get("assigned_member") else "Unassigned",
            "due_date": t["due_date"],
            "status": t["status"],
            "priority": t["priority"],
        }
        for t in all_tasks
        if t.get("week_number") == next_week_num
    ]
    upcoming_milestones = []
    if next_week_doc:
        nw_start = parse_date_value(next_week_doc["start_date"], "nw_start")
        nw_end = parse_date_value(next_week_doc["end_date"], "nw_end")
        for m in all_milestones:
            m_dl = parse_date_value(m["deadline"], "deadline")
            if nw_start <= m_dl <= nw_end and m["status"] != "Completed":
                upcoming_milestones.append(
                    {"id": m["id"], "title": m["title"], "deadline": m["deadline"], "status": m["status"]}
                )

    task_stats = progress["task_stats"]
    week_tasks = [t for t in all_tasks if t.get("week_number") == resolved_week_num]

    now = utc_now()
    report_doc = {
        "project_id": project_oid,
        "project_title": project_doc.get("title", "Untitled Project"),
        "project_code": project_doc.get("code", ""),
        "week_number": resolved_week_num,
        "week_label": f"Week {resolved_week_num}",
        "week_start": week_start,
        "week_end": week_end,
        "generated_by": user_doc["raw_id"],
        "generated_by_name": user_doc["name"],
        "generated_at": now,
        "summary": {
            "total_tasks_assigned": task_stats["total"],
            "tasks_completed": task_stats["completed"],
            "tasks_pending": task_stats["pending"],
            "tasks_in_progress": task_stats["in_progress"],
            "delayed_tasks": task_stats["delayed"],
            "week_tasks_total": len(week_tasks),
            "week_tasks_completed": sum(1 for t in week_tasks if t["status"] == "Completed"),
            "milestones_achieved_count": len(milestones_achieved),
            "total_milestones": progress["milestone_stats"]["total"],
            "overall_completion_pct": progress["overall_completion_pct"],
        },
        "milestones_achieved": milestones_achieved,
        "team_member_contributions": member_contributions,
        "upcoming_week_activities": {
            "next_week_number": next_week_num,
            "next_week_start": next_week_doc["start_date"] if next_week_doc else None,
            "next_week_end": next_week_doc["end_date"] if next_week_doc else None,
            "tasks": upcoming_tasks,
            "milestones": upcoming_milestones,
        },
        "delayed_items": [
            {
                "id": t["id"],
                "title": t["title"],
                "due_date": t["due_date"],
                "assigned_to_name": t["assigned_member"]["name"] if t.get("assigned_member") else "Unassigned",
            }
            for t in all_tasks
            if t["status"] == "Delayed"
        ],
    }

    res = db["weekly_reports"].insert_one(report_doc)
    saved = db["weekly_reports"].find_one({"_id": res.inserted_id})
    return serialize_doc(saved)


def list_weekly_reports(db, project_oid: Any) -> list[dict[str, Any]]:
    docs = list(
        db["weekly_reports"]
        .find({"project_id": project_oid})
        .sort([("generated_at", -1), ("week_number", -1)])
    )
    return serialize_docs(docs)


def get_weekly_report_by_id(db, project_oid: Any, report_id: str) -> dict[str, Any]:
    r_oid = parse_object_id(report_id)
    if not r_oid:
        raise ValidationError("Invalid report ID.")
    doc = db["weekly_reports"].find_one({"_id": r_oid, "project_id": project_oid})
    if not doc:
        raise NotFoundError("Weekly report not found.")
    return serialize_doc(doc)
