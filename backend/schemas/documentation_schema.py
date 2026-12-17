"""
Pydantic Schemas for the AETHERIS Documentation Generation Agent.
Defines strict validation models for:
- The single unified agent's three capabilities (synopsis, methodology, progress)
- Capability-specific user inputs and overrides
- Structured section outputs validated from Groq LLM completions
- Deterministic MongoDB-computed Progress Report metrics (anti-hallucination lock)
- Document edit, section regeneration, partial recovery, and token usage tracking records
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class DocumentCapability(str, Enum):
    SYNOPSIS = "synopsis"
    METHODOLOGY = "methodology"
    PROGRESS = "progress"


class AcademicStyle(str, Enum):
    FORMAL_ACADEMIC = "Formal Academic"
    IEEE_TECHNICAL = "IEEE Technical"
    CAPSTONE_SUBMISSION = "Capstone Submission"


class DetailLevel(str, Enum):
    CONCISE = "concise"
    STANDARD = "standard"
    COMPREHENSIVE = "comprehensive"


def _clean_str_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        parts = [line.strip("- •\t ") for line in value.splitlines() if line.strip("- •\t ")]
        if len(parts) <= 1 and "," in value:
            parts = [part.strip() for part in value.split(",") if part.strip()]
        return parts
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value).strip()] if str(value).strip() else []


# ==============================================================================
# Capability Input Schemas
# ==============================================================================


class BaseDocumentationInput(BaseModel):
    project_id: Optional[str] = Field(default="")
    academic_style: AcademicStyle = Field(default=AcademicStyle.FORMAL_ACADEMIC)
    detail_level: DetailLevel = Field(default=DetailLevel.STANDARD)
    custom_instructions: Optional[str] = Field(default="", max_length=2000)


class SynopsisInput(BaseDocumentationInput):
    department_or_institution: Optional[str] = Field(default="", max_length=200)
    mentor_or_guide_name: Optional[str] = Field(default="", max_length=150)
    target_beneficiaries: Optional[str] = Field(default="", max_length=500)
    problem_statement_override: Optional[str] = Field(default="", max_length=3000)
    objectives_override: List[str] = Field(default_factory=list)
    proposed_methodology_summary: Optional[str] = Field(default="", max_length=1500)
    expected_outcomes_notes: Optional[str] = Field(default="", max_length=1500)

    @field_validator("objectives_override", mode="before")
    @classmethod
    def _normalize_objectives(cls, v: Any) -> List[str]:
        return _clean_str_list(v)


class MethodologyInput(BaseDocumentationInput):
    research_or_sdlc_model: Optional[str] = Field(default="Agile Iterative", max_length=150)
    architecture_pattern: Optional[str] = Field(default="", max_length=200)
    data_collection_notes: Optional[str] = Field(default="", max_length=1500)
    evaluation_metrics: List[str] = Field(default_factory=list)
    testing_approaches: List[str] = Field(default_factory=list)

    @field_validator("evaluation_metrics", "testing_approaches", mode="before")
    @classmethod
    def _normalize_lists(cls, v: Any) -> List[str]:
        return _clean_str_list(v)


class ProgressReportInput(BaseDocumentationInput):
    reporting_period_label: Optional[str] = Field(default="", max_length=120)
    reporting_start_date: Optional[str] = Field(default="", max_length=30)
    reporting_end_date: Optional[str] = Field(default="", max_length=30)
    student_accomplishments_notes: Optional[str] = Field(default="", max_length=2000)
    blockers_and_challenges: Optional[str] = Field(default="", max_length=2000)
    mentor_feedback_addressed: Optional[str] = Field(default="", max_length=1500)
    next_period_goals: Optional[str] = Field(default="", max_length=1500)
    include_task_breakdown_table: bool = Field(default=True)


CAPABILITY_INPUT_MODELS = {
    DocumentCapability.SYNOPSIS: SynopsisInput,
    DocumentCapability.METHODOLOGY: MethodologyInput,
    DocumentCapability.PROGRESS: ProgressReportInput,
}


class DocumentationGenerateRequest(BaseModel):
    project_id: str = Field(..., min_length=1)
    capability: DocumentCapability
    inputs: Dict[str, Any] = Field(default_factory=dict)


class DocumentationUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=300)
    sections: Dict[str, Any] = Field(...)
    status: Optional[str] = Field(default=None, max_length=40)


class SectionRegenerateRequest(BaseModel):
    section_key: str = Field(..., min_length=1, max_length=80)
    instruction: Optional[str] = Field(default="", max_length=1500)


# ==============================================================================
# Structured Output Schemas (Validated from Groq JSON)
# ==============================================================================


class SynopsisSections(BaseModel):
    project_title: str = Field(..., min_length=2)
    abstract: str = Field(..., min_length=20)
    introduction: str = Field(..., min_length=20)
    problem_statement: str = Field(..., min_length=15)
    objectives: List[str] = Field(..., min_length=1)
    proposed_solution: str = Field(..., min_length=20)
    project_scope: str = Field(..., min_length=15)
    proposed_methodology: str = Field(..., min_length=20)
    system_requirements: List[str] = Field(default_factory=list)
    expected_outcomes: List[str] = Field(..., min_length=1)
    limitations: List[str] = Field(default_factory=list)
    conclusion: str = Field(..., min_length=15)

    @field_validator("objectives", "system_requirements", "expected_outcomes", "limitations", mode="before")
    @classmethod
    def _coerce_lists(cls, v: Any) -> List[str]:
        return _clean_str_list(v)


class MethodologySections(BaseModel):
    proposed_system_approach: str = Field(..., min_length=20)
    development_methodology: str = Field(..., min_length=20)
    system_architecture_description: str = Field(..., min_length=20)
    implementation_phases: List[str] = Field(..., min_length=1)
    module_design_breakdown: List[str] = Field(..., min_length=1)
    data_collection_and_processing: str = Field(..., min_length=15)
    testing_strategy: List[str] = Field(..., min_length=1)
    evaluation_methodology: str = Field(..., min_length=15)
    expected_results: List[str] = Field(..., min_length=1)
    limitations: List[str] = Field(default_factory=list)

    @field_validator(
        "implementation_phases",
        "module_design_breakdown",
        "testing_strategy",
        "expected_results",
        "limitations",
        mode="before",
    )
    @classmethod
    def _coerce_lists(cls, v: Any) -> List[str]:
        return _clean_str_list(v)


class ProgressReportNarrative(BaseModel):
    """
    Narrative-only schema produced by LLM for Progress Reports.
    All numeric metrics, counts, and completion percentages are calculated
    deterministically in Python from MongoDB records and never supplied by the LLM.
    """

    project_overview: str = Field(..., min_length=15)
    reporting_period: str = Field(..., min_length=3)
    narrative_summary: str = Field(..., min_length=20)
    challenges_and_blockers: List[str] = Field(default_factory=list)
    mentor_feedback_summary: str = Field(default="")
    next_planned_activities: List[str] = Field(..., min_length=1)

    @field_validator("challenges_and_blockers", "next_planned_activities", mode="before")
    @classmethod
    def _coerce_lists(cls, v: Any) -> List[str]:
        return _clean_str_list(v)


class VerifiedProgressMetrics(BaseModel):
    """Deterministic Python-computed metrics from MongoDB tasks and milestones."""

    actual_progress_percentage: float = 0.0
    milestone_progress_percentage: float = 0.0
    task_progress_percentage: float = 0.0
    total_tasks: int = 0
    completed_tasks_count: int = 0
    in_progress_tasks_count: int = 0
    pending_tasks_count: int = 0
    delayed_tasks_count: int = 0
    total_milestones: int = 0
    completed_milestones_count: int = 0
    in_progress_milestones_count: int = 0
    pending_milestones_count: int = 0
    delayed_milestones_count: int = 0


class ProgressReportSections(BaseModel):
    """Combined grounded Progress Report combining DB metrics/records and LLM narrative."""

    project_overview: str
    reporting_period: str
    narrative_summary: str
    verified_metrics_summary: VerifiedProgressMetrics
    completed_agent_analyses: List[str] = Field(default_factory=list)
    completed_milestones: List[str] = Field(default_factory=list)
    pending_milestones: List[str] = Field(default_factory=list)
    completed_tasks: List[str] = Field(default_factory=list)
    in_progress_tasks: List[str] = Field(default_factory=list)
    pending_tasks: List[str] = Field(default_factory=list)
    delayed_tasks: List[str] = Field(default_factory=list)
    identified_risks_and_mitigations: List[str] = Field(default_factory=list)
    challenges_and_blockers: List[str] = Field(default_factory=list)
    mentor_feedback_summary: str = ""
    next_planned_activities: List[str] = Field(default_factory=list)


class SectionRegenerationOutput(BaseModel):
    section_key: str = Field(..., min_length=1)
    updated_value: Any


CAPABILITY_OUTPUT_MODELS = {
    DocumentCapability.SYNOPSIS: SynopsisSections,
    DocumentCapability.METHODOLOGY: MethodologySections,
    DocumentCapability.PROGRESS: ProgressReportSections,
}

# Progress Report fields locked to verified MongoDB records (never AI-regenerated)
LOCKED_PROGRESS_FIELDS = frozenset({
    "verified_metrics_summary",
    "completed_agent_analyses",
    "completed_milestones",
    "pending_milestones",
    "completed_tasks",
    "in_progress_tasks",
    "pending_tasks",
    "delayed_tasks",
    "identified_risks_and_mitigations",
})


# ==============================================================================
# Token Usage Tracking Schema (Documentation Analytics, Compatible with Shared Ledger)
# ==============================================================================


class DocumentationTokenUsageRecord(BaseModel):
    usage_id: str
    student_id: str
    project_id: str
    doc_id: Optional[str] = None
    agent_name: str = "Documentation Generation Agent"
    capability: str
    operation: str = "full_generate"  # full_generate | regenerate_section | retry_incomplete
    provider: str = "groq"
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    thoughts_tokens: int = 0
    latency_ms: int = 0
    status: str = "success"
    recorded_in_shared_ledger: bool = True
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
