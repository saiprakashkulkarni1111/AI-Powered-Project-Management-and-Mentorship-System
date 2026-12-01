"""Stateful AI Project Planning Agent backed by Google Gemini and existing Milestone tools."""

from datetime import date, timedelta
import json
import os
import re
import time
from typing import Any, Callable, TypedDict

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field, ValidationError as PydanticValidationError

from config import Config
from db.mongo import parse_object_id, serialize_doc, serialize_docs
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

DEFAULT_GEMINI_MODEL = getattr(Config, "GEMINI_MODEL", "gemini-3.1-flash-lite") or "gemini-3.1-flash-lite"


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
    last_interaction_id: str | None
    model_used: str | None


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
# GEMINI CLIENT & STRUCTURED INVOCATION
# ==========================================


def get_gemini_model_name() -> str:
    configured = os.getenv("GEMINI_MODEL") or getattr(Config, "GEMINI_MODEL", None) or DEFAULT_GEMINI_MODEL
    return str(configured).strip() or DEFAULT_GEMINI_MODEL


def get_gemini_retry_attempts() -> int:
    raw = os.getenv("GEMINI_RETRY_ATTEMPTS") or getattr(Config, "GEMINI_RETRY_ATTEMPTS", 3)
    try:
        val = int(raw)
    except (TypeError, ValueError):
        val = 3
    return max(0, min(5, val))


def get_gemini_backoff_base() -> float:
    raw = os.getenv("GEMINI_BACKOFF_BASE_SECONDS") or getattr(Config, "GEMINI_BACKOFF_BASE_SECONDS", 1.0)
    try:
        val = float(raw)
    except (TypeError, ValueError):
        val = 1.0
    return max(0.0, val)


def get_configured_fallback_models() -> list[str]:
    raw = os.getenv("GEMINI_FALLBACK_MODELS") or getattr(Config, "GEMINI_FALLBACK_MODELS", "") or ""
    return [item.strip() for item in str(raw).split(",") if item.strip()]


def get_planning_gemini_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY") or Config.GEMINI_API_KEY
    if not api_key or not str(api_key).strip():
        raise ServiceError(
            "GEMINI_API_KEY is not configured in backend/.env. Set GEMINI_API_KEY to use the AI agent.",
            503,
        )
    return genai.Client(api_key=str(api_key).strip())


def _extract_json_text(raw_text: str) -> dict[str, Any]:
    if not raw_text or not raw_text.strip():
        raise ServiceError("AI model returned an empty response.", 502)
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ServiceError("AI model returned malformed JSON output. Please retry.", 502) from exc
    if not isinstance(parsed, dict):
        raise ServiceError("AI model output must be a JSON object.", 502)
    return parsed


def _is_service_unavailable_503(exc: Exception) -> bool:
    if isinstance(exc, ServiceError):
        return exc.status_code == 503
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if status_code == 503:
        return True
    msg = str(exc).lower()
    if status_code in (401, 403, 404, 429) or "not_found" in msg or "is not found" in msg:
        return False
    return (
        "503" in msg
        or "service unavailable" in msg
        or "temporarily unavailable" in msg
        or "model is overloaded" in msg
        or "unavailable" in msg
    )


def _short_model_name(name: str) -> str:
    cleaned = str(name or "").strip()
    if cleaned.startswith("models/"):
        return cleaned[len("models/"):]
    return cleaned


def _model_supports_text_generation(model_obj: Any) -> bool:
    actions = getattr(model_obj, "supported_actions", None) or getattr(
        model_obj, "supported_generation_methods", None
    )
    if not actions:
        return True
    lowered = {str(a).lower() for a in actions}
    return bool(lowered & {"generatecontent", "generate_content", "interactions", "bidi"})


def _is_text_flash_candidate(model_obj: Any, primary_model: str) -> str | None:
    short = _short_model_name(getattr(model_obj, "name", ""))
    lower = short.lower()
    if not short or lower == primary_model.lower():
        return None
    if "gemini" not in lower or "flash" not in lower:
        return None
    if any(bad in lower for bad in ("embedding", "tts", "image", "audio", "aqa", "live")):
        return None
    if not _model_supports_text_generation(model_obj):
        return None
    return short


def verify_model_supported(client: Any, model_name: str) -> bool:
    """Confirm via the caller's API key that `model_name` exists and supports generation."""
    models_iface = getattr(client, "models", None)
    if models_iface is None or not hasattr(models_iface, "get"):
        return True
    try:
        info = models_iface.get(model=model_name)
    except Exception:
        try:
            info = models_iface.get(model=f"models/{model_name}")
        except Exception:
            return False
    return _model_supports_text_generation(info)


def discover_verified_fallback_flash_models(client: Any, primary_model: str) -> list[str]:
    """Query the API key's available models and return verified Gemini Flash fallback models."""
    models_iface = getattr(client, "models", None)
    if models_iface is None or not hasattr(models_iface, "list"):
        return []

    try:
        listed = list(models_iface.list())
    except Exception:
        return []

    candidates_by_lower: dict[str, str] = {}
    for m_obj in listed:
        short = _is_text_flash_candidate(m_obj, primary_model)
        if short and short.lower() not in candidates_by_lower:
            candidates_by_lower[short.lower()] = short

    if not candidates_by_lower:
        return []

    ordered: list[str] = []
    seen: set[str] = set()

    # Prioritize configured preferred names ONLY if confirmed present for this API key
    for pref in get_configured_fallback_models():
        p_short = _short_model_name(pref).lower()
        if p_short in candidates_by_lower and p_short not in seen:
            seen.add(p_short)
            ordered.append(candidates_by_lower[p_short])

    # Sort remaining verified Flash models newest/stable first
    def _sort_key(name: str):
        ver_match = re.findall(r"(\d+(?:\.\d+)?)", name)
        ver_num = float(ver_match[0]) if ver_match else 0.0
        lower = name.lower()
        is_preview_or_exp = 1 if any(tag in lower for tag in ("exp", "preview", "lite")) else 0
        return (-ver_num, is_preview_or_exp, lower)

    remaining = sorted(
        (v for k, v in candidates_by_lower.items() if k not in seen),
        key=_sort_key,
    )
    ordered.extend(remaining)

    return [cand for cand in ordered if verify_model_supported(client, cand)]


def _translate_gemini_exception(exc: Exception, model_name: str) -> ServiceError:
    if isinstance(exc, ServiceError):
        return exc

    msg = str(exc)
    lower = msg.lower()
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)

    if (
        isinstance(exc, TimeoutError)
        or "timeout" in type(exc).__name__.lower()
        or "timed out" in lower
        or "deadline_exceeded" in lower
        or status_code in (408, 504)
    ):
        return ServiceError("Gemini AI request timed out. Please retry.", 504)

    if status_code == 429 or "resource_exhausted" in lower or "rate limit" in lower or "429" in lower:
        return ServiceError("Gemini API rate limit reached. Please wait a moment and try again.", 429)

    if (
        status_code in (401, 403)
        or "authentication" in type(exc).__name__.lower()
        or "permissiondenied" in type(exc).__name__.lower()
        or "api_key_invalid" in lower
        or "api key not valid" in lower
        or "unauthorized" in lower
        or "invalid api key" in lower
    ):
        return ServiceError("Invalid or unauthorized GEMINI_API_KEY in backend/.env.", 502)

    if (
        status_code == 404
        or "notfound" in type(exc).__name__.lower()
        or "not_found" in lower
        or "is not found" in lower
    ):
        return ServiceError(
            f"Gemini model '{model_name}' is unavailable (404 NOT_FOUND). Configure GEMINI_MODEL in backend/.env.",
            502,
        )

    if _is_service_unavailable_503(exc):
        return ServiceError(
            f"Gemini model '{model_name}' returned HTTP 503 Service Unavailable.",
            503,
        )

    if (
        isinstance(exc, (ConnectionError, OSError))
        or "connection" in type(exc).__name__.lower()
        or "network" in lower
        or "nameresolution" in lower
        or "failed to connect" in lower
    ):
        return ServiceError("Network failure connecting to Gemini AI API. Check connectivity and retry.", 502)

    if isinstance(exc, genai_errors.APIError):
        return ServiceError(f"Gemini API error: {msg}", 502)

    return ServiceError(f"Gemini AI request failed: {msg}", 502)


def _call_single_model_structured(
    client: Any,
    model_name: str,
    prompt: str,
    schema_cls: type[BaseModel],
    timeout_seconds: float,
    previous_interaction_id: str | None = None,
    system_instruction: str | None = None,
    allow_models_fallback: bool = False,
) -> tuple[BaseModel, str | None]:
    response = None
    interaction_id: str | None = None

    interactions_iface = getattr(client, "interactions", None)
    models_iface = getattr(client, "models", None)

    used_interactions = interactions_iface is not None and hasattr(interactions_iface, "create")
    if used_interactions:
        interaction_kwargs: dict[str, Any] = {
            "model": model_name,
            "input": prompt,
            "response_format": {
                "type": "text",
                "mime_type": "application/json",
                "schema": schema_cls.model_json_schema(),
            },
            "generation_config": {"temperature": 0.2},
            "timeout": timeout_seconds,
        }
        if previous_interaction_id:
            interaction_kwargs["previous_interaction_id"] = previous_interaction_id
        if system_instruction:
            interaction_kwargs["system_instruction"] = system_instruction

        try:
            response = interactions_iface.create(**interaction_kwargs)
            interaction_id = getattr(response, "id", None)
            if getattr(response, "status", None) == "failed":
                errs = getattr(response, "errors", None) or "Gemini interaction failed."
                raise ServiceError(f"Gemini interaction failed: {errs}", 502)
        except Exception as inter_exc:
            # Fallback to standard generateContent when Interactions API is unsupported by the model
            inter_status = getattr(inter_exc, "code", None) or getattr(inter_exc, "status_code", None)
            if (
                allow_models_fallback
                and models_iface is not None
                and hasattr(models_iface, "generate_content")
                and not _is_service_unavailable_503(inter_exc)
                and inter_status not in (401, 403, 429)
            ):
                gen_cfg_kwargs: dict[str, Any] = {
                    "response_mime_type": "application/json",
                    "response_schema": schema_cls,
                    "temperature": 0.2,
                }
                if system_instruction:
                    gen_cfg_kwargs["system_instruction"] = system_instruction
                response = models_iface.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(**gen_cfg_kwargs),
                )
            else:
                raise
    else:
        gen_cfg_kwargs = {
            "response_mime_type": "application/json",
            "response_schema": schema_cls,
            "temperature": 0.2,
        }
        if system_instruction:
            gen_cfg_kwargs["system_instruction"] = system_instruction
        response = models_iface.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(**gen_cfg_kwargs),
        )

    raw_text = getattr(response, "output_text", None)
    if not raw_text:
        raw_text = getattr(response, "text", None)

    parsed = _extract_json_text(raw_text or "")
    try:
        return schema_cls.model_validate(parsed), interaction_id
    except PydanticValidationError as exc:
        raise ServiceError(
            f"AI output failed validation checks: {exc.errors()[0].get('msg', 'invalid schema')}",
            422,
        ) from exc


def invoke_gemini_structured(
    prompt: str,
    schema_cls: type[BaseModel],
    previous_interaction_id: str | None = None,
    system_instruction: str | None = None,
) -> tuple[BaseModel, str | None, str]:
    """Call primary Gemini model with 503 exponential backoff, then verified Flash fallback."""
    client = get_planning_gemini_client()
    primary_model = get_gemini_model_name()
    timeout_seconds = float(getattr(Config, "GEMINI_TIMEOUT_SECONDS", 45) or 45)
    max_retries = get_gemini_retry_attempts()
    backoff_base = get_gemini_backoff_base()

    for attempt in range(max_retries + 1):
        try:
            model_obj, interaction_id = _call_single_model_structured(
                client,
                primary_model,
                prompt,
                schema_cls,
                timeout_seconds,
                previous_interaction_id=previous_interaction_id,
                system_instruction=system_instruction,
                allow_models_fallback=True,
            )
            return model_obj, interaction_id, primary_model
        except ServiceError:
            raise
        except Exception as exc:
            if _is_service_unavailable_503(exc):
                if attempt < max_retries:
                    delay = backoff_base * (2 ** attempt)
                    if delay > 0:
                        time.sleep(delay)
                    continue
                break
            raise _translate_gemini_exception(exc, primary_model) from exc

    # Primary model returned HTTP 503 after max_retries with exponential backoff
    fallback_candidates = discover_verified_fallback_flash_models(client, primary_model)
    if not fallback_candidates:
        raise ServiceError(
            f"Primary model '{primary_model}' returned HTTP 503 after {max_retries} retries, "
            "and no verified fallback Gemini Flash model was supported by your API key.",
            503,
        )

    last_fb_exc: Exception | None = None
    for fb_model in fallback_candidates:
        try:
            model_obj, interaction_id = _call_single_model_structured(
                client,
                fb_model,
                prompt,
                schema_cls,
                timeout_seconds,
                previous_interaction_id=None,
                system_instruction=system_instruction,
                allow_models_fallback=True,
            )
            return model_obj, interaction_id, fb_model
        except Exception as exc:
            last_fb_exc = exc
            continue

    if isinstance(last_fb_exc, ServiceError):
        raise last_fb_exc
    raise _translate_gemini_exception(
        last_fb_exc or ServiceError("All Gemini models failed with HTTP 503.", 503),
        fallback_candidates[-1],
    )


def invoke_gemini_json(
    prompt: str,
    schema_cls: type[BaseModel],
    previous_interaction_id: str | None = None,
    system_instruction: str | None = None,
) -> BaseModel:
    """Call Gemini structured API and return the validated Pydantic model."""
    model_obj, _interaction_id, _model_used = invoke_gemini_structured(
        prompt,
        schema_cls,
        previous_interaction_id=previous_interaction_id,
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
        existing_tasks = db["tasks"].find({"project_id": pid_filter})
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

    ai_plan, interaction_id, model_used = invoke_gemini_structured(
        prompt,
        GeneratedProjectPlanSchema,
        previous_interaction_id=state.get("last_interaction_id"),
    )
    if interaction_id:
        state["last_interaction_id"] = interaction_id
    state["model_used"] = model_used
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
    proposal_doc = {
        "project_id": storage_pid,
        "student_id": student_id,
        "proposal_type": proposal_type,
        "status": "pending_review",
        "interaction_id": state.get("last_interaction_id"),
        "model_used": state.get("model_used") or get_gemini_model_name(),
        "fallback_used": bool(state.get("model_used") and state.get("model_used") != get_gemini_model_name()),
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

    adaptive, _inter_id, model_used = invoke_gemini_structured(prompt, AdaptivePlanSchema)
    state["model_used"] = model_used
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
    proposal_doc = {
        "project_id": storage_pid,
        "student_id": student_id,
        "proposal_type": "adaptive_schedule",
        "status": "pending_review",
        "model_used": state.get("model_used") or get_gemini_model_name(),
        "fallback_used": bool(state.get("model_used") and state.get("model_used") != get_gemini_model_name()),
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
    answer_obj, _inter_id, model_used = invoke_gemini_structured(prompt, AssistantAnswerSchema)
    result = answer_obj.model_dump()
    result["model_used"] = model_used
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
