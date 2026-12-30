"""
Centralized Native Tool Registry for AETHERIS Conversational Mentor Agent.

Provides:
- Allowlisted Groq-compatible function definitions (JSON schemas)
- Pydantic argument validation
- Session-derived identity & project ownership enforcement (never trusts LLM IDs)
- Server-side confirmation records with expiration & single-use idempotency
- Read-only, State-changing, and Analysis/Orchestration tools reusing existing services
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import logging
from typing import Any, Callable, Literal, Optional
import uuid

from pydantic import BaseModel, Field, ValidationError as PydanticValidationError

from config import Config
from agents.progress_tracking_agent import (
    AgentIntegrationCoordinator,
    ProgressTrackingAgent,
    normalize_milestone_status,
    normalize_task_status,
)
from db.mongo import serialize_doc, serialize_docs
from repositories.feasibility_repository import FeasibilityRepository
from repositories.project_repository import ProjectRepository
from repositories.scope_repository import ScopeRepository
from repositories.user_repository import UserRepository
from services.milestone_service import (
    ValidationError,
    get_deadlines_overview,
    get_project_context,
    resolve_student_local_date,
    today_utc,
    utc_now,
    _canonical_project_str,
)
from services.progress_tracking_service import ProgressTrackingService
from services.report_generator_service import ReportGeneratorService
from services.risk_assessment_service import RiskAssessmentService
from services.documentation_service import DocumentationService
from services.token_usage_service import aggregate_token_usage

logger = logging.getLogger("Aetheris.MentorToolRegistry")

CONFIRMATION_TTL_MINUTES = 15


# ============================================================
# TOOL CONTEXT & DEFINITION
# ============================================================


@dataclass
class ToolExecutionContext:
    db: Any
    student_id: str
    user_doc: dict[str, Any]
    project_id: Optional[str]
    project_doc: Optional[dict[str, Any]]
    members: list[dict[str, Any]]
    member_map: dict[str, dict[str, Any]]
    conversation_id: Optional[str] = None
    turn_id: Optional[str] = None
    confirmed_action_id: Optional[str] = None
    is_direct_confirmed_execution: bool = False


@dataclass
class ToolSpec:
    name: str
    description: str
    category: Literal["read_only", "state_changing", "analysis"]
    requires_confirmation: bool
    args_model: type[BaseModel]
    parameters_schema: dict[str, Any]
    handler: Callable[[ToolExecutionContext, BaseModel], dict[str, Any]]
    allowed_roles: tuple[str, ...] = ("student", "mentor", "admin")


# ============================================================
# PYDANTIC ARGUMENT SCHEMAS
# ============================================================


class EmptyArgs(BaseModel):
    pass


class GetTasksArgs(BaseModel):
    status: Optional[str] = Field(default=None, description="Optional filter: Pending, In Progress, Completed, Blocked, or Overdue.")
    milestone_id: Optional[str] = Field(default=None, description="Optional milestone ID filter.")


class GetConversationHistoryArgs(BaseModel):
    limit: int = Field(default=15, ge=1, le=50)


class GetTokenUsageArgs(BaseModel):
    scope: Literal["project", "all"] = Field(default="project")


class UpdateTaskStatusArgs(BaseModel):
    task_id: Optional[str] = Field(default=None, description="Exact task ID if known.")
    task_query: Optional[str] = Field(default=None, description="Task title or keywords when task_id is unknown.")
    new_status: str = Field(..., description="Target status: Pending, In Progress, Completed, or Blocked.")
    reason: str = Field(default="Updated via Conversational Mentor")


class UpdateMilestoneStatusArgs(BaseModel):
    milestone_id: Optional[str] = Field(default=None, description="Exact milestone ID if known.")
    milestone_query: Optional[str] = Field(default=None, description="Milestone title or keywords if ID unknown.")
    new_status: Optional[str] = Field(default=None, description="Target status: Not Started, In Progress, Completed, or Delayed.")
    new_deadline: Optional[str] = Field(default=None, description="Optional revised deadline in YYYY-MM-DD format.")
    override: bool = Field(default=False, description="Explicit manual override flag if incomplete tasks exist.")
    override_reason: str = Field(default="", description="Required explanation if override is true.")


class RecordDailyCheckinArgs(BaseModel):
    completed_today: list[str] = Field(default_factory=list, description="Tasks or items completed today.")
    in_progress: list[str] = Field(default_factory=list, description="Tasks currently in progress.")
    technical_difficulties: str = Field(default="", description="Technical difficulties encountered.")
    unresolved_blockers: list[str] = Field(default_factory=list, description="Any unresolved blockers.")
    planned_tomorrow: list[str] = Field(default_factory=list, description="Planned activities for tomorrow.")
    assistance_required: str = Field(default="", description="Additional assistance required.")


class RecordWeeklyCheckinArgs(BaseModel):
    week_number: Optional[int] = Field(default=None, ge=1, le=52)
    accomplishments: list[str] = Field(default_factory=list)
    completed_milestones: list[str] = Field(default_factory=list)
    pending_activities: list[str] = Field(default_factory=list)
    technical_challenges: list[str] = Field(default_factory=list)
    next_week_goals: list[str] = Field(default_factory=list)


class ReportBlockerArgs(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(default="")
    severity: Literal["low", "medium", "high", "critical"] = Field(default="medium")
    affected_task_id: Optional[str] = Field(default=None)
    affected_task_query: Optional[str] = Field(default=None)
    affected_milestone_id: Optional[str] = Field(default=None)
    mitigation_steps: list[str] = Field(default_factory=list)


class ResolveBlockerArgs(BaseModel):
    blocker_id: str = Field(..., min_length=3)
    resolution_notes: str = Field(default="Resolved by student")


class RequestTimelineAdjustmentArgs(BaseModel):
    reason: str = Field(default="Schedule adjustment requested due to delays or blockers")
    requested_extension_days: Optional[int] = Field(default=None, ge=1, le=60)


class ApplyTimelineAdjustmentArgs(BaseModel):
    adjustment_id: str = Field(..., min_length=3)
    authorize_final_deadline_extension: bool = Field(default=False)


class GenerateProgressSummaryArgs(BaseModel):
    summary_type: Literal["daily", "weekly", "progress", "technical_issue", "next_steps"] = Field(default="progress")


class TriggerRiskAssessmentArgs(BaseModel):
    reason: str = Field(default="Evaluate blockers and schedule risks")


class GenerateDocumentationArgs(BaseModel):
    report_type: Literal["synopsis", "methodology", "progress", "weekly"] = Field(default="progress")


class GetProjectRisksArgs(BaseModel):
    category: Optional[str] = Field(default=None)
    severity: Optional[str] = Field(default=None)
    status: Optional[str] = Field(default=None)


class AssessProjectRisksArgs(BaseModel):
    scenario: str = Field(default="")


class RiskLookupArgs(BaseModel):
    risk_id: Optional[str] = Field(default=None)
    risk_query: Optional[str] = Field(default=None)


class UpdateRiskStatusArgs(BaseModel):
    risk_id: Optional[str] = Field(default=None)
    risk_query: Optional[str] = Field(default=None)
    new_status: Literal["open", "mitigating", "resolved"]
    monitor_note: Optional[str] = Field(default=None)


class UpdateMitigationChecklistArgs(BaseModel):
    risk_id: Optional[str] = Field(default=None)
    risk_query: Optional[str] = Field(default=None)
    step_index: int = Field(..., ge=0)
    done: bool = True


class ReassessRiskArgs(BaseModel):
    risk_id: Optional[str] = Field(default=None)
    risk_query: Optional[str] = Field(default=None)
    reason: str = Field(default="Reassessed during Conversational Mentor review")
    likelihood: Optional[int] = Field(default=None, ge=1, le=5)
    impact: Optional[int] = Field(default=None, ge=1, le=5)


class CreateTaskFromMitigationArgs(BaseModel):
    risk_id: Optional[str] = Field(default=None)
    risk_query: Optional[str] = Field(default=None)
    step_index: int = Field(default=0, ge=0)
    priority: Literal["P0", "P1", "P2"] = Field(default="P1")


class GenerateDocCapabilityArgs(BaseModel):
    academic_style: Optional[str] = Field(default=None)
    detail_level: Optional[Literal["concise", "standard", "comprehensive"]] = Field(default="standard")
    custom_instructions: Optional[str] = Field(default="")


class ListProjectDocumentsArgs(BaseModel):
    capability: Optional[Literal["synopsis", "methodology", "progress"]] = Field(default=None)


class GetDocumentDetailsArgs(BaseModel):
    doc_id: Optional[str] = Field(default=None)
    capability: Optional[Literal["synopsis", "methodology", "progress"]] = Field(default=None)


# ============================================================
# HELPER FUNCTIONS
# ============================================================


def _require_project(ctx: ToolExecutionContext) -> dict[str, Any]:
    if not ctx.project_doc:
        raise ValidationError("No active project is selected. Please create or select a project first.")
    return ctx.project_doc


def _match_tasks(tasks: list[dict[str, Any]], task_id: Optional[str], task_query: Optional[str]) -> list[dict[str, Any]]:
    if task_id:
        tid_clean = str(task_id).strip()
        exact = [t for t in tasks if str(t.get("id")) == tid_clean or str(t.get("task_id")) == tid_clean]
        if exact:
            return exact
    if task_query:
        q = str(task_query).strip().lower()
        exact_title = [t for t in tasks if (t.get("title") or "").strip().lower() == q]
        if exact_title:
            return exact_title
        contains = [t for t in tasks if q in (t.get("title") or "").strip().lower()]
        if contains:
            return contains
        # Token overlap match
        q_tokens = {w for w in q.replace("-", " ").replace("_", " ").split() if len(w) > 2}
        if q_tokens:
            scored = []
            for t in tasks:
                title_lower = (t.get("title") or "").lower()
                overlap = sum(1 for tok in q_tokens if tok in title_lower)
                if overlap > 0:
                    scored.append((overlap, t))
            if scored:
                scored.sort(key=lambda pair: pair[0], reverse=True)
                top_score = scored[0][0]
                return [pair[1] for pair in scored if pair[0] == top_score]
    return []


def _match_milestones(
    milestones: list[dict[str, Any]],
    milestone_id: Optional[str],
    milestone_query: Optional[str],
) -> list[dict[str, Any]]:
    if milestone_id:
        mid_clean = str(milestone_id).strip()
        exact = [m for m in milestones if str(m.get("id")) == mid_clean]
        if exact:
            return exact
    if milestone_query:
        q = str(milestone_query).strip().lower()
        exact_title = [m for m in milestones if (m.get("title") or "").strip().lower() == q]
        if exact_title:
            return exact_title
        contains = [m for m in milestones if q in (m.get("title") or "").strip().lower()]
        if contains:
            return contains
    return []


def _create_confirmation_record(
    ctx: ToolExecutionContext,
    *,
    action_name: str,
    title: str,
    summary: str,
    payload: dict[str, Any],
    preview: dict[str, Any],
) -> dict[str, Any]:
    col_name = getattr(Config, "MONGODB_COLLECTION_MENTOR_CONFIRMATIONS", "mentor_action_confirmations")
    pid = _canonical_project_str(ctx.project_doc) if ctx.project_doc else None
    now = utc_now()
    expires_at = (now + timedelta(minutes=CONFIRMATION_TTL_MINUTES)).isoformat()
    idem_raw = json.dumps(
        {
            "student_id": ctx.student_id,
            "project_id": pid,
            "action_name": action_name,
            "payload": payload,
            "turn_id": ctx.turn_id,
        },
        sort_keys=True,
    )
    idempotency_key = hashlib.sha256(idem_raw.encode("utf-8")).hexdigest()[:24]

    existing = ctx.db[col_name].find_one(
        {
            "student_id": ctx.student_id,
            "project_id": pid,
            "idempotency_key": idempotency_key,
            "status": "pending",
        }
    )
    if existing:
        return serialize_doc(existing) or existing

    confirmation_id = f"conf_{uuid.uuid4().hex[:12]}"
    doc = {
        "confirmation_id": confirmation_id,
        "student_id": ctx.student_id,
        "project_id": pid,
        "conversation_id": ctx.conversation_id,
        "turn_id": ctx.turn_id,
        "action_name": action_name,
        "title": title,
        "summary": summary,
        "payload": payload,
        "preview": preview,
        "idempotency_key": idempotency_key,
        "status": "pending",
        "expires_at": expires_at,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
        "executed_at": None,
        "execution_result": None,
    }
    ctx.db[col_name].insert_one(doc)
    return serialize_doc(doc) or doc


# ============================================================
# TOOL HANDLERS (READ-ONLY)
# ============================================================


def _handle_get_student_profile(ctx: ToolExecutionContext, _args: EmptyArgs) -> dict[str, Any]:
    u = ctx.user_doc
    return {
        "student_id": ctx.student_id,
        "name": u.get("name"),
        "email": u.get("email"),
        "role": u.get("role", "student"),
        "academic_level": u.get("academic_level", "Undergraduate"),
        "skills": u.get("skills") or [],
        "interests": u.get("interests") or "",
    }


def _handle_get_assigned_faculty_mentor(ctx: ToolExecutionContext, _args: EmptyArgs) -> dict[str, Any]:
    """Retrieve verified assigned faculty mentor(s) for the authenticated student's active project.

    Strictly checks ownership via `ctx.project_doc` and never exposes credentials or other teams' data.
    """
    proj = _require_project(ctx)
    pid = _canonical_project_str(proj)
    db = ctx.db
    if db is None:
        return {"assigned": False, "faculty_mentors": [], "message": "Database is currently unavailable."}

    faculty_id_candidates: set[str] = set()
    sources: dict[str, set[str]] = {}

    def _record_ref(fid: Any, source: str) -> None:
        clean = str(fid or "").strip()
        if clean:
            faculty_id_candidates.add(clean)
            sources.setdefault(clean, set()).add(source)

    # 1. Explicit advisor/mentor/faculty fields directly on the verified project document
    for field in ("mentor_id", "faculty_id", "advisor_id", "supervisor_id"):
        raw = proj.get(field)
        if isinstance(raw, list):
            for item in raw:
                _record_ref(item, "project_record")
        elif raw:
            _record_ref(raw, "project_record")

    # 2. Linked team record for this exact project_id
    team_ids_for_project: set[str] = set()
    teams_col_name = getattr(Config, "MONGODB_COLLECTION_TEAMS", "teams")
    try:
        if teams_col_name in db.list_collection_names():
            for tdoc in db[teams_col_name].find({"project_id": pid}):
                tid = str(tdoc.get("team_id") or tdoc.get("id") or tdoc.get("_id") or "").strip()
                if tid:
                    team_ids_for_project.add(tid)
                for field in ("mentor_id", "faculty_id", "advisor_id", "supervisor_id"):
                    if tdoc.get(field):
                        _record_ref(tdoc.get(field), "team_record")
    except Exception:
        pass

    # 3. `faculty_assignments` collection (project-based primary; legacy student/team only when `project_ids` absent)
    fa_col_name = getattr(Config, "MONGODB_COLLECTION_FACULTY_ASSIGNMENTS", "faculty_assignments")
    try:
        if fa_col_name in db.list_collection_names():
            for fa in db[fa_col_name].find({}):
                fa_fid = str(fa.get("faculty_id") or "").strip()
                if not fa_fid:
                    continue
                if "project_ids" in fa:
                    proj_ids = {str(x).strip() for x in (fa.get("project_ids") or []) if str(x).strip()}
                    if pid in proj_ids:
                        _record_ref(fa_fid, "faculty_assignments")
                else:
                    s_ids = {str(x).strip() for x in (fa.get("student_ids") or []) if str(x).strip()}
                    t_ids = {str(x).strip() for x in (fa.get("team_ids") or []) if str(x).strip()}
                    if str(ctx.student_id) in s_ids or t_ids.intersection(team_ids_for_project):
                        _record_ref(fa_fid, "faculty_assignments")
    except Exception:
        pass

    if not faculty_id_candidates:
        return {
            "assigned": False,
            "project_id": pid,
            "faculty_mentors": [],
            "message": "No faculty mentor is currently assigned to this project in MongoDB.",
        }

    # Resolve safe public faculty profile fields only (never expose password_hash, tokens, or secrets)
    users_col = db[getattr(Config, "MONGODB_COLLECTION_USERS", "users")]
    mentors: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for fid in sorted(faculty_id_candidates):
        doc = users_col.find_one(
            {"$or": [{"id": fid}, {"student_id": fid}, {"email": fid.lower()}]},
            {
                "_id": 0,
                "id": 1,
                "student_id": 1,
                "name": 1,
                "email": 1,
                "role": 1,
                "department": 1,
                "academic_level": 1,
            },
        )
        if not doc:
            continue
        canonical_fid = str(doc.get("id") or doc.get("student_id") or fid)
        if canonical_fid in seen_ids:
            continue
        seen_ids.add(canonical_fid)
        mentors.append(
            {
                "faculty_id": canonical_fid,
                "name": doc.get("name") or "Assigned Faculty Mentor",
                "email": doc.get("email") or "",
                "role": str(doc.get("role") or "faculty").strip().lower(),
                "department": doc.get("department") or doc.get("academic_level") or "",
                "assignment_sources": sorted(sources.get(fid) or set()),
            }
        )

    if not mentors:
        return {
            "assigned": False,
            "project_id": pid,
            "faculty_mentors": [],
            "message": "A faculty assignment reference exists, but the corresponding faculty profile could not be retrieved.",
        }

    return {
        "assigned": True,
        "project_id": pid,
        "count": len(mentors),
        "faculty_mentors": mentors,
    }


def _handle_get_project_details(ctx: ToolExecutionContext, _args: EmptyArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    feas = FeasibilityRepository(db=ctx.db).get_latest_by_project(_canonical_project_str(proj))
    feas_rep = (feas or {}).get("feasibility_report") or {}
    return {
        "project_id": _canonical_project_str(proj),
        "title": proj.get("project_title") or proj.get("title"),
        "description": proj.get("problem_statement") or proj.get("description") or "",
        "domain": proj.get("domain") or "Computer Science",
        "academic_level": proj.get("academic_level") or "Undergraduate",
        "objectives": proj.get("objectives") or [],
        "technology_stack": proj.get("selected_technologies") or proj.get("technology_stack") or proj.get("preferred_technologies") or [],
        "constraints": proj.get("constraints") or [],
        "start_date": proj.get("start_date"),
        "deadline": proj.get("deadline"),
        "duration_weeks": proj.get("duration_weeks") or proj.get("total_weeks") or 12,
        "feasibility_verdict": (feas or {}).get("verdict"),
        "feasibility_score": (feas or {}).get("feasibility_score"),
        "identified_risks": feas_rep.get("concerns") or [],
    }


def _handle_get_project_scope(ctx: ToolExecutionContext, _args: EmptyArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    pid = _canonical_project_str(proj)
    scope = ScopeRepository(db=ctx.db).get_latest_by_project(pid, student_id=ctx.student_id)
    if not scope:
        return {"has_scope": False, "message": "No Scope Definition report has been generated for this project yet."}
    gen = scope.get("generated_scope") or {}
    return {
        "has_scope": True,
        "scope_report_id": scope.get("scope_report_id"),
        "project_overview": gen.get("project_overview"),
        "project_objectives": gen.get("project_objectives") or [],
        "required_concepts": gen.get("required_concepts") or [],
        "in_scope_features": gen.get("in_scope_features") or [],
        "out_of_scope_features": gen.get("out_of_scope_features") or [],
        "core_modules": [m.get("module_name") for m in (gen.get("core_modules") or []) if isinstance(m, dict)],
        "expected_deliverables": gen.get("expected_deliverables") or [],
    }


def _handle_get_project_progress(ctx: ToolExecutionContext, _args: EmptyArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    snap = agent.evaluate_project_progress(proj, user_doc=ctx.user_doc)
    return {
        "project_id": snap["project_id"],
        "overall_completion_pct": snap["overall_completion_pct"],
        "calculation_mode": snap["calculation_mode"],
        "task_stats": snap["task_stats"],
        "milestone_stats": snap["milestone_stats"],
        "planned_vs_actual": snap["planned_vs_actual"],
        "health": snap["health"],
        "forecast": snap["forecast"],
    }


def _handle_get_tasks(ctx: ToolExecutionContext, args: GetTasksArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    snap = agent.evaluate_project_progress(proj, user_doc=ctx.user_doc)
    tasks = snap["tasks"]
    if args.status:
        st_clean = args.status.strip().lower()
        if st_clean in ("overdue", "delayed"):
            tasks = [t for t in tasks if t["is_overdue"] or t["status"] == "Delayed"]
        else:
            norm = normalize_task_status(args.status)
            tasks = [t for t in tasks if t["status"] == norm]
    if args.milestone_id:
        tasks = [t for t in tasks if t.get("milestone_id") == args.milestone_id]
    return {"count": len(tasks), "tasks": tasks}


def _handle_get_milestones(ctx: ToolExecutionContext, _args: EmptyArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    snap = agent.evaluate_project_progress(proj, user_doc=ctx.user_doc)
    return {"count": len(snap["milestones"]), "milestones": snap["milestones"]}


def _handle_get_upcoming_deadlines(ctx: ToolExecutionContext, _args: EmptyArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    overview = get_deadlines_overview(ctx.db, proj, ctx.member_map)
    agent = ProgressTrackingAgent(ctx.db)
    snap = agent.evaluate_project_progress(proj, user_doc=ctx.user_doc)
    upcoming_tasks = [
        t for t in snap["tasks"]
        if t["status"] != "Completed" and t.get("due_date")
    ]
    upcoming_tasks.sort(key=lambda t: t["due_date"])
    return {
        "project_deadline": snap["planned_vs_actual"].get("deadline"),
        "remaining_days": snap["planned_vs_actual"].get("remaining_days"),
        "overdue_tasks": snap["delays"]["overdue_tasks"],
        "approaching_tasks": overview.get("approaching_tasks") or [],
        "upcoming_tasks": upcoming_tasks[:8],
        "overdue_milestones": snap["delays"]["delayed_milestones"],
        "approaching_milestones": overview.get("approaching_milestones") or [],
    }


def _handle_get_conversation_history(ctx: ToolExecutionContext, args: GetConversationHistoryArgs) -> dict[str, Any]:
    msg_col = getattr(Config, "MONGODB_COLLECTION_AI_MESSAGES", "ai_messages")
    query: dict[str, Any] = {"student_id": ctx.student_id}
    if ctx.conversation_id:
        query["conversation_id"] = ctx.conversation_id
    elif ctx.project_id:
        query["project_id"] = ctx.project_id
    docs = list(ctx.db[msg_col].find(query).sort("created_at", -1).limit(args.limit))
    docs.reverse()
    return {"count": len(docs), "messages": serialize_docs(docs)}


def _handle_get_unresolved_blockers(ctx: ToolExecutionContext, _args: EmptyArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    blockers = agent.get_unresolved_blockers(proj)
    return {"count": len(blockers), "blockers": blockers}


def _handle_get_token_usage(ctx: ToolExecutionContext, args: GetTokenUsageArgs) -> dict[str, Any]:
    pid = _canonical_project_str(ctx.project_doc) if (args.scope == "project" and ctx.project_doc) else None
    agg = aggregate_token_usage(
        ctx.db,
        user_id=ctx.student_id,
        project_id=pid,
        limit=10,
    )
    return {
        "scope": "project" if pid else "all",
        "project_id": pid,
        "summary": agg["summary"],
        "by_agent": agg["by_agent"],
        "by_model": agg["by_model"],
    }


# ============================================================
# TOOL HANDLERS (STATE-CHANGING, CONFIRMATION-GATED & IDEMPOTENT)
# ============================================================


def _handle_update_task_status(ctx: ToolExecutionContext, args: UpdateTaskStatusArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    snap = agent.evaluate_project_progress(proj, user_doc=ctx.user_doc)
    matches = _match_tasks(snap["tasks"], args.task_id, args.task_query)

    if not matches:
        return {
            "status": "not_found",
            "message": "No matching task was found in your active project. Ask the student to clarify the exact task name.",
            "available_tasks": [{"id": t["id"], "title": t["title"], "status": t["status"]} for t in snap["tasks"][:10]],
        }
    if len(matches) > 1:
        return {
            "status": "clarification_required",
            "message": f"Multiple tasks ({len(matches)}) matched your description. Ask the student which exact task they want to update.",
            "matching_tasks": [{"id": t["id"], "title": t["title"], "status": t["status"]} for t in matches],
        }

    target = matches[0]
    canonical_new = normalize_task_status(args.new_status)

    if not ctx.is_direct_confirmed_execution:
        conf = _create_confirmation_record(
            ctx,
            action_name="update_task_status",
            title=f"Update Task Status: {target['title']}",
            summary=f"Change '{target['title']}' from '{target['status']}' to '{canonical_new}'.",
            payload={
                "task_id": target["id"],
                "new_status": canonical_new,
                "reason": args.reason,
            },
            preview={
                "entity_type": "task",
                "task_id": target["id"],
                "task_title": target["title"],
                "previous_status": target["status"],
                "proposed_status": canonical_new,
            },
        )
        return {
            "status": "confirmation_required",
            "message": (
                f"Identified task '{target['title']}' (currently '{target['status']}'). "
                f"Confirmation required before changing status to '{canonical_new}'."
            ),
            "confirmation": conf,
        }

    result = agent.update_task_status(
        project_doc=proj,
        user_doc=ctx.user_doc,
        task_id=target["id"],
        new_status=canonical_new,
        reason=args.reason,
        source="conversational_mentor",
        turn_id=ctx.turn_id,
    )
    return {"status": "executed", **result}


def _handle_update_milestone_status(ctx: ToolExecutionContext, args: UpdateMilestoneStatusArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    snap = agent.evaluate_project_progress(proj, user_doc=ctx.user_doc)
    matches = _match_milestones(snap["milestones"], args.milestone_id, args.milestone_query)

    if not matches:
        return {
            "status": "not_found",
            "message": "No matching milestone found in this project.",
            "available_milestones": [{"id": m["id"], "title": m["title"], "status": m["status"]} for m in snap["milestones"]],
        }
    if len(matches) > 1:
        return {
            "status": "clarification_required",
            "message": "Multiple milestones matched. Ask the student to clarify which milestone.",
            "matching_milestones": [{"id": m["id"], "title": m["title"], "status": m["status"]} for m in matches],
        }

    target = matches[0]
    norm_new = normalize_milestone_status(args.new_status) if args.new_status else None
    incomplete = target.get("incomplete_mandatory_tasks") or []
    if norm_new == "Completed" and incomplete and not args.override:
        return {
            "status": "blocked_by_incomplete_tasks",
            "message": (
                f"Milestone '{target['title']}' cannot be marked Completed because "
                f"{len(incomplete)} linked task(s) remain incomplete."
            ),
            "incomplete_tasks": incomplete,
        }

    if not ctx.is_direct_confirmed_execution:
        changes = []
        if norm_new:
            changes.append(f"status '{target['status']}' -> '{norm_new}'")
        if args.new_deadline:
            changes.append(f"deadline '{target.get('deadline')}' -> '{args.new_deadline}'")
        conf = _create_confirmation_record(
            ctx,
            action_name="update_milestone_status",
            title=f"Update Milestone: {target['title']}",
            summary=f"Apply update to milestone '{target['title']}': {', '.join(changes) or 'update'}.",
            payload={
                "milestone_id": target["id"],
                "new_status": norm_new,
                "new_deadline": args.new_deadline,
                "override": args.override,
                "override_reason": args.override_reason,
            },
            preview={
                "entity_type": "milestone",
                "milestone_id": target["id"],
                "milestone_title": target["title"],
                "previous_status": target["status"],
                "proposed_status": norm_new or target["status"],
                "previous_deadline": target.get("deadline"),
                "proposed_deadline": args.new_deadline or target.get("deadline"),
            },
        )
        return {
            "status": "confirmation_required",
            "message": f"Confirmation required before updating milestone '{target['title']}'.",
            "confirmation": conf,
        }

    result = agent.update_milestone_status(
        project_doc=proj,
        user_doc=ctx.user_doc,
        milestone_id=target["id"],
        new_status=norm_new,
        new_deadline=args.new_deadline,
        override=args.override,
        override_reason=args.override_reason,
        source="conversational_mentor",
        turn_id=ctx.turn_id,
    )
    return {"status": "executed", **result}


def _handle_record_daily_checkin(ctx: ToolExecutionContext, args: RecordDailyCheckinArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    pid = _canonical_project_str(proj)
    local_date, _tz = resolve_student_local_date(ctx.user_doc)
    today_str = local_date.isoformat()
    col_name = getattr(Config, "MONGODB_COLLECTION_STUDENT_CHECKINS", "student_checkins")

    existing = ctx.db[col_name].find_one(
        {
            "student_id": ctx.student_id,
            "project_id": pid,
            "checkin_type": "daily",
            "period_key": today_str,
        }
    )
    if existing:
        return {
            "status": "duplicate_prevented",
            "message": f"A daily check-in for today ({today_str}) has already been recorded for this project.",
            "checkin": serialize_doc(existing),
        }

    now_iso = utc_now().isoformat()
    checkin_id = f"chk_d_{uuid.uuid4().hex[:10]}"
    doc = {
        "checkin_id": checkin_id,
        "student_id": ctx.student_id,
        "project_id": pid,
        "checkin_type": "daily",
        "period_key": today_str,
        "completed_today": args.completed_today,
        "in_progress": args.in_progress,
        "technical_difficulties": args.technical_difficulties,
        "unresolved_blockers": args.unresolved_blockers,
        "planned_tomorrow": args.planned_tomorrow,
        "assistance_required": args.assistance_required,
        "turn_id": ctx.turn_id,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    ctx.db[col_name].insert_one(doc)
    return {"status": "recorded", "checkin": serialize_doc(doc)}


def _handle_record_weekly_checkin(ctx: ToolExecutionContext, args: RecordWeeklyCheckinArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    pid = _canonical_project_str(proj)
    today, _tz = resolve_student_local_date(ctx.user_doc)
    iso_year, iso_week, _ = today.isocalendar()
    period_key = f"{iso_year}-W{args.week_number or iso_week:02d}"
    col_name = getattr(Config, "MONGODB_COLLECTION_STUDENT_CHECKINS", "student_checkins")

    existing = ctx.db[col_name].find_one(
        {
            "student_id": ctx.student_id,
            "project_id": pid,
            "checkin_type": "weekly",
            "period_key": period_key,
        }
    )
    if existing:
        return {
            "status": "duplicate_prevented",
            "message": f"A weekly check-in for {period_key} has already been recorded for this project.",
            "checkin": serialize_doc(existing),
        }

    svc = ProgressTrackingService(db=ctx.db)
    report = svc.generate_progress_report(
        pid,
        ctx.student_id,
        report_type="weekly",
        week_number=args.week_number,
        accomplishments=args.accomplishments,
        challenges=args.technical_challenges,
        next_week_goals=args.next_week_goals,
    )

    now_iso = utc_now().isoformat()
    doc = {
        "checkin_id": f"chk_w_{uuid.uuid4().hex[:10]}",
        "student_id": ctx.student_id,
        "project_id": pid,
        "checkin_type": "weekly",
        "period_key": period_key,
        "week_number": args.week_number or iso_week,
        "accomplishments": args.accomplishments,
        "completed_milestones": args.completed_milestones,
        "pending_activities": args.pending_activities,
        "technical_challenges": args.technical_challenges,
        "next_week_goals": args.next_week_goals,
        "progress_report_id": report.get("report_id"),
        "turn_id": ctx.turn_id,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    ctx.db[col_name].insert_one(doc)
    return {"status": "recorded", "checkin": serialize_doc(doc), "weekly_report": report}


def _handle_report_blocker(ctx: ToolExecutionContext, args: ReportBlockerArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    affected_task_id = args.affected_task_id
    affected_task_title = None

    if not affected_task_id and args.affected_task_query:
        snap = agent.evaluate_project_progress(proj, user_doc=ctx.user_doc)
        matches = _match_tasks(snap["tasks"], None, args.affected_task_query)
        if len(matches) == 1:
            affected_task_id = matches[0]["id"]
            affected_task_title = matches[0]["title"]

    if not ctx.is_direct_confirmed_execution:
        conf = _create_confirmation_record(
            ctx,
            action_name="report_blocker",
            title=f"Record Project Blocker: {args.title}",
            summary=f"Record '{args.title}' (severity: {args.severity}) as an unresolved project blocker.",
            payload={
                "title": args.title,
                "description": args.description,
                "severity": args.severity,
                "affected_task_id": affected_task_id,
                "affected_milestone_id": args.affected_milestone_id,
                "mitigation_steps": args.mitigation_steps,
            },
            preview={
                "entity_type": "blocker",
                "title": args.title,
                "severity": args.severity,
                "affected_task_title": affected_task_title,
            },
        )
        return {
            "status": "confirmation_required",
            "message": f"Offer to record blocker '{args.title}' after student confirmation.",
            "confirmation": conf,
        }

    result = agent.report_blocker(
        project_doc=proj,
        user_doc=ctx.user_doc,
        title=args.title,
        description=args.description,
        severity=args.severity,
        affected_task_id=affected_task_id,
        affected_milestone_id=args.affected_milestone_id,
        mitigation_steps=args.mitigation_steps,
        source="conversational_mentor",
        turn_id=ctx.turn_id,
    )
    return {"status": "executed", **result}


def _handle_resolve_blocker(ctx: ToolExecutionContext, args: ResolveBlockerArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    if not ctx.is_direct_confirmed_execution:
        conf = _create_confirmation_record(
            ctx,
            action_name="resolve_blocker",
            title=f"Resolve Blocker: {args.blocker_id}",
            summary=f"Mark blocker {args.blocker_id} as resolved.",
            payload={"blocker_id": args.blocker_id, "resolution_notes": args.resolution_notes},
            preview={"entity_type": "blocker", "blocker_id": args.blocker_id},
        )
        return {
            "status": "confirmation_required",
            "message": f"Confirmation required before resolving blocker '{args.blocker_id}'.",
            "confirmation": conf,
        }

    result = agent.resolve_blocker(
        project_doc=proj,
        user_doc=ctx.user_doc,
        blocker_id=args.blocker_id,
        resolution_notes=args.resolution_notes,
        turn_id=ctx.turn_id,
    )
    return {"status": "executed", **result}


def _handle_apply_approved_timeline_adjustment(ctx: ToolExecutionContext, args: ApplyTimelineAdjustmentArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    if not ctx.is_direct_confirmed_execution:
        conf = _create_confirmation_record(
            ctx,
            action_name="apply_approved_timeline_adjustment",
            title=f"Apply Timeline Adjustment: {args.adjustment_id}",
            summary=f"Apply proposed schedule changes from {args.adjustment_id} to project tasks/milestones.",
            payload={
                "adjustment_id": args.adjustment_id,
                "authorize_final_deadline_extension": args.authorize_final_deadline_extension,
            },
            preview={"entity_type": "timeline_adjustment", "adjustment_id": args.adjustment_id},
        )
        return {
            "status": "confirmation_required",
            "message": f"Explicit student approval required to apply timeline adjustment '{args.adjustment_id}'.",
            "confirmation": conf,
        }

    result = agent.approve_timeline_adjustment(
        project_doc=proj,
        user_doc=ctx.user_doc,
        adjustment_id=args.adjustment_id,
        authorize_final_deadline_extension=args.authorize_final_deadline_extension,
        actor_role=ctx.user_doc.get("role", "student"),
        turn_id=ctx.turn_id,
    )
    return {"status": "executed", **result}


# ============================================================
# TOOL HANDLERS (ANALYSIS & AGENT ORCHESTRATION)
# ============================================================


def _handle_generate_progress_summary(ctx: ToolExecutionContext, args: GenerateProgressSummaryArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    pid = _canonical_project_str(proj)
    svc = ProgressTrackingService(db=ctx.db)
    report = svc.generate_progress_report(pid, ctx.student_id, report_type=args.summary_type)
    return {"status": "generated", "summary": report}


def _handle_recommend_next_tasks(ctx: ToolExecutionContext, _args: EmptyArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    recs = agent.recommend_next_tasks(proj, limit=5)
    return {"count": len(recs), "recommended_tasks": recs}


def _handle_calculate_project_completion(ctx: ToolExecutionContext, _args: EmptyArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    snap = agent.evaluate_project_progress(proj, user_doc=ctx.user_doc)
    return {
        "overall_completion_pct": snap["overall_completion_pct"],
        "calculation_mode": snap["calculation_mode"],
        "task_stats": snap["task_stats"],
        "milestones": [{"id": m["id"], "title": m["title"], "progress_pct": m["progress_pct"]} for m in snap["milestones"]],
    }


def _handle_detect_delayed_tasks(ctx: ToolExecutionContext, _args: EmptyArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    snap = agent.evaluate_project_progress(proj, user_doc=ctx.user_doc)
    return snap["delays"]


def _handle_evaluate_project_health(ctx: ToolExecutionContext, _args: EmptyArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    snap = agent.evaluate_project_progress(proj, user_doc=ctx.user_doc, trigger_orchestration=True, turn_id=ctx.turn_id)
    return {
        "health": snap["health"],
        "planned_vs_actual": snap["planned_vs_actual"],
        "forecast": snap["forecast"],
        "orchestration_events": snap["orchestration_events"],
    }


def _handle_request_timeline_adjustment(ctx: ToolExecutionContext, args: RequestTimelineAdjustmentArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    proposal = agent.propose_timeline_adjustment(
        project_doc=proj,
        user_doc=ctx.user_doc,
        reason=args.reason,
        requested_extension_days=args.requested_extension_days,
        turn_id=ctx.turn_id,
    )
    return {
        "status": "proposal_created",
        "message": "Timeline adjustment proposal created. Present the original vs proposed comparison for approval.",
        "proposal": proposal,
    }


def _handle_trigger_risk_assessment(ctx: ToolExecutionContext, args: TriggerRiskAssessmentArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    agent = ProgressTrackingAgent(ctx.db)
    snap = agent.evaluate_project_progress(proj, user_doc=ctx.user_doc)
    coord = AgentIntegrationCoordinator(ctx.db)
    res = coord.invoke_risk_assessment(
        project_doc=proj,
        user_doc=ctx.user_doc,
        blockers=snap["blockers"],
        delayed_tasks=snap["delays"]["overdue_tasks"],
        reason=args.reason,
        turn_id=ctx.turn_id,
    )
    return res


def _handle_generate_project_documentation(ctx: ToolExecutionContext, args: GenerateDocumentationArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    pid = _canonical_project_str(proj)
    if args.report_type == "weekly":
        svc = ProgressTrackingService(db=ctx.db)
        doc = svc.generate_progress_report(pid, ctx.student_id, report_type="weekly")
        return {"status": "generated", "report_type": "weekly", "report": doc}

    doc_svc = DocumentationService(db=ctx.db)
    doc = doc_svc.generate_document(pid, ctx.student_id, args.report_type)
    return {
        "status": doc.get("status", "generated"),
        "report_type": args.report_type,
        "doc_id": doc.get("doc_id"),
        "version": doc.get("version"),
        "title": doc.get("title"),
        "document": doc,
    }


def _resolve_risk_id(ctx: ToolExecutionContext, risk_id: Optional[str], risk_query: Optional[str]) -> str:
    proj = _require_project(ctx)
    pid = _canonical_project_str(proj)
    svc = RiskAssessmentService(db=ctx.db)
    if risk_id:
        r = svc.get_risk(risk_id, ctx.student_id)
        return r["risk_id"]
    risks = svc.list_risks(pid, ctx.student_id)["risks"]
    if risk_query:
        q = risk_query.strip().lower()
        exact = [r for r in risks if (r.get("title") or "").strip().lower() == q]
        matches = exact or [r for r in risks if q in (r.get("title") or "").strip().lower()]
        if len(matches) == 1:
            return matches[0]["risk_id"]
        if len(matches) > 1:
            titles = ", ".join(m["title"] for m in matches[:4])
            raise ValidationError(f"Multiple risks matched '{risk_query}' ({titles}). Specify exact title or risk_id.")
    if not risks:
        raise ValidationError("No risks found for this project yet.")
    if risk_query:
        raise ValidationError(f"No project risk matched '{risk_query}'.")
    return risks[0]["risk_id"]


def _handle_get_project_risks(ctx: ToolExecutionContext, args: GetProjectRisksArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    pid = _canonical_project_str(proj)
    res = RiskAssessmentService(db=ctx.db).list_risks(
        pid, ctx.student_id, category=args.category, severity=args.severity, status=args.status
    )
    return res


def _handle_assess_project_risks(ctx: ToolExecutionContext, args: AssessProjectRisksArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    pid = _canonical_project_str(proj)
    res = RiskAssessmentService(db=ctx.db).assess_project_risks(
        pid, ctx.student_id, scenario=args.scenario or "", assessment_source="ai_predicted"
    )
    return {
        "status": "assessed",
        "added_count": len(res.get("added") or []),
        "added_titles": [r.get("title") for r in (res.get("added") or [])],
        "summary": res.get("summary"),
        "risks": res.get("risks")[:8],
    }


def _handle_get_risk_details(ctx: ToolExecutionContext, args: RiskLookupArgs) -> dict[str, Any]:
    rid = _resolve_risk_id(ctx, args.risk_id, args.risk_query)
    risk = RiskAssessmentService(db=ctx.db).get_risk(rid, ctx.student_id)
    return {"risk": risk}


def _handle_get_mitigation_recommendations(ctx: ToolExecutionContext, args: RiskLookupArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    pid = _canonical_project_str(proj)
    if args.risk_id or args.risk_query:
        rid = _resolve_risk_id(ctx, args.risk_id, args.risk_query)
        risk = RiskAssessmentService(db=ctx.db).get_risk(rid, ctx.student_id)
        return {
            "risk_id": risk["risk_id"],
            "title": risk["title"],
            "severity": risk["severity"],
            "score": risk["score"],
            "status": risk["status"],
            "mitigations": risk.get("mitigations") or [],
        }
    risks = RiskAssessmentService(db=ctx.db).list_risks(pid, ctx.student_id)["risks"]
    unresolved = [r for r in risks if r.get("status") != "resolved"][:5]
    return {
        "unresolved_count": len(unresolved),
        "recommendations": [
            {
                "risk_id": r["risk_id"],
                "title": r["title"],
                "severity": r["severity"],
                "score": r["score"],
                "mitigations": r.get("mitigations") or [],
            }
            for r in unresolved
        ],
    }


def _handle_update_risk_status(ctx: ToolExecutionContext, args: UpdateRiskStatusArgs) -> dict[str, Any]:
    rid = _resolve_risk_id(ctx, args.risk_id, args.risk_query)
    svc = RiskAssessmentService(db=ctx.db)
    risk = svc.get_risk(rid, ctx.student_id)
    if not ctx.is_direct_confirmed_execution:
        conf = _create_confirmation_record(
            ctx,
            action_name="update_risk_status",
            title=f"Update Risk '{risk['title']}' to '{args.new_status}'",
            summary=f"Change risk '{risk['title']}' status from '{risk['status']}' to '{args.new_status}'.",
            payload={
                "risk_id": rid,
                "new_status": args.new_status,
                "monitor_note": args.monitor_note,
            },
            preview={"entity_type": "risk", "risk_id": rid, "new_status": args.new_status},
        )
        return {
            "status": "confirmation_required",
            "message": f"Confirmation required to mark risk '{risk['title']}' as {args.new_status}.",
            "confirmation": conf,
        }
    res = svc.update_risk(rid, ctx.student_id, {"status": args.new_status, "monitor_note": args.monitor_note})
    return {"status": "executed", **res}


def _handle_update_mitigation_checklist(ctx: ToolExecutionContext, args: UpdateMitigationChecklistArgs) -> dict[str, Any]:
    rid = _resolve_risk_id(ctx, args.risk_id, args.risk_query)
    svc = RiskAssessmentService(db=ctx.db)
    risk = svc.get_risk(rid, ctx.student_id)
    mits = risk.get("mitigations") or []
    if args.step_index < 0 or args.step_index >= len(mits):
        raise ValidationError(f"Mitigation step index {args.step_index} is out of range (0..{max(0, len(mits)-1)}).")
    step_txt = mits[args.step_index].get("text", "")
    if not ctx.is_direct_confirmed_execution:
        conf = _create_confirmation_record(
            ctx,
            action_name="update_mitigation_checklist",
            title=f"Update Mitigation Step for '{risk['title']}'",
            summary=f"Mark step #{args.step_index + 1} ('{step_txt[:70]}') done={args.done}.",
            payload={"risk_id": rid, "step_index": args.step_index, "done": args.done},
            preview={"entity_type": "risk_mitigation", "risk_id": rid, "step_index": args.step_index},
        )
        return {
            "status": "confirmation_required",
            "message": f"Confirmation required to update mitigation step '{step_txt[:60]}'.",
            "confirmation": conf,
        }
    res = svc.update_mitigation_checklist(rid, ctx.student_id, args.step_index, args.done)
    return {"status": "executed", **res}


def _handle_reassess_project_risk(ctx: ToolExecutionContext, args: ReassessRiskArgs) -> dict[str, Any]:
    rid = _resolve_risk_id(ctx, args.risk_id, args.risk_query)
    res = RiskAssessmentService(db=ctx.db).reassess_risk(
        rid, ctx.student_id, reason=args.reason, likelihood=args.likelihood, impact=args.impact
    )
    return {"status": "reassessed", **res}


def _handle_create_task_from_risk_mitigation(ctx: ToolExecutionContext, args: CreateTaskFromMitigationArgs) -> dict[str, Any]:
    rid = _resolve_risk_id(ctx, args.risk_id, args.risk_query)
    svc = RiskAssessmentService(db=ctx.db)
    risk = svc.get_risk(rid, ctx.student_id)
    mits = risk.get("mitigations") or []
    if args.step_index < 0 or args.step_index >= len(mits):
        raise ValidationError(f"Mitigation step index {args.step_index} is out of range.")
    step_txt = mits[args.step_index].get("text", "")
    if not ctx.is_direct_confirmed_execution:
        conf = _create_confirmation_record(
            ctx,
            action_name="create_task_from_risk_mitigation",
            title=f"Create Task from Mitigation: {step_txt[:60]}",
            summary=f"Add Kanban task '{step_txt[:80]}' for risk '{risk['title']}' ({risk['severity']}).",
            payload={"risk_id": rid, "step_index": args.step_index, "priority": args.priority},
            preview={"entity_type": "task", "risk_id": rid, "step_index": args.step_index},
        )
        return {
            "status": "confirmation_required",
            "message": f"Confirmation required before creating Kanban task '{step_txt[:60]}'.",
            "confirmation": conf,
        }
    res = svc.create_task_from_mitigation(
        rid, ctx.student_id, args.step_index, confirmed=True, priority=args.priority
    )
    return {"status": "executed", **res}


def _generate_doc_capability(ctx: ToolExecutionContext, capability: str, args: GenerateDocCapabilityArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    pid = _canonical_project_str(proj)
    inputs: dict[str, Any] = {"detail_level": args.detail_level or "standard"}
    if args.academic_style:
        inputs["academic_style"] = args.academic_style
    if args.custom_instructions:
        inputs["custom_instructions"] = args.custom_instructions
    doc = DocumentationService(db=ctx.db).generate_document(pid, ctx.student_id, capability, user_inputs=inputs)
    return {
        "status": doc.get("status", "generated"),
        "doc_id": doc.get("doc_id"),
        "capability": capability,
        "version": doc.get("version"),
        "title": doc.get("title"),
        "library_document_id": doc.get("library_document_id"),
        "failed_sections": doc.get("failed_sections") or [],
        "sections_preview": {k: str(v)[:180] for k, v in list((doc.get("sections") or {}).items())[:4]},
    }


def _handle_generate_project_synopsis(ctx: ToolExecutionContext, args: GenerateDocCapabilityArgs) -> dict[str, Any]:
    return _generate_doc_capability(ctx, "synopsis", args)


def _handle_generate_project_methodology(ctx: ToolExecutionContext, args: GenerateDocCapabilityArgs) -> dict[str, Any]:
    return _generate_doc_capability(ctx, "methodology", args)


def _handle_generate_project_progress_report(ctx: ToolExecutionContext, args: GenerateDocCapabilityArgs) -> dict[str, Any]:
    return _generate_doc_capability(ctx, "progress", args)


def _handle_list_project_documents(ctx: ToolExecutionContext, args: ListProjectDocumentsArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    pid = _canonical_project_str(proj)
    docs = DocumentationService(db=ctx.db).list_project_documents(
        pid, ctx.student_id, capability=args.capability
    )
    return {
        "count": len(docs),
        "documents": [
            {
                "doc_id": d.get("doc_id"),
                "capability": d.get("capability"),
                "title": d.get("title"),
                "version": d.get("version"),
                "status": d.get("status"),
                "created_at": d.get("created_at"),
                "pdf_filename": d.get("pdf_filename"),
            }
            for d in docs[:15]
        ],
    }


def _handle_get_document_details(ctx: ToolExecutionContext, args: GetDocumentDetailsArgs) -> dict[str, Any]:
    proj = _require_project(ctx)
    pid = _canonical_project_str(proj)
    svc = DocumentationService(db=ctx.db)
    if args.doc_id:
        doc = svc.get_document(args.doc_id, ctx.student_id)
    elif args.capability:
        doc = svc.get_latest_project_documents(pid, ctx.student_id, capability=args.capability)
        if not doc:
            raise ValidationError(f"No '{args.capability}' document generated yet for this project.")
    else:
        docs = svc.list_project_documents(pid, ctx.student_id)
        if not docs:
            raise ValidationError("No generated documentation found for this project yet.")
        doc = docs[0]
    return {
        "doc_id": doc.get("doc_id"),
        "capability": doc.get("capability"),
        "title": doc.get("title"),
        "version": doc.get("version"),
        "status": doc.get("status"),
        "sections": doc.get("sections") or {},
        "verified_metrics": doc.get("verified_metrics"),
    }


# ============================================================
# CENTRALIZED TOOL REGISTRY
# ============================================================


def _build_registry() -> dict[str, ToolSpec]:
    specs = [
        # Read-only tools
        ToolSpec(
            name="get_student_profile",
            description="Retrieve the authenticated student's profile, academic level, skills, and interests.",
            category="read_only",
            requires_confirmation=False,
            args_model=EmptyArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=_handle_get_student_profile,
        ),
        ToolSpec(
            name="get_project_details",
            description="Retrieve the active project's title, description, domain, objectives, tech stack, constraints, and feasibility summary.",
            category="read_only",
            requires_confirmation=False,
            args_model=EmptyArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=_handle_get_project_details,
        ),
        ToolSpec(
            name="get_project_scope",
            description="Retrieve the project's approved scope, required concepts, core modules, in-scope and out-of-scope features.",
            category="read_only",
            requires_confirmation=False,
            args_model=EmptyArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=_handle_get_project_scope,
        ),
        ToolSpec(
            name="get_project_progress",
            description="Retrieve overall project completion percentage, task stats, milestone stats, health status, and forecast.",
            category="read_only",
            requires_confirmation=False,
            args_model=EmptyArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=_handle_get_project_progress,
        ),
        ToolSpec(
            name="get_tasks",
            description="Retrieve project tasks, optionally filtered by status (Pending, In Progress, Completed, Blocked, Overdue) or milestone_id.",
            category="read_only",
            requires_confirmation=False,
            args_model=GetTasksArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "status": {"type": "string", "description": "Optional status filter: Pending, In Progress, Completed, Blocked, Overdue"},
                    "milestone_id": {"type": "string", "description": "Optional milestone ID"},
                },
                "required": [],
            },
            handler=_handle_get_tasks,
        ),
        ToolSpec(
            name="get_milestones",
            description="Retrieve project milestones with deadlines, completion percentage, and incomplete task counts.",
            category="read_only",
            requires_confirmation=False,
            args_model=EmptyArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=_handle_get_milestones,
        ),
        ToolSpec(
            name="get_upcoming_deadlines",
            description="Retrieve upcoming task and milestone deadlines, overdue items, and remaining project duration.",
            category="read_only",
            requires_confirmation=False,
            args_model=EmptyArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=_handle_get_upcoming_deadlines,
        ),
        ToolSpec(
            name="get_conversation_history",
            description="Retrieve recent persisted messages from the student's current or project mentor conversation.",
            category="read_only",
            requires_confirmation=False,
            args_model=GetConversationHistoryArgs,
            parameters_schema={
                "type": "object",
                "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 50}},
                "required": [],
            },
            handler=_handle_get_conversation_history,
        ),
        ToolSpec(
            name="get_unresolved_blockers",
            description="Retrieve currently open/unresolved project blockers and their severity.",
            category="read_only",
            requires_confirmation=False,
            args_model=EmptyArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=_handle_get_unresolved_blockers,
        ),
        ToolSpec(
            name="get_token_usage",
            description="Retrieve actual AI token consumption metrics for the active project or student account.",
            category="read_only",
            requires_confirmation=False,
            args_model=GetTokenUsageArgs,
            parameters_schema={
                "type": "object",
                "properties": {"scope": {"type": "string", "enum": ["project", "all"]}},
                "required": [],
            },
            handler=_handle_get_token_usage,
        ),
        ToolSpec(
            name="get_assigned_faculty_mentor",
            description="Retrieve the verified faculty mentor/advisor assigned to the authenticated student's active project from MongoDB.",
            category="read_only",
            requires_confirmation=False,
            args_model=EmptyArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=_handle_get_assigned_faculty_mentor,
        ),
        # State-changing tools
        ToolSpec(
            name="update_task_status",
            description="Propose or execute a task status update (Pending, In Progress, Completed, Blocked). Identifies matching task and requires confirmation.",
            category="state_changing",
            requires_confirmation=True,
            args_model=UpdateTaskStatusArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "task_id": {"type": "string", "description": "Exact task ID if known"},
                    "task_query": {"type": "string", "description": "Task title or keywords"},
                    "new_status": {"type": "string", "description": "Pending | In Progress | Completed | Blocked"},
                    "reason": {"type": "string", "description": "Reason for status change"},
                },
                "required": ["new_status"],
            },
            handler=_handle_update_task_status,
        ),
        ToolSpec(
            name="update_milestone_status",
            description="Propose or execute a milestone status or deadline update. Blocks completion if linked tasks remain incomplete unless authorized override.",
            category="state_changing",
            requires_confirmation=True,
            args_model=UpdateMilestoneStatusArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "milestone_id": {"type": "string"},
                    "milestone_query": {"type": "string"},
                    "new_status": {"type": "string"},
                    "new_deadline": {"type": "string", "description": "YYYY-MM-DD"},
                    "override": {"type": "boolean"},
                    "override_reason": {"type": "string"},
                },
                "required": [],
            },
            handler=_handle_update_milestone_status,
        ),
        ToolSpec(
            name="record_daily_checkin",
            description="Record the student's daily check-in (completed today, in progress, difficulties, blockers, tomorrow's plan, assistance needed). Prevents duplicate daily check-ins.",
            category="state_changing",
            requires_confirmation=False,
            args_model=RecordDailyCheckinArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "completed_today": {"type": "array", "items": {"type": "string"}},
                    "in_progress": {"type": "array", "items": {"type": "string"}},
                    "technical_difficulties": {"type": "string"},
                    "unresolved_blockers": {"type": "array", "items": {"type": "string"}},
                    "planned_tomorrow": {"type": "array", "items": {"type": "string"}},
                    "assistance_required": {"type": "string"},
                },
                "required": [],
            },
            handler=_handle_record_daily_checkin,
        ),
        ToolSpec(
            name="record_weekly_checkin",
            description="Record a structured weekly review and generate a persistent weekly progress summary report.",
            category="state_changing",
            requires_confirmation=False,
            args_model=RecordWeeklyCheckinArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "week_number": {"type": "integer", "minimum": 1, "maximum": 52},
                    "accomplishments": {"type": "array", "items": {"type": "string"}},
                    "completed_milestones": {"type": "array", "items": {"type": "string"}},
                    "pending_activities": {"type": "array", "items": {"type": "string"}},
                    "technical_challenges": {"type": "array", "items": {"type": "string"}},
                    "next_week_goals": {"type": "array", "items": {"type": "string"}},
                },
                "required": [],
            },
            handler=_handle_record_weekly_checkin,
        ),
        ToolSpec(
            name="report_blocker",
            description="Offer/record a technical or project blocker (requires student confirmation before saving).",
            category="state_changing",
            requires_confirmation=True,
            args_model=ReportBlockerArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
                    "affected_task_id": {"type": "string"},
                    "affected_task_query": {"type": "string"},
                    "affected_milestone_id": {"type": "string"},
                    "mitigation_steps": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["title"],
            },
            handler=_handle_report_blocker,
        ),
        ToolSpec(
            name="resolve_blocker",
            description="Mark an existing project blocker as resolved (requires confirmation).",
            category="state_changing",
            requires_confirmation=True,
            args_model=ResolveBlockerArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "blocker_id": {"type": "string"},
                    "resolution_notes": {"type": "string"},
                },
                "required": ["blocker_id"],
            },
            handler=_handle_resolve_blocker,
        ),
        ToolSpec(
            name="apply_approved_timeline_adjustment",
            description="Apply an existing timeline adjustment proposal after explicit student approval.",
            category="state_changing",
            requires_confirmation=True,
            args_model=ApplyTimelineAdjustmentArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "adjustment_id": {"type": "string"},
                    "authorize_final_deadline_extension": {"type": "boolean"},
                },
                "required": ["adjustment_id"],
            },
            handler=_handle_apply_approved_timeline_adjustment,
        ),
        # Analysis & orchestration tools
        ToolSpec(
            name="generate_progress_summary",
            description="Generate and persist a structured progress summary report using live project records.",
            category="analysis",
            requires_confirmation=False,
            args_model=GenerateProgressSummaryArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "summary_type": {
                        "type": "string",
                        "enum": ["daily", "weekly", "progress", "technical_issue", "next_steps"],
                    }
                },
                "required": [],
            },
            handler=_handle_generate_progress_summary,
        ),
        ToolSpec(
            name="recommend_next_tasks",
            description="Recommend the highest-priority next tasks to work on based on overdue status, dependencies, and priority.",
            category="analysis",
            requires_confirmation=False,
            args_model=EmptyArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=_handle_recommend_next_tasks,
        ),
        ToolSpec(
            name="calculate_project_completion",
            description="Deterministically calculate overall project completion percentage and milestone progress.",
            category="analysis",
            requires_confirmation=False,
            args_model=EmptyArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=_handle_calculate_project_completion,
        ),
        ToolSpec(
            name="detect_delayed_tasks",
            description="Detect overdue tasks, delayed milestones, dependency conflicts, and insufficient remaining duration.",
            category="analysis",
            requires_confirmation=False,
            args_model=EmptyArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=_handle_detect_delayed_tasks,
        ),
        ToolSpec(
            name="evaluate_project_health",
            description="Evaluate overall project health (On Track, At Risk, Delayed, Completed), planned vs actual progress, and completion forecast.",
            category="analysis",
            requires_confirmation=False,
            args_model=EmptyArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=_handle_evaluate_project_health,
        ),
        ToolSpec(
            name="request_timeline_adjustment",
            description="Analyze delays and dependencies to create a proposed timeline adjustment (original vs proposed) without overwriting deadlines.",
            category="analysis",
            requires_confirmation=False,
            args_model=RequestTimelineAdjustmentArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "reason": {"type": "string"},
                    "requested_extension_days": {"type": "integer", "minimum": 1, "maximum": 60},
                },
                "required": [],
            },
            handler=_handle_request_timeline_adjustment,
        ),
        ToolSpec(
            name="trigger_risk_assessment",
            description="Conditionally trigger the Risk Assessment Agent (or honest risk telemetry if standalone teammate agent is awaiting integration).",
            category="analysis",
            requires_confirmation=False,
            args_model=TriggerRiskAssessmentArgs,
            parameters_schema={
                "type": "object",
                "properties": {"reason": {"type": "string"}},
                "required": [],
            },
            handler=_handle_trigger_risk_assessment,
        ),
        ToolSpec(
            name="generate_project_documentation",
            description="Trigger project documentation or weekly report generation (synopsis, methodology, progress, weekly).",
            category="analysis",
            requires_confirmation=False,
            args_model=GenerateDocumentationArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "report_type": {"type": "string", "enum": ["synopsis", "methodology", "progress", "weekly"]}
                },
                "required": [],
            },
            handler=_handle_generate_project_documentation,
        ),
        # Risk Assessment & Mitigation Tools
        ToolSpec(
            name="get_project_risks",
            description="List project risks with optional category, severity, or status filters and summary posture.",
            category="read_only",
            requires_confirmation=False,
            args_model=GetProjectRisksArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "category": {"type": "string"},
                    "severity": {"type": "string"},
                    "status": {"type": "string"},
                },
                "required": [],
            },
            handler=_handle_get_project_risks,
        ),
        ToolSpec(
            name="assess_project_risks",
            description="Run Risk Assessment Agent to identify new grounded project risks (with optional scenario).",
            category="analysis",
            requires_confirmation=False,
            args_model=AssessProjectRisksArgs,
            parameters_schema={
                "type": "object",
                "properties": {"scenario": {"type": "string"}},
                "required": [],
            },
            handler=_handle_assess_project_risks,
        ),
        ToolSpec(
            name="get_risk_details",
            description="Get detailed information, scoring, mitigations, and history for a specific project risk.",
            category="read_only",
            requires_confirmation=False,
            args_model=RiskLookupArgs,
            parameters_schema={
                "type": "object",
                "properties": {"risk_id": {"type": "string"}, "risk_query": {"type": "string"}},
                "required": [],
            },
            handler=_handle_get_risk_details,
        ),
        ToolSpec(
            name="get_mitigation_recommendations",
            description="Retrieve concrete mitigation checklist steps for unresolved project risks.",
            category="read_only",
            requires_confirmation=False,
            args_model=RiskLookupArgs,
            parameters_schema={
                "type": "object",
                "properties": {"risk_id": {"type": "string"}, "risk_query": {"type": "string"}},
                "required": [],
            },
            handler=_handle_get_mitigation_recommendations,
        ),
        ToolSpec(
            name="update_risk_status",
            description="Propose updating a risk status (open|mitigating|resolved); requires confirmation.",
            category="state_changing",
            requires_confirmation=True,
            args_model=UpdateRiskStatusArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "risk_id": {"type": "string"},
                    "risk_query": {"type": "string"},
                    "new_status": {"type": "string", "enum": ["open", "mitigating", "resolved"]},
                    "monitor_note": {"type": "string"},
                },
                "required": ["new_status"],
            },
            handler=_handle_update_risk_status,
        ),
        ToolSpec(
            name="update_mitigation_checklist",
            description="Propose toggling a mitigation step done/undone; requires confirmation.",
            category="state_changing",
            requires_confirmation=True,
            args_model=UpdateMitigationChecklistArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "risk_id": {"type": "string"},
                    "risk_query": {"type": "string"},
                    "step_index": {"type": "integer"},
                    "done": {"type": "boolean"},
                },
                "required": ["step_index"],
            },
            handler=_handle_update_mitigation_checklist,
        ),
        ToolSpec(
            name="reassess_project_risk",
            description="Reassess likelihood/impact of an existing risk while preserving mitigation history.",
            category="analysis",
            requires_confirmation=False,
            args_model=ReassessRiskArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "risk_id": {"type": "string"},
                    "risk_query": {"type": "string"},
                    "reason": {"type": "string"},
                    "likelihood": {"type": "integer"},
                    "impact": {"type": "integer"},
                },
                "required": [],
            },
            handler=_handle_reassess_project_risk,
        ),
        ToolSpec(
            name="create_task_from_risk_mitigation",
            description="Propose converting an approved mitigation step into a Kanban project task; requires confirmation.",
            category="state_changing",
            requires_confirmation=True,
            args_model=CreateTaskFromMitigationArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "risk_id": {"type": "string"},
                    "risk_query": {"type": "string"},
                    "step_index": {"type": "integer"},
                    "priority": {"type": "string", "enum": ["P0", "P1", "P2"]},
                },
                "required": [],
            },
            handler=_handle_create_task_from_risk_mitigation,
        ),
        # Documentation Generation Agent Tools
        ToolSpec(
            name="generate_project_synopsis",
            description="Generate and save an academic Project Synopsis in MongoDB & Document Library.",
            category="analysis",
            requires_confirmation=False,
            args_model=GenerateDocCapabilityArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "academic_style": {"type": "string"},
                    "detail_level": {"type": "string", "enum": ["concise", "standard", "comprehensive"]},
                    "custom_instructions": {"type": "string"},
                },
                "required": [],
            },
            handler=_handle_generate_project_synopsis,
        ),
        ToolSpec(
            name="generate_project_methodology",
            description="Generate and save an academic Project Methodology in MongoDB & Document Library.",
            category="analysis",
            requires_confirmation=False,
            args_model=GenerateDocCapabilityArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "academic_style": {"type": "string"},
                    "detail_level": {"type": "string", "enum": ["concise", "standard", "comprehensive"]},
                    "custom_instructions": {"type": "string"},
                },
                "required": [],
            },
            handler=_handle_generate_project_methodology,
        ),
        ToolSpec(
            name="generate_project_progress_report",
            description="Generate and save a DB-verified Project Progress Report in MongoDB & Document Library.",
            category="analysis",
            requires_confirmation=False,
            args_model=GenerateDocCapabilityArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "academic_style": {"type": "string"},
                    "detail_level": {"type": "string", "enum": ["concise", "standard", "comprehensive"]},
                    "custom_instructions": {"type": "string"},
                },
                "required": [],
            },
            handler=_handle_generate_project_progress_report,
        ),
        ToolSpec(
            name="list_project_documents",
            description="List generated Documentation Agent versions (synopsis, methodology, progress) for this project.",
            category="read_only",
            requires_confirmation=False,
            args_model=ListProjectDocumentsArgs,
            parameters_schema={
                "type": "object",
                "properties": {"capability": {"type": "string", "enum": ["synopsis", "methodology", "progress"]}},
                "required": [],
            },
            handler=_handle_list_project_documents,
        ),
        ToolSpec(
            name="get_document_details",
            description="Retrieve sections and verified metrics for a generated documentation record.",
            category="read_only",
            requires_confirmation=False,
            args_model=GetDocumentDetailsArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "doc_id": {"type": "string"},
                    "capability": {"type": "string", "enum": ["synopsis", "methodology", "progress"]},
                },
                "required": [],
            },
            handler=_handle_get_document_details,
        ),
    ]
    from services.mentor_team_tools import build_team_tool_specs

    specs.extend(build_team_tool_specs(ToolSpec, _create_confirmation_record))
    return {s.name: s for s in specs}


TOOL_REGISTRY: dict[str, ToolSpec] = _build_registry()


def get_groq_tool_schemas() -> list[dict[str, Any]]:
    """Return Groq/OpenAI-compatible `tools` list for all allowlisted tools."""
    return [
        {
            "type": "function",
            "function": {
                "name": spec.name,
                "description": spec.description,
                "parameters": spec.parameters_schema,
            },
        }
        for spec in TOOL_REGISTRY.values()
    ]


def is_read_only_tool(tool_name: str) -> bool:
    spec = TOOL_REGISTRY.get(str(tool_name or "").strip())
    return bool(spec and spec.category == "read_only")


_COMPACT_TOOL_DESCRIPTIONS: dict[str, str] = {
    "get_student_profile": "Get student profile & skills.",
    "get_assigned_faculty_mentor": "Get assigned faculty mentor/advisor name, email & role for this project.",
    "get_project_details": "Get active project title, domain, stack, objectives, deadline.",
    "get_project_scope": "Get project in-scope/out-of-scope features and deliverables.",
    "get_project_progress": "Get completion %, task/milestone stats, health, forecast.",
    "get_tasks": "List tasks, optionally filtered by status or milestone_id.",
    "get_milestones": "List milestones with deadlines and completion %.",
    "get_upcoming_deadlines": "Get overdue & upcoming task/milestone deadlines.",
    "get_conversation_history": "Get recent messages from this conversation.",
    "get_unresolved_blockers": "List open project blockers.",
    "get_token_usage": "Get AI token usage summary.",
    "update_task_status": "Propose task status change (Pending|In Progress|Completed|Blocked); requires confirmation.",
    "update_milestone_status": "Propose milestone status or deadline change; requires confirmation.",
    "record_daily_checkin": "Save daily check-in (completed, in_progress, difficulties, blockers, plan).",
    "record_weekly_checkin": "Save weekly check-in and generate weekly report.",
    "report_blocker": "Propose logging a project blocker; requires confirmation.",
    "resolve_blocker": "Propose marking a blocker resolved; requires confirmation.",
    "apply_approved_timeline_adjustment": "Apply an approved timeline adjustment.",
    "generate_progress_summary": "Generate a progress summary report.",
    "recommend_next_tasks": "Recommend top priority next tasks.",
    "calculate_project_completion": "Compute project completion %.",
    "detect_delayed_tasks": "Detect overdue tasks & dependency conflicts.",
    "evaluate_project_health": "Evaluate project health and completion forecast.",
    "request_timeline_adjustment": "Propose timeline adjustment (original vs proposed).",
    "trigger_risk_assessment": "Evaluate project risks via Risk Assessment Agent.",
    "generate_project_documentation": "Generate project report (synopsis|methodology|progress|weekly).",
    "get_project_risks": "List project risks & severity counts.",
    "assess_project_risks": "Run AI risk scan for project or scenario.",
    "get_risk_details": "Get details & checklist for a specific risk.",
    "get_mitigation_recommendations": "Get mitigation steps for open risks.",
    "update_risk_status": "Propose risk status update (open|mitigating|resolved).",
    "update_mitigation_checklist": "Propose toggling a mitigation step done/undone.",
    "reassess_project_risk": "Reassess likelihood/impact of an existing risk.",
    "create_task_from_risk_mitigation": "Propose creating a Kanban task from a mitigation step.",
    "generate_project_synopsis": "Generate & save project synopsis.",
    "generate_project_methodology": "Generate & save project methodology.",
    "generate_project_progress_report": "Generate & save DB-verified progress report.",
    "list_project_documents": "List generated project documents.",
    "get_document_details": "Read sections of a generated document.",
    "get_project_team": "List teammate profiles, roles, skills, responsibilities.",
    "get_team_member_details": "Get role, skills & details for one teammate.",
    "get_team_member_tasks": "List tasks assigned to teammate(s).",
    "get_team_workload": "Compute team workload %, completion contribution, overdue counts.",
    "get_team_progress_summary": "Summarize team progress, milestones & blockers.",
    "recommend_task_assignment": "Suggest balanced task assignments based on skills & load.",
    "add_project_team_member": "Propose adding a teammate profile; requires confirmation.",
    "update_team_member_details": "Propose updating teammate role/skills; requires confirmation.",
    "assign_task_to_team_member": "Propose assigning a task to a teammate; requires confirmation.",
    "reassign_project_task": "Propose reassigning a task; requires confirmation.",
    "get_tech_stack_recommendations": "Get saved technologies & AI tech stack options for team.",
}


def _compact_schema(spec: ToolSpec) -> dict[str, Any]:
    """Build a minimal-token OpenAI/Groq function definition preserving exact schema semantics."""
    params = dict(spec.parameters_schema or {"type": "object", "properties": {}, "required": []})
    props = params.get("properties")
    if isinstance(props, dict) and props:
        slim_props = {}
        for k, v in props.items():
            if isinstance(v, dict):
                entry = {pk: pv for pk, pv in v.items() if pk != "description"}
                slim_props[k] = entry
            else:
                slim_props[k] = v
        params = {**params, "properties": slim_props}
    return {
        "type": "function",
        "function": {
            "name": spec.name,
            "description": _COMPACT_TOOL_DESCRIPTIONS.get(spec.name, spec.description[:90]),
            "parameters": params,
        },
    }


def select_relevant_tool_schemas(
    message: str,
    *,
    workflow_state: Optional[str] = None,
    llm_guidance_mode: Optional[str] = None,
    has_project: bool = True,
    max_tools: int = 7,
) -> list[dict[str, Any]]:
    """Dynamically select only relevant compact tool schemas for the current turn.

    Reduces prompt tool-schema footprint from ~2,000+ tokens down to ~300-650 tokens
    while preserving native tool calling for every relevant capability.
    """
    if not has_project:
        return [_compact_schema(TOOL_REGISTRY["get_student_profile"])]

    lower = (message or "").lower()
    selected: list[str] = []

    def _add(*names: str) -> None:
        for n in names:
            if n in TOOL_REGISTRY and n not in selected:
                selected.append(n)

    if llm_guidance_mode in ("technical_difficulty", "guidance_followup"):
        _add("report_blocker", "get_unresolved_blockers", "get_project_details", "get_tasks", "recommend_next_tasks")
    else:
        is_faculty_q = any(
            k in lower
            for k in (
                "faculty",
                "advisor",
                "supervisor",
                "professor",
                "guide",
                "assigned mentor",
                "our mentor",
                "my mentor",
            )
        )
        is_team_q = any(
            k in lower
            for k in (
                "team",
                "teammate",
                "member",
                "everyone",
                "leader",
                "my role",
                "our role",
                "who ",
                "whose",
                "workload",
                "distribute",
                "balance",
                "assign",
                "reassign",
                "responsib",
                "contributor",
            )
        )
        is_task_q = any(
            k in lower
            for k in (
                "task",
                "completed",
                "finished",
                "done",
                "working on",
                "pending",
                "todo",
                "recommend",
                "next",
                "should i",
                "should we",
            )
        )
        is_task_mutation = any(
            k in lower
            for k in (
                "mark ",
                "update ",
                "set ",
                "change ",
                "i completed",
                "i finished",
                "we completed",
                "we finished",
                "done with",
                "wrapped up",
            )
        )

        # Combined team + task question: prioritize every tool needed to separate the user's vs teammates' work
        if is_team_q and is_task_q:
            _add(
                "get_project_team",
                "get_team_member_tasks",
                "get_tasks",
                "get_student_profile",
                "get_project_details",
                "recommend_next_tasks",
                "get_assigned_faculty_mentor",
            )
        elif is_faculty_q:
            _add("get_assigned_faculty_mentor", "get_project_team")

        if any(k in lower for k in ("progress", "completion", "percentage", "status", "health", "forecast", "summary", "how am i doing", "how are we doing", "how is our project")):
            _add("get_project_progress", "get_milestones", "get_tasks", "evaluate_project_health")
        if is_task_q:
            _add("get_tasks")
            if is_task_mutation:
                _add("update_task_status")
            _add("get_team_member_tasks", "recommend_next_tasks", "get_student_profile")
        if any(k in lower for k in ("milestone", "phase")):
            _add("get_milestones", "update_milestone_status", "get_tasks")
        if any(k in lower for k in ("deadline", "due", "overdue", "delay", "late", "behind", "timeline", "schedule", "extend", "adjust")):
            _add("get_upcoming_deadlines", "detect_delayed_tasks", "request_timeline_adjustment", "apply_approved_timeline_adjustment")
        if any(k in lower for k in ("risk", "severity", "mitigat", "vulnerab", "reassess", "checklist")):
            _add(
                "get_project_risks",
                "get_risk_details",
                "get_mitigation_recommendations",
                "assess_project_risks",
                "update_risk_status",
                "reassess_project_risk",
                "create_task_from_risk_mitigation",
            )
        if any(k in lower for k in ("blocker", "blocked", "stuck", "error", "bug", "issue", "fail", "cannot", "can't", "resolve")):
            _add("get_unresolved_blockers", "report_blocker", "resolve_blocker", "trigger_risk_assessment")
        if any(k in lower for k in ("check-in", "checkin", "daily", "weekly")):
            _add("record_daily_checkin", "record_weekly_checkin", "recommend_next_tasks")
        if any(k in lower for k in ("synopsis", "methodology", "progress report", "document", "documentation", "report", "pdf", "library")):
            _add(
                "generate_project_synopsis",
                "generate_project_methodology",
                "generate_project_progress_report",
                "list_project_documents",
                "get_document_details",
                "generate_progress_summary",
            )
        if is_team_q:
            _add(
                "get_project_team",
                "get_team_member_tasks",
                "get_team_member_details",
                "get_team_workload",
                "get_student_profile",
                "get_assigned_faculty_mentor",
                "get_team_progress_summary",
                "recommend_task_assignment",
                "assign_task_to_team_member",
                "reassign_project_task",
                "add_project_team_member",
                "update_team_member_details",
            )
        if any(k in lower for k in ("scope", "objective", "tech", "stack", "project", "detail", "overview", "implement", "auth", "jwt", "session", "database", "api", "backend", "frontend", "deploy")):
            _add("get_project_details", "get_project_scope", "get_tech_stack_recommendations")
        if any(k in lower for k in ("token", "usage", "cost")):
            _add("get_token_usage")
        if any(k in lower for k in ("history", "previous", "earlier", "we discussed")):
            _add("get_conversation_history")
        if any(k in lower for k in ("profile", "skill", "my level")):
            _add("get_student_profile")

    # Sensible compact fallback for general queries so read tools remain available when needed
    if not selected:
        _add(
            "get_project_progress",
            "get_tasks",
            "get_milestones",
            "get_project_details",
            "get_project_team",
            "get_assigned_faculty_mentor",
            "recommend_next_tasks",
            "get_upcoming_deadlines",
        )

    return [_compact_schema(TOOL_REGISTRY[name]) for name in selected[:max_tools]]


def execute_registered_tool(
    ctx: ToolExecutionContext,
    tool_name: str,
    raw_arguments: str | dict[str, Any],
) -> dict[str, Any]:
    """Validate tool name against allowlist, validate role & arguments, and execute Python handler."""
    spec = TOOL_REGISTRY.get(str(tool_name or "").strip())
    if not spec:
        return {"ok": False, "error": f"Tool '{tool_name}' is not in the authorized tool allowlist."}

    user_role = str(ctx.user_doc.get("role") or "student").lower()
    if user_role not in spec.allowed_roles:
        return {"ok": False, "error": f"Role '{user_role}' is not authorized to invoke tool '{tool_name}'."}

    if isinstance(raw_arguments, str):
        try:
            parsed_args = json.loads(raw_arguments) if raw_arguments.strip() else {}
        except json.JSONDecodeError as exc:
            return {"ok": False, "error": f"Invalid JSON arguments for '{tool_name}': {exc}"}
    elif isinstance(raw_arguments, dict):
        parsed_args = raw_arguments
    else:
        return {"ok": False, "error": f"Invalid arguments type for '{tool_name}'."}

    if not isinstance(parsed_args, dict):
        return {"ok": False, "error": f"Tool arguments for '{tool_name}' must be a JSON object."}

    # Strip any LLM-injected authorization/identity overrides so session identity is never spoofed
    for forbidden_key in ("student_id", "user_id", "owner_id", "role"):
        parsed_args.pop(forbidden_key, None)

    try:
        validated = spec.args_model(**parsed_args)
    except PydanticValidationError as exc:
        return {"ok": False, "error": f"Argument validation failed for '{tool_name}': {exc.errors()[0].get('msg')}"}

    try:
        result = spec.handler(ctx, validated)
        return {"ok": True, "tool": tool_name, "result": result}
    except ValidationError as val_err:
        return {"ok": False, "tool": tool_name, "error": val_err.message}
    except Exception as exc:
        logger.error("Tool '%s' execution error: %s", tool_name, exc, exc_info=True)
        return {"ok": False, "tool": tool_name, "error": f"Tool '{tool_name}' failed: {str(exc)}"}


def confirm_pending_action(
    *,
    db: Any,
    student_id: str,
    user_doc: dict[str, Any],
    confirmation_id: str,
    idempotency_key: Optional[str] = None,
) -> dict[str, Any]:
    """Verify ownership, expiry, and single-use idempotency, then execute confirmed state-changing tool."""
    col_name = getattr(Config, "MONGODB_COLLECTION_MENTOR_CONFIRMATIONS", "mentor_action_confirmations")
    conf = db[col_name].find_one({"confirmation_id": str(confirmation_id)})
    if not conf:
        raise ValidationError("Confirmation record not found.")

    if str(conf.get("student_id")) != str(student_id):
        raise PermissionError("Unauthorized: confirmation does not belong to the authenticated student.")

    status = conf.get("status")
    if status == "confirmed":
        if idempotency_key and idempotency_key == conf.get("idempotency_key"):
            return {
                "already_executed": True,
                "confirmation": serialize_doc(conf),
                "result": conf.get("execution_result"),
            }
        raise ValidationError("This confirmation has already been used and cannot be reused.")

    if status != "pending":
        raise ValidationError(f"Confirmation is no longer pending (status: {status}).")

    expires_at = conf.get("expires_at")
    if expires_at:
        exp_dt = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
        if utc_now() > exp_dt:
            db[col_name].update_one(
                {"_id": conf["_id"]},
                {"$set": {"status": "expired", "updated_at": utc_now().isoformat()}},
            )
            raise ValidationError("Confirmation has expired. Please request the action again.")

    # Atomic claim to prevent concurrent double-execution
    claim_res = db[col_name].update_one(
        {"_id": conf["_id"], "status": "pending"},
        {"$set": {"status": "executing", "updated_at": utc_now().isoformat()}},
    )
    if claim_res.matched_count == 0:
        raise ValidationError("Confirmation was already claimed by another request.")

    project_id = conf.get("project_id")
    project_doc = None
    members: list[dict[str, Any]] = []
    member_map: dict[str, dict[str, Any]] = {}
    if project_id:
        project_doc, members, member_map = get_project_context(db, project_id, user_doc)

    ctx = ToolExecutionContext(
        db=db,
        student_id=str(student_id),
        user_doc=user_doc,
        project_id=project_id,
        project_doc=project_doc,
        members=members,
        member_map=member_map,
        conversation_id=conf.get("conversation_id"),
        turn_id=conf.get("turn_id"),
        confirmed_action_id=confirmation_id,
        is_direct_confirmed_execution=True,
    )

    try:
        exec_res = execute_registered_tool(ctx, conf["action_name"], dict(conf.get("payload") or {}))
        if not exec_res.get("ok"):
            db[col_name].update_one(
                {"_id": conf["_id"]},
                {
                    "$set": {
                        "status": "failed",
                        "execution_result": exec_res,
                        "updated_at": utc_now().isoformat(),
                    }
                },
            )
            raise ValidationError(exec_res.get("error") or "Confirmed action failed.")

        now_iso = utc_now().isoformat()
        db[col_name].update_one(
            {"_id": conf["_id"]},
            {
                "$set": {
                    "status": "confirmed",
                    "executed_at": now_iso,
                    "execution_result": exec_res.get("result"),
                    "updated_at": now_iso,
                }
            },
        )
        updated_conf = serialize_doc(db[col_name].find_one({"_id": conf["_id"]}))
        return {
            "already_executed": False,
            "confirmation": updated_conf,
            "result": exec_res.get("result"),
        }
    except Exception:
        # Ensure failed confirmation does not stay stuck in 'executing'
        db[col_name].update_one(
            {"_id": conf["_id"], "status": "executing"},
            {"$set": {"status": "failed", "updated_at": utc_now().isoformat()}},
        )
        raise


def cancel_pending_action(
    *,
    db: Any,
    student_id: str,
    confirmation_id: str,
) -> dict[str, Any]:
    col_name = getattr(Config, "MONGODB_COLLECTION_MENTOR_CONFIRMATIONS", "mentor_action_confirmations")
    conf = db[col_name].find_one({"confirmation_id": str(confirmation_id)})
    if not conf:
        raise ValidationError("Confirmation record not found.")
    if str(conf.get("student_id")) != str(student_id):
        raise PermissionError("Unauthorized: confirmation does not belong to the authenticated student.")
    if conf.get("status") != "pending":
        raise ValidationError(f"Confirmation cannot be cancelled (status: {conf.get('status')}).")

    now_iso = utc_now().isoformat()
    db[col_name].update_one(
        {"_id": conf["_id"]},
        {"$set": {"status": "cancelled", "updated_at": now_iso}},
    )
    return serialize_doc(db[col_name].find_one({"_id": conf["_id"]}))
