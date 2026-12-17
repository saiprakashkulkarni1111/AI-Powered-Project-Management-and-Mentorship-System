"""
Unified Documentation Generation Agent for AETHERIS.

ONE AI agent supporting THREE academic documentation capabilities:
1. Project Synopsis Generator ("synopsis")
2. Project Methodology Generator ("methodology")
3. Project Progress Report Generator ("progress")

Uses AETHERIS's shared Groq integration (`services/documentation_llm_service.py`)
with model-aware token budgeting, bounded section-group generation, partial-success
preservation (`status='incomplete'`), and deterministic MongoDB progress metrics.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from pydantic import ValidationError

from schemas.documentation_schema import (
    CAPABILITY_INPUT_MODELS,
    CAPABILITY_OUTPUT_MODELS,
    DocumentCapability,
    LOCKED_PROGRESS_FIELDS,
    MethodologySections,
    ProgressReportNarrative,
    ProgressReportSections,
    SectionRegenerationOutput,
    SynopsisSections,
    VerifiedProgressMetrics,
    _clean_str_list,
)
from services.documentation_llm_service import (
    DocumentationLLMError,
    DocumentationLLMPayloadError,
    DocumentationLLMRateLimitError,
    DocumentationLLMResponse,
    DocumentationLLMTimeoutError,
    DocumentationLLMUnavailableError,
    generate_documentation_completion,
    get_documentation_request_token_budget,
)
from services.pdf_font_service import strip_internal_prompt_markers
from services.token_budget_manager import estimate_messages_tokens

logger = logging.getLogger("Aetheris.DocumentationAgent")

_SYNOPSIS_SECTION_GROUPS: List[List[str]] = [
    [
        "project_title",
        "abstract",
        "introduction",
        "problem_statement",
        "objectives",
        "proposed_solution",
    ],
    [
        "project_scope",
        "proposed_methodology",
        "system_requirements",
        "expected_outcomes",
        "limitations",
        "conclusion",
    ],
]

_METHODOLOGY_SECTION_GROUPS: List[List[str]] = [
    [
        "proposed_system_approach",
        "development_methodology",
        "system_architecture_description",
        "implementation_phases",
        "module_design_breakdown",
    ],
    [
        "data_collection_and_processing",
        "testing_strategy",
        "evaluation_methodology",
        "expected_results",
        "limitations",
    ],
]

_PROGRESS_NARRATIVE_GROUPS: List[List[str]] = [
    ["project_overview", "reporting_period", "narrative_summary"],
    ["challenges_and_blockers", "mentor_feedback_summary", "next_planned_activities"],
]

_LIST_KEYS = frozenset({
    "objectives",
    "system_requirements",
    "expected_outcomes",
    "limitations",
    "implementation_phases",
    "module_design_breakdown",
    "testing_strategy",
    "expected_results",
    "challenges_and_blockers",
    "next_planned_activities",
})


def load_documentation_prompt() -> str:
    """Loads the unified system prompt from backend/prompts/documentation_prompt.txt."""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    prompt_path = os.path.join(base_dir, "prompts", "documentation_prompt.txt")
    if os.path.exists(prompt_path):
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()
    return (
        "You are the AETHERIS Documentation Generation Agent. "
        "Support synopsis, methodology, and progress report generation in strictly valid JSON."
    )


def _strip_json_fences(raw_text: str) -> str:
    cleaned = (raw_text or "").strip()
    fence_match = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()
    first_brace = cleaned.find("{")
    last_brace = cleaned.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        return cleaned[first_brace : last_brace + 1]
    return cleaned


def _escape_xml_delimiters(payload: Any) -> str:
    serialized = json.dumps(payload, separators=(",", ":"), default=str)
    for tag in (
        "</PROJECT_CONTEXT>",
        "</USER_PARAMETERS>",
        "</VERIFIED_MONGODB_METRICS>",
        "</SECTION_REGENERATION_REQUEST>",
    ):
        serialized = serialized.replace(tag, "[ESCAPED_TAG]")
    return serialized


def _sanitize_parsed_json_values(obj: Any) -> Any:
    """Recursively strips echoed internal XML prompt markers and exotic hyphen/zero-width glyphs."""
    if isinstance(obj, str):
        cleaned = strip_internal_prompt_markers(obj)
        for src, dst in (
            ("\u2010", "-"),
            ("\u2011", "-"),
            ("\u2012", "-"),
            ("\u2015", "-"),
            ("\u00ad", ""),
            ("\u200b", ""),
            ("\u200c", ""),
            ("\u200d", ""),
            ("\u2060", ""),
            ("\ufeff", ""),
            ("\u00a0", " "),
            ("\u202f", " "),
        ):
            cleaned = cleaned.replace(src, dst)
        return cleaned
    if isinstance(obj, list):
        return [_sanitize_parsed_json_values(item) for item in obj]
    if isinstance(obj, dict):
        return {k: _sanitize_parsed_json_values(v) for k, v in obj.items()}
    return obj


def compute_verified_progress_metrics(
    tasks: List[Dict[str, Any]],
    milestones: List[Dict[str, Any]],
    progress_evaluation: Optional[Dict[str, Any]] = None,
) -> VerifiedProgressMetrics:
    """
    Deterministically computes numerical progress metrics strictly from MongoDB records
    (reusing ProgressTrackingAgent output when present). The LLM never supplies these figures.
    """
    if progress_evaluation and isinstance(progress_evaluation.get("task_stats"), dict):
        ts = progress_evaluation["task_stats"]
        ms = progress_evaluation.get("milestone_stats") or {}
        ms_items = progress_evaluation.get("milestones") or milestones or []
        completed_tasks = int(ts.get("completed", 0) or 0)
        in_progress_tasks = int(ts.get("in_progress", 0) or 0)
        delayed_tasks = int(ts.get("overdue", ts.get("delayed", 0)) or 0)
        total_tasks = int(ts.get("total", 0) or 0)
        pending_tasks = int(ts.get("pending", 0) or 0) + int(ts.get("blocked", 0) or 0)
        task_pct = round(float(ts.get("completion_pct", 0.0) or 0.0), 1)

        total_ms = int(ms.get("total", len(ms_items)) or 0)
        completed_ms = int(ms.get("completed", 0) or 0)
        delayed_ms = int(ms.get("delayed", 0) or 0)
        in_progress_ms = sum(
            1
            for m in ms_items
            if str(m.get("status") or "").strip().lower().replace(" ", "_") == "in_progress"
        )
        pending_ms = max(0, total_ms - completed_ms - in_progress_ms - delayed_ms)
        ms_pct_list = [
            float(m.get("progress") if m.get("progress") is not None else (100.0 if str(m.get("status") or "").lower() == "completed" else 0.0))
            for m in ms_items
        ]
        milestone_pct = round(sum(ms_pct_list) / len(ms_pct_list), 1) if ms_pct_list else round(float(ms.get("completion_pct", 0.0) or 0.0), 1)
        actual_pct = round(float(progress_evaluation.get("overall_completion_pct", milestone_pct if total_ms > 0 else task_pct) or 0.0), 1)

        return VerifiedProgressMetrics(
            actual_progress_percentage=actual_pct,
            milestone_progress_percentage=milestone_pct,
            task_progress_percentage=task_pct,
            total_tasks=total_tasks,
            completed_tasks_count=completed_tasks,
            in_progress_tasks_count=in_progress_tasks,
            pending_tasks_count=pending_tasks,
            delayed_tasks_count=delayed_tasks,
            total_milestones=total_ms,
            completed_milestones_count=completed_ms,
            in_progress_milestones_count=in_progress_ms,
            pending_milestones_count=pending_ms,
            delayed_milestones_count=delayed_ms,
        )

    completed_tasks = 0
    in_progress_tasks = 0
    pending_tasks = 0
    delayed_tasks = 0

    for t in tasks or []:
        status = str(t.get("milestone_status") or t.get("status") or "backlog").strip().lower().replace(" ", "_")
        is_delayed = bool(t.get("is_delayed")) or status == "delayed"
        if is_delayed:
            delayed_tasks += 1

        if status == "completed":
            completed_tasks += 1
        elif status in ("in_progress", "in_review"):
            in_progress_tasks += 1
        elif status != "delayed":
            pending_tasks += 1

    total_tasks = len(tasks or [])
    task_pct = round((completed_tasks / total_tasks) * 100.0, 1) if total_tasks > 0 else 0.0

    completed_ms = 0
    in_progress_ms = 0
    pending_ms = 0
    delayed_ms = 0
    progress_sum = 0.0

    for m in milestones or []:
        m_status = str(m.get("status") or "not_started").strip().lower().replace(" ", "_")
        m_delayed = bool(m.get("is_delayed")) or m_status == "delayed"
        if m_delayed:
            delayed_ms += 1

        raw_prog = m.get("progress") if m.get("progress") is not None else m.get("completion_percentage")
        if m_status == "completed":
            completed_ms += 1
            m_prog = 100.0 if raw_prog is None else float(raw_prog)
        elif m_status == "in_progress":
            in_progress_ms += 1
            m_prog = float(raw_prog or 0.0)
        else:
            if m_status != "delayed":
                pending_ms += 1
            m_prog = float(raw_prog or 0.0)

        progress_sum += max(0.0, min(100.0, m_prog))

    total_ms = len(milestones or [])
    milestone_pct = round(progress_sum / total_ms, 1) if total_ms > 0 else 0.0
    actual_pct = milestone_pct if total_ms > 0 else task_pct

    return VerifiedProgressMetrics(
        actual_progress_percentage=actual_pct,
        milestone_progress_percentage=milestone_pct,
        task_progress_percentage=task_pct,
        total_tasks=total_tasks,
        completed_tasks_count=completed_tasks,
        in_progress_tasks_count=in_progress_tasks,
        pending_tasks_count=pending_tasks,
        delayed_tasks_count=delayed_tasks,
        total_milestones=total_ms,
        completed_milestones_count=completed_ms,
        in_progress_milestones_count=in_progress_ms,
        pending_milestones_count=pending_ms,
        delayed_milestones_count=delayed_ms,
    )


def _format_progress_task_lists(tasks: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    completed, in_progress, pending, delayed = [], [], [], []
    for t in tasks or []:
        tid = t.get("id") or str(t.get("_id") or "")
        title = t.get("title") or "Untitled Task"
        status = str(t.get("milestone_status") or t.get("status") or "backlog").strip().lower().replace(" ", "_")
        label = f"{tid}: {title}" if tid else title
        if bool(t.get("is_delayed")) or bool(t.get("is_overdue")) or status == "delayed":
            delayed.append(f"{label} ({status})")
        if status == "completed":
            completed.append(label)
        elif status in ("in_progress", "in_review"):
            in_progress.append(f"{label} ({status})")
        elif status != "delayed":
            pending.append(label)
    return {
        "completed_tasks": completed,
        "in_progress_tasks": in_progress,
        "pending_tasks": pending,
        "delayed_tasks": delayed,
    }


def _format_progress_milestone_lists(milestones: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    completed, pending = [], []
    for m in milestones or []:
        title = m.get("title") or "Untitled Milestone"
        status = str(m.get("status") or "not_started").strip().lower().replace(" ", "_")
        pct = m.get("progress") if m.get("progress") is not None else m.get("completion_percentage", 0)
        if status == "completed":
            completed.append(title)
        else:
            pending.append(f"{title} ({pct}% - {status})")
    return {"completed_milestones": completed, "pending_milestones": pending}


def _summarize_risks_for_context(risks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    summarized: List[Dict[str, Any]] = []
    for r in (risks or [])[:8]:
        mitigations = r.get("mitigation") or []
        mit_texts = [
            m.get("text") if isinstance(m, dict) else str(m)
            for m in mitigations[:3]
            if (isinstance(m, dict) and m.get("text")) or isinstance(m, str)
        ]
        summarized.append({
            "title": r.get("title"),
            "category": r.get("category"),
            "severity": r.get("severity"),
            "score": r.get("score"),
            "status": r.get("status"),
            "source_classification": r.get("assessment_source") or "ai_predicted_risk",
            "mitigation_highlights": mit_texts,
        })
    return summarized


def _format_risk_lines(risks: List[Dict[str, Any]]) -> List[str]:
    lines: List[str] = []
    for r in (risks or [])[:10]:
        title = r.get("title") or "Untitled Risk"
        sev = r.get("severity") or "Medium"
        score = r.get("score") or 0
        status = r.get("status") or "open"
        cat = r.get("category") or "Technical"
        mits = [
            (m.get("text") if isinstance(m, dict) else str(m))
            for m in (r.get("mitigation") or [])[:2]
        ]
        mit_str = f" — Mitigations: {'; '.join(mits)}" if mits else ""
        lines.append(f"[{sev} | Score {score} | {cat} | {status}] {title}{mit_str}")
    return lines


@dataclass
class DocumentationGenerationResult:
    capability: DocumentCapability
    sections: Dict[str, Any]
    verified_metrics: Optional[Dict[str, Any]]
    validated_inputs: Dict[str, Any]
    model: str
    provider: str
    prompt_tokens: int
    completion_tokens: int
    thoughts_tokens: int
    total_tokens: int
    latency_ms: int
    status: str = "generated"
    failed_sections: List[str] = field(default_factory=list)
    partial_error: Optional[str] = None


@dataclass
class SectionRegenerationResult:
    capability: DocumentCapability
    section_key: str
    updated_value: Any
    model: str
    provider: str
    prompt_tokens: int
    completion_tokens: int
    thoughts_tokens: int
    total_tokens: int
    latency_ms: int


class DocumentationGenerationAgent:
    """
    ONE unified Documentation Generation Agent supporting three capabilities:
    - synopsis
    - methodology
    - progress
    """

    AGENT_NAME = "Documentation Generation Agent"
    CAPABILITIES = (
        DocumentCapability.SYNOPSIS,
        DocumentCapability.METHODOLOGY,
        DocumentCapability.PROGRESS,
    )

    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name
        self.system_prompt = load_documentation_prompt()

    @staticmethod
    def normalize_capability(capability: Any) -> DocumentCapability:
        if isinstance(capability, DocumentCapability):
            return capability
        clean = str(capability or "").strip().lower()
        aliases = {
            "synopsis": DocumentCapability.SYNOPSIS,
            "project_synopsis": DocumentCapability.SYNOPSIS,
            "methodology": DocumentCapability.METHODOLOGY,
            "project_methodology": DocumentCapability.METHODOLOGY,
            "progress": DocumentCapability.PROGRESS,
            "progress_report": DocumentCapability.PROGRESS,
        }
        if clean not in aliases:
            raise ValueError(
                "Unsupported documentation capability. Must be 'synopsis', 'methodology', or 'progress'."
            )
        return aliases[clean]

    def validate_inputs(self, capability: DocumentCapability, raw_inputs: Dict[str, Any]) -> Dict[str, Any]:
        model_cls = CAPABILITY_INPUT_MODELS[capability]
        validated = model_cls(**(raw_inputs or {}))
        return validated.model_dump(mode="json")

    def _build_grounded_payload(
        self,
        capability: DocumentCapability,
        grounded_context: Dict[str, Any],
        validated_inputs: Dict[str, Any],
        *,
        compact: bool = False,
    ) -> Tuple[Dict[str, Any], Optional[VerifiedProgressMetrics], List[str]]:
        proj = grounded_context.get("project") or {}
        student = grounded_context.get("student") or {}
        feas = grounded_context.get("feasibility") or {}
        feas_rep = feas.get("feasibility_report") or {}
        scope = grounded_context.get("scope") or {}
        scope_gen = scope.get("generated_scope") or {}
        wf = grounded_context.get("workflow") or {}
        tasks = grounded_context.get("tasks") or []
        milestones = grounded_context.get("milestones") or []
        activity = grounded_context.get("activity") or []
        risks = grounded_context.get("risks") or []
        blockers = grounded_context.get("blockers") or []
        progress_eval = grounded_context.get("progress_evaluation")

        techs = (
            proj.get("selected_technologies")
            or proj.get("preferred_technologies")
            or proj.get("technology_stack")
            or []
        )

        risk_summary = _summarize_risks_for_context(risks[:4] if compact else risks)
        blocker_titles = [
            f"{b.get('title')} ({b.get('severity', 'medium')})"
            for b in (blockers[:4] if compact else blockers[:8])
            if b.get("title")
        ]

        if capability == DocumentCapability.SYNOPSIS:
            ctx_payload = {
                "project_title": proj.get("project_title") or proj.get("title"),
                "domain": proj.get("domain"),
                "academic_level": proj.get("academic_level") or student.get("academic_level"),
                "student_name": student.get("name"),
                "student_skills": (proj.get("student_skills") or student.get("skills") or [])[: (6 if compact else 12)],
                "problem_statement": (
                    validated_inputs.get("problem_statement_override")
                    or feas_rep.get("refined_problem_statement")
                    or proj.get("problem_statement")
                ),
                "duration_weeks": proj.get("duration_weeks", 12),
                "team_size": proj.get("team_size", 1),
                "selected_technologies": techs[: (8 if compact else 20)],
                "feasibility_verdict": feas.get("verdict"),
                "feasibility_score": feas.get("feasibility_score"),
                "feasibility_concerns": (feas_rep.get("concerns") or [])[: (3 if compact else 8)],
                "scope_overview": scope_gen.get("project_overview"),
                "scope_objectives": validated_inputs.get("objectives_override")
                or scope_gen.get("project_objectives")
                or proj.get("objectives")
                or [],
                "required_concepts": (scope_gen.get("required_concepts") or [])[: (6 if compact else 12)],
                "in_scope_features": (scope_gen.get("in_scope_features") or [])[: (6 if compact else 12)],
                "out_of_scope_features": (scope_gen.get("out_of_scope_features") or [])[: (4 if compact else 10)],
                "limitations": (scope_gen.get("limitations") or [])[: (4 if compact else 8)],
                "dependencies": (scope_gen.get("dependencies") or [])[: (4 if compact else 8)],
                "identified_project_risks": risk_summary,
                "confirmed_blockers": blocker_titles,
            }
            return ctx_payload, None, []

        if capability == DocumentCapability.METHODOLOGY:
            modules = scope_gen.get("core_modules") or []
            if compact:
                modules = modules[:5]
            ctx_payload = {
                "project_title": proj.get("project_title") or proj.get("title"),
                "domain": proj.get("domain"),
                "academic_level": proj.get("academic_level") or student.get("academic_level"),
                "approved_problem_statement": feas_rep.get("refined_problem_statement")
                or proj.get("problem_statement"),
                "duration_weeks": proj.get("duration_weeks", 12),
                "team_size": proj.get("team_size", 1),
                "selected_technologies": techs[: (8 if compact else 20)],
                "constraints": (proj.get("constraints") or [])[: (4 if compact else 10)],
                "available_resources": (proj.get("available_resources") or [])[: (4 if compact else 10)],
                "scope_overview": scope_gen.get("project_overview"),
                "core_modules": modules,
                "functional_requirements": (scope_gen.get("functional_requirements") or [])[: (5 if compact else 12)],
                "non_functional_requirements": (scope_gen.get("non_functional_requirements") or [])[: (4 if compact else 10)],
                "required_concepts": (scope_gen.get("required_concepts") or [])[: (5 if compact else 12)],
                "in_scope_features": (scope_gen.get("in_scope_features") or [])[: (5 if compact else 12)],
                "out_of_scope_features": (scope_gen.get("out_of_scope_features") or [])[: (4 if compact else 8)],
                "limitations": (scope_gen.get("limitations") or [])[: (4 if compact else 8)],
                "success_criteria": (scope_gen.get("success_criteria") or [])[: (4 if compact else 8)],
                "identified_project_risks": risk_summary,
                "confirmed_blockers": blocker_titles,
            }
            return ctx_payload, None, []

        # PROGRESS capability: strict DB metrics computed in Python
        metrics = compute_verified_progress_metrics(tasks, milestones, progress_evaluation=progress_eval)
        completed_analyses = []
        if feas:
            completed_analyses.append(
                f"Feasibility Analysis (v{feas.get('report_version', 1)}, "
                f"verdict={feas.get('verdict')}, score={feas.get('feasibility_score')}/10)"
            )
        if scope:
            completed_analyses.append(
                f"Academic Scope Definition (v{scope.get('scope_version', 1)}, "
                f"status={scope.get('scope_status')})"
            )
        if risks:
            completed_analyses.append(f"Risk Assessment ({len(risks)} tracked project risks)")

        task_lists = _format_progress_task_lists(tasks)
        ms_lists = _format_progress_milestone_lists(milestones)

        ctx_payload = {
            "project_title": proj.get("project_title") or proj.get("title"),
            "project_created_at": proj.get("created_at"),
            "reporting_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "workflow_status": wf.get("workflow_status") or "not_started",
            "progress_health": (progress_eval or {}).get("health", {}).get("status"),
            "completed_agent_analyses": completed_analyses or ["None executed yet"],
            "feasibility_concerns": (feas_rep.get("concerns") or [])[: (3 if compact else 8)],
            "confirmed_blockers": blocker_titles,
            "identified_project_risks": risk_summary,
            "recent_activity": [
                f"{a.get('action')}: {a.get('details')}" for a in activity[: (5 if compact else 10)]
            ],
            "completed_milestones": ms_lists["completed_milestones"][: (6 if compact else 15)],
            "pending_milestones": ms_lists["pending_milestones"][: (6 if compact else 15)],
            "completed_tasks": task_lists["completed_tasks"][: (8 if compact else 20)],
            "in_progress_tasks": task_lists["in_progress_tasks"][: (6 if compact else 15)],
            "pending_tasks": task_lists["pending_tasks"][: (6 if compact else 15)],
            "delayed_tasks": task_lists["delayed_tasks"][: (6 if compact else 15)],
        }
        return ctx_payload, metrics, completed_analyses

    def _build_prompt(
        self,
        capability: DocumentCapability,
        ctx_payload: Dict[str, Any],
        validated_inputs: Dict[str, Any],
        metrics: Optional[VerifiedProgressMetrics] = None,
        section_subset: Optional[List[str]] = None,
    ) -> str:
        prompt_parts = [
            f"CAPABILITY: {capability.value}",
            f"ACADEMIC_STYLE: {validated_inputs.get('academic_style', 'Formal Academic')}",
            f"DETAIL_LEVEL: {validated_inputs.get('detail_level', 'standard')}",
            "<PROJECT_CONTEXT>",
            _escape_xml_delimiters(ctx_payload),
            "</PROJECT_CONTEXT>",
            "<USER_PARAMETERS>",
            _escape_xml_delimiters({k: v for k, v in validated_inputs.items() if v not in ("", [], None)}),
            "</USER_PARAMETERS>",
        ]
        if metrics is not None:
            prompt_parts.extend([
                "<VERIFIED_MONGODB_METRICS>",
                _escape_xml_delimiters(metrics.model_dump()),
                "</VERIFIED_MONGODB_METRICS>",
            ])
        if section_subset:
            prompt_parts.append(
                f"SUBSET RECOVERY MODE: Return ONLY valid JSON containing these exact keys: {json.dumps(section_subset)}."
            )
        else:
            prompt_parts.append(
                f"Return strictly valid JSON matching all required keys for capability '{capability.value}'."
            )
        return "\n".join(prompt_parts)

    def _invoke_with_schema_retries(
        self,
        user_prompt: str,
        validator_model: Any,
        max_schema_retries: int = 1,
        preferred_max_completion: Optional[int] = None,
    ) -> Tuple[Any, Dict[str, Any]]:
        prompt = user_prompt
        total_prompt_tokens = 0
        total_completion_tokens = 0
        total_thoughts_tokens = 0
        total_tokens = 0
        total_latency_ms = 0
        last_model = ""
        last_provider = "groq"

        last_err: Optional[Exception] = None
        for attempt in range(max_schema_retries + 1):
            llm_resp: DocumentationLLMResponse = generate_documentation_completion(
                system_instruction=self.system_prompt,
                user_content=prompt,
                model_name=self.model_name,
                preferred_max_completion=preferred_max_completion,
            )
            total_prompt_tokens += llm_resp.prompt_tokens
            total_completion_tokens += llm_resp.completion_tokens
            total_thoughts_tokens += llm_resp.thoughts_tokens
            total_tokens += llm_resp.total_tokens
            total_latency_ms += llm_resp.latency_ms
            last_model = llm_resp.model
            last_provider = llm_resp.provider

            cleaned = _strip_json_fences(llm_resp.text)
            try:
                parsed_raw = _sanitize_parsed_json_values(json.loads(cleaned))
                validated = validator_model(**parsed_raw) if validator_model is not None else parsed_raw
                return validated, {
                    "model": last_model,
                    "provider": last_provider,
                    "prompt_tokens": total_prompt_tokens,
                    "completion_tokens": total_completion_tokens,
                    "thoughts_tokens": total_thoughts_tokens,
                    "total_tokens": total_tokens,
                    "latency_ms": total_latency_ms,
                }
            except (json.JSONDecodeError, ValidationError, TypeError) as val_err:
                last_err = val_err
                logger.warning(
                    "Documentation Agent output validation failed (attempt %d/%d): %s",
                    attempt + 1,
                    max_schema_retries + 1,
                    val_err,
                )
                if attempt < max_schema_retries:
                    prompt = (
                        f"{user_prompt}\n\n"
                        f"CORRECTION REQUIRED: Previous JSON failed validation ({val_err}). "
                        f"Return strictly valid compact JSON matching required keys."
                    )
                    continue
                raise ValueError(f"Documentation Agent failed schema validation: {val_err}") from val_err

        raise ValueError(f"Documentation Agent failed: {last_err}")

    def _generate_chunked_sections(
        self,
        cap: DocumentCapability,
        grounded_context: Dict[str, Any],
        validated_inputs: Dict[str, Any],
        groups: List[List[str]],
        metrics: Optional[VerifiedProgressMetrics],
        prior_sections: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Dict[str, Any], List[str], Optional[str], Dict[str, Any]]:
        """Generates bounded section groups sequentially, preserving succeeded sections on failure."""
        compact_ctx, _, _ = self._build_grounded_payload(
            cap, grounded_context, validated_inputs, compact=True
        )
        sections_acc: Dict[str, Any] = dict(prior_sections or {})
        failed_sections: List[str] = []
        partial_error: Optional[str] = None

        telemetry = {
            "model": self.model_name or "",
            "provider": "groq",
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "thoughts_tokens": 0,
            "total_tokens": 0,
            "latency_ms": 0,
        }

        for grp_idx, keys in enumerate(groups):
            missing_keys = [k for k in keys if not sections_acc.get(k)]
            if not missing_keys:
                continue
            chunk_prompt = self._build_prompt(
                cap,
                compact_ctx,
                validated_inputs,
                metrics=metrics,
                section_subset=missing_keys,
            )
            try:
                parsed_chunk, chunk_tel = self._invoke_with_schema_retries(
                    chunk_prompt,
                    validator_model=None,
                    max_schema_retries=1,
                    preferred_max_completion=1400,
                )
                for key, val in chunk_tel.items():
                    if key in ("model", "provider"):
                        if val:
                            telemetry[key] = val
                    else:
                        telemetry[key] += int(val or 0)

                if not isinstance(parsed_chunk, dict):
                    raise ValueError("Section group response was not a JSON object.")

                for k in missing_keys:
                    if k not in parsed_chunk:
                        failed_sections.append(k)
                        continue
                    v = parsed_chunk[k]
                    if k in _LIST_KEYS:
                        coerced = _clean_str_list(v)
                        if coerced or k in ("limitations", "system_requirements", "challenges_and_blockers"):
                            sections_acc[k] = coerced
                        else:
                            failed_sections.append(k)
                    else:
                        text_val = str(v or "").strip()
                        if text_val or k == "mentor_feedback_summary":
                            sections_acc[k] = text_val
                        else:
                            failed_sections.append(k)
            except (
                DocumentationLLMRateLimitError,
                DocumentationLLMTimeoutError,
                DocumentationLLMUnavailableError,
                DocumentationLLMPayloadError,
                DocumentationLLMError,
                ValueError,
            ) as exc:
                logger.warning(
                    "Documentation section group %d failed for %s: %s",
                    grp_idx + 1,
                    cap.value,
                    exc,
                )
                if not sections_acc and grp_idx == 0:
                    raise
                failed_sections.extend(k for k in keys if not sections_acc.get(k) and k not in failed_sections)
                partial_error = str(exc)

        if not sections_acc:
            raise ValueError(partial_error or "All documentation section groups failed.")

        return sections_acc, failed_sections, partial_error, telemetry

    def _assemble_progress_sections(
        self,
        raw_narrative: Dict[str, Any],
        grounded_context: Dict[str, Any],
        validated_inputs: Dict[str, Any],
        metrics: VerifiedProgressMetrics,
        completed_analyses: List[str],
    ) -> Dict[str, Any]:
        proj = grounded_context.get("project") or {}
        tasks = grounded_context.get("tasks") or []
        milestones = grounded_context.get("milestones") or []
        risks = grounded_context.get("risks") or []
        task_lists = _format_progress_task_lists(tasks)
        ms_lists = _format_progress_milestone_lists(milestones)

        combined = ProgressReportSections(
            project_overview=str(raw_narrative.get("project_overview") or f"Progress report for {proj.get('project_title') or 'Academic Project'}."),
            reporting_period=validated_inputs.get("reporting_period_label")
            or str(raw_narrative.get("reporting_period") or "")
            or f"{str(proj.get('created_at') or '')[:10]} to {datetime.now(timezone.utc).strftime('%Y-%m-%d')}",
            narrative_summary=str(raw_narrative.get("narrative_summary") or "Progress narrative pending review."),
            verified_metrics_summary=metrics,
            completed_agent_analyses=completed_analyses or ["None executed yet"],
            completed_milestones=ms_lists["completed_milestones"],
            pending_milestones=ms_lists["pending_milestones"],
            completed_tasks=task_lists["completed_tasks"],
            in_progress_tasks=task_lists["in_progress_tasks"],
            pending_tasks=task_lists["pending_tasks"],
            delayed_tasks=task_lists["delayed_tasks"],
            identified_risks_and_mitigations=_format_risk_lines(risks),
            challenges_and_blockers=_clean_str_list(raw_narrative.get("challenges_and_blockers")),
            mentor_feedback_summary=str(raw_narrative.get("mentor_feedback_summary") or ""),
            next_planned_activities=_clean_str_list(raw_narrative.get("next_planned_activities")) or ["Review upcoming milestone tasks"],
        )
        return combined.model_dump()

    def generate(
        self,
        capability: Any,
        grounded_context: Dict[str, Any],
        user_inputs: Optional[Dict[str, Any]] = None,
    ) -> DocumentationGenerationResult:
        cap = self.normalize_capability(capability)
        validated_inputs = self.validate_inputs(cap, user_inputs or {})
        ctx_payload, metrics, completed_analyses = self._build_grounded_payload(
            cap, grounded_context, validated_inputs, compact=False
        )
        user_prompt = self._build_prompt(cap, ctx_payload, validated_inputs, metrics=metrics)

        if cap == DocumentCapability.SYNOPSIS:
            validator_cls = SynopsisSections
            groups = _SYNOPSIS_SECTION_GROUPS
        elif cap == DocumentCapability.METHODOLOGY:
            validator_cls = MethodologySections
            groups = _METHODOLOGY_SECTION_GROUPS
        else:
            validator_cls = ProgressReportNarrative
            groups = _PROGRESS_NARRATIVE_GROUPS

        est_prompt = estimate_messages_tokens([
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": user_prompt},
        ])
        req_budget = get_documentation_request_token_budget()
        should_chunk = (est_prompt + 900) > req_budget

        status = "generated"
        failed_sections: List[str] = []
        partial_error: Optional[str] = None

        if not should_chunk:
            try:
                validated_obj, telemetry = self._invoke_with_schema_retries(user_prompt, validator_cls)
                if cap == DocumentCapability.PROGRESS:
                    assert metrics is not None
                    sections_dict = self._assemble_progress_sections(
                        validated_obj.model_dump(), grounded_context, validated_inputs, metrics, completed_analyses
                    )
                    metrics_dict = metrics.model_dump()
                else:
                    sections_dict = validated_obj.model_dump()
                    metrics_dict = None
                return DocumentationGenerationResult(
                    capability=cap,
                    sections=sections_dict,
                    verified_metrics=metrics_dict,
                    validated_inputs=validated_inputs,
                    model=telemetry["model"],
                    provider=telemetry["provider"],
                    prompt_tokens=telemetry["prompt_tokens"],
                    completion_tokens=telemetry["completion_tokens"],
                    thoughts_tokens=telemetry["thoughts_tokens"],
                    total_tokens=telemetry["total_tokens"],
                    latency_ms=telemetry["latency_ms"],
                    status="generated",
                    failed_sections=[],
                    partial_error=None,
                )
            except (DocumentationLLMPayloadError, ValueError) as exc:
                logger.info(
                    "Falling back to bounded section-group generation for %s: %s",
                    cap.value,
                    exc,
                )

        # Bounded section-group generation (preserves succeeded sections if later chunk fails)
        chunked_raw, failed_sections, partial_error, telemetry = self._generate_chunked_sections(
            cap, grounded_context, validated_inputs, groups, metrics
        )
        if failed_sections:
            status = "incomplete"

        if cap == DocumentCapability.PROGRESS:
            assert metrics is not None
            sections_dict = self._assemble_progress_sections(
                chunked_raw, grounded_context, validated_inputs, metrics, completed_analyses
            )
            metrics_dict = metrics.model_dump()
        else:
            sections_dict = chunked_raw
            metrics_dict = None

        return DocumentationGenerationResult(
            capability=cap,
            sections=sections_dict,
            verified_metrics=metrics_dict,
            validated_inputs=validated_inputs,
            model=telemetry["model"],
            provider=telemetry["provider"],
            prompt_tokens=telemetry["prompt_tokens"],
            completion_tokens=telemetry["completion_tokens"],
            thoughts_tokens=telemetry["thoughts_tokens"],
            total_tokens=telemetry["total_tokens"],
            latency_ms=telemetry["latency_ms"],
            status=status,
            failed_sections=failed_sections,
            partial_error=partial_error,
        )

    def retry_failed_sections(
        self,
        capability: Any,
        current_sections: Dict[str, Any],
        failed_sections: List[str],
        grounded_context: Dict[str, Any],
        validated_inputs: Optional[Dict[str, Any]] = None,
    ) -> DocumentationGenerationResult:
        cap = self.normalize_capability(capability)
        v_inputs = self.validate_inputs(cap, validated_inputs or {})
        _, metrics, completed_analyses = self._build_grounded_payload(
            cap, grounded_context, v_inputs, compact=True
        )
        groups = [[k] for k in failed_sections] if len(failed_sections) <= 3 else [failed_sections]
        updated_raw, remaining_failed, partial_error, telemetry = self._generate_chunked_sections(
            cap,
            grounded_context,
            v_inputs,
            groups,
            metrics,
            prior_sections=current_sections,
        )
        status = "incomplete" if remaining_failed else "generated"
        if cap == DocumentCapability.PROGRESS:
            assert metrics is not None
            sections_dict = self._assemble_progress_sections(
                updated_raw, grounded_context, v_inputs, metrics, completed_analyses
            )
            metrics_dict = metrics.model_dump()
        else:
            sections_dict = updated_raw
            metrics_dict = None

        return DocumentationGenerationResult(
            capability=cap,
            sections=sections_dict,
            verified_metrics=metrics_dict,
            validated_inputs=v_inputs,
            model=telemetry["model"],
            provider=telemetry["provider"],
            prompt_tokens=telemetry["prompt_tokens"],
            completion_tokens=telemetry["completion_tokens"],
            thoughts_tokens=telemetry["thoughts_tokens"],
            total_tokens=telemetry["total_tokens"],
            latency_ms=telemetry["latency_ms"],
            status=status,
            failed_sections=remaining_failed,
            partial_error=partial_error,
        )

    def regenerate_section(
        self,
        capability: Any,
        current_sections: Dict[str, Any],
        section_key: str,
        instruction: str = "",
        grounded_context: Optional[Dict[str, Any]] = None,
    ) -> SectionRegenerationResult:
        cap = self.normalize_capability(capability)
        output_model = CAPABILITY_OUTPUT_MODELS[cap]

        if section_key not in output_model.model_fields:
            raise ValueError(
                f"Invalid section_key '{section_key}' for capability '{cap.value}'."
            )
        if cap == DocumentCapability.PROGRESS and section_key in LOCKED_PROGRESS_FIELDS:
            raise ValueError(
                f"Section '{section_key}' is computed directly from verified MongoDB records and cannot be AI-regenerated."
            )

        ctx_payload, metrics, _ = self._build_grounded_payload(
            cap, grounded_context or {}, {}, compact=True
        )
        field_info = output_model.model_fields[section_key]
        expects_list = "List" in str(field_info.annotation) or "list" in str(field_info.annotation)

        regen_req = {
            "capability": cap.value,
            "section_key": section_key,
            "expected_type": "list[str]" if expects_list else "str",
            "current_value": (current_sections or {}).get(section_key),
            "user_refinement_instruction": instruction or "Improve clarity, academic rigor, and grounding.",
        }

        prompt_parts = [
            f"MODE: SECTION REGENERATION ({cap.value.upper()})",
            "<PROJECT_CONTEXT>",
            _escape_xml_delimiters(ctx_payload),
            "</PROJECT_CONTEXT>",
            "<SECTION_REGENERATION_REQUEST>",
            _escape_xml_delimiters(regen_req),
            "</SECTION_REGENERATION_REQUEST>",
        ]
        if metrics is not None:
            prompt_parts.extend([
                "<VERIFIED_MONGODB_METRICS>",
                _escape_xml_delimiters(metrics.model_dump()),
                "</VERIFIED_MONGODB_METRICS>",
            ])
        prompt_parts.append(
            f'\nReturn ONLY valid JSON: {{"section_key": "{section_key}", "updated_value": ...}}'
        )

        validated_obj, telemetry = self._invoke_with_schema_retries(
            "\n".join(prompt_parts), SectionRegenerationOutput, preferred_max_completion=1024
        )
        updated_val = validated_obj.updated_value
        if expects_list:
            if isinstance(updated_val, str):
                updated_val = [s.strip("- •\t ") for s in updated_val.splitlines() if s.strip("- •\t ")]
            elif isinstance(updated_val, list):
                updated_val = [str(item).strip() for item in updated_val if str(item).strip()]
            else:
                raise ValueError(f"Regenerated section '{section_key}' must be a list of strings.")
        else:
            if isinstance(updated_val, list):
                updated_val = "\n".join(str(x).strip() for x in updated_val if str(x).strip())
            else:
                updated_val = str(updated_val or "").strip()
            if not updated_val:
                raise ValueError(f"Regenerated section '{section_key}' cannot be empty.")

        return SectionRegenerationResult(
            capability=cap,
            section_key=section_key,
            updated_value=updated_val,
            model=telemetry["model"],
            provider=telemetry["provider"],
            prompt_tokens=telemetry["prompt_tokens"],
            completion_tokens=telemetry["completion_tokens"],
            thoughts_tokens=telemetry["thoughts_tokens"],
            total_tokens=telemetry["total_tokens"],
            latency_ms=telemetry["latency_ms"],
        )
