"""
Automated Mentor Summaries Service for AETHERIS Faculty Dashboard.

Provides:
- Strict faculty/mentor assignment discovery & access control across users, projects, and teams
- Deterministic progress, delay, blocker, inactivity, and priority classification (zero AI fabrication)
- Deduplicated team-level and individual student monitoring views with honest contribution tracking
- On-demand AI summary generation via shared Groq AI service (`services.groq_service`)
  with source-data hashing to avoid redundant API calls and duplicate MongoDB records
"""

from __future__ import annotations

from datetime import date, datetime, timezone
import hashlib
import json
import logging
from typing import Any, Optional
import uuid

from pydantic import BaseModel, Field

from agents.progress_tracking_agent import ProgressTrackingAgent
from config import Config
from db.mongo import id_match_candidates, serialize_doc, serialize_docs
from services.groq_service import (
    GroqServiceError,
    generate_structured_completion_with_usage,
    get_groq_model_name,
)
from services.llm_types import (
    LLMAuthError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
)

_default_summary_generate_structured = generate_structured_completion_with_usage
from services.milestone_service import (
    AuthError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
    _canonical_project_str,
    format_date,
    today_utc,
    utc_now,
)
from services.mongodb_service import get_mongo_db
from services.token_usage_service import track_agent_tokens

logger = logging.getLogger("Aetheris.FacultyMentorService")

PRIORITY_ORDER = {"high": 3, "medium": 2, "low": 1}
PRIORITY_LABELS = {
    "high": "High Priority",
    "medium": "Medium Priority",
    "low": "Low Priority – On Track",
}
FACULTY_ROLES = {"mentor", "faculty", "admin"}


class MentorSummaryOutput(BaseModel):
    executive_summary: str = Field(default="")
    overall_project_progress: str = Field(default="")
    recently_completed_work: list[str] = Field(default_factory=list)
    pending_work: list[str] = Field(default_factory=list)
    identified_risks: list[str] = Field(default_factory=list)
    reported_blockers: list[str] = Field(default_factory=list)
    attention_assessment: str = Field(default="")
    recommended_faculty_actions: list[str] = Field(default_factory=list)
    suggested_consultation_points: list[str] = Field(default_factory=list)


def _clean_str_list(raw: Any, limit: int = 8) -> list[str]:
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()][:limit]
    if isinstance(raw, str):
        lines = [ln.strip("- •\t ") for ln in raw.splitlines() if ln.strip("- •\t ")]
        return lines[:limit]
    return []


def _parse_iso_dt(raw: Any) -> Optional[datetime]:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    text = str(raw).strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        try:
            d = date.fromisoformat(text[:10])
            return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
        except ValueError:
            return None


def _collect_user_identity_set(user_doc: dict[str, Any]) -> set[str]:
    values: set[str] = set()
    for key in ("raw_id", "_id", "id", "oid_str", "student_id", "legacy_id"):
        val = user_doc.get(key)
        if val is not None and str(val).strip():
            for cand in id_match_candidates(val):
                values.add(str(cand))
            values.add(str(val).strip())
    email = str(user_doc.get("email") or "").strip().lower()
    if email:
        values.add(email)
    return values


def _extract_id_strings(raw: Any) -> set[str]:
    out: set[str] = set()
    if raw is None:
        return out
    items = raw if isinstance(raw, list) else [raw]
    for item in items:
        if item is None:
            continue
        if isinstance(item, dict):
            for k in ("id", "user_id", "student_id", "team_id", "project_id", "_id", "email"):
                v = item.get(k)
                if v is not None and str(v).strip():
                    val = str(v).strip()
                    out.add(val.lower() if k == "email" else val)
        else:
            val = str(item).strip()
            if val:
                out.add(val)
                out.add(val.lower())
    return out


class FacultyMentorService:
    """Service layer for Automated Mentor Summaries on the Faculty Dashboard."""

    def __init__(self, db: Any = None):
        self._db = db

    @property
    def db(self):
        database = self._db if self._db is not None else get_mongo_db()
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable.")
        return database

    def _resolve_authenticated_user(
        self,
        uid: Any,
        *,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        database = self.db
        if not uid and not session_email:
            raise AuthError("Please log in first.")

        or_clauses: list[dict[str, Any]] = []
        if uid is not None and str(uid).strip():
            candidates = id_match_candidates(uid)
            if candidates:
                or_clauses.extend(
                    [
                        {"_id": {"$in": candidates}},
                        {"id": {"$in": candidates}},
                        {"student_id": {"$in": candidates}},
                        {"legacy_id": {"$in": candidates}},
                        {"mysql_id": {"$in": candidates}},
                    ]
                )
        if session_email and isinstance(session_email, str) and session_email.strip():
            or_clauses.append({"email": session_email.strip().lower()})

        if not or_clauses:
            raise AuthError("Please log in first.")

        raw_user = database[Config.MONGODB_COLLECTION_USERS].find_one({"$or": or_clauses})
        if not raw_user:
            raise AuthError("Authenticated user account was not found in MongoDB users.")

        role = str(raw_user.get("role") or "student").strip().lower()
        legacy_id = raw_user.get("legacy_id")
        if legacy_id is None:
            legacy_id = raw_user.get("mysql_id")
        if legacy_id is None and raw_user.get("id") != str(raw_user["_id"]):
            legacy_id = raw_user.get("id")

        canonical_uid = str(raw_user.get("student_id") or raw_user.get("id") or raw_user["_id"])
        return {
            "raw_id": raw_user["_id"],
            "id": canonical_uid,
            "oid_str": str(raw_user["_id"]),
            "student_id": canonical_uid,
            "legacy_id": legacy_id,
            "name": raw_user.get("name", "User"),
            "email": raw_user.get("email", ""),
            "role": role,
            "assigned_students": raw_user.get("assigned_students") or [],
            "assigned_teams": raw_user.get("assigned_teams") or [],
            "assigned_projects": raw_user.get("assigned_projects") or [],
        }

    def _require_faculty_user(
        self,
        faculty_uid: Any,
        *,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        user_doc = self._resolve_authenticated_user(faculty_uid, session_email=session_email)
        if user_doc["role"] not in FACULTY_ROLES:
            raise ForbiddenError("Access denied: faculty or mentor role is required.")
        return user_doc

    def _require_admin_user(
        self,
        admin_uid: Any,
        *,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        user_doc = self._resolve_authenticated_user(admin_uid, session_email=session_email)
        if user_doc["role"] != "admin":
            raise ForbiddenError("Access denied: administrator role is required to manage assignments.")
        return user_doc

    def _canonical_user_id(self, u: dict[str, Any]) -> str:
        return str(u.get("student_id") or u.get("id") or u.get("_id") or "").strip()

    def _dedupe_strs(self, values: Any) -> list[str]:
        out: list[str] = []
        seen: set[str] = set()
        for item in values or []:
            s = str(item or "").strip()
            if s and s not in seen:
                seen.add(s)
                out.append(s)
        return out

    def _resolve_available_teams(
        self,
        database: Any,
        all_projects: list[dict[str, Any]],
        users_by_any_id: Optional[dict[str, dict[str, Any]]] = None,
    ) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
        """
        Derive available teams from explicit `teams` collection (if present) and
        embedded team metadata (`team_profiles`, `team_size`, `team_id`, `team_name`) in `projects`.
        """
        teams_col_name = getattr(Config, "MONGODB_COLLECTION_TEAMS", "teams")
        explicit_by_pid: dict[str, dict[str, Any]] = {}
        explicit_by_tid: dict[str, dict[str, Any]] = {}
        if teams_col_name in database.list_collection_names():
            for t in database[teams_col_name].find({}):
                st = serialize_doc(t) or dict(t)
                tid = str(st.get("team_id") or st.get("id") or st.get("_id") or "").strip()
                pid = str(st.get("project_id") or "").strip()
                if pid:
                    explicit_by_pid[pid] = st
                if tid:
                    explicit_by_tid[tid] = st

        teams_out: list[dict[str, Any]] = []
        teams_map: dict[str, dict[str, Any]] = {}

        for proj in all_projects:
            pid = _canonical_project_str(proj)
            title = proj.get("project_title") or proj.get("title") or "Untitled Project"
            exp_team = explicit_by_pid.get(pid)
            tp = [p for p in (proj.get("team_profiles") or []) if isinstance(p, dict)]
            declared_size = int(proj.get("team_size") or 1)
            is_team = (
                bool(exp_team)
                or len(tp) > 1
                or declared_size > 1
                or bool(proj.get("team_id"))
                or bool(proj.get("team_name"))
            )
            if not is_team:
                continue

            tid = str(
                (exp_team or {}).get("team_id")
                or (exp_team or {}).get("id")
                or proj.get("team_id")
                or f"team_{pid}"
            ).strip()
            tname = (
                str(
                    (exp_team or {}).get("team_name")
                    or (exp_team or {}).get("name")
                    or proj.get("team_name")
                    or ""
                ).strip()
                or f"Team — {title}"
            )
            members = [
                {
                    "id": str(m.get("id") or m.get("user_id") or m.get("student_id") or "").strip(),
                    "name": m.get("name") or "Team Member",
                    "role": m.get("role") or "team member",
                }
                for m in tp
                if m.get("name") or m.get("id")
            ]
            owner_sid = str(proj.get("student_id") or proj.get("owner_id") or "").strip()
            if not members and owner_sid and users_by_any_id:
                owner_doc = users_by_any_id.get(owner_sid)
                if owner_doc:
                    members = [{
                        "id": self._canonical_user_id(owner_doc),
                        "name": owner_doc.get("name") or owner_sid,
                        "role": owner_doc.get("role") or "student",
                    }]

            entry = {
                "team_id": tid,
                "team_name": tname,
                "project_id": pid,
                "project_title": title,
                "owner_id": owner_sid,
                "member_count": max(len(members), declared_size),
                "members": members,
            }
            if tid not in teams_map:
                teams_map[tid] = entry
                teams_out.append(entry)

        # Include any standalone explicit `teams` records whose project wasn't listed
        for tid, st in explicit_by_tid.items():
            if tid not in teams_map:
                entry = {
                    "team_id": tid,
                    "team_name": str(st.get("team_name") or st.get("name") or tid).strip(),
                    "project_id": str(st.get("project_id") or "").strip(),
                    "project_title": str(st.get("project_title") or "").strip(),
                    "owner_id": str(st.get("owner_id") or st.get("student_id") or "").strip(),
                    "member_count": len(st.get("member_ids") or st.get("members") or []) or 1,
                    "members": [],
                }
                teams_map[tid] = entry
                teams_out.append(entry)

        teams_out.sort(key=lambda t: t["team_name"].lower())
        return teams_out, teams_map

    def _get_assigned_context(
        self,
        database: Any,
        faculty_doc: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], list[str], Optional[dict[str, Any]]]:
        """
        Resolve assigned projects and optional `teams` records strictly from
        project-based `faculty_assignments` (`project_ids`) and explicit project advisor links.
        Legacy `student_ids` / `team_ids` are only honored for unmigrated pre-existing docs that lack `project_ids`.
        """
        faculty_ids = _collect_user_identity_set(faculty_doc)

        fa_col_name = getattr(Config, "MONGODB_COLLECTION_FACULTY_ASSIGNMENTS", "faculty_assignments")
        fa_doc = database[fa_col_name].find_one({"faculty_id": {"$in": list(faculty_ids)}})

        use_legacy_links = bool(fa_doc and "project_ids" not in fa_doc) or not fa_doc

        canonical_student_ids: list[str] = []
        assigned_student_ids: set[str] = set()
        assigned_team_ids: set[str] = set()
        if use_legacy_links:
            if fa_doc:
                canonical_student_ids.extend(self._dedupe_strs(fa_doc.get("student_ids")))
                assigned_student_ids |= _extract_id_strings(fa_doc.get("student_ids"))
                assigned_team_ids |= _extract_id_strings(fa_doc.get("team_ids"))
            assigned_student_ids |= _extract_id_strings(faculty_doc.get("assigned_students"))
            assigned_team_ids |= _extract_id_strings(faculty_doc.get("assigned_teams"))
            for sid in _extract_id_strings(faculty_doc.get("assigned_students")):
                if sid not in canonical_student_ids:
                    canonical_student_ids.append(sid)

        assigned_project_ids = _extract_id_strings(
            (fa_doc or {}).get("project_ids")
        ) | _extract_id_strings(faculty_doc.get("assigned_projects"))

        if use_legacy_links:
            # Resolve legacy direct mentor_id/faculty_id links on users only when no project-based assignment overrides
            for u in database[Config.MONGODB_COLLECTION_USERS].find(
                {"role": {"$nin": ["mentor", "faculty", "admin"]}},
                {"_id": 1, "id": 1, "student_id": 1, "legacy_id": 1, "mysql_id": 1, "mentor_id": 1, "faculty_id": 1, "advisor_id": 1, "email": 1},
            ):
                u_identities = _extract_id_strings([u.get("_id"), u.get("id"), u.get("student_id"), u.get("legacy_id"), u.get("mysql_id")])
                direct_mentor = False
                for ffield in ("mentor_id", "faculty_id", "advisor_id"):
                    if _extract_id_strings(u.get(ffield)).intersection(faculty_ids):
                        direct_mentor = True
                        break
                if direct_mentor or u_identities.intersection(assigned_student_ids):
                    assigned_student_ids.update(u_identities)
                    cid = self._canonical_user_id(u)
                    if cid and cid not in canonical_student_ids:
                        canonical_student_ids.append(cid)

        # Load `teams` metadata mapped by project_id
        team_by_project_id: dict[str, dict[str, Any]] = {}
        assigned_team_project_ids: set[str] = set()
        teams_col_name = getattr(Config, "MONGODB_COLLECTION_TEAMS", "teams")
        all_teams = list(database[teams_col_name].find({})) if teams_col_name in database.list_collection_names() else []
        for t in all_teams:
            t_pid = str(t.get("project_id") or "").strip()
            t_id = str(t.get("team_id") or t.get("id") or t.get("_id") or "").strip()
            t_name = str(t.get("team_name") or t.get("name") or "").strip()
            if t_pid:
                team_by_project_id[t_pid] = serialize_doc(t) or t

            if use_legacy_links:
                mentor_refs = _extract_id_strings(
                    [t.get("mentor_id"), t.get("faculty_id"), t.get("advisor_id"), t.get("supervisor_id")]
                )
                t_keys = {k for k in (t_id, t_name, str(t.get("_id") or "")) if k}
                if mentor_refs.intersection(faculty_ids) or t_keys.intersection(assigned_team_ids):
                    if t_id:
                        assigned_team_ids.add(t_id)
                    if t_pid:
                        assigned_team_project_ids.add(t_pid)

        all_projects = list(database[Config.MONGODB_COLLECTION_PROJECTS].find({}))
        matched_projects: list[dict[str, Any]] = []
        seen_pids: set[str] = set()

        for proj in all_projects:
            pid = _canonical_project_str(proj)
            if pid in seen_pids:
                continue

            proj_mentor_refs = _extract_id_strings(
                [
                    proj.get("mentor_id"),
                    proj.get("faculty_id"),
                    proj.get("advisor_id"),
                    proj.get("supervisor_id"),
                    proj.get("mentor_ids"),
                    proj.get("faculty_ids"),
                ]
            )
            is_assigned = bool(
                proj_mentor_refs.intersection(faculty_ids)
                or pid in assigned_project_ids
                or str(proj.get("_id")) in assigned_project_ids
            )
            if not is_assigned and use_legacy_links:
                proj_team_refs = _extract_id_strings([proj.get("team_id"), proj.get("team_name"), f"team_{pid}"])
                proj_student_refs = _extract_id_strings(
                    [
                        proj.get("student_id"),
                        proj.get("owner_id"),
                        proj.get("lead_id"),
                        proj.get("member_ids"),
                        proj.get("members"),
                        proj.get("team_member_ids"),
                    ]
                )
                for tp in proj.get("team_profiles") or []:
                    if isinstance(tp, dict):
                        proj_student_refs.update(_extract_id_strings([tp.get("id"), tp.get("user_id"), tp.get("student_id")]))
                is_assigned = bool(
                    pid in assigned_team_project_ids
                    or proj_team_refs.intersection(assigned_team_ids)
                    or proj_student_refs.intersection(assigned_student_ids)
                )

            if is_assigned:
                seen_pids.add(pid)
                matched_projects.append(proj)

        return matched_projects, team_by_project_id, self._dedupe_strs(canonical_student_ids), serialize_doc(fa_doc)

    def _get_assigned_projects(
        self,
        database: Any,
        faculty_doc: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
        """Resolve projects and optional `teams` records strictly assigned to this faculty member."""
        matched_projects, team_by_project_id, _sids, _fa_doc = self._get_assigned_context(database, faculty_doc)
        return matched_projects, team_by_project_id

    def _compute_last_activity(
        self,
        *,
        proj_doc: dict[str, Any],
        snapshot: dict[str, Any],
        checkins: list[dict[str, Any]],
        reference_date: Optional[date] = None,
    ) -> tuple[Optional[str], Optional[int]]:
        """Derive latest verifiable timestamp across activity, tasks, milestones, and check-ins."""
        timestamps: list[tuple[datetime, str]] = []
        for ev in snapshot.get("activity_feed") or []:
            dt = _parse_iso_dt(ev.get("timestamp"))
            if dt:
                timestamps.append((dt, str(ev.get("timestamp"))))
        for t in snapshot.get("tasks") or []:
            for fld in ("updated_at", "completed_at", "start_date"):
                dt = _parse_iso_dt(t.get(fld))
                if dt:
                    timestamps.append((dt, str(t.get(fld))))
        for m in snapshot.get("milestones") or []:
            for fld in ("updated_at", "created_at"):
                dt = _parse_iso_dt(m.get(fld))
                if dt:
                    timestamps.append((dt, str(m.get(fld))))
        for chk in checkins:
            dt = _parse_iso_dt(chk.get("updated_at") or chk.get("created_at"))
            if dt:
                timestamps.append((dt, str(chk.get("updated_at") or chk.get("created_at"))))

        if not timestamps:
            # No activity/task/milestone timestamps exist; check project timestamps only as reference metadata
            proj_ts = proj_doc.get("updated_at") or proj_doc.get("created_at")
            return (str(proj_ts) if proj_ts else None), None

        timestamps.sort(key=lambda pair: pair[0], reverse=True)
        latest_dt, latest_str = timestamps[0]
        ref_d = today_utc(reference_date)
        days_since = max(0, (ref_d - latest_dt.date()).days)
        return latest_str, days_since

    def _classify_priority(
        self,
        *,
        proj_doc: dict[str, Any],
        snapshot: dict[str, Any],
        checkins: list[dict[str, Any]],
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        """
        Deterministic, transparent rule-based priority classifier.
        Never fabricates risk or claims inactivity when activity/task history is absent.
        """
        today = today_utc(reference_date)
        task_stats = snapshot["task_stats"]
        milestone_stats = snapshot["milestone_stats"]
        pva = snapshot["planned_vs_actual"]
        delays = snapshot["delays"]
        blockers = snapshot.get("blockers") or []
        risks = snapshot.get("risks") or {}
        activity_feed = snapshot.get("activity_feed") or []
        progress_reports = snapshot.get("progress_reports") or []

        total_tasks = int(task_stats.get("total") or 0)
        completed_tasks = int(task_stats.get("completed") or 0)
        in_progress_tasks = int(task_stats.get("ongoing") or task_stats.get("in_progress") or 0)
        pending_tasks = int(task_stats.get("pending") or 0)
        overdue_tasks = int(task_stats.get("overdue") or 0)
        blocked_tasks = int(task_stats.get("blocked") or 0)
        delayed_milestones = int(milestone_stats.get("delayed") or 0)
        total_milestones = int(milestone_stats.get("total") or 0)
        overall_pct = float(snapshot.get("overall_completion_pct") or 0.0)
        health_status = str((snapshot.get("health") or {}).get("status") or "On Track")
        gap_pct = max(0.0, -float(pva.get("variance_pct") or 0.0))
        remaining_days = pva.get("remaining_days")

        active_blockers_count = max(len(blockers), blocked_tasks)
        high_crit_blockers = sum(
            1 for b in blockers if str(b.get("severity") or "").lower() in ("high", "critical")
        )
        high_crit_risks = int(risks.get("high_critical_count") or 0)

        # Upcoming deadlines within 7 days for incomplete tasks
        approaching_deadlines = 0
        for t in snapshot.get("tasks") or []:
            if t.get("status") != "Completed" and not t.get("is_overdue") and t.get("due_date"):
                dt = _parse_iso_dt(t.get("due_date"))
                if dt and 0 <= (dt.date() - today).days <= 7:
                    approaching_deadlines += 1

        last_activity_at, inactivity_days = self._compute_last_activity(
            proj_doc=proj_doc, snapshot=snapshot, checkins=checkins, reference_date=today
        )

        # Strictly require tangible project/task/milestone/activity records before judging pace/inactivity
        has_sufficient_data = (
            total_tasks > 0
            or total_milestones > 0
            or len(activity_feed) > 0
            or len(progress_reports) > 0
            or len(checkins) > 0
        )

        is_completed = total_tasks > 0 and completed_tasks == total_tasks and (
            total_milestones == 0 or int(milestone_stats.get("completed") or 0) == total_milestones
        )
        past_final_deadline = (
            remaining_days is not None and remaining_days < 0 and not is_completed
        )
        significant_inactivity = (
            has_sufficient_data
            and not is_completed
            and inactivity_days is not None
            and inactivity_days >= 14
        )
        moderate_inactivity = (
            has_sufficient_data
            and not is_completed
            and inactivity_days is not None
            and inactivity_days >= 7
        )

        reasons: list[str] = []
        high_triggers = 0
        medium_triggers = 0

        if not has_sufficient_data:
            reasons.append(
                "Insufficient task, milestone, or activity data recorded yet; verify project onboarding and initial planning."
            )
            medium_triggers += 1
        elif is_completed:
            reasons.append(f"All {total_tasks} task(s) and milestones are completed (100%).")
        else:
            # High priority triggers
            if delayed_milestones >= 1:
                ms_titles = ", ".join(m.get("title", "Milestone") for m in (delays.get("delayed_milestones") or [])[:2])
                reasons.append(f"{delayed_milestones} delayed milestone(s)" + (f" ({ms_titles})" if ms_titles else "") + ".")
                high_triggers += 2
            if overdue_tasks >= 2:
                ot_titles = ", ".join(t.get("title", "Task") for t in (delays.get("overdue_tasks") or [])[:2])
                reasons.append(f"{overdue_tasks} overdue task(s)" + (f" ({ot_titles})" if ot_titles else "") + ".")
                high_triggers += 2
            if high_crit_blockers >= 1 or active_blockers_count >= 2:
                reasons.append(
                    f"{active_blockers_count} unresolved technical blocker(s)"
                    + (f" ({high_crit_blockers} high/critical severity)" if high_crit_blockers else "")
                    + "."
                )
                high_triggers += 2
            if past_final_deadline:
                reasons.append(f"Project is {abs(int(remaining_days))} day(s) past target deadline with pending work.")
                high_triggers += 2
            if gap_pct >= 25.0:
                reasons.append(f"Actual progress ({overall_pct:.1f}%) trails planned schedule by {gap_pct:.1f}%.")
                high_triggers += 1
            if significant_inactivity:
                reasons.append(f"No recorded task or check-in activity in the last {inactivity_days} day(s).")
                high_triggers += 1
            if health_status == "Delayed" and high_triggers == 0:
                reasons.append("Deterministic schedule health is classified as Delayed.")
                high_triggers += 1

            # Medium priority triggers
            if overdue_tasks == 1:
                ot_title = (delays.get("overdue_tasks") or [{}])[0].get("title", "Task")
                reasons.append(f"1 overdue task requiring follow-up ({ot_title}).")
                medium_triggers += 2
            if active_blockers_count == 1 and high_crit_blockers == 0:
                b_title = blockers[0].get("title") if blockers else "Blocked task"
                reasons.append(f"1 active blocker reported ({b_title}).")
                medium_triggers += 2
            if high_crit_risks >= 1:
                reasons.append(f"{high_crit_risks} high/critical open project risk(s) flagged.")
                medium_triggers += 1
            if 10.0 <= gap_pct < 25.0:
                reasons.append(f"Progress ({overall_pct:.1f}%) lags planned schedule by {gap_pct:.1f}%.")
                medium_triggers += 1
            if approaching_deadlines >= 1 and overall_pct < 80.0:
                reasons.append(f"{approaching_deadlines} incomplete task(s) due within 7 days.")
                medium_triggers += 1
            if (pending_tasks + in_progress_tasks) >= 3 and completed_tasks == 0 and (pva.get("elapsed_days") or 0) >= 7:
                reasons.append(f"{pending_tasks} pending and {in_progress_tasks} in-progress tasks with 0 completed after {pva.get('elapsed_days')} elapsed day(s).")
                medium_triggers += 1
            if moderate_inactivity and not significant_inactivity:
                reasons.append(f"No recorded activity for {inactivity_days} day(s).")
                medium_triggers += 1
            if health_status == "At Risk" and high_triggers == 0 and medium_triggers == 0:
                reasons.append("Project schedule health is classified as At Risk.")
                medium_triggers += 1

        if high_triggers > 0:
            level = "high"
            actions = [
                "Immediate faculty consultation",
                "Review project progress",
                "Help resolve blockers",
                "Reassess task allocation and deadlines",
            ]
            needs_consultation = True
            consultation_reason = reasons[0] if reasons else "Critical delays or blockers require faculty intervention."
        elif medium_triggers > 0:
            level = "medium"
            if not has_sufficient_data:
                actions = [
                    "Schedule an initial onboarding check-in",
                    "Confirm milestone setup and task breakdown",
                    "Verify initial technical plan",
                ]
                consultation_reason = "Insufficient tracking data recorded yet; verify milestone & task setup."
            else:
                actions = [
                    "Schedule a consultation",
                    "Review pending tasks",
                    "Provide technical guidance",
                ]
                consultation_reason = reasons[0] if reasons else "Slow progress or pending tasks need follow-up."
            needs_consultation = True
        else:
            level = "low"
            if not reasons:
                reasons.append(
                    f"Milestones and tasks are progressing on schedule ({overall_pct:.1f}% complete, no active blockers or overdue items)."
                )
            actions = [
                "Routine monitoring",
                "Continue existing guidance",
            ]
            needs_consultation = False
            consultation_reason = ""

        # Priority score strictly orders high > medium > low cleanly
        tier_base = PRIORITY_ORDER[level] * 100
        severity_bonus = min(
            99,
            delayed_milestones * 15
            + overdue_tasks * 10
            + active_blockers_count * 12
            + int(round(gap_pct / 2.0))
            + (10 if past_final_deadline else 0)
            + (5 if not has_sufficient_data else 0),
        )

        return {
            "priority_level": level,
            "priority_label": PRIORITY_LABELS[level],
            "priority_score": tier_base + severity_bonus,
            "priority_reasons": reasons,
            "recommended_actions": actions,
            "needs_consultation": needs_consultation,
            "consultation_reason": consultation_reason,
            "has_sufficient_data": has_sufficient_data,
            "last_activity_at": last_activity_at,
            "inactivity_days": inactivity_days,
        }

    def _evaluate_project_bundle(
        self,
        database: Any,
        proj_doc: dict[str, Any],
        team_by_project_id: dict[str, dict[str, Any]],
        faculty_id: str,
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        """Builds full grounded monitoring state for one project/team."""
        pid = _canonical_project_str(proj_doc)
        agent = ProgressTrackingAgent(database)
        snapshot = agent.evaluate_project_progress(proj_doc, reference_date=reference_date)

        chk_col = getattr(Config, "MONGODB_COLLECTION_STUDENT_CHECKINS", "student_checkins")
        checkins = serialize_docs(
            list(database[chk_col].find({"project_id": pid}).sort("created_at", -1).limit(5))
        )

        classification = self._classify_priority(
            proj_doc=proj_doc, snapshot=snapshot, checkins=checkins, reference_date=reference_date
        )

        # Team metadata & members (strictly from MongoDB records; exclude assigned faculty/mentors)
        team_doc = team_by_project_id.get(pid) or {}
        team_workload = snapshot.get("team_workload") or {}
        members = [
            m for m in (team_workload.get("members") or [])
            if str(m.get("role") or "").strip().lower() not in FACULTY_ROLES
            and str(m.get("id") or "").strip() != str(faculty_id)
        ]
        owner_sid = str(proj_doc.get("student_id") or proj_doc.get("owner_id") or "").strip()

        # Ensure owner is represented safely if member list was empty (including unresolved legacy IDs)
        if not members and owner_sid:
            owner_candidates = id_match_candidates(owner_sid)
            owner_user = database[Config.MONGODB_COLLECTION_USERS].find_one(
                {
                    "$or": [
                        {"_id": {"$in": owner_candidates}},
                        {"id": {"$in": owner_candidates}},
                        {"student_id": {"$in": owner_candidates}},
                        {"legacy_id": {"$in": owner_candidates}},
                        {"mysql_id": {"$in": owner_candidates}},
                    ]
                },
                {"password_hash": 0},
            )
            owner_tasks = [
                t for t in (snapshot.get("tasks") or [])
                if str(t.get("assigned_to") or "").strip() == owner_sid
            ]
            assigned_cnt = len(owner_tasks)
            completed_cnt = sum(1 for t in owner_tasks if t.get("status") == "Completed")
            ongoing_cnt = sum(1 for t in owner_tasks if t.get("status") in ("In Progress", "In Review"))
            blocked_cnt = sum(1 for t in owner_tasks if t.get("status") == "Blocked")
            overdue_cnt = sum(1 for t in owner_tasks if t.get("is_overdue"))
            pending_cnt = max(0, assigned_cnt - completed_cnt - ongoing_cnt - blocked_cnt)
            total_project_tasks = int((snapshot.get("task_stats") or {}).get("total") or 0)
            contrib_pct = round((completed_cnt / total_project_tasks) * 100.0, 1) if total_project_tasks > 0 and assigned_cnt > 0 else 0.0
            workload_pct = round((assigned_cnt / total_project_tasks) * 100.0, 1) if total_project_tasks > 0 else 0.0

            if owner_user and str(owner_user.get("role") or "student").strip().lower() not in FACULTY_ROLES:
                canonical_owner = str(owner_user.get("student_id") or owner_user.get("id") or owner_sid)
                members = [{
                    "id": canonical_owner,
                    "name": owner_user.get("name") or canonical_owner,
                    "email": owner_user.get("email") or "",
                    "role": owner_user.get("role") or "student",
                    "skills": list(owner_user.get("skills") or []),
                    "is_account_user": True,
                    "is_unresolved_legacy_owner": False,
                    "assigned_tasks": assigned_cnt,
                    "completed_tasks": completed_cnt,
                    "pending_tasks": pending_cnt,
                    "in_progress_tasks": ongoing_cnt,
                    "blocked_tasks": blocked_cnt,
                    "overdue_tasks": overdue_cnt,
                    "workload_pct": workload_pct,
                    "contribution_pct": contrib_pct,
                }]
            elif not owner_user:
                legacy_name = str(proj_doc.get("student_name") or "").strip() or f"Legacy Student ({owner_sid})"
                members = [{
                    "id": owner_sid,
                    "name": legacy_name,
                    "email": str(proj_doc.get("student_email") or "").strip(),
                    "role": "student",
                    "skills": list(proj_doc.get("student_skills") or []),
                    "is_account_user": False,
                    "is_unresolved_legacy_owner": True,
                    "assigned_tasks": assigned_cnt,
                    "completed_tasks": completed_cnt,
                    "pending_tasks": pending_cnt,
                    "in_progress_tasks": ongoing_cnt,
                    "blocked_tasks": blocked_cnt,
                    "overdue_tasks": overdue_cnt,
                    "workload_pct": workload_pct,
                    "contribution_pct": contrib_pct,
                }]

        for m in members:
            if m.get("is_unresolved_legacy_owner"):
                if int(m.get("assigned_tasks") or 0) == 0:
                    m["contribution_note"] = (
                        f"Legacy student identifier '{m.get('id')}' has no matching registered account in users, "
                        "and no tasks are explicitly assigned to this ID; absence of task assignment does not indicate lack of contribution."
                    )
                else:
                    m["contribution_note"] = (
                        f"{m['completed_tasks']}/{m['assigned_tasks']} assigned task(s) completed "
                        f"(legacy owner ID '{m.get('id')}' is not linked to a registered user account)."
                    )
            elif int(m.get("assigned_tasks") or 0) == 0:
                m["contribution_note"] = (
                    "No tasks explicitly assigned to this member in task records; "
                    "absence of task assignment does not indicate lack of contribution."
                )
            else:
                m["contribution_note"] = (
                    f"{m['completed_tasks']}/{m['assigned_tasks']} assigned task(s) completed."
                )

        is_team = len(members) > 1 or bool(team_doc) or bool(proj_doc.get("team_name")) or int(proj_doc.get("team_size") or 1) > 1
        team_id = str(team_doc.get("team_id") or team_doc.get("id") or proj_doc.get("team_id") or f"team_{pid}")
        team_name = (
            str(team_doc.get("team_name") or team_doc.get("name") or proj_doc.get("team_name") or "").strip()
            or (f"Team — {proj_doc.get('project_title') or proj_doc.get('title') or pid}" if is_team else "Individual Project")
        )

        # Pick current active milestone cleanly
        milestones_list = snapshot.get("milestones") or []
        active_ms = next(
            (m for m in milestones_list if m.get("status") in ("Delayed", "In Progress", "Not Started")),
            milestones_list[0] if milestones_list else None,
        )

        source_payload = {
            "project_id": pid,
            "updated_at": proj_doc.get("updated_at"),
            "overall_pct": snapshot["overall_completion_pct"],
            "task_stats": snapshot["task_stats"],
            "milestone_stats": snapshot["milestone_stats"],
            "blockers": [b.get("blocker_id") for b in (snapshot.get("blockers") or [])],
            "last_activity": classification["last_activity_at"],
            "priority": classification["priority_level"],
        }
        source_data_hash = hashlib.sha256(
            json.dumps(source_payload, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()

        msum_col = getattr(Config, "MONGODB_COLLECTION_MENTOR_SUMMARIES", "mentor_summaries")
        persisted_summary = serialize_doc(
            database[msum_col].find_one(
                {"faculty_id": str(faculty_id), "entity_type": "team", "entity_key": team_id}
            )
        )

        project_title = proj_doc.get("project_title") or proj_doc.get("title") or "Untitled Project"
        task_stats = snapshot["task_stats"]
        milestone_stats = snapshot["milestone_stats"]

        return {
            "team_id": team_id,
            "team_name": team_name,
            "is_team": is_team,
            "project_id": pid,
            "project_title": project_title,
            "project_description": proj_doc.get("problem_statement") or proj_doc.get("description") or "",
            "domain": proj_doc.get("domain") or "",
            "academic_level": proj_doc.get("academic_level") or "",
            "owner_student_id": owner_sid,
            "members": members,
            "member_names": [m["name"] for m in members if m.get("name")],
            "overall_progress": float(snapshot["overall_completion_pct"]),
            "health": snapshot["health"],
            "current_milestone": active_ms.get("title") if active_ms else None,
            "milestone_stats": milestone_stats,
            "milestones": milestones_list,
            "task_stats": task_stats,
            "completed_tasks_count": int(task_stats.get("completed") or 0),
            "in_progress_tasks_count": int(task_stats.get("ongoing") or task_stats.get("in_progress") or 0),
            "pending_tasks_count": int(task_stats.get("pending") or 0),
            "blocked_tasks_count": int(task_stats.get("blocked") or 0),
            "overdue_tasks_count": int(task_stats.get("overdue") or 0),
            "delayed_milestones_count": int(milestone_stats.get("delayed") or 0),
            "active_blockers_count": len(snapshot.get("blockers") or []),
            "tasks": snapshot.get("tasks") or [],
            "delays": snapshot.get("delays") or {},
            "blockers": snapshot.get("blockers") or [],
            "risks": snapshot.get("risks") or {},
            "planned_vs_actual": snapshot.get("planned_vs_actual") or {},
            "recent_activity": (snapshot.get("activity_feed") or [])[:15],
            "previous_reports": (snapshot.get("progress_reports") or [])[:5],
            "weekly_reports": (snapshot.get("weekly_reports") or [])[:5],
            "checkins": checkins,
            "team_workload": team_workload,
            "unassigned_tasks_count": int(team_workload.get("unassigned_tasks_count") or 0),
            **classification,
            "main_issue": classification["priority_reasons"][0] if classification["priority_reasons"] else "",
            "last_updated": proj_doc.get("updated_at") or classification["last_activity_at"],
            "source_data_hash": source_data_hash,
            "latest_summary": persisted_summary,
            "summary_is_stale": bool(
                persisted_summary and persisted_summary.get("source_data_hash") != source_data_hash
            ),
        }

    def _build_student_records(self, bundles: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Project assigned project bundles into deduplicated student monitoring entries."""
        students_by_key: dict[str, dict[str, Any]] = {}
        email_to_key: dict[str, str] = {}

        for b in bundles:
            for member in b["members"]:
                sid = str(member.get("id") or "").strip()
                email_key = str(member.get("email") or "").strip().lower()
                if not sid and not email_key:
                    continue
                dedupe_key = email_to_key.get(email_key) if email_key and email_key in email_to_key else (sid or email_key)
                if email_key and dedupe_key not in email_to_key:
                    email_to_key[email_key] = dedupe_key

                assigned_t = int(member.get("assigned_tasks") or 0)
                completed_t = int(member.get("completed_tasks") or 0)
                in_progress_t = int(member.get("in_progress_tasks") or 0)
                pending_t = int(member.get("pending_tasks") or 0)
                overdue_t = int(member.get("overdue_tasks") or 0)

                existing = students_by_key.get(dedupe_key)
                proj_ids = list(existing.get("project_ids") or []) if existing else []
                proj_titles = list(existing.get("project_titles") or []) if existing else []
                if b["project_id"] not in proj_ids:
                    proj_ids.append(b["project_id"])
                if b["project_title"] not in proj_titles:
                    proj_titles.append(b["project_title"])

                student_entry = {
                    "student_id": sid or dedupe_key,
                    "student_name": member.get("name") or sid,
                    "student_email": member.get("email") or "",
                    "member_role": member.get("role") or "student",
                    "is_account_user": bool(member.get("is_account_user")),
                    "project_id": b["project_id"],
                    "project_title": b["project_title"],
                    "project_ids": proj_ids,
                    "project_titles": proj_titles,
                    "team_id": b["team_id"],
                    "team_name": b["team_name"],
                    "is_team": b["is_team"],
                    "team_members": b["member_names"],
                    "overall_progress": b["overall_progress"],
                    "current_milestone": b["current_milestone"],
                    "pending_tasks": b["pending_tasks_count"],
                    "in_progress_tasks": b["in_progress_tasks_count"],
                    "completed_tasks": b["completed_tasks_count"],
                    "blocked_tasks": b["blocked_tasks_count"],
                    "overdue_tasks": b["overdue_tasks_count"],
                    "delayed_milestones": b["delayed_milestones_count"],
                    "active_blockers_count": b["active_blockers_count"],
                    "member_contribution": {
                        "assigned_tasks": assigned_t,
                        "completed_tasks": completed_t,
                        "in_progress_tasks": in_progress_t,
                        "pending_tasks": pending_t,
                        "overdue_tasks": overdue_t,
                        "contribution_pct": float(member.get("contribution_pct") or 0.0),
                        "workload_pct": float(member.get("workload_pct") or 0.0),
                        "note": member.get("contribution_note") or "",
                    },
                    "last_activity": b["last_activity_at"],
                    "priority_level": b["priority_level"],
                    "priority_label": b["priority_label"],
                    "priority_score": b["priority_score"],
                    "priority_reasons": b["priority_reasons"],
                    "recommended_actions": b["recommended_actions"],
                    "needs_consultation": b["needs_consultation"],
                    "consultation_reason": b["consultation_reason"],
                    "has_sufficient_data": b["has_sufficient_data"],
                    "main_issue": b["main_issue"],
                    "latest_summary": b["latest_summary"],
                    "summary_is_stale": b["summary_is_stale"],
                }

                if not existing:
                    students_by_key[dedupe_key] = student_entry
                elif student_entry["priority_score"] > existing["priority_score"]:
                    students_by_key[dedupe_key] = student_entry
                else:
                    existing["project_ids"] = proj_ids
                    existing["project_titles"] = proj_titles

        students = list(students_by_key.values())
        students.sort(key=lambda s: (-s["priority_score"], s["overall_progress"], s["student_name"].lower()))
        return students

    def get_faculty_overview(
        self,
        faculty_uid: Any,
        *,
        session_email: Optional[str] = None,
        priority_filter: Optional[str] = None,
        search: Optional[str] = None,
        consultation_only: bool = False,
        on_track_only: bool = False,
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        """Returns aggregated Faculty Automated Mentor Summaries overview strictly for assigned students/teams."""
        database = self.db
        faculty_doc = self._require_faculty_user(faculty_uid, session_email=session_email)
        faculty_id = str(faculty_doc["id"])

        projects, team_by_pid, assigned_student_ids, fa_doc = self._get_assigned_context(database, faculty_doc)
        bundles = [
            self._evaluate_project_bundle(
                database, proj, team_by_pid, faculty_id, reference_date=reference_date
            )
            for proj in projects
        ]
        bundles.sort(key=lambda b: (-b["priority_score"], b["overall_progress"], b["team_name"].lower()))

        students_all = self._build_student_records(bundles)
        existing_student_keys = {str(s.get("student_id") or "").strip() for s in students_all}
        for b in bundles:
            for m in b.get("members") or []:
                existing_student_keys.add(str(m.get("id") or "").strip())

        # Include assigned students who have not created a project yet without fabricating projects
        for sid in assigned_student_ids:
            if sid in existing_student_keys:
                continue
            stu_doc = self._find_user_by_any_id(database, sid)
            if not stu_doc or str(stu_doc.get("role") or "student").strip().lower() in FACULTY_ROLES:
                continue
            canon_sid = self._canonical_user_id(stu_doc)
            if canon_sid in existing_student_keys:
                continue
            existing_student_keys.add(canon_sid)
            reason = "Student has no projects created yet; verify onboarding and initial project planning."
            students_all.append({
                "student_id": canon_sid,
                "student_name": stu_doc.get("name") or canon_sid,
                "student_email": stu_doc.get("email") or "",
                "member_role": stu_doc.get("role") or "student",
                "is_account_user": True,
                "project_id": "",
                "project_title": "No Project Created Yet",
                "team_id": "",
                "team_name": "Individual (Pending Project)",
                "is_team": False,
                "team_members": [stu_doc.get("name") or canon_sid],
                "overall_progress": 0.0,
                "current_milestone": None,
                "pending_tasks": 0,
                "completed_tasks": 0,
                "overdue_tasks": 0,
                "delayed_milestones": 0,
                "active_blockers_count": 0,
                "member_contribution": {
                    "assigned_tasks": 0,
                    "completed_tasks": 0,
                    "pending_tasks": 0,
                    "overdue_tasks": 0,
                    "contribution_pct": 0.0,
                    "workload_pct": 0.0,
                    "note": "No project or task records exist for this student yet.",
                },
                "last_activity": stu_doc.get("updated_at") or stu_doc.get("created_at"),
                "priority_level": "medium",
                "priority_label": PRIORITY_LABELS["medium"],
                "priority_score": 40,
                "priority_reasons": [reason],
                "recommended_actions": [
                    "Schedule initial onboarding consultation",
                    "Guide student to register their project workspace",
                ],
                "needs_consultation": True,
                "consultation_reason": reason,
                "has_sufficient_data": False,
                "main_issue": reason,
                "latest_summary": None,
                "summary_is_stale": False,
            })

        students_all.sort(key=lambda s: (-s["priority_score"], s["overall_progress"], s["student_name"].lower()))

        # Summary card metrics calculated strictly from actual assigned MongoDB records
        total_assigned_students = len(students_all)
        total_project_teams = len(bundles)
        high_priority_count = sum(1 for b in bundles if b["priority_level"] == "high")
        medium_priority_count = sum(1 for b in bundles if b["priority_level"] == "medium")
        needs_consultation_count = sum(1 for b in bundles if b["needs_consultation"])
        on_track_count = sum(1 for b in bundles if b["priority_level"] == "low")

        # Dedicated Faculty Priority Sections (before optional table search filtering)
        teams_requiring_attention = [
            {
                "team_id": b["team_id"],
                "team_name": b["team_name"],
                "is_team": b["is_team"],
                "student_names": b["member_names"],
                "project_id": b["project_id"],
                "project_title": b["project_title"],
                "priority_level": b["priority_level"],
                "priority_label": b["priority_label"],
                "priority_score": b["priority_score"],
                "progress_pct": b["overall_progress"],
                "main_issue": b["main_issue"],
                "priority_reasons": b["priority_reasons"],
                "recommended_action": b["recommended_actions"][0] if b["recommended_actions"] else "Review project",
                "recommended_actions": b["recommended_actions"],
                "last_updated": b["last_updated"],
                "latest_summary": b["latest_summary"],
            }
            for b in bundles
            if b["priority_level"] in ("high", "medium")
        ]

        needs_consultation = [
            {
                "entity_type": "team" if b["is_team"] else "student",
                "team_id": b["team_id"],
                "team_name": b["team_name"],
                "student_names": b["member_names"],
                "owner_student_id": b["owner_student_id"],
                "project_id": b["project_id"],
                "project_title": b["project_title"],
                "priority_level": b["priority_level"],
                "priority_label": b["priority_label"],
                "progress_pct": b["overall_progress"],
                "consultation_reason": b["consultation_reason"],
                "recommended_actions": b["recommended_actions"],
                "last_activity": b["last_activity_at"],
            }
            for b in bundles
            if b["needs_consultation"]
        ]

        def _matches_filters(item: dict[str, Any], is_student: bool) -> bool:
            p_lvl = item["priority_level"]
            if priority_filter and p_lvl != priority_filter.lower():
                return False
            if consultation_only and not item.get("needs_consultation"):
                return False
            if on_track_only and p_lvl != "low":
                return False
            if search:
                q = search.strip().lower()
                haystack = " ".join([
                    str(item.get("student_name") or ""),
                    str(item.get("student_id") or ""),
                    str(item.get("team_name") or ""),
                    str(item.get("project_title") or ""),
                    " ".join(item.get("team_members" if is_student else "member_names") or []),
                ]).lower()
                if q not in haystack:
                    return False
            return True

        filtered_teams = [b for b in bundles if _matches_filters(b, is_student=False)]
        filtered_students = [s for s in students_all if _matches_filters(s, is_student=True)]

        # Compact table-friendly team representations (full task/report lists fetched on detail endpoints)
        compact_teams = [
            {
                key: b[key]
                for key in (
                    "team_id",
                    "team_name",
                    "is_team",
                    "project_id",
                    "project_title",
                    "domain",
                    "academic_level",
                    "owner_student_id",
                    "members",
                    "member_names",
                    "overall_progress",
                    "health",
                    "current_milestone",
                    "milestone_stats",
                    "task_stats",
                    "completed_tasks_count",
                    "in_progress_tasks_count",
                    "pending_tasks_count",
                    "blocked_tasks_count",
                    "overdue_tasks_count",
                    "delayed_milestones_count",
                    "active_blockers_count",
                    "last_activity_at",
                    "inactivity_days",
                    "has_sufficient_data",
                    "priority_level",
                    "priority_label",
                    "priority_score",
                    "priority_reasons",
                    "recommended_actions",
                    "needs_consultation",
                    "consultation_reason",
                    "main_issue",
                    "last_updated",
                    "source_data_hash",
                    "latest_summary",
                    "summary_is_stale",
                )
            }
            for b in filtered_teams
        ]

        summary_timestamps = [
            str(b["latest_summary"].get("generated_at") or b["latest_summary"].get("updated_at"))
            for b in bundles
            if b.get("latest_summary")
        ]
        last_generated_at = max(summary_timestamps) if summary_timestamps else None

        return {
            "faculty_profile": {
                "id": faculty_id,
                "name": faculty_doc.get("name"),
                "email": faculty_doc.get("email"),
                "role": faculty_doc.get("role"),
            },
            "overview_cards": {
                "total_assigned_students": total_assigned_students,
                "total_project_teams": total_project_teams,
                "high_priority_count": high_priority_count,
                "medium_priority_count": medium_priority_count,
                "needs_consultation_count": needs_consultation_count,
                "on_track_count": on_track_count,
            },
            "teams": compact_teams,
            "students": filtered_students,
            "teams_requiring_attention": teams_requiring_attention,
            "needs_consultation": needs_consultation,
            "assignment_summary": {
                "student_ids": list((fa_doc or {}).get("student_ids") or assigned_student_ids),
                "team_ids": list((fa_doc or {}).get("team_ids") or []),
                "project_ids": list((fa_doc or {}).get("project_ids") or []),
                "updated_at": (fa_doc or {}).get("updated_at"),
            },
            "last_generated_at": last_generated_at,
            "evaluated_at": utc_now().isoformat(),
        }

    def _authorize_target_team_or_project(
        self,
        database: Any,
        faculty_doc: dict[str, Any],
        target_id: str,
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        """Verify target team_id or project_id belongs to an assigned project/team for this faculty member."""
        clean_id = str(target_id).strip()
        faculty_id = str(faculty_doc["id"])
        assigned_projects, team_by_pid = self._get_assigned_projects(database, faculty_doc)

        for proj in assigned_projects:
            pid = _canonical_project_str(proj)
            team_doc = team_by_pid.get(pid) or {}
            cand_team_id = str(team_doc.get("team_id") or team_doc.get("id") or proj.get("team_id") or f"team_{pid}")
            if clean_id in (pid, cand_team_id, str(proj.get("_id")), str(proj.get("id") or "")):
                return self._evaluate_project_bundle(
                    database, proj, team_by_pid, faculty_id, reference_date=reference_date
                )

        # Check whether target exists in MongoDB at all -> 403 Forbidden vs 404 NotFound
        raw_exists = database[Config.MONGODB_COLLECTION_PROJECTS].find_one(
            {"$or": [{"project_id": clean_id}, {"team_id": clean_id}, {"id": clean_id}]}
        )
        if not raw_exists and clean_id.startswith("team_"):
            raw_pid = clean_id[len("team_"):]
            raw_exists = database[Config.MONGODB_COLLECTION_PROJECTS].find_one({"project_id": raw_pid})
        teams_col = getattr(Config, "MONGODB_COLLECTION_TEAMS", "teams")
        if not raw_exists and teams_col in database.list_collection_names():
            raw_exists = database[teams_col].find_one({"$or": [{"team_id": clean_id}, {"id": clean_id}]})

        if raw_exists:
            raise ForbiddenError("Access denied: this project/team is not assigned to you.")
        raise NotFoundError(f"Team or project '{clean_id}' was not found.")

    def _authorize_target_student(
        self,
        database: Any,
        faculty_doc: dict[str, Any],
        student_id: str,
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        """Verify requested student belongs to at least one project/team assigned to this faculty member."""
        clean_sid = str(student_id).strip()
        faculty_id = str(faculty_doc["id"])
        assigned_projects, team_by_pid, assigned_student_ids, _fa_doc = self._get_assigned_context(
            database, faculty_doc
        )

        matched_bundles: list[dict[str, Any]] = []
        matched_student: Optional[dict[str, Any]] = None
        for proj in assigned_projects:
            bundle = self._evaluate_project_bundle(
                database, proj, team_by_pid, faculty_id, reference_date=reference_date
            )
            member_ids = {str(m.get("id")) for m in bundle["members"]}
            if clean_sid == bundle["owner_student_id"] or clean_sid in member_ids:
                matched_bundles.append(bundle)
                for m in bundle["members"]:
                    if str(m.get("id")) == clean_sid:
                        matched_student = m

        if matched_bundles:
            # Sort descending priority so primary bundle is highest priority
            matched_bundles.sort(key=lambda b: (-b["priority_score"], b["overall_progress"]))
            primary = matched_bundles[0]
            return {
                "student_id": clean_sid,
                "student_name": (matched_student or {}).get("name") or clean_sid,
                "student_email": (matched_student or {}).get("email") or "",
                "member_role": (matched_student or {}).get("role") or "student",
                "member_contribution": {
                    "assigned_tasks": int((matched_student or {}).get("assigned_tasks") or 0),
                    "completed_tasks": int((matched_student or {}).get("completed_tasks") or 0),
                    "in_progress_tasks": int((matched_student or {}).get("in_progress_tasks") or 0),
                    "pending_tasks": int((matched_student or {}).get("pending_tasks") or 0),
                    "overdue_tasks": int((matched_student or {}).get("overdue_tasks") or 0),
                    "contribution_pct": float((matched_student or {}).get("contribution_pct") or 0.0),
                    "note": (matched_student or {}).get("contribution_note") or "",
                },
                "primary_project": primary,
                "assigned_projects": matched_bundles,
            }

        # Check if student is explicitly assigned to this faculty even with 0 created projects
        stu_user = self._find_user_by_any_id(database, clean_sid)
        stu_ids_set = _extract_id_strings(
            [clean_sid, (stu_user or {}).get("_id"), (stu_user or {}).get("id"), (stu_user or {}).get("student_id")]
        )
        if stu_ids_set.intersection(set(assigned_student_ids)):
            canon_sid = self._canonical_user_id(stu_user) if stu_user else clean_sid
            return {
                "student_id": canon_sid,
                "student_name": (stu_user or {}).get("name") or canon_sid,
                "student_email": (stu_user or {}).get("email") or "",
                "member_role": (stu_user or {}).get("role") or "student",
                "member_contribution": {
                    "assigned_tasks": 0,
                    "completed_tasks": 0,
                    "pending_tasks": 0,
                    "overdue_tasks": 0,
                    "contribution_pct": 0.0,
                    "note": "No projects or task records exist for this student yet.",
                },
                "primary_project": None,
                "assigned_projects": [],
            }

        # Distinguish unauthorized student (403) from missing student (404)
        cand_ids = id_match_candidates(clean_sid)
        user_exists = database[Config.MONGODB_COLLECTION_USERS].find_one(
            {"$or": [{"_id": {"$in": cand_ids}}, {"student_id": clean_sid}, {"id": clean_sid}]}
        )
        proj_exists = database[Config.MONGODB_COLLECTION_PROJECTS].find_one(
            {"$or": [{"student_id": clean_sid}, {"owner_id": {"$in": cand_ids}}]}
        )
        if user_exists or proj_exists:
            raise ForbiddenError("Access denied: this student is not assigned to you.")
        raise NotFoundError(f"Student '{clean_sid}' was not found.")

    def get_student_detail(
        self,
        faculty_uid: Any,
        student_id: str,
        *,
        session_email: Optional[str] = None,
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        database = self.db
        faculty_doc = self._require_faculty_user(faculty_uid, session_email=session_email)
        return self._authorize_target_student(
            database, faculty_doc, student_id, reference_date=reference_date
        )

    def get_team_detail(
        self,
        faculty_uid: Any,
        team_id: str,
        *,
        session_email: Optional[str] = None,
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        database = self.db
        faculty_doc = self._require_faculty_user(faculty_uid, session_email=session_email)
        return self._authorize_target_team_or_project(
            database, faculty_doc, team_id, reference_date=reference_date
        )

    def _build_insufficient_data_summary(self, bundle: dict[str, Any]) -> dict[str, Any]:
        msg = "Insufficient data for assessment."
        return {
            "executive_summary": f"{msg} No tasks, milestones, or activity logs are recorded yet for '{bundle['project_title']}'.",
            "overall_project_progress": f"{msg} (Recorded completion: {bundle['overall_progress']}% across 0 tasks).",
            "recently_completed_work": [],
            "pending_work": [],
            "identified_risks": [msg],
            "reported_blockers": [],
            "attention_assessment": "Verify initial milestone breakdown and task setup with the student/team.",
            "recommended_faculty_actions": bundle["recommended_actions"],
            "suggested_consultation_points": [
                "Confirm initial problem statement, milestone schedule, and Kanban task breakdown."
            ],
        }

    def _generate_summary_for_bundle(
        self,
        database: Any,
        faculty_doc: dict[str, Any],
        bundle: dict[str, Any],
        *,
        force: bool = False,
    ) -> tuple[dict[str, Any], bool]:
        """Generate or return cached AI mentor summary for a project/team bundle."""
        faculty_id = str(faculty_doc["id"])
        msum_col = getattr(Config, "MONGODB_COLLECTION_MENTOR_SUMMARIES", "mentor_summaries")
        existing = bundle.get("latest_summary")
        if (
            existing
            and not force
            and existing.get("source_data_hash") == bundle["source_data_hash"]
            and existing.get("summary_status") == "generated"
        ):
            return existing, True

        now_iso = utc_now().isoformat()
        pid = bundle["project_id"]
        team_id = bundle["team_id"]
        completed_tasks = [t["title"] for t in bundle["tasks"] if t["status"] == "Completed"][:8]
        in_progress_tasks = [
            t["title"] for t in bundle["tasks"] if t["status"] in ("In Progress", "In Review", "Ongoing")
        ][:10]
        pending_tasks = [
            t["title"]
            for t in bundle["tasks"]
            if t["status"] not in ("Completed", "In Progress", "In Review", "Ongoing", "Blocked")
        ][:10]
        overdue_tasks = [
            {"title": t["title"], "due_date": t.get("due_date"), "days_overdue": t.get("days_overdue", 0)}
            for t in (bundle["delays"].get("overdue_tasks") or [])[:6]
        ]
        blockers_list = [
            {"title": b.get("title"), "severity": b.get("severity"), "description": str(b.get("description") or "")[:200]}
            for b in bundle["blockers"][:6]
        ]

        if not bundle["has_sufficient_data"]:
            structured = self._build_insufficient_data_summary(bundle)
            summary_doc = {
                "summary_id": (existing or {}).get("summary_id") or f"fsum_{uuid.uuid4().hex[:12]}",
                "faculty_id": faculty_id,
                "entity_type": "team",
                "entity_key": team_id,
                "team_id": team_id,
                "team_name": bundle["team_name"],
                "project_id": pid,
                "project_title": bundle["project_title"],
                "student_id": bundle["owner_student_id"],
                "student_names": bundle["member_names"],
                "priority_level": bundle["priority_level"],
                "priority_label": bundle["priority_label"],
                "priority_reasons": bundle["priority_reasons"],
                "overall_progress": bundle["overall_progress"],
                "has_sufficient_data": False,
                "summary_status": "generated",
                "source_data_hash": bundle["source_data_hash"],
                "model_used": "deterministic_insufficient_data_guard",
                "token_usage": None,
                "content": structured,
                "generated_at": now_iso,
                "updated_at": now_iso,
            }
            database[msum_col].update_one(
                {"faculty_id": faculty_id, "entity_type": "team", "entity_key": team_id},
                {"$set": summary_doc},
                upsert=True,
            )
            saved = serialize_doc(
                database[msum_col].find_one(
                    {"faculty_id": faculty_id, "entity_type": "team", "entity_key": team_id}
                )
            )
            return saved or summary_doc, False

        # Grounded AI generation via shared AETHERIS Groq service + centralized token tracking
        system_prompt = (
            "You are the AETHERIS Faculty Mentorship Intelligence Summarizer. "
            "Summarize strictly from the verified MongoDB project telemetry provided below. "
            "Rules:\n"
            "1. Never invent completed tasks, blockers, commit activity, or risk severities.\n"
            "2. Respect the computed priority_level and priority_reasons.\n"
            "3. Never claim a team member failed to contribute solely because zero tasks are assigned to them.\n"
            "4. If evidence for a category is absent, state 'Insufficient data for assessment.' or 'None recorded.'\n"
            "Return ONLY valid JSON matching keys:\n"
            '{"executive_summary": str, "overall_project_progress": str, '
            '"recently_completed_work": [str], "pending_work": [str], '
            '"identified_risks": [str], "reported_blockers": [str], '
            '"attention_assessment": str, "recommended_faculty_actions": [str], '
            '"suggested_consultation_points": [str]}'
        )
        grounded_payload = {
            "team_name": bundle["team_name"],
            "project_title": bundle["project_title"],
            "project_description": bundle["project_description"][:500],
            "students_and_members": bundle["member_names"],
            "overall_progress_pct": bundle["overall_progress"],
            "health": bundle["health"],
            "priority_level": bundle["priority_label"],
            "priority_reasons": bundle["priority_reasons"],
            "recommended_actions": bundle["recommended_actions"],
            "task_stats": bundle["task_stats"],
            "milestone_stats": bundle["milestone_stats"],
            "milestones": [
                {"title": m.get("title"), "status": m.get("status"), "deadline": m.get("deadline"), "progress_pct": m.get("progress_pct")}
                for m in bundle["milestones"][:8]
            ],
            "recently_completed_tasks": completed_tasks,
            "in_progress_tasks": in_progress_tasks,
            "pending_tasks": pending_tasks,
            "overdue_tasks": overdue_tasks,
            "unresolved_blockers": blockers_list,
            "open_risks": (bundle["risks"].get("top_risks") or [])[:5],
            "recent_activity": [
                {"title": a.get("title"), "detail": a.get("detail"), "timestamp": a.get("timestamp")}
                for a in bundle["recent_activity"][:8]
            ],
            "previous_progress_reports": [
                {"date": r.get("created_at"), "pct": r.get("overall_completion_pct"), "health": r.get("project_health")}
                for r in bundle["previous_reports"][:3]
            ],
        }

        max_toks = getattr(Config, "FACULTY_MENTOR_SUMMARY_MAX_COMPLETION_TOKENS", 1400)
        provider_used = "groq"
        fallback_used = False
        fallback_from = None

        with track_agent_tokens(
            database,
            agent="automated_mentor_summaries",
            operation="generate_faculty_summary",
            user_id=faculty_id,
            project_id=pid,
            metadata={"team_id": team_id, "priority_level": bundle["priority_level"]},
        ) as tracker:
            if generate_structured_completion_with_usage is not _default_summary_generate_structured:
                model_name = get_groq_model_name()
                raw_text, call_usage, used_model = generate_structured_completion_with_usage(
                    system_instruction=system_prompt,
                    user_content=json.dumps(grounded_payload, indent=2, default=str),
                    model_name=model_name,
                    max_completion_tokens=max_toks,
                    temperature=0.2,
                    notify_active_tracker=True,
                )
            else:
                from services.llm_provider_router import route_structured_completion
                model_name = None
                try:
                    llm_resp = route_structured_completion(
                        agent="automated_mentor_summaries",
                        system_instruction=system_prompt,
                        user_content=json.dumps(grounded_payload, indent=2, default=str),
                        max_completion_tokens=max_toks,
                        temperature=0.2,
                        notify_active_tracker=True,
                    )
                except LLMProviderError as llm_err:
                    status_code = int(getattr(llm_err, "status_code", 503) or 503)
                    raise GroqServiceError(llm_err.message, status_code=status_code) from llm_err
                raw_text = llm_resp.text
                call_usage = llm_resp.usage
                used_model = llm_resp.model
                provider_used = llm_resp.provider
                fallback_used = bool(llm_resp.fallback_used)
                fallback_from = llm_resp.fallback_from

            if not tracker.usage.get("calls") and call_usage:
                tracker.add_call(
                    {
                        **call_usage,
                        "calls": call_usage.get("calls", 1),
                        "usage_available": bool(
                            call_usage.get("usage_available", call_usage.get("total_tokens", 0) > 0)
                        ),
                    },
                    model_name=used_model,
                )
            parsed_json = json.loads(raw_text)
            validated = MentorSummaryOutput(**parsed_json)

        content = validated.model_dump()
        summary_doc = {
            "summary_id": (existing or {}).get("summary_id") or f"fsum_{uuid.uuid4().hex[:12]}",
            "faculty_id": faculty_id,
            "entity_type": "team",
            "entity_key": team_id,
            "team_id": team_id,
            "team_name": bundle["team_name"],
            "project_id": pid,
            "project_title": bundle["project_title"],
            "student_id": bundle["owner_student_id"],
            "student_names": bundle["member_names"],
            "priority_level": bundle["priority_level"],
            "priority_label": bundle["priority_label"],
            "priority_reasons": bundle["priority_reasons"],
            "overall_progress": bundle["overall_progress"],
            "has_sufficient_data": True,
            "summary_status": "generated",
            "source_data_hash": bundle["source_data_hash"],
            "model_used": used_model or model_name,
            "provider_used": provider_used,
            "fallback_used": fallback_used,
            "fallback_from": fallback_from,
            "token_usage": dict(tracker.usage),
            "content": content,
            "generated_at": now_iso,
            "updated_at": now_iso,
        }
        database[msum_col].update_one(
            {"faculty_id": faculty_id, "entity_type": "team", "entity_key": team_id},
            {"$set": summary_doc},
            upsert=True,
        )
        saved = serialize_doc(
            database[msum_col].find_one(
                {"faculty_id": faculty_id, "entity_type": "team", "entity_key": team_id}
            )
        )
        return saved or summary_doc, False

    def generate_summaries(
        self,
        faculty_uid: Any,
        *,
        session_email: Optional[str] = None,
        project_id: Optional[str] = None,
        team_id: Optional[str] = None,
        student_id: Optional[str] = None,
        force: bool = False,
        attention_only: bool = False,
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        """Generates or refreshes AI mentor summaries for assigned target(s) safely."""
        database = self.db
        faculty_doc = self._require_faculty_user(faculty_uid, session_email=session_email)

        targets: list[dict[str, Any]] = []
        if team_id or project_id:
            targets = [
                self._authorize_target_team_or_project(
                    database, faculty_doc, str(team_id or project_id), reference_date=reference_date
                )
            ]
        elif student_id:
            detail = self._authorize_target_student(
                database, faculty_doc, str(student_id), reference_date=reference_date
            )
            targets = [detail["primary_project"]]
        else:
            assigned_projects, team_by_pid = self._get_assigned_projects(database, faculty_doc)
            faculty_id = str(faculty_doc["id"])
            for proj in assigned_projects:
                bundle = self._evaluate_project_bundle(
                    database, proj, team_by_pid, faculty_id, reference_date=reference_date
                )
                if attention_only and bundle["priority_level"] == "low":
                    continue
                targets.append(bundle)

        if not targets:
            return {
                "generated": [],
                "cached_count": 0,
                "generated_count": 0,
                "errors": [],
                "message": "No assigned students or teams matched for summary generation.",
            }

        generated_items: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
        cached_count = 0
        generated_count = 0

        for bundle in targets:
            try:
                summary_doc, was_cached = self._generate_summary_for_bundle(
                    database, faculty_doc, bundle, force=force
                )
                generated_items.append(summary_doc)
                if was_cached:
                    cached_count += 1
                else:
                    generated_count += 1
            except GroqServiceError as ai_err:
                errors.append({
                    "project_id": bundle["project_id"],
                    "team_id": bundle["team_id"],
                    "team_name": bundle["team_name"],
                    "error": ai_err.message,
                    "status_code": ai_err.status_code,
                    "_exc": ai_err,
                })
            except (ValueError, json.JSONDecodeError) as parse_err:
                errors.append({
                    "project_id": bundle["project_id"],
                    "team_id": bundle["team_id"],
                    "team_name": bundle["team_name"],
                    "error": f"AI returned invalid structured summary JSON: {parse_err}",
                    "status_code": 502,
                })

        # If a single explicit target failed due to AI outage/rate-limit, surface proper error subclass
        if len(targets) == 1 and errors and not generated_items:
            exc = errors[0].pop("_exc", None)
            if isinstance(exc, GroqServiceError):
                raise exc
            raise GroqServiceError(errors[0]["error"], status_code=int(errors[0].get("status_code") or 503))

        for err_item in errors:
            err_item.pop("_exc", None)

        return {
            "generated": generated_items,
            "generated_count": generated_count,
            "cached_count": cached_count,
            "errors": errors,
        }

    # ============================================================
    # FACULTY-TO-STUDENT & FACULTY-TO-PROJECT ASSIGNMENT MECHANISM
    # ============================================================

    def _find_user_by_any_id(self, database: Any, uid: Any) -> Optional[dict[str, Any]]:
        clean = str(uid or "").strip()
        if not clean:
            return None
        cands = id_match_candidates(clean)
        return database[Config.MONGODB_COLLECTION_USERS].find_one(
            {
                "$or": [
                    {"_id": {"$in": cands}},
                    {"id": {"$in": cands}},
                    {"student_id": {"$in": cands}},
                    {"legacy_id": {"$in": cands}},
                    {"mysql_id": {"$in": cands}},
                ]
            },
            {"password_hash": 0, "password": 0},
        )

    def _find_project_by_any_id(self, database: Any, project_id: Any) -> Optional[dict[str, Any]]:
        clean = str(project_id or "").strip()
        if not clean:
            return None
        cands = id_match_candidates(clean)
        return database[Config.MONGODB_COLLECTION_PROJECTS].find_one(
            {
                "$or": [
                    {"project_id": clean},
                    {"_id": {"$in": cands}},
                    {"id": {"$in": cands}},
                    {"code": clean},
                ]
            }
        )

    def list_faculty_mentors(
        self,
        requester_uid: Any,
        *,
        session_email: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Lists registered mentor/faculty directory entries (public profile fields only)."""
        database = self.db
        self._resolve_authenticated_user(requester_uid, session_email=session_email)
        mentors = list(
            database[Config.MONGODB_COLLECTION_USERS].find(
                {"role": {"$in": ["mentor", "faculty"]}},
                {"_id": 1, "id": 1, "student_id": 1, "name": 1, "email": 1, "role": 1},
            )
        )
        out: list[dict[str, Any]] = []
        for m in mentors:
            mid = str(m.get("id") or m.get("student_id") or m.get("_id") or "").strip()
            if not mid:
                continue
            out.append({
                "id": mid,
                "name": m.get("name") or mid,
                "email": m.get("email") or "",
                "role": str(m.get("role") or "mentor").lower(),
            })
        out.sort(key=lambda x: x["name"].lower())
        return out

    def assign_project_advisor(
        self,
        requester_uid: Any,
        project_id: str,
        mentor_id: Optional[str],
        *,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """Allows a project-owning student (or administrator) to assign or clear the project's mentor_id/faculty_id."""
        database = self.db
        requester = self._resolve_authenticated_user(requester_uid, session_email=session_email)
        proj = self._find_project_by_any_id(database, project_id)
        if not proj:
            raise NotFoundError(f"Project '{project_id}' was not found.")

        req_ids = _collect_user_identity_set(requester)
        proj_owners = _extract_id_strings([proj.get("student_id"), proj.get("owner_id")])
        if requester["role"] != "admin" and not req_ids.intersection(proj_owners):
            raise ForbiddenError("Unauthorized: only the project owner or an administrator can assign an advisor.")

        clean_mentor = str(mentor_id).strip() if mentor_id is not None and str(mentor_id).strip() else None
        advisor_info: Optional[dict[str, Any]] = None
        canonical_mid: Optional[str] = None
        if clean_mentor:
            advisor_doc = self._find_user_by_any_id(database, clean_mentor)
            if not advisor_doc or str(advisor_doc.get("role") or "").strip().lower() not in FACULTY_ROLES:
                raise ValidationError(f"Faculty advisor '{clean_mentor}' was not found.")
            canonical_mid = str(advisor_doc.get("id") or advisor_doc.get("student_id") or advisor_doc["_id"]).strip()
            advisor_info = {
                "id": canonical_mid,
                "name": advisor_doc.get("name") or canonical_mid,
                "email": advisor_doc.get("email") or "",
                "role": str(advisor_doc.get("role") or "mentor").lower(),
            }

        now_iso = utc_now().isoformat()
        database[Config.MONGODB_COLLECTION_PROJECTS].update_one(
            {"_id": proj["_id"]},
            {"$set": {"mentor_id": canonical_mid, "faculty_id": canonical_mid, "updated_at": now_iso}},
        )
        return {
            "project_id": _canonical_project_str(proj),
            "mentor_id": canonical_mid,
            "faculty_id": canonical_mid,
            "advisor": advisor_info,
            "updated_at": now_iso,
        }

    def _collect_all_users_index(
        self, database: Any
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, dict[str, Any]]]:
        """Returns (faculty_users, student_users, lookup_by_any_id) strictly from MongoDB `users`."""
        users = list(
            database[Config.MONGODB_COLLECTION_USERS].find(
                {},
                {"password_hash": 0, "password": 0},
            )
        )
        faculty_users: list[dict[str, Any]] = []
        student_users: list[dict[str, Any]] = []
        by_any_id: dict[str, dict[str, Any]] = {}

        for u in users:
            role = str(u.get("role") or "student").strip().lower()
            cid = self._canonical_user_id(u)
            for k in (cid, str(u.get("_id") or ""), str(u.get("id") or ""), str(u.get("student_id") or "")):
                if k and k != "None":
                    by_any_id[k] = u
            if role in ("mentor", "faculty"):
                faculty_users.append(u)
            elif role == "student":
                student_users.append(u)

        return faculty_users, student_users, by_any_id

    def _derive_project_entities(
        self,
        proj: dict[str, Any],
        by_any_id: dict[str, dict[str, Any]],
        teams_by_tid: dict[str, dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], Optional[dict[str, Any]], str]:
        """
        Derive deduplicated student details, owner name, and team metadata from an actual MongoDB project record.
        """
        pid = _canonical_project_str(proj)
        title = proj.get("project_title") or proj.get("title") or "Untitled Project"

        derived_students: list[dict[str, Any]] = []
        seen_skeys: set[str] = set()

        def _add_student_ref(raw_id: Any, fallback_name: str = "", fallback_email: str = "", role: str = "student") -> None:
            rid = str(raw_id or "").strip()
            su = by_any_id.get(rid) if rid else None
            if not su and fallback_email:
                for u in by_any_id.values():
                    if str(u.get("email") or "").strip().lower() == fallback_email.strip().lower():
                        su = u
                        break
            if su:
                if str(su.get("role") or "student").strip().lower() in FACULTY_ROLES:
                    return
                csid = self._canonical_user_id(su)
                email = str(su.get("email") or "").strip()
                name = str(su.get("name") or fallback_name or csid).strip()
                dedupe_key = f"email:{email.lower()}" if email else f"id:{csid}"
                if dedupe_key in seen_skeys or f"id:{csid}" in seen_skeys:
                    return
                seen_skeys.add(dedupe_key)
                seen_skeys.add(f"id:{csid}")
                derived_students.append({
                    "student_id": csid,
                    "name": name,
                    "email": email,
                    "role": str(su.get("role") or role or "student"),
                })
                return

            clean_name = str(fallback_name or "").strip()
            clean_email = str(fallback_email or "").strip()
            if not rid and not clean_name:
                return
            key_id = rid or f"member_{pid}_{len(derived_students) + 1}"
            dedupe_key = f"email:{clean_email.lower()}" if clean_email else f"id:{key_id}"
            if dedupe_key in seen_skeys:
                return
            seen_skeys.add(dedupe_key)
            derived_students.append({
                "student_id": key_id,
                "name": clean_name or key_id,
                "email": clean_email,
                "role": str(role or "student"),
            })

        # Owner / lead student first
        owner_raw = str(proj.get("student_id") or proj.get("owner_id") or "").strip()
        if owner_raw:
            _add_student_ref(
                owner_raw,
                fallback_name=str(proj.get("student_name") or ""),
                fallback_email=str(proj.get("student_email") or ""),
            )
        if proj.get("lead_id"):
            _add_student_ref(proj.get("lead_id"))

        # Embedded team_profiles
        tp_list = [m for m in (proj.get("team_profiles") or []) if isinstance(m, dict)]
        for member in tp_list:
            _add_student_ref(
                member.get("id") or member.get("user_id") or member.get("student_id"),
                fallback_name=str(member.get("name") or ""),
                fallback_email=str(member.get("email") or ""),
                role=str(member.get("role") or "team member"),
            )

        # Array student references
        for arr_key in ("member_ids", "team_member_ids", "members"):
            val = proj.get(arr_key)
            if isinstance(val, list):
                for item in val:
                    if isinstance(item, dict):
                        _add_student_ref(
                            item.get("id") or item.get("user_id") or item.get("student_id"),
                            fallback_name=str(item.get("name") or ""),
                            fallback_email=str(item.get("email") or ""),
                        )
                    else:
                        _add_student_ref(item)

        owner_user = by_any_id.get(owner_raw)
        owner_name = (owner_user or {}).get("name") or str(proj.get("student_name") or "") or owner_raw or "Unlinked Owner"

        # Resolve team details dynamically from explicit teams or embedded project team metadata
        explicit_tid = str(proj.get("team_id") or "").strip()
        candidate_tid = explicit_tid or f"team_{pid}"
        t_entry = teams_by_tid.get(candidate_tid) or teams_by_tid.get(explicit_tid)
        declared_size = int(proj.get("team_size") or 1)
        is_team = bool(t_entry or len(derived_students) > 1 or len(tp_list) > 1 or declared_size > 1 or explicit_tid or proj.get("team_name"))

        team_info: Optional[dict[str, Any]] = None
        if is_team:
            tid = (t_entry or {}).get("team_id") or explicit_tid or f"team_{pid}"
            tname = (t_entry or {}).get("team_name") or str(proj.get("team_name") or "").strip() or f"Team — {title}"
            team_info = {
                "team_id": tid,
                "team_name": tname,
                "project_id": pid,
                "project_title": title,
                "member_count": max(len(derived_students), len(tp_list), declared_size),
            }

        return derived_students, team_info, owner_name

    def _hydrate_assignment_record(
        self,
        fa_doc: Optional[dict[str, Any]],
        fac_user: dict[str, Any],
        by_any_id: dict[str, dict[str, Any]],
        projects_by_pid: dict[str, dict[str, Any]],
        teams_by_tid: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        """Builds clean assignment summary from `faculty_assignments.project_ids`, deriving students & teams dynamically."""
        canon_fid = self._canonical_user_id(fac_user)
        fac_ids = _collect_user_identity_set(
            {
                "id": canon_fid,
                "raw_id": fac_user.get("_id"),
                "oid_str": str(fac_user.get("_id") or ""),
                "student_id": fac_user.get("student_id"),
                "legacy_id": fac_user.get("legacy_id"),
                "email": fac_user.get("email"),
            }
        )

        # Primary relationship: project_ids in `faculty_assignments` (+ pre-existing project advisor fields)
        project_ids = self._dedupe_strs(
            list((fa_doc or {}).get("project_ids") or [])
            + list(fac_user.get("assigned_projects") or [])
        )
        for pid, p in projects_by_pid.items():
            for ffield in ("mentor_id", "faculty_id", "advisor_id", "supervisor_id"):
                if _extract_id_strings(p.get(ffield)).intersection(fac_ids):
                    if pid not in project_ids:
                        project_ids.append(pid)
                    break

        assigned_projects: list[dict[str, Any]] = []
        students_map: dict[str, dict[str, Any]] = {}
        email_map: dict[str, str] = {}
        teams_map: dict[str, dict[str, Any]] = {}

        for pid in project_ids:
            pd = projects_by_pid.get(pid)
            if not pd:
                continue
            p_students, t_info, owner_name = self._derive_project_entities(pd, by_any_id, teams_by_tid)
            title = pd.get("project_title") or pd.get("title") or pid
            assigned_projects.append({
                "project_id": pid,
                "project_title": title,
                "domain": pd.get("domain") or "",
                "academic_level": pd.get("academic_level") or "",
                "student_id": str(pd.get("student_id") or pd.get("owner_id") or ""),
                "owner_name": owner_name,
                "student_names": [s["name"] for s in p_students],
                "associated_students_count": len(p_students),
                "team_id": t_info["team_id"] if t_info else "",
                "team_name": t_info["team_name"] if t_info else "",
                "is_team": bool(t_info),
                "member_count": t_info["member_count"] if t_info else max(len(p_students), 1),
            })

            for st in p_students:
                skey = email_map.get(st["email"].lower()) if st.get("email") and st["email"].lower() in email_map else st["student_id"]
                if st.get("email") and st["email"].lower() not in email_map:
                    email_map[st["email"].lower()] = skey
                if skey not in students_map:
                    students_map[skey] = {
                        "student_id": st["student_id"],
                        "name": st["name"],
                        "email": st.get("email") or "",
                        "project_ids": [pid],
                        "project_titles": [title],
                    }
                else:
                    if pid not in students_map[skey]["project_ids"]:
                        students_map[skey]["project_ids"].append(pid)
                    if title not in students_map[skey]["project_titles"]:
                        students_map[skey]["project_titles"].append(title)

            if t_info and t_info["team_id"] not in teams_map:
                teams_map[t_info["team_id"]] = t_info

        assigned_students = list(students_map.values())
        assigned_teams = list(teams_map.values())

        return {
            "assignment_id": (fa_doc or {}).get("assignment_id"),
            "faculty_id": canon_fid,
            "faculty_name": fac_user.get("name") or canon_fid,
            "faculty_email": fac_user.get("email") or "",
            "faculty_role": str(fac_user.get("role") or "faculty").lower(),
            "project_ids": [p["project_id"] for p in assigned_projects],
            "student_ids": [s["student_id"] for s in assigned_students],
            "team_ids": [t["team_id"] for t in assigned_teams],
            "projects": assigned_projects,
            "students": assigned_students,
            "teams": assigned_teams,
            "counts": {
                "projects": len(assigned_projects),
                "students": len(assigned_students),
                "teams": len(assigned_teams),
            },
            "created_at": (fa_doc or {}).get("created_at"),
            "updated_at": (fa_doc or {}).get("updated_at"),
        }

    def list_admin_faculty_members(
        self,
        admin_uid: Any,
        *,
        session_email: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        directory = self.get_assignment_directory(admin_uid, session_email=session_email)
        return directory["faculty_members"]

    def list_admin_students(
        self,
        admin_uid: Any,
        *,
        session_email: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        directory = self.get_assignment_directory(admin_uid, session_email=session_email)
        return directory["students"]

    def list_admin_teams_and_projects(
        self,
        admin_uid: Any,
        *,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        directory = self.get_assignment_directory(admin_uid, session_email=session_email)
        return {
            "teams": directory["teams"],
            "projects": directory["projects"],
        }

    def get_assignment_directory(
        self,
        admin_uid: Any,
        *,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """Admin-only directory of faculty, derived student/team details per project, and `faculty_assignments` mappings."""
        database = self.db
        self._require_admin_user(admin_uid, session_email=session_email)

        faculty_users, student_users, by_any_id = self._collect_all_users_index(database)
        all_projects = list(database[Config.MONGODB_COLLECTION_PROJECTS].find({}))
        projects_by_pid = {_canonical_project_str(p): p for p in all_projects}
        teams_list, teams_by_tid = self._resolve_available_teams(database, all_projects, by_any_id)

        fa_col_name = getattr(Config, "MONGODB_COLLECTION_FACULTY_ASSIGNMENTS", "faculty_assignments")
        all_fa_docs = list(database[fa_col_name].find({}))
        fa_by_fid = {str(d.get("faculty_id") or "").strip(): serialize_doc(d) for d in all_fa_docs}

        assignments_list: list[dict[str, Any]] = []
        faculty_list: list[dict[str, Any]] = []
        for f in faculty_users:
            fid = self._canonical_user_id(f)
            fa_doc = (
                fa_by_fid.get(fid)
                or fa_by_fid.get(str(f.get("_id") or ""))
                or fa_by_fid.get(str(f.get("id") or ""))
            )
            hydrated = self._hydrate_assignment_record(
                fa_doc, f, by_any_id, projects_by_pid, teams_by_tid
            )
            if fa_doc or hydrated["counts"]["projects"] > 0:
                assignments_list.append(hydrated)
            faculty_list.append({
                "id": fid,
                "name": f.get("name") or fid,
                "email": f.get("email") or "",
                "role": str(f.get("role") or "faculty").lower(),
                "assigned_students_count": hydrated["counts"]["students"],
                "assigned_teams_count": hydrated["counts"]["teams"],
                "assigned_projects_count": hydrated["counts"]["projects"],
                "project_ids": hydrated["project_ids"],
                "student_ids": hydrated["student_ids"],
                "team_ids": hydrated["team_ids"],
                "assigned_projects": hydrated["project_ids"],
            })

        faculty_list.sort(key=lambda x: x["name"].lower())

        project_counts_by_owner: dict[str, int] = {}
        projects_list: list[dict[str, Any]] = []
        for p in all_projects:
            pid = _canonical_project_str(p)
            p_students, t_info, owner_name = self._derive_project_entities(p, by_any_id, teams_by_tid)
            owner_raw = str(p.get("student_id") or p.get("owner_id") or "").strip()
            owner_user = by_any_id.get(owner_raw)
            owner_cid = self._canonical_user_id(owner_user) if owner_user else owner_raw
            if owner_cid:
                project_counts_by_owner[owner_cid] = project_counts_by_owner.get(owner_cid, 0) + 1
            projects_list.append({
                "project_id": pid,
                "project_title": p.get("project_title") or p.get("title") or "Untitled Project",
                "domain": p.get("domain") or "",
                "academic_level": p.get("academic_level") or "",
                "student_id": owner_cid,
                "owner_name": owner_name,
                "associated_students": p_students,
                "associated_students_count": len(p_students),
                "mentor_id": p.get("mentor_id"),
                "faculty_id": p.get("faculty_id"),
                "team_id": t_info["team_id"] if t_info else "",
                "team_name": t_info["team_name"] if t_info else "",
                "is_team": bool(t_info),
                "team_size": t_info["member_count"] if t_info else max(len(p_students), 1),
            })
        projects_list.sort(key=lambda x: x["project_title"].lower())

        student_list: list[dict[str, Any]] = []
        for s in student_users:
            sid = self._canonical_user_id(s)
            student_list.append({
                "id": sid,
                "student_id": sid,
                "name": s.get("name") or sid,
                "email": s.get("email") or "",
                "role": "student",
                "academic_level": s.get("academic_level") or "Undergraduate",
                "mentor_id": s.get("mentor_id"),
                "faculty_id": s.get("faculty_id"),
                "projects_count": project_counts_by_owner.get(sid, 0),
            })
        student_list.sort(key=lambda x: x["name"].lower())

        return {
            "faculty_members": faculty_list,
            "students": student_list,
            "teams": teams_list,
            "projects": projects_list,
            "assignments": assignments_list,
        }

    def get_faculty_assignment(
        self,
        admin_uid: Any,
        faculty_id: str,
        *,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """Admin-only: retrieve hydrated `faculty_assignments` record for a specific faculty member."""
        database = self.db
        self._require_admin_user(admin_uid, session_email=session_email)

        fac_user = self._find_user_by_any_id(database, faculty_id)
        if not fac_user or str(fac_user.get("role") or "").strip().lower() not in FACULTY_ROLES:
            raise NotFoundError(f"Faculty/mentor user '{faculty_id}' was not found.")

        _, _, by_any_id = self._collect_all_users_index(database)
        all_projects = list(database[Config.MONGODB_COLLECTION_PROJECTS].find({}))
        projects_by_pid = {_canonical_project_str(p): p for p in all_projects}
        _, teams_by_tid = self._resolve_available_teams(database, all_projects, by_any_id)

        canon_fid = self._canonical_user_id(fac_user)
        fa_col_name = getattr(Config, "MONGODB_COLLECTION_FACULTY_ASSIGNMENTS", "faculty_assignments")
        fa_doc = serialize_doc(
            database[fa_col_name].find_one(
                {"faculty_id": {"$in": [canon_fid, str(faculty_id).strip(), str(fac_user["_id"])]}}
            )
        )
        return self._hydrate_assignment_record(
            fa_doc, fac_user, by_any_id, projects_by_pid, teams_by_tid
        )

    def get_own_faculty_assignments(
        self,
        faculty_uid: Any,
        *,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """Faculty-only: retrieve assignments strictly for the authenticated session user."""
        database = self.db
        faculty_doc = self._require_faculty_user(faculty_uid, session_email=session_email)
        fac_user = self._find_user_by_any_id(database, faculty_doc["id"]) or {}
        _, _, by_any_id = self._collect_all_users_index(database)
        all_projects = list(database[Config.MONGODB_COLLECTION_PROJECTS].find({}))
        projects_by_pid = {_canonical_project_str(p): p for p in all_projects}
        _, teams_by_tid = self._resolve_available_teams(database, all_projects, by_any_id)
        fa_col_name = getattr(Config, "MONGODB_COLLECTION_FACULTY_ASSIGNMENTS", "faculty_assignments")
        fa_doc = serialize_doc(
            database[fa_col_name].find_one(
                {"faculty_id": {"$in": list(_collect_user_identity_set(faculty_doc))}}
            )
        )
        return self._hydrate_assignment_record(
            fa_doc, fac_user or faculty_doc, by_any_id, projects_by_pid, teams_by_tid
        )

    def save_faculty_assignment(
        self,
        admin_uid: Any,
        *,
        faculty_id: str,
        student_ids: Optional[list[str]] = None,
        team_ids: Optional[list[str]] = None,
        project_ids: Optional[list[str]] = None,
        mode: str = "replace",
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Admin-only: save project-based `faculty_assignments` (`project_ids` primary relationship).
        Validates every project ID against actual MongoDB records, prevents duplicates, and
        derives student and team details dynamically from assigned projects.
        """
        database = self.db
        admin_doc = self._require_admin_user(admin_uid, session_email=session_email)

        clean_fid = str(faculty_id or "").strip()
        if not clean_fid:
            raise ValidationError("faculty_id is required.")

        fac_user = self._find_user_by_any_id(database, clean_fid)
        if not fac_user or str(fac_user.get("role") or "").strip().lower() not in FACULTY_ROLES:
            raise NotFoundError(f"Faculty/mentor user '{clean_fid}' was not found.")
        canonical_fid = self._canonical_user_id(fac_user)
        fac_identities = list({canonical_fid, clean_fid, str(fac_user["_id"])})

        _, _, by_any_id = self._collect_all_users_index(database)
        all_projects = list(database[Config.MONGODB_COLLECTION_PROJECTS].find({}))
        projects_by_pid = {_canonical_project_str(p): p for p in all_projects}
        _, teams_by_tid = self._resolve_available_teams(database, all_projects, by_any_id)

        # Validate project IDs against real MongoDB project records
        validated_projects: list[str] = []
        for raw_pid in self._dedupe_strs(project_ids):
            p = self._find_project_by_any_id(database, raw_pid)
            if not p:
                raise NotFoundError(f"Project '{raw_pid}' was not found.")
            cpid = _canonical_project_str(p)
            if cpid not in validated_projects:
                validated_projects.append(cpid)

        fa_col = database[getattr(Config, "MONGODB_COLLECTION_FACULTY_ASSIGNMENTS", "faculty_assignments")]
        existing_fa = fa_col.find_one({"faculty_id": {"$in": fac_identities}})
        now_iso = utc_now().isoformat()

        if mode == "merge" and existing_fa:
            final_projects = self._dedupe_strs(list(existing_fa.get("project_ids") or []) + validated_projects)
        elif mode == "merge":
            final_projects = self._dedupe_strs(list(fac_user.get("assigned_projects") or []) + validated_projects)
        else:
            final_projects = validated_projects

        # Clear stale project advisor references if projects were removed on replace
        if mode == "replace":
            prev_projects = set(
                list((existing_fa or {}).get("project_ids") or [])
                + list(fac_user.get("assigned_projects") or [])
            )
            for pid, pr in projects_by_pid.items():
                if pid not in final_projects and (
                    str(pr.get("mentor_id") or "").strip() in fac_identities
                    or str(pr.get("faculty_id") or "").strip() in fac_identities
                ):
                    prev_projects.add(pid)
            for removed_pid in prev_projects - set(final_projects):
                pr = self._find_project_by_any_id(database, removed_pid)
                if pr:
                    p_set: dict[str, Any] = {}
                    if str(pr.get("mentor_id") or "").strip() in fac_identities:
                        p_set["mentor_id"] = None
                    if str(pr.get("faculty_id") or "").strip() in fac_identities:
                        p_set["faculty_id"] = None
                    if p_set:
                        p_set["updated_at"] = now_iso
                        database[Config.MONGODB_COLLECTION_PROJECTS].update_one({"_id": pr["_id"]}, {"$set": p_set})

        # Keep project advisor links synchronized without modifying student-to-project ownership/team_profiles
        for cpid in final_projects:
            pr = projects_by_pid.get(cpid) or self._find_project_by_any_id(database, cpid)
            if pr:
                database[Config.MONGODB_COLLECTION_PROJECTS].update_one(
                    {"_id": pr["_id"]},
                    {"$set": {"mentor_id": canonical_fid, "faculty_id": canonical_fid, "updated_at": now_iso}},
                )

        assignment_doc = {
            "assignment_id": (existing_fa or {}).get("assignment_id") or f"fa_{uuid.uuid4().hex[:12]}",
            "faculty_id": canonical_fid,
            "project_ids": final_projects,
            "assigned_by": str(admin_doc["id"]),
            "created_at": (existing_fa or {}).get("created_at") or now_iso,
            "updated_at": now_iso,
        }
        if existing_fa:
            # Clean up any legacy student_ids/team_ids so project_ids is the single source of truth
            fa_col.update_one(
                {"_id": existing_fa["_id"]},
                {"$set": assignment_doc, "$unset": {"student_ids": "", "team_ids": ""}},
            )
        else:
            fa_col.insert_one(assignment_doc)

        database[Config.MONGODB_COLLECTION_USERS].update_one(
            {"_id": fac_user["_id"]},
            {
                "$set": {"assigned_projects": final_projects, "updated_at": now_iso},
                "$unset": {"assigned_students": "", "assigned_teams": ""},
            },
        )

        # Refresh snapshot for dynamically hydrated response
        refreshed_fac_user = (
            database[Config.MONGODB_COLLECTION_USERS].find_one({"_id": fac_user["_id"]})
            or fac_user
        )
        _, _, refreshed_by_any_id = self._collect_all_users_index(database)
        refreshed_projects = {_canonical_project_str(p): p for p in database[Config.MONGODB_COLLECTION_PROJECTS].find({})}
        return self._hydrate_assignment_record(
            serialize_doc(assignment_doc), refreshed_fac_user, refreshed_by_any_id, refreshed_projects, teams_by_tid
        )

    def delete_faculty_assignment(
        self,
        admin_uid: Any,
        *,
        faculty_id: str,
        student_ids: Optional[list[str]] = None,
        team_ids: Optional[list[str]] = None,
        project_ids: Optional[list[str]] = None,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Admin-only: remove specific assigned `project_ids` OR delete the entire
        `faculty_assignments` mapping for `faculty_id` when no project subset is provided.
        """
        database = self.db
        self._require_admin_user(admin_uid, session_email=session_email)

        clean_fid = str(faculty_id or "").strip()
        if not clean_fid:
            raise ValidationError("faculty_id is required.")

        fac_user = self._find_user_by_any_id(database, clean_fid)
        if not fac_user:
            raise NotFoundError(f"Faculty/mentor user '{clean_fid}' was not found.")
        canonical_fid = self._canonical_user_id(fac_user)
        fac_ids = list({canonical_fid, clean_fid, str(fac_user["_id"])})

        rem_projects = self._dedupe_strs(project_ids)
        remove_all = not rem_projects

        fa_col = database[getattr(Config, "MONGODB_COLLECTION_FACULTY_ASSIGNMENTS", "faculty_assignments")]
        existing_fa = fa_col.find_one({"faculty_id": {"$in": fac_ids}})

        if remove_all:
            rem_projects = self._dedupe_strs(
                list((existing_fa or {}).get("project_ids") or []) + list(fac_user.get("assigned_projects") or [])
            )
            for p in database[Config.MONGODB_COLLECTION_PROJECTS].find(
                {"$or": [{"mentor_id": {"$in": fac_ids}}, {"faculty_id": {"$in": fac_ids}}]}
            ):
                cpid = _canonical_project_str(p)
                if cpid not in rem_projects:
                    rem_projects.append(cpid)
            if existing_fa:
                fa_col.delete_one({"_id": existing_fa["_id"]})
            new_projects: list[str] = []
        else:
            cur_projects = self._dedupe_strs(
                list((existing_fa or {}).get("project_ids") or []) + list(fac_user.get("assigned_projects") or [])
            )
            norm_rem_projects = set(rem_projects)
            for rp in rem_projects:
                pr = self._find_project_by_any_id(database, rp)
                if pr:
                    norm_rem_projects.update(_extract_id_strings([pr.get("_id"), pr.get("id"), _canonical_project_str(pr)]))

            new_projects = [p for p in cur_projects if p not in norm_rem_projects]
            if existing_fa:
                if not new_projects:
                    fa_col.delete_one({"_id": existing_fa["_id"]})
                else:
                    fa_col.update_one(
                        {"_id": existing_fa["_id"]},
                        {
                            "$set": {"project_ids": new_projects, "updated_at": utc_now().isoformat()},
                            "$unset": {"student_ids": "", "team_ids": ""},
                        },
                    )

        now_iso = utc_now().isoformat()
        for rpid in rem_projects:
            proj = self._find_project_by_any_id(database, rpid)
            if proj:
                unset_fields: dict[str, Any] = {}
                if str(proj.get("mentor_id") or "").strip() in fac_ids:
                    unset_fields["mentor_id"] = None
                if str(proj.get("faculty_id") or "").strip() in fac_ids:
                    unset_fields["faculty_id"] = None
                if unset_fields:
                    unset_fields["updated_at"] = now_iso
                    database[Config.MONGODB_COLLECTION_PROJECTS].update_one(
                        {"_id": proj["_id"]}, {"$set": unset_fields}
                    )

        database[Config.MONGODB_COLLECTION_USERS].update_one(
            {"_id": fac_user["_id"]},
            {
                "$set": {"assigned_projects": new_projects, "updated_at": now_iso},
                "$unset": {"assigned_students": "", "assigned_teams": ""},
            },
        )
        return {
            "faculty_id": canonical_fid,
            "removed_all": remove_all,
            "project_ids": new_projects,
            "updated_at": now_iso,
        }

    def assign_faculty_target(
        self,
        admin_uid: Any,
        *,
        faculty_id: str,
        project_id: Optional[str] = None,
        student_id: Optional[str] = None,
        team_id: Optional[str] = None,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """Admin-only: idempotently assign a faculty/mentor to a project, student, and/or team."""
        if not any([project_id, student_id, team_id]):
            raise ValidationError("Provide at least one of project_id, student_id, or team_id.")
        return self.save_faculty_assignment(
            admin_uid,
            faculty_id=faculty_id,
            student_ids=[student_id] if student_id else [],
            team_ids=[team_id] if team_id else [],
            project_ids=[project_id] if project_id else [],
            mode="merge",
            session_email=session_email,
        )

    def unassign_faculty_target(
        self,
        admin_uid: Any,
        *,
        faculty_id: str,
        project_id: Optional[str] = None,
        student_id: Optional[str] = None,
        team_id: Optional[str] = None,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """Admin-only: remove a faculty assignment link from project, student, and/or team."""
        if not any([project_id, student_id, team_id]):
            raise ValidationError("Provide at least one of project_id, student_id, or team_id.")
        return self.delete_faculty_assignment(
            admin_uid,
            faculty_id=faculty_id,
            student_ids=[student_id] if student_id else [],
            team_ids=[team_id] if team_id else [],
            project_ids=[project_id] if project_id else [],
            session_email=session_email,
        )
