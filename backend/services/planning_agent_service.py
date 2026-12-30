"""Stateful AI Project Planning Agent backed by Groq AI and existing Milestone tools."""

from datetime import date, timedelta
import json
import os
import re
import time
from typing import Any, Callable, TypedDict

from pydantic import BaseModel, Field, ValidationError as PydanticValidationError

from config import Config
from db.mongo import parse_object_id, serialize_doc, serialize_docs
from services.groq_service import (
    DEFAULT_GROQ_MODEL,
    GroqServiceError,
    GroqTruncatedError,
    _parse_json_object,
    generate_structured_completion_with_usage as _default_planning_generate_structured,
    get_groq_backoff_base,
    get_groq_client,
    get_groq_fallback_models,
    get_groq_model_name,
    get_groq_retry_attempts,
)

generate_structured_completion_with_usage = _default_planning_generate_structured
from services.token_usage_service import (
    empty_usage,
    extract_usage_metadata,
    merge_usage,
    record_token_usage,
)
from services.milestone_service import (
    NotFoundError,
    ServiceError,
    ValidationError,
    _owner_student_id,
    _project_id_filter,
    _storage_project_id,
    compute_progress_snapshot,
    create_milestone,
    create_weekly_task,
    enrich_project_with_upstream_context,
    format_date,
    generate_weekly_plan,
    generate_weekly_report,
    get_deadlines_overview,
    get_team_allocation,
    get_weekly_plan_view,
    list_milestones,
    parse_date_value,
    reschedule_weekly_task,
    today_utc,
    update_project_schedule_window,
    update_weekly_task,
    utc_now,
)

DEFAULT_PLANNING_MODEL = getattr(Config, "GROQ_MODEL", DEFAULT_GROQ_MODEL) or DEFAULT_GROQ_MODEL


# ==========================================
# PYDANTIC OUTPUT SCHEMAS (STRICT AI VALIDATION)
# ==========================================


class GeneratedTaskDraft(BaseModel):
    key: str = Field(..., min_length=1, max_length=40)
    title: str = Field(..., min_length=2, max_length=200)
    description: str = Field(default="")
    milestone_key: str = Field(..., min_length=1, max_length=40)
    week_number: int = Field(..., ge=1, le=52)
    duration_days: int = Field(..., ge=1, le=30)
    estimated_hours: float = Field(..., ge=0.5, le=200)
    start_date: str
    due_date: str
    priority: str = Field(default="Medium")
    dependencies: list[str] = Field(default_factory=list)
    suggested_assignee_id: str = Field(..., min_length=1)
    why_recommended: str = Field(..., min_length=3)


class GeneratedMilestoneDraft(BaseModel):
    key: str = Field(..., min_length=1, max_length=40)
    title: str = Field(..., min_length=2, max_length=200)
    description: str = Field(default="")
    deliverables: list[str] = Field(default_factory=list)
    completion_criteria: str = Field(default="")
    start_date: str
    deadline: str
    priority: str = Field(default="High")
    why_recommended: str = Field(..., min_length=3)


class GeneratedProjectPlanSchema(BaseModel):
    executive_summary: str = Field(..., min_length=5)
    milestones: list[GeneratedMilestoneDraft] = Field(..., min_length=1)
    weekly_tasks: list[GeneratedTaskDraft] = Field(..., min_length=1)
    workload_notes: str = Field(default="")


class ScheduleChangeDraft(BaseModel):
    task_id: str = Field(..., min_length=1)
    task_title: str = Field(default="")
    new_week_number: int = Field(..., ge=1, le=52)
    new_start_date: str
    new_due_date: str
    reason: str = Field(..., min_length=3)


class TaskRedistributionDraft(BaseModel):
    task_id: str = Field(..., min_length=1)
    task_title: str = Field(default="")
    new_assigned_to: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=3)


class DeadlineRiskItem(BaseModel):
    severity: str = Field(default="Medium")
    entity_type: str = Field(default="task")
    title: str = Field(..., min_length=1)
    risk_reason: str = Field(..., min_length=3)
    mitigation: str = Field(..., min_length=3)


class AdaptivePlanSchema(BaseModel):
    progress_assessment: str = Field(..., min_length=5)
    deadline_risks: list[DeadlineRiskItem] = Field(default_factory=list)
    schedule_changes: list[ScheduleChangeDraft] = Field(default_factory=list)
    task_redistributions: list[TaskRedistributionDraft] = Field(default_factory=list)
    updated_weekly_guidance: list[str] = Field(default_factory=list)


class AssistantAnswerSchema(BaseModel):
    answer: str = Field(..., min_length=3)
    key_recommendations: list[str] = Field(default_factory=list)
    referenced_entities: list[str] = Field(default_factory=list)


# ==========================================
# STATEFUL GRAPH ORCHESTRATOR
# ==========================================


class PlanningAgentState(TypedDict, total=False):
    db: Any
    project_doc: dict[str, Any]
    user_doc: dict[str, Any]
    members: list[dict[str, Any]]
    member_map: dict[str, dict[str, Any]]
    input_payload: dict[str, Any]
    context_snapshot: dict[str, Any]
    raw_ai_output: dict[str, Any]
    validated_proposal: dict[str, Any]
    saved_proposal: dict[str, Any]
    assistant_response: dict[str, Any]
    message_history: list[dict[str, str]]
    model_used: str | None
    token_usage: dict[str, Any]


class SequentialStateGraph:
    """Lightweight deterministic state-graph runner compatible with LangGraph node semantics."""

    def __init__(self, steps: list[tuple[str, Callable[[PlanningAgentState], PlanningAgentState]]]):
        self.steps = steps

    def invoke(self, initial_state: PlanningAgentState) -> PlanningAgentState:
        state = dict(initial_state)
        for _node_name, node_fn in self.steps:
            state = node_fn(state)
        return state


# ==========================================
# GROQ CLIENT & STRUCTURED INVOCATION
# ==========================================


_SCHEMA_PROMPT_INSTRUCTIONS: dict[type[BaseModel], str] = {
    GeneratedProjectPlanSchema: """
Return a single JSON object matching this EXACT top-level structure (do NOT use `weekly_plan` or omit `executive_summary` or keys):
{
  "executive_summary": "Concise 2-3 sentence summary of the execution strategy (>=5 chars, REQUIRED)",
  "workload_notes": "Short summary of how work is balanced across members",
  "milestones": [
    {
      "key": "M1",
      "title": "Milestone title",
      "description": "Milestone description",
      "deliverables": ["Concrete artifact 1", "Concrete artifact 2"],
      "completion_criteria": "Verifiable completion condition",
      "start_date": "YYYY-MM-DD",
      "deadline": "YYYY-MM-DD",
      "priority": "Critical | High | Medium | Low",
      "why_recommended": "Why this milestone is needed (>=3 chars)"
    }
  ],
  "weekly_tasks": [
    {
      "key": "T1",
      "title": "Concrete task title",
      "description": "Task implementation details",
      "milestone_key": "M1",
      "week_number": 1,
      "duration_days": 3,
      "estimated_hours": 6.0,
      "start_date": "YYYY-MM-DD",
      "due_date": "YYYY-MM-DD",
      "priority": "Critical | High | Medium | Low",
      "dependencies": [],
      "suggested_assignee_id": "exact member id from prompt",
      "why_recommended": "Skill/timeline justification (>=3 chars)"
    }
  ]
}
Field rules: `executive_summary`, `milestones` (>=1), and `weekly_tasks` (>=1) are REQUIRED. Each milestone requires `key`, `title`, `start_date`, `deadline`, `why_recommended`. Each item in `weekly_tasks` must be a flat task object with `key`, `title`, `milestone_key`, `week_number` (1..52), `duration_days` (1..30), `estimated_hours` (0.5..200), `start_date`, `due_date`, `suggested_assignee_id`, `why_recommended`.
""".strip(),
    AdaptivePlanSchema: """
Return a single JSON object matching this EXACT structure:
{
  "progress_assessment": "Concise diagnosis of current velocity and bottlenecks (>=5 chars, REQUIRED)",
  "deadline_risks": [
    {
      "severity": "High | Medium | Low",
      "entity_type": "task | milestone",
      "title": "Risk item title",
      "risk_reason": "Why it is at risk (>=3 chars)",
      "mitigation": "Concrete mitigation (>=3 chars)"
    }
  ],
  "schedule_changes": [
    {
      "task_id": "exact task id",
      "task_title": "Task title",
      "new_week_number": 1,
      "new_start_date": "YYYY-MM-DD",
      "new_due_date": "YYYY-MM-DD",
      "reason": "Why reschedule is needed (>=3 chars)"
    }
  ],
  "task_redistributions": [
    {
      "task_id": "exact task id",
      "task_title": "Task title",
      "new_assigned_to": "exact member id",
      "reason": "Why reassignment helps workload (>=3 chars)"
    }
  ],
  "updated_weekly_guidance": ["Concrete action item for upcoming weeks"]
}
""".strip(),
    AssistantAnswerSchema: """
Return a single JSON object matching this EXACT structure:
{
  "answer": "Clear, grounded answer citing project specifics (>=3 chars, REQUIRED)",
  "key_recommendations": ["Actionable recommendation 1"],
  "referenced_entities": ["Milestone or Task title/id"]
}
""".strip(),
}


def _normalize_optional_nulls(data: Any, schema_cls: type[BaseModel]) -> Any:
    """Convert explicit JSON nulls on optional schema fields to their defaults without inventing required fields."""
    if not isinstance(data, dict):
        return data
    cleaned = dict(data)
    nested_list_models: dict[type[BaseModel], dict[str, type[BaseModel]]] = {
        GeneratedProjectPlanSchema: {
            "milestones": GeneratedMilestoneDraft,
            "weekly_tasks": GeneratedTaskDraft,
        },
        AdaptivePlanSchema: {
            "deadline_risks": DeadlineRiskItem,
            "schedule_changes": ScheduleChangeDraft,
            "task_redistributions": TaskRedistributionDraft,
        },
    }
    for fname, field_info in schema_cls.model_fields.items():
        if fname in cleaned and cleaned[fname] is None and not field_info.is_required():
            if field_info.default_factory is not None:
                cleaned[fname] = field_info.default_factory()
            else:
                cleaned[fname] = field_info.default
    for list_field, item_cls in nested_list_models.get(schema_cls, {}).items():
        items = cleaned.get(list_field)
        if isinstance(items, list):
            cleaned[list_field] = [_normalize_optional_nulls(item, item_cls) for item in items]
    return cleaned


def _format_validation_errors(exc: PydanticValidationError) -> str:
    parts = []
    for err in exc.errors()[:6]:
        loc = ".".join(str(x) for x in err.get("loc") or ())
        msg = str(err.get("msg") or "invalid value")
        parts.append(f"{loc}: {msg}" if loc else msg)
    return "; ".join(parts) or "invalid schema"


def invoke_planning_structured_with_usage(
    prompt: str | None = None,
    schema_cls: type[BaseModel] = BaseModel,
    *,
    messages: list[dict[str, str]] | None = None,
    system_instruction: str | None = None,
) -> tuple[BaseModel, str, str, dict[str, Any]]:
    """Invoke centralized Groq service with explicit schema contract, optional null safety, and bounded corrective retry."""
    base_sys = (
        system_instruction
        or "You are a precise academic engineering assistant. Output strictly valid JSON matching the required schema."
    )
    schema_hint = _SCHEMA_PROMPT_INSTRUCTIONS.get(schema_cls)
    if not schema_hint and schema_cls is not BaseModel:
        schema_hint = f"Required JSON Schema:\n{json.dumps(schema_cls.model_json_schema())}"
    full_sys = f"{base_sys}\n\n{schema_hint}" if schema_hint else base_sys

    conv_messages = list(messages) if messages else [{"role": "user", "content": prompt or ""}]
    total_usage = empty_usage()
    last_model = get_groq_model_name()
    max_schema_attempts = 2

    try:
        for attempt in range(max_schema_attempts):
            try:
                if generate_structured_completion_with_usage is not _default_planning_generate_structured:
                    raw_text, call_usage, used_model = generate_structured_completion_with_usage(
                        system_instruction=full_sys,
                        user_content=prompt or "",
                        messages=conv_messages,
                        reasoning_effort="low",
                    )
                else:
                    from services.llm_provider_router import call_routed_structured_legacy
                    raw_text, call_usage, used_model = call_routed_structured_legacy(
                        agent="milestone_planning_agent",
                        system_instruction=full_sys,
                        user_content=prompt or "",
                        messages=conv_messages,
                        reasoning_effort="low",
                        notify_active_tracker=False,
                    )
            except GroqTruncatedError as trunc_err:
                total_usage = merge_usage(total_usage, trunc_err.usage or empty_usage())
                last_model = trunc_err.model_used or last_model
                if attempt + 1 < max_schema_attempts:
                    conv_messages.append({
                        "role": "user",
                        "content": (
                            "Your previous JSON response was truncated before finishing. "
                            "Regenerate the complete JSON more concisely so all required fields close cleanly."
                        ),
                    })
                    continue
                raise
            total_usage = merge_usage(total_usage, call_usage)
            last_model = used_model

            parsed = _parse_json_object(raw_text)
            normalized = _normalize_optional_nulls(parsed, schema_cls)
            try:
                validated = schema_cls.model_validate(normalized)
                return validated, raw_text, last_model, total_usage
            except PydanticValidationError as exc:
                err_summary = _format_validation_errors(exc)
                if attempt + 1 < max_schema_attempts:
                    conv_messages.append({"role": "assistant", "content": raw_text})
                    conv_messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"Your previous JSON failed schema validation: {err_summary}. "
                                "Regenerate the complete response as ONE valid JSON object containing all required fields "
                                "and matching the exact field names shown in the system schema."
                            ),
                        }
                    )
                    continue
                raise ServiceError(
                    f"AI output failed validation checks: {err_summary}",
                    422,
                ) from exc
    except GroqServiceError as exc:
        raise ServiceError(exc.message, exc.status_code) from exc


def invoke_planning_json(
    prompt: str,
    schema_cls: type[BaseModel],
    system_instruction: str | None = None,
) -> BaseModel:
    """Call Groq structured API and return the validated Pydantic model."""
    model_obj, _raw_text, _model_used, _usage = invoke_planning_structured_with_usage(
        prompt,
        schema_cls,
        system_instruction=system_instruction,
    )
    return model_obj


# ==========================================
# AGENT TOOLS (WRAPPING EXISTING SERVICES)
# ==========================================


class PlanningAgentToolkit:
    """Explicit read/write tools connecting the AI agent to existing Milestone services."""

    @staticmethod
    def read_project_info(
        db, project_doc: dict[str, Any], members: list[dict[str, Any]], team_skills: dict[str, Any]
    ) -> dict[str, Any]:
        enriched_members = []
        for m in members:
            mid = m["id"]
            raw_skills = team_skills.get(mid) or team_skills.get(m.get("email", ""))
            if isinstance(raw_skills, str):
                skills = [s.strip() for s in raw_skills.split(",") if s.strip()]
            elif isinstance(raw_skills, list):
                skills = [str(s).strip() for s in raw_skills if str(s).strip()]
            else:
                skills = list(m.get("skills") or [])
            enriched_members.append({**m, "skills": skills})

        upstream = enrich_project_with_upstream_context(db, project_doc)
        return {
            "id": upstream.get("canonical_project_id") or str(project_doc["_id"]),
            "mongo_id": str(project_doc["_id"]),
            "code": project_doc.get("code", ""),
            "title": upstream.get("title") or project_doc.get("title") or project_doc.get("project_title") or "",
            "description": upstream.get("description") or project_doc.get("description", ""),
            "domain": upstream.get("domain", ""),
            "academic_level": upstream.get("academic_level", ""),
            "objectives": upstream.get("objectives") or list(project_doc.get("objectives") or []),
            "expected_outcome": upstream.get("expected_outcome") or project_doc.get("expected_outcome", ""),
            "technology_stack": upstream.get("technology_stack") or list(project_doc.get("technology_stack") or []),
            "student_skills": upstream.get("student_skills") or [],
            "constraints": upstream.get("constraints") or [],
            "available_resources": upstream.get("available_resources") or [],
            "feasibility_context": upstream.get("feasibility_context"),
            "scope_context": upstream.get("scope_context"),
            "start_date": format_date(project_doc.get("start_date")) or upstream.get("start_date"),
            "deadline": format_date(project_doc.get("deadline")) or upstream.get("deadline"),
            "total_weeks": project_doc.get("total_weeks") or project_doc.get("duration_weeks") or upstream.get("total_weeks"),
            "team_size": len(enriched_members),
            "members": enriched_members,
        }

    @staticmethod
    def read_milestones_and_tasks(
        db, project_doc: dict[str, Any], member_map: dict[str, dict[str, Any]]
    ) -> dict[str, Any]:
        milestones = list_milestones(db, project_doc)
        weekly_plan = get_weekly_plan_view(db, project_doc, member_map)
        all_tasks = []
        for week in weekly_plan.get("weeks", []):
            all_tasks.extend(week.get("tasks", []))
        all_tasks.extend(weekly_plan.get("unscheduled_tasks", []))
        return {
            "milestones": milestones,
            "weekly_plan": weekly_plan,
            "tasks": all_tasks,
        }

    @staticmethod
    def read_progress_and_deadlines(
        db,
        project_doc: dict[str, Any],
        members: list[dict[str, Any]],
        member_map: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        return {
            "progress": compute_progress_snapshot(db, project_doc),
            "deadlines": get_deadlines_overview(db, project_doc, member_map),
            "team_allocation": get_team_allocation(db, project_doc, members, member_map),
        }

    @staticmethod
    def generate_progress_report_tool(
        db,
        project_doc: dict[str, Any],
        user_doc: dict[str, Any],
        members: list[dict[str, Any]],
        member_map: dict[str, dict[str, Any]],
        week_number: int | None = None,
    ) -> dict[str, Any]:
        return generate_weekly_report(
            db, project_doc, user_doc, members, member_map, week_number=week_number
        )

    @staticmethod
    def create_approved_milestones_and_tasks(
        db,
        project_doc: dict[str, Any],
        user_doc: dict[str, Any],
        member_map: dict[str, dict[str, Any]],
        proposal: dict[str, Any],
        selection: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        selection = selection or {}
        plan_window = proposal.get("plan_window") or {}
        if plan_window.get("start_date") and plan_window.get("deadline"):
            update_project_schedule_window(
                db, project_doc, plan_window["start_date"], plan_window["deadline"]
            )
            project_doc = db["projects"].find_one({"_id": project_doc["_id"]})
            generate_weekly_plan(db, project_doc, user_doc)

        milestones = proposal.get("milestones") or []
        tasks = proposal.get("weekly_tasks") or []

        sel_m = selection.get("milestone_keys")
        sel_t = selection.get("task_keys")

        pid_filter = _project_id_filter(project_doc)
        existing_milestones_by_title = {
            (m.get("title") or "").strip().lower(): m
            for m in list_milestones(db, project_doc)
            if (m.get("title") or "").strip()
        }
        # Safely backfill any legacy tasks missing a non-null unique task_id before inserting
        for legacy_t in db["tasks"].find({"$or": [{"task_id": None}, {"task_id": {"$exists": False}}]}):
            backfill_id = str(legacy_t.get("id") or legacy_t["_id"])
            db["tasks"].update_one(
                {"_id": legacy_t["_id"]},
                {"$set": {"id": backfill_id, "task_id": backfill_id}},
            )

        existing_tasks = list(db["tasks"].find({"project_id": pid_filter}))
        existing_task_keys = {
            ((t.get("title") or "").strip().lower(), t.get("week_number"))
            for t in existing_tasks
            if (t.get("title") or "").strip()
        }

        milestone_id_by_key: dict[str, str] = {}
        created_milestones: list[dict[str, Any]] = []
        for idx, m in enumerate(milestones):
            m_key = m.get("key") or f"M{idx + 1}"
            if sel_m is not None and m_key not in sel_m:
                continue
            norm_title = (m["title"] or "").strip().lower()
            if norm_title in existing_milestones_by_title:
                milestone_id_by_key[m_key] = existing_milestones_by_title[norm_title]["id"]
                continue
            created = create_milestone(
                db,
                project_doc,
                user_doc,
                {
                    "title": m["title"],
                    "description": m.get("description", ""),
                    "deliverables": m.get("deliverables") or [],
                    "completion_criteria": m.get("completion_criteria", ""),
                    "start_date": m["start_date"],
                    "deadline": m["deadline"],
                    "priority": m.get("priority", "High"),
                    "status": "Not Started",
                    "ai_rationale": m.get("why_recommended", ""),
                },
            )
            milestone_id_by_key[m_key] = created["id"]
            existing_milestones_by_title[norm_title] = created
            created_milestones.append(created)

        created_tasks: list[dict[str, Any]] = []
        for idx, t in enumerate(tasks):
            t_key = t.get("key") or f"T{idx + 1}"
            if sel_t is not None and t_key not in sel_t:
                continue
            norm_t_key = ((t["title"] or "").strip().lower(), t["week_number"])
            if norm_t_key in existing_task_keys:
                continue
            linked_m_id = milestone_id_by_key.get(t.get("milestone_key"))
            created_t = create_weekly_task(
                db,
                project_doc,
                user_doc,
                member_map,
                {
                    "title": t["title"],
                    "description": t.get("description", ""),
                    "assigned_to": t["suggested_assignee_id"],
                    "milestone_id": linked_m_id,
                    "week_number": t["week_number"],
                    "start_date": t["start_date"],
                    "due_date": t["due_date"],
                    "priority": t.get("priority", "Medium"),
                    "status": "Pending",
                    "duration_days": t.get("duration_days"),
                    "estimated_hours": t.get("estimated_hours"),
                    "dependencies": t.get("dependencies") or [],
                    "ai_rationale": t.get("why_recommended", ""),
                },
            )
            existing_task_keys.add(norm_t_key)
            created_tasks.append(created_t)

        return {
            "created_milestones": created_milestones,
            "created_tasks": created_tasks,
        }

    @staticmethod
    def update_schedules_from_approval(
        db,
        project_doc: dict[str, Any],
        member_map: dict[str, dict[str, Any]],
        proposal: dict[str, Any],
        selection: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        selection = selection or {}
        sel_schedules = selection.get("schedule_task_ids")
        sel_redist = selection.get("redistribution_task_ids")

        pid_filter = _project_id_filter(project_doc)
        applied_schedules: list[dict[str, Any]] = []
        for sc in proposal.get("schedule_changes") or []:
            tid = sc["task_id"]
            if sel_schedules is not None and tid not in sel_schedules:
                continue
            t_oid = parse_object_id(tid)
            id_clauses = [{"id": tid}]
            if t_oid:
                id_clauses.append({"_id": t_oid})
            existing_t = db["tasks"].find_one({"$or": id_clauses, "project_id": pid_filter})
            if existing_t and existing_t.get("status") in ("Completed", "completed"):
                continue
            updated = reschedule_weekly_task(
                db,
                project_doc,
                tid,
                member_map,
                {
                    "week_number": sc["new_week_number"],
                    "start_date": sc["new_start_date"],
                    "due_date": sc["new_due_date"],
                },
            )
            applied_schedules.append(updated)

        applied_redistributions: list[dict[str, Any]] = []
        for rd in proposal.get("task_redistributions") or []:
            tid = rd["task_id"]
            if sel_redist is not None and tid not in sel_redist:
                continue
            t_oid = parse_object_id(tid)
            id_clauses = [{"id": tid}]
            if t_oid:
                id_clauses.append({"_id": t_oid})
            existing_t = db["tasks"].find_one({"$or": id_clauses, "project_id": pid_filter})
            if existing_t and existing_t.get("status") in ("Completed", "completed"):
                continue
            updated = update_weekly_task(
                db,
                project_doc,
                tid,
                member_map,
                {"assigned_to": rd["new_assigned_to"]},
            )
            applied_redistributions.append(updated)

        return {
            "applied_schedules": applied_schedules,
            "applied_redistributions": applied_redistributions,
        }


# ==========================================
# SANITIZATION & NORMALIZATION HELPERS
# ==========================================


def _normalize_priority(raw_priority: str) -> str:
    cleaned = (raw_priority or "Medium").strip().capitalize()
    if cleaned in ("Critical", "High", "Medium", "Low"):
        return cleaned
    mapping = {"P0": "Critical", "P1": "High", "P2": "Medium"}
    return mapping.get(raw_priority.strip().upper(), "Medium")


def _clamp_date(raw_date: Any, min_d: date, max_d: date, fallback_d: date) -> date:
    try:
        parsed = parse_date_value(raw_date, "date")
    except ValidationError:
        parsed = fallback_d
    if parsed < min_d:
        return min_d
    if parsed > max_d:
        return max_d
    return parsed


def _build_member_workload_map(allocation: dict[str, Any]) -> dict[str, int]:
    workload: dict[str, int] = {}
    for entry in allocation.get("allocations", []):
        mid = entry["member"]["id"]
        counts = entry["counts"]
        workload[mid] = counts["pending"] + counts["in_progress"] + counts["delayed"]
    return workload


def _pick_fallback_assignee(
    members: list[dict[str, Any]], workload: dict[str, int]
) -> dict[str, Any]:
    if not members:
        raise ValidationError(
            "Cannot generate team-allocated tasks: no team members are assigned to this project."
        )
    return min(members, key=lambda m: workload.get(m["id"], 0))


# ==========================================
# WORKFLOW 1: INTELLIGENT PROJECT PLANNING GRAPH
# ==========================================


def _plan_load_context(state: PlanningAgentState) -> PlanningAgentState:
    db = state["db"]
    project_doc = state["project_doc"]
    members = state["members"]
    member_map = state["member_map"]
    payload = state["input_payload"]

    team_skills = payload.get("team_skills") or {}
    project_info = PlanningAgentToolkit.read_project_info(db, project_doc, members, team_skills)
    existing = PlanningAgentToolkit.read_milestones_and_tasks(db, project_doc, member_map)
    telemetry = PlanningAgentToolkit.read_progress_and_deadlines(
        db, project_doc, members, member_map
    )

    state["context_snapshot"] = {
        "project": project_info,
        "existing": existing,
        "telemetry": telemetry,
    }
    return state


def _plan_synthesize_node(state: PlanningAgentState) -> PlanningAgentState:
    ctx = state["context_snapshot"]
    project_info = ctx["project"]
    existing = ctx["existing"]
    telemetry = ctx["telemetry"]
    payload = state["input_payload"]

    title = (payload.get("title") or project_info.get("title") or "").strip()
    description = (payload.get("description") or project_info.get("description") or "").strip()
    expected_outcome = (
        payload.get("expected_outcome") or project_info.get("expected_outcome") or ""
    ).strip()

    raw_objectives = payload.get("objectives") if "objectives" in payload else project_info.get("objectives") or []
    if isinstance(raw_objectives, str):
        objectives = [line.strip("- •\t ") for line in raw_objectives.splitlines() if line.strip()]
    else:
        objectives = [str(o).strip() for o in (raw_objectives or []) if str(o).strip()]

    raw_stack = (
        payload.get("technology_stack")
        if "technology_stack" in payload
        else project_info.get("technology_stack") or []
    )
    if isinstance(raw_stack, str):
        technology_stack = [s.strip() for s in raw_stack.split(",") if s.strip()]
    else:
        technology_stack = [str(s).strip() for s in (raw_stack or []) if str(s).strip()]

    raw_start = payload.get("start_date") or project_info.get("start_date") or today_utc().isoformat()
    start_d = parse_date_value(raw_start, "start_date")

    duration_weeks = payload.get("duration_weeks") or payload.get("total_weeks")
    if duration_weeks is not None:
        try:
            wk_count = int(duration_weeks)
        except (TypeError, ValueError) as exc:
            raise ValidationError("duration_weeks must be a positive integer.") from exc
        if wk_count < 1 or wk_count > 52:
            raise ValidationError("duration_weeks must be between 1 and 52.")
        if payload.get("deadline") or project_info.get("deadline"):
            end_d = parse_date_value(payload.get("deadline") or project_info.get("deadline"), "deadline")
            if start_d >= end_d:
                end_d = start_d + timedelta(days=(wk_count * 7) - 1)
        else:
            end_d = start_d + timedelta(days=(wk_count * 7) - 1)
    elif payload.get("deadline") or project_info.get("deadline"):
        end_d = parse_date_value(payload.get("deadline") or project_info.get("deadline"), "deadline")
        if start_d >= end_d:
            raise ValidationError("Project deadline must be after start date.")
        wk_count = max(1, ((end_d - start_d).days + 6) // 7)
    else:
        wk_count = 6
        end_d = start_d + timedelta(days=(wk_count * 7) - 1)

    if not title:
        raise ValidationError("Project title is required for AI planning.")
    if not project_info["members"]:
        raise ValidationError("At least one project team member is required for task assignment.")

    mode = (payload.get("mode") or "full").strip().lower()
    workload_map = _build_member_workload_map(telemetry["team_allocation"])
    member_lines = "\n".join(
        f"- id: {m['id']} | name: {m['name']} | role: {m['role']} | responsibility: {m.get('responsibility') or 'Contributor'} | skills: {', '.join(m['skills']) or 'General'} | active_tasks: {workload_map.get(m['id'], 0)}"
        for m in project_info["members"]
    )
    existing_milestones_summary = json.dumps(
        [
            {
                "title": m["title"],
                "start_date": m["start_date"],
                "deadline": m["deadline"],
                "status": m["status"],
                "progress_pct": m["progress_pct"],
            }
            for m in existing["milestones"]
        ]
    )
    existing_tasks_summary = json.dumps(
        [
            {
                "title": t["title"],
                "week_number": t["week_number"],
                "status": t["status"],
                "due_date": t["due_date"],
            }
            for t in existing["tasks"]
        ]
    )

    feasibility_ctx = project_info.get("feasibility_context")
    scope_ctx = project_info.get("scope_context")
    constraints = project_info.get("constraints") or []
    resources = project_info.get("available_resources") or []

    prompt = f"""
You are the Milestone and Timeline Planning Agent for an academic & engineering project management platform.
Analyze the project complexity, development phases, duration, team size, existing member skills, upstream feasibility/scope boundaries, task dependencies, workload, and deadlines to generate a complete, realistic, week-wise execution plan in strict JSON matching the schema.

Project Title: {title}
Domain: {project_info.get('domain') or 'Academic Project'} | Academic Level: {project_info.get('academic_level') or 'Undergraduate'}
Description: {description or 'N/A'}
Objectives: {json.dumps(objectives)}
Expected Outcome: {expected_outcome or 'Working tested project deliverables'}
Available / Student-Selected Technology Stack: {json.dumps(technology_stack)}
Project Constraints: {json.dumps(constraints)}
Available Resources: {json.dumps(resources)}
Upstream Feasibility Summary: {json.dumps(feasibility_ctx) if feasibility_ctx else 'Not run yet'}
Upstream Approved Scope Boundaries (build ONLY in-scope modules/concepts; avoid out-of-scope features): {json.dumps(scope_ctx) if scope_ctx else 'Not defined yet'}
Team Size: {project_info.get('team_size', len(project_info['members']))} member(s)
Mode: {"Regenerate remaining milestones and weekly execution tasks while preserving existing completed work" if mode == "weekly" else "Generate full project milestones and week-wise execution plan"}
Start Date: {start_d.isoformat()}
Final Deadline: {end_d.isoformat()}
Total Available Weeks: {wk_count}

Team Members & Existing Skills (ONLY use `suggested_assignee_id` from these exact `id` values; match tasks to skills and balance workload; do NOT evaluate, test, or recommend learning tracks for these skills):
{member_lines}

Existing Milestones (do NOT recreate already completed milestones): {existing_milestones_summary}
Existing Tasks (preserve existing completed tasks cleanly without duplicating them): {existing_tasks_summary}
Current Progress Summary: {json.dumps(telemetry['progress']['task_stats'])}

Planning Rules:
1. Divide the project into 3 to 6 sequential major development milestones spanning {start_d.isoformat()} to {end_d.isoformat()}.
2. Each milestone MUST include `title`, `description`, `deliverables` (concrete output artifacts), `completion_criteria` (verifiable done condition), `start_date`, `deadline`, `priority`, and `why_recommended`.
3. Break milestones into concrete weekly tasks across Weeks 1 to {wk_count} fitting strictly inside {start_d.isoformat()}..{end_d.isoformat()}.
4. Every task must include realistic `duration_days` (1..14), `estimated_hours` (1..40), `dependencies` (list of earlier task keys or titles), `start_date`, `due_date`, `priority` (Critical/High/Medium/Low), `suggested_assignee_id` (exact member `id`), and `why_recommended`.
5. Strictly respect approved in-scope features/modules and exclude out-of-scope features if provided above. Never fail or stall if an automated Tech Stack Recommendation backend report is absent — plan effectively using the project's available technologies or domain standards.
6. Never generate skill tests, skill gap reports, or learning roadmaps — allocate project execution tasks directly using team members' existing skills and responsibilities.
"""

    history = list(state.get("message_history") or [])
    history.append({"role": "user", "content": prompt})
    ai_plan, raw_text, model_used, call_usage = invoke_planning_structured_with_usage(
        messages=history,
        schema_cls=GeneratedProjectPlanSchema,
    )
    history.append({"role": "assistant", "content": raw_text})
    state["message_history"] = history
    state["model_used"] = model_used
    state["token_usage"] = merge_usage(state.get("token_usage"), call_usage)
    state["raw_ai_output"] = ai_plan.model_dump()
    state["context_snapshot"]["plan_window"] = {
        "title": title,
        "description": description,
        "objectives": objectives,
        "start_date": start_d.isoformat(),
        "deadline": end_d.isoformat(),
        "duration_weeks": wk_count,
        "mode": mode,
    }
    return state


def _plan_validate_and_stage_node(state: PlanningAgentState) -> PlanningAgentState:
    db = state["db"]
    project_doc = state["project_doc"]
    user_doc = state["user_doc"]
    members = state["members"]
    member_map = state["member_map"]
    ctx = state["context_snapshot"]
    plan_window = ctx["plan_window"]
    raw_plan = state["raw_ai_output"]

    start_d = parse_date_value(plan_window["start_date"], "start_date")
    end_d = parse_date_value(plan_window["deadline"], "deadline")
    total_weeks = plan_window["duration_weeks"]
    workload = _build_member_workload_map(ctx["telemetry"]["team_allocation"])

    validated_milestones = []
    valid_m_keys: set[str] = set()
    for idx, m in enumerate(raw_plan.get("milestones", [])):
        m_key = m.get("key") or f"M{idx + 1}"
        m_start = _clamp_date(m.get("start_date"), start_d, end_d, start_d)
        m_end = _clamp_date(m.get("deadline"), m_start, end_d, end_d)
        valid_m_keys.add(m_key)
        validated_milestones.append(
            {
                "key": m_key,
                "title": m["title"].strip(),
                "description": (m.get("description") or "").strip(),
                "deliverables": [str(d).strip() for d in (m.get("deliverables") or []) if str(d).strip()],
                "completion_criteria": (m.get("completion_criteria") or "").strip(),
                "start_date": m_start.isoformat(),
                "deadline": m_end.isoformat(),
                "priority": _normalize_priority(m.get("priority", "High")),
                "why_recommended": m["why_recommended"].strip(),
            }
        )

    default_m_key = validated_milestones[0]["key"]
    validated_tasks = []
    for idx, t in enumerate(raw_plan.get("weekly_tasks", [])):
        t_key = t.get("key") or f"T{idx + 1}"
        wk_num = max(1, min(total_weeks, int(t.get("week_number") or 1)))
        wk_start = start_d + timedelta(days=(wk_num - 1) * 7)
        wk_end = min(wk_start + timedelta(days=6), end_d)
        t_start = _clamp_date(t.get("start_date"), start_d, end_d, wk_start)
        t_due = _clamp_date(t.get("due_date"), t_start, end_d, wk_end)

        assignee_id = str(t.get("suggested_assignee_id") or "").strip()
        if assignee_id not in member_map:
            chosen = _pick_fallback_assignee(members, workload)
            assignee_id = chosen["id"]
        workload[assignee_id] = workload.get(assignee_id, 0) + 1

        m_key = t.get("milestone_key")
        if m_key not in valid_m_keys:
            m_key = default_m_key

        validated_tasks.append(
            {
                "key": t_key,
                "title": t["title"].strip(),
                "description": (t.get("description") or "").strip(),
                "milestone_key": m_key,
                "week_number": wk_num,
                "duration_days": max(1, int(t.get("duration_days") or 2)),
                "estimated_hours": max(0.5, float(t.get("estimated_hours") or 4.0)),
                "start_date": t_start.isoformat(),
                "due_date": t_due.isoformat(),
                "priority": _normalize_priority(t.get("priority", "Medium")),
                "dependencies": [str(d).strip() for d in (t.get("dependencies") or []) if str(d).strip()],
                "suggested_assignee_id": assignee_id,
                "suggested_assignee_name": member_map[assignee_id]["name"],
                "why_recommended": t["why_recommended"].strip(),
            }
        )

    now = utc_now()
    storage_pid = _storage_project_id(project_doc)
    pid_filter = _project_id_filter(project_doc)
    student_id = _owner_student_id(project_doc, user_doc)
    proposal_type = "weekly_regeneration" if plan_window["mode"] == "weekly" else "project_plan"
    # Prevent duplicate pending proposals of the same type when retrying generation
    db["ai_planning_proposals"].update_many(
        {
            "project_id": pid_filter,
            "proposal_type": proposal_type,
            "status": "pending_review",
        },
        {"$set": {"status": "superseded", "updated_at": now}},
    )
    token_usage = state.get("token_usage") or empty_usage()
    model_used = state.get("model_used") or get_groq_model_name()
    proposal_doc = {
        "project_id": storage_pid,
        "student_id": student_id,
        "proposal_type": proposal_type,
        "status": "pending_review",
        "model_used": model_used,
        "fallback_used": bool(state.get("model_used") and state.get("model_used") != get_groq_model_name()),
        "token_usage": token_usage,
        "plan_window": plan_window,
        "executive_summary": raw_plan.get("executive_summary", ""),
        "workload_notes": raw_plan.get("workload_notes", ""),
        "milestones": validated_milestones,
        "weekly_tasks": validated_tasks,
        "created_by": user_doc["raw_id"],
        "created_by_name": user_doc["name"],
        "created_at": now,
        "updated_at": now,
    }
    res = db["ai_planning_proposals"].insert_one(proposal_doc)
    record_token_usage(
        db,
        agent="milestone_planning_agent",
        operation="regenerate_weekly_plan" if plan_window["mode"] == "weekly" else "generate_plan",
        model_used=model_used,
        usage=token_usage,
        user_id=user_doc["raw_id"],
        project_id=storage_pid,
        metadata={"proposal_id": str(res.inserted_id), "mode": plan_window["mode"]},
    )
    saved = db["ai_planning_proposals"].find_one({"_id": res.inserted_id})
    state["saved_proposal"] = serialize_doc(saved)
    return state


_PROJECT_PLANNING_GRAPH = SequentialStateGraph(
    [
        ("load_context", _plan_load_context),
        ("synthesize_plan", _plan_synthesize_node),
        ("validate_and_stage", _plan_validate_and_stage_node),
    ]
)


def generate_ai_project_plan(
    db,
    project_doc: dict[str, Any],
    user_doc: dict[str, Any],
    members: list[dict[str, Any]],
    member_map: dict[str, dict[str, Any]],
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Run the stateful Intelligent Project Planning workflow and stage draft recommendations."""
    final_state = _PROJECT_PLANNING_GRAPH.invoke(
        {
            "db": db,
            "project_doc": project_doc,
            "user_doc": user_doc,
            "members": members,
            "member_map": member_map,
            "input_payload": payload,
        }
    )
    return final_state["saved_proposal"]


# ==========================================
# WORKFLOW 2: ADAPTIVE PLANNING GRAPH
# ==========================================


def _adaptive_inspect_node(state: PlanningAgentState) -> PlanningAgentState:
    db = state["db"]
    project_doc = state["project_doc"]
    members = state["members"]
    member_map = state["member_map"]
    payload = state["input_payload"]

    project_info = PlanningAgentToolkit.read_project_info(
        db, project_doc, members, payload.get("team_skills") or {}
    )
    existing = PlanningAgentToolkit.read_milestones_and_tasks(db, project_doc, member_map)
    telemetry = PlanningAgentToolkit.read_progress_and_deadlines(
        db, project_doc, members, member_map
    )

    state["context_snapshot"] = {
        "project": project_info,
        "existing": existing,
        "telemetry": telemetry,
    }
    return state


def _adaptive_reason_node(state: PlanningAgentState) -> PlanningAgentState:
    ctx = state["context_snapshot"]
    project_info = ctx["project"]
    existing = ctx["existing"]
    telemetry = ctx["telemetry"]

    tasks = existing["tasks"]
    if not tasks and not existing["milestones"]:
        raise ValidationError(
            "Create milestones/tasks or generate an AI project plan first before running adaptive analysis."
        )

    today = today_utc().isoformat()
    task_summary = [
        {
            "id": t["id"],
            "title": t["title"],
            "status": t["status"],
            "priority": t["priority"],
            "week_number": t["week_number"],
            "start_date": t["start_date"],
            "due_date": t["due_date"],
            "assigned_to": t.get("assigned_to"),
            "assigned_member_name": (t.get("assigned_member") or {}).get("name"),
        }
        for t in tasks
    ]
    member_summary = [
        {
            "id": a["member"]["id"],
            "name": a["member"]["name"],
            "counts": a["counts"],
            "completion_pct": a["completion_pct"],
        }
        for a in telemetry["team_allocation"]["allocations"]
    ]

    prompt = f"""
You are an Adaptive Project Planning Agent analyzing live execution telemetry.
Current Date (UTC): {today}
Project: {project_info['title']} ({project_info.get('start_date')} to {project_info.get('deadline')})
Total Weeks: {existing['weekly_plan'].get('total_weeks') or 1}
Progress Snapshot: {json.dumps(telemetry['progress']['task_stats'])}
Overdue Tasks: {json.dumps([{'id': t['id'], 'title': t['title'], 'due_date': t['due_date']} for t in telemetry['deadlines']['overdue_tasks']])}
Approaching Deadlines: {json.dumps([{'id': t['id'], 'title': t['title'], 'due_date': t['due_date']} for t in telemetry['deadlines']['approaching_tasks']])}

All Current Tasks (ONLY reference `task_id` from these exact `id`s):
{json.dumps(task_summary)}

Team Workload & Member IDs (ONLY reference `new_assigned_to` from these exact `id`s):
{json.dumps(member_summary)}

Return strict JSON recommending:
1. `progress_assessment`: concise diagnosis of current velocity, bottlenecks, and completed vs pending work.
2. `deadline_risks`: upcoming or missed deadline risks with severity (High/Medium/Low) and mitigation.
3. `schedule_changes`: revised dates (`new_week_number`, `new_start_date`, `new_due_date` >= {today}) for delayed or at-risk incomplete tasks.
4. `task_redistributions`: reassign overloaded/delayed tasks to less busy team members if imbalance exists.
5. `updated_weekly_guidance`: concrete week-by-week adaptation recommendations.
"""

    adaptive, _raw_text, model_used, call_usage = invoke_planning_structured_with_usage(
        prompt, AdaptivePlanSchema
    )
    state["model_used"] = model_used
    state["token_usage"] = merge_usage(state.get("token_usage"), call_usage)
    state["raw_ai_output"] = adaptive.model_dump()
    return state


def _adaptive_validate_and_stage_node(state: PlanningAgentState) -> PlanningAgentState:
    db = state["db"]
    project_doc = state["project_doc"]
    user_doc = state["user_doc"]
    member_map = state["member_map"]
    ctx = state["context_snapshot"]
    raw_adaptive = state["raw_ai_output"]

    task_map = {t["id"]: t for t in ctx["existing"]["tasks"]}
    total_weeks = max(1, ctx["existing"]["weekly_plan"].get("total_weeks") or 1)
    proj_start_raw = ctx["project"].get("start_date") or today_utc().isoformat()
    proj_end_raw = ctx["project"].get("deadline") or (today_utc() + timedelta(days=30)).isoformat()
    proj_start = parse_date_value(proj_start_raw, "start_date")
    proj_end = parse_date_value(proj_end_raw, "deadline")
    if proj_end < today_utc():
        proj_end = today_utc() + timedelta(days=14)

    valid_schedule_changes = []
    for sc in raw_adaptive.get("schedule_changes", []):
        tid = str(sc.get("task_id") or "").strip()
        if tid not in task_map:
            continue
        task_obj = task_map[tid]
        if task_obj.get("status") == "Completed":
            continue
        new_start = _clamp_date(sc.get("new_start_date"), proj_start, proj_end, today_utc())
        new_due = _clamp_date(sc.get("new_due_date"), new_start, proj_end, new_start + timedelta(days=3))
        valid_schedule_changes.append(
            {
                "task_id": tid,
                "task_title": task_obj["title"],
                "previous_due_date": task_obj.get("due_date"),
                "previous_week_number": task_obj.get("week_number"),
                "new_week_number": max(1, min(total_weeks, int(sc.get("new_week_number") or 1))),
                "new_start_date": new_start.isoformat(),
                "new_due_date": new_due.isoformat(),
                "reason": sc["reason"].strip(),
            }
        )

    valid_redistributions = []
    for rd in raw_adaptive.get("task_redistributions", []):
        tid = str(rd.get("task_id") or "").strip()
        new_assignee = str(rd.get("new_assigned_to") or "").strip()
        if tid not in task_map or new_assignee not in member_map:
            continue
        task_obj = task_map[tid]
        if task_obj.get("status") == "Completed":
            continue
        valid_redistributions.append(
            {
                "task_id": tid,
                "task_title": task_obj["title"],
                "previous_assignee_name": (task_obj.get("assigned_member") or {}).get("name", "Unassigned"),
                "new_assigned_to": new_assignee,
                "new_assignee_name": member_map[new_assignee]["name"],
                "reason": rd["reason"].strip(),
            }
        )

    now = utc_now()
    storage_pid = _storage_project_id(project_doc)
    student_id = _owner_student_id(project_doc, user_doc)
    token_usage = state.get("token_usage") or empty_usage()
    model_used = state.get("model_used") or get_groq_model_name()
    proposal_doc = {
        "project_id": storage_pid,
        "student_id": student_id,
        "proposal_type": "adaptive_schedule",
        "status": "pending_review",
        "model_used": model_used,
        "fallback_used": bool(state.get("model_used") and state.get("model_used") != get_groq_model_name()),
        "token_usage": token_usage,
        "progress_assessment": raw_adaptive.get("progress_assessment", ""),
        "deadline_risks": raw_adaptive.get("deadline_risks", []),
        "schedule_changes": valid_schedule_changes,
        "task_redistributions": valid_redistributions,
        "updated_weekly_guidance": raw_adaptive.get("updated_weekly_guidance", []),
        "created_by": user_doc["raw_id"],
        "created_by_name": user_doc["name"],
        "created_at": now,
        "updated_at": now,
    }
    res = db["ai_planning_proposals"].insert_one(proposal_doc)
    record_token_usage(
        db,
        agent="milestone_planning_agent",
        operation="adaptive_plan",
        model_used=model_used,
        usage=token_usage,
        user_id=user_doc["raw_id"],
        project_id=storage_pid,
        metadata={"proposal_id": str(res.inserted_id)},
    )
    saved = db["ai_planning_proposals"].find_one({"_id": res.inserted_id})
    state["saved_proposal"] = serialize_doc(saved)
    return state


_ADAPTIVE_PLANNING_GRAPH = SequentialStateGraph(
    [
        ("inspect_telemetry", _adaptive_inspect_node),
        ("reason_adaptively", _adaptive_reason_node),
        ("validate_and_stage", _adaptive_validate_and_stage_node),
    ]
)


def generate_adaptive_recommendations(
    db,
    project_doc: dict[str, Any],
    user_doc: dict[str, Any],
    members: list[dict[str, Any]],
    member_map: dict[str, dict[str, Any]],
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run Adaptive Planning graph and stage schedule/redistribution proposals for review."""
    final_state = _ADAPTIVE_PLANNING_GRAPH.invoke(
        {
            "db": db,
            "project_doc": project_doc,
            "user_doc": user_doc,
            "members": members,
            "member_map": member_map,
            "input_payload": payload or {},
        }
    )
    return final_state["saved_proposal"]


# ==========================================
# WORKFLOW 3: READ-ONLY AI PLANNING ASSISTANT
# ==========================================


def ask_planning_assistant(
    db,
    project_doc: dict[str, Any],
    members: list[dict[str, Any]],
    member_map: dict[str, dict[str, Any]],
    question: str,
    proposal_id: str | None = None,
    user_doc: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Answer questions or explain planning recommendations grounded in live MongoDB context."""
    cleaned_question = (question or "").strip()
    if not cleaned_question:
        raise ValidationError("Please enter a question for the AI Planning Assistant.")

    project_info = PlanningAgentToolkit.read_project_info(db, project_doc, members, {})
    existing = PlanningAgentToolkit.read_milestones_and_tasks(db, project_doc, member_map)
    telemetry = PlanningAgentToolkit.read_progress_and_deadlines(
        db, project_doc, members, member_map
    )

    pid_filter = _project_id_filter(project_doc)
    proposal_context = None
    if proposal_id:
        p_oid = parse_object_id(proposal_id)
        if p_oid:
            prop_doc = db["ai_planning_proposals"].find_one(
                {"_id": p_oid, "project_id": pid_filter}
            )
            if prop_doc:
                proposal_context = serialize_doc(prop_doc)

    prompt = f"""
You are the AI Project Planning Assistant for "{project_info['title']}".
Answer the student's question accurately using ONLY the live project data below.
Explain milestone/task rationale, dependencies, upstream feasibility/scope alignment, workload balance, or deadline risks clearly.

Project Info (with Feasibility & Scope context): {json.dumps(project_info)}
Progress Snapshot: {json.dumps(telemetry['progress'])}
Milestones: {json.dumps(existing['milestones'])}
Overdue / Approaching Deadlines: {json.dumps({'overdue': telemetry['deadlines']['overdue_tasks'], 'approaching': telemetry['deadlines']['approaching_tasks']})}
Active Staged AI Proposal (if any): {json.dumps(proposal_context)}

Student Question: {cleaned_question}
"""
    answer_obj, _raw_text, model_used, call_usage = invoke_planning_structured_with_usage(
        prompt, AssistantAnswerSchema
    )
    storage_pid = _storage_project_id(project_doc)
    actor_id = (user_doc or {}).get("raw_id") or (user_doc or {}).get("id") or _owner_student_id(project_doc, user_doc)
    record_token_usage(
        db,
        agent="milestone_planning_agent",
        operation="planning_assistant",
        model_used=model_used,
        usage=call_usage,
        user_id=actor_id,
        project_id=storage_pid,
        metadata={"proposal_id": proposal_id} if proposal_id else {},
    )
    result = answer_obj.model_dump()
    result["model_used"] = model_used
    result["token_usage"] = call_usage
    return result


# ==========================================
# PROPOSAL REVIEW, APPROVAL & REJECTION
# ==========================================


def list_ai_proposals(db, project_or_id: Any) -> list[dict[str, Any]]:
    pid_filter = _project_id_filter(project_or_id) if isinstance(project_or_id, dict) else project_or_id
    docs = list(
        db["ai_planning_proposals"]
        .find({"project_id": pid_filter})
        .sort("created_at", -1)
    )
    return serialize_docs(docs)


def approve_ai_proposal(
    db,
    project_doc: dict[str, Any],
    user_doc: dict[str, Any],
    member_map: dict[str, dict[str, Any]],
    proposal_id: str,
    selection: dict[str, Any] | None = None,
) -> dict[str, Any]:
    p_oid = parse_object_id(proposal_id)
    if not p_oid:
        raise ValidationError("Invalid proposal ID.")

    pid_filter = _project_id_filter(project_doc)
    proposal = db["ai_planning_proposals"].find_one(
        {"_id": p_oid, "project_id": pid_filter}
    )
    if not proposal:
        raise NotFoundError("AI planning proposal not found.")
    if proposal.get("status") != "pending_review":
        raise ValidationError(f"Proposal has already been {proposal.get('status')}.")

    proposal_type = proposal.get("proposal_type")
    if proposal_type in ("project_plan", "weekly_regeneration"):
        applied = PlanningAgentToolkit.create_approved_milestones_and_tasks(
            db, project_doc, user_doc, member_map, proposal, selection=selection
        )
    elif proposal_type == "adaptive_schedule":
        applied = PlanningAgentToolkit.update_schedules_from_approval(
            db, project_doc, member_map, proposal, selection=selection
        )
    else:
        raise ValidationError("Unsupported proposal type.")

    now = utc_now()
    db["ai_planning_proposals"].update_one(
        {"_id": p_oid},
        {
            "$set": {
                "status": "approved",
                "approved_by": user_doc["raw_id"],
                "approved_by_name": user_doc["name"],
                "approved_at": now,
                "updated_at": now,
            }
        },
    )
    updated_proposal = serialize_doc(db["ai_planning_proposals"].find_one({"_id": p_oid}))
    progress = compute_progress_snapshot(db, project_doc)
    return {
        "proposal": updated_proposal,
        "applied": applied,
        "progress": progress,
    }


def reject_ai_proposal(
    db,
    project_or_id: Any,
    user_doc: dict[str, Any],
    proposal_id: str,
) -> dict[str, Any]:
    p_oid = parse_object_id(proposal_id)
    if not p_oid:
        raise ValidationError("Invalid proposal ID.")
    pid_filter = _project_id_filter(project_or_id) if isinstance(project_or_id, dict) else project_or_id
    proposal = db["ai_planning_proposals"].find_one(
        {"_id": p_oid, "project_id": pid_filter}
    )
    if not proposal:
        raise NotFoundError("AI planning proposal not found.")
    if proposal.get("status") != "pending_review":
        raise ValidationError(f"Proposal has already been {proposal.get('status')}.")

    now = utc_now()
    db["ai_planning_proposals"].update_one(
        {"_id": p_oid},
        {
            "$set": {
                "status": "rejected",
                "rejected_by": user_doc["raw_id"],
                "updated_at": now,
            }
        },
    )
    return serialize_doc(db["ai_planning_proposals"].find_one({"_id": p_oid}))
