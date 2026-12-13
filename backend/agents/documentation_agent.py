"""
Unified Documentation Generation Agent for AETHERIS.

ONE AI agent supporting THREE academic documentation capabilities:
1. Project Synopsis Generator ("synopsis")
2. Project Methodology Generator ("methodology")
3. Project Progress Report Generator ("progress")

Backed exclusively by the dedicated Google Gemini integration
(backend/services/documentation_gemini_service.py). Never modifies or invokes
other agents' shared Gemini or Groq configurations.
"""

from dataclasses import dataclass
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
)
from services.documentation_gemini_service import (
    DocumentationGeminiError,
    DocumentationLLMResponse,
    generate_documentation_completion,
)

logger = logging.getLogger("Aetheris.DocumentationAgent")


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
    return cleaned


def _escape_xml_delimiters(payload: Any) -> str:
    serialized = json.dumps(payload, indent=2, default=str)
    for tag in (
        "</PROJECT_CONTEXT>",
        "</USER_PARAMETERS>",
        "</VERIFIED_MONGODB_METRICS>",
        "</SECTION_REGENERATION_REQUEST>",
    ):
        serialized = serialized.replace(tag, "[ESCAPED_TAG]")
    return serialized


def compute_verified_progress_metrics(
    tasks: List[Dict[str, Any]], milestones: List[Dict[str, Any]]
) -> VerifiedProgressMetrics:
    """
    Deterministically computes all numerical progress metrics strictly from MongoDB records.
    Gemini NEVER supplies or overrides these figures.
    """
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
        if bool(t.get("is_delayed")) or status == "delayed":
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
        self, capability: DocumentCapability, grounded_context: Dict[str, Any], validated_inputs: Dict[str, Any]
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

        techs = (
            proj.get("selected_technologies")
            or proj.get("preferred_technologies")
            or proj.get("technology_stack")
            or []
        )

        if capability == DocumentCapability.SYNOPSIS:
            ctx_payload = {
                "project_title": proj.get("project_title") or proj.get("title"),
                "domain": proj.get("domain"),
                "academic_level": proj.get("academic_level") or student.get("academic_level"),
                "student_name": student.get("name"),
                "student_skills": proj.get("student_skills") or student.get("skills") or [],
                "problem_statement": (
                    validated_inputs.get("problem_statement_override")
                    or feas_rep.get("refined_problem_statement")
                    or proj.get("problem_statement")
                ),
                "duration_weeks": proj.get("duration_weeks", 12),
                "team_size": proj.get("team_size", 1),
                "selected_technologies": techs,
                "feasibility_verdict": feas.get("verdict"),
                "feasibility_score": feas.get("feasibility_score"),
                "feasibility_concerns": feas_rep.get("concerns") or [],
                "scope_overview": scope_gen.get("project_overview"),
                "scope_objectives": validated_inputs.get("objectives_override")
                or scope_gen.get("project_objectives")
                or proj.get("objectives")
                or [],
                "required_concepts": scope_gen.get("required_concepts") or [],
                "in_scope_features": scope_gen.get("in_scope_features") or [],
                "out_of_scope_features": scope_gen.get("out_of_scope_features") or [],
                "limitations": scope_gen.get("limitations") or [],
                "dependencies": scope_gen.get("dependencies") or [],
            }
            return ctx_payload, None, []

        if capability == DocumentCapability.METHODOLOGY:
            ctx_payload = {
                "project_title": proj.get("project_title") or proj.get("title"),
                "domain": proj.get("domain"),
                "academic_level": proj.get("academic_level") or student.get("academic_level"),
                "approved_problem_statement": feas_rep.get("refined_problem_statement")
                or proj.get("problem_statement"),
                "duration_weeks": proj.get("duration_weeks", 12),
                "team_size": proj.get("team_size", 1),
                "selected_technologies": techs,
                "constraints": proj.get("constraints") or [],
                "available_resources": proj.get("available_resources") or [],
                "scope_overview": scope_gen.get("project_overview"),
                "core_modules": scope_gen.get("core_modules") or [],
                "functional_requirements": scope_gen.get("functional_requirements") or [],
                "non_functional_requirements": scope_gen.get("non_functional_requirements") or [],
                "required_concepts": scope_gen.get("required_concepts") or [],
                "in_scope_features": scope_gen.get("in_scope_features") or [],
                "out_of_scope_features": scope_gen.get("out_of_scope_features") or [],
                "limitations": scope_gen.get("limitations") or [],
                "success_criteria": scope_gen.get("success_criteria") or [],
            }
            return ctx_payload, None, []

        # PROGRESS capability: strict DB metrics computed in Python
        metrics = compute_verified_progress_metrics(tasks, milestones)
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

        task_lists = _format_progress_task_lists(tasks)
        ms_lists = _format_progress_milestone_lists(milestones)

        ctx_payload = {
            "project_title": proj.get("project_title") or proj.get("title"),
            "project_created_at": proj.get("created_at"),
            "reporting_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "workflow_status": wf.get("workflow_status") or "not_started",
            "completed_agent_analyses": completed_analyses or ["None executed yet"],
            "feasibility_concerns": feas_rep.get("concerns") or [],
            "recent_activity": [
                f"{a.get('action')}: {a.get('details')}" for a in activity[:10]
            ],
            **ms_lists,
            **task_lists,
        }
        return ctx_payload, metrics, completed_analyses

    def _build_prompt(
        self,
        capability: DocumentCapability,
        ctx_payload: Dict[str, Any],
        validated_inputs: Dict[str, Any],
        metrics: Optional[VerifiedProgressMetrics] = None,
    ) -> str:
        prompt_parts = [
            f"CAPABILITY MODE: {capability.value.upper()}",
            f"ACADEMIC STYLE: {validated_inputs.get('academic_style', 'Formal Academic')}",
            f"DETAIL LEVEL: {validated_inputs.get('detail_level', 'standard')}",
            "",
            "<PROJECT_CONTEXT>",
            _escape_xml_delimiters(ctx_payload),
            "</PROJECT_CONTEXT>",
            "",
            "<USER_PARAMETERS>",
            _escape_xml_delimiters(validated_inputs),
            "</USER_PARAMETERS>",
        ]
        if metrics is not None:
            prompt_parts.extend([
                "",
                "<VERIFIED_MONGODB_METRICS>",
                _escape_xml_delimiters(metrics.model_dump()),
                "</VERIFIED_MONGODB_METRICS>",
            ])

        prompt_parts.append(f"\nGenerate strictly valid JSON for capability '{capability.value}'.")
        return "\n".join(prompt_parts)

    def _invoke_with_schema_retries(
        self,
        user_prompt: str,
        validator_model: Any,
        max_schema_retries: int = 2,
    ) -> Tuple[Any, Dict[str, Any]]:
        prompt = user_prompt
        total_prompt_tokens = 0
        total_completion_tokens = 0
        total_thoughts_tokens = 0
        total_tokens = 0
        total_latency_ms = 0
        last_model = ""
        last_provider = "google_gemini"

        last_err: Optional[Exception] = None
        for attempt in range(max_schema_retries + 1):
            llm_resp: DocumentationLLMResponse = generate_documentation_completion(
                system_instruction=self.system_prompt,
                user_content=prompt,
                model_name=self.model_name,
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
                parsed_raw = json.loads(cleaned)
                validated = validator_model(**parsed_raw)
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
                        f"CORRECTION REQUIRED: Your previous JSON response failed validation:\n{val_err}\n"
                        f"Return strictly valid JSON matching the required keys and types."
                    )
                    continue
                raise ValueError(f"Documentation Agent failed schema validation: {val_err}") from val_err

        raise ValueError(f"Documentation Agent failed: {last_err}")

    def generate(
        self,
        capability: Any,
        grounded_context: Dict[str, Any],
        user_inputs: Optional[Dict[str, Any]] = None,
    ) -> DocumentationGenerationResult:
        cap = self.normalize_capability(capability)
        validated_inputs = self.validate_inputs(cap, user_inputs or {})
        ctx_payload, metrics, completed_analyses = self._build_grounded_payload(
            cap, grounded_context, validated_inputs
        )
        user_prompt = self._build_prompt(cap, ctx_payload, validated_inputs, metrics=metrics)

        if cap == DocumentCapability.SYNOPSIS:
            validator_cls = SynopsisSections
        elif cap == DocumentCapability.METHODOLOGY:
            validator_cls = MethodologySections
        else:
            validator_cls = ProgressReportNarrative

        validated_obj, telemetry = self._invoke_with_schema_retries(user_prompt, validator_cls)

        if cap == DocumentCapability.PROGRESS:
            assert metrics is not None
            proj = grounded_context.get("project") or {}
            tasks = grounded_context.get("tasks") or []
            milestones = grounded_context.get("milestones") or []
            task_lists = _format_progress_task_lists(tasks)
            ms_lists = _format_progress_milestone_lists(milestones)

            combined = ProgressReportSections(
                project_overview=validated_obj.project_overview,
                reporting_period=validated_inputs.get("reporting_period_label")
                or validated_obj.reporting_period
                or f"{str(proj.get('created_at') or '')[:10]} to {datetime.now(timezone.utc).strftime('%Y-%m-%d')}",
                narrative_summary=validated_obj.narrative_summary,
                verified_metrics_summary=metrics,
                completed_agent_analyses=completed_analyses or ["None executed yet"],
                completed_milestones=ms_lists["completed_milestones"],
                pending_milestones=ms_lists["pending_milestones"],
                completed_tasks=task_lists["completed_tasks"],
                in_progress_tasks=task_lists["in_progress_tasks"],
                pending_tasks=task_lists["pending_tasks"],
                delayed_tasks=task_lists["delayed_tasks"],
                challenges_and_blockers=validated_obj.challenges_and_blockers,
                mentor_feedback_summary=validated_obj.mentor_feedback_summary,
                next_planned_activities=validated_obj.next_planned_activities,
            )
            sections_dict = combined.model_dump()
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
            cap, grounded_context or {}, {}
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
            "",
            "<PROJECT_CONTEXT>",
            _escape_xml_delimiters(ctx_payload),
            "</PROJECT_CONTEXT>",
            "",
            "<SECTION_REGENERATION_REQUEST>",
            _escape_xml_delimiters(regen_req),
            "</SECTION_REGENERATION_REQUEST>",
        ]
        if metrics is not None:
            prompt_parts.extend([
                "",
                "<VERIFIED_MONGODB_METRICS>",
                _escape_xml_delimiters(metrics.model_dump()),
                "</VERIFIED_MONGODB_METRICS>",
            ])
        prompt_parts.append(
            f'\nReturn ONLY valid JSON: {{"section_key": "{section_key}", "updated_value": ...}}'
        )

        validated_obj, telemetry = self._invoke_with_schema_retries(
            "\n".join(prompt_parts), SectionRegenerationOutput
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
