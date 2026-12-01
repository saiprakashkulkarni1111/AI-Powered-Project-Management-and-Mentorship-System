"""
Pydantic Schemas for Academic Scope Definition Agent.
Defines data models for upstream feasibility inputs, teammate Reusable AI Scope Agent metadata,
Gemini structured outputs, MongoDB document persistence, and REST API responses.
"""

from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field, field_validator
from datetime import datetime, timezone


class ProjectModule(BaseModel):
    module_name: str = Field(..., min_length=2, description="Name of the functional core module")
    description: str = Field(..., description="Scope and responsibility of this module")
    key_features: List[str] = Field(default_factory=list, description="Primary features implemented by this module")
    estimated_effort_weeks: Optional[int] = Field(None, ge=1, le=52, description="Estimated development duration in weeks")


class AcademicScopeInput(BaseModel):
    """
    Input schema accepted by Scope Definition Agent, mapped from Feasibility output
    and student project context.
    """
    student_id: str = Field(..., min_length=1, description="Authenticated student identifier")
    project_id: str = Field(..., min_length=1, description="Unique project identifier")
    feasibility_report_id: str = Field(..., min_length=1, description="ID of predecessor Feasibility Report")
    project_title: str = Field(..., min_length=2, description="Project title")
    original_problem_statement: str = Field(..., min_length=5, description="Initial problem statement")
    approved_problem_statement: str = Field(..., min_length=5, description="Refined or approved problem statement")
    academic_level: Optional[str] = Field("Undergraduate", description="Diploma, Undergraduate, Postgraduate, PhD")
    project_domain: Optional[str] = Field("General Computer Science", description="Project domain")
    student_skills: List[str] = Field(default_factory=list, description="Student technical skills")
    feasibility_score: Optional[float] = Field(None, ge=0.0, le=10.0, description="Overall feasibility score")
    feasibility_verdict: str = Field(..., description="Verdict: feasible, feasible_with_changes, etc.")
    feasibility_recommendations: List[str] = Field(default_factory=list, description="Recommendations from feasibility")
    identified_risks: List[str] = Field(default_factory=list, description="Concerns or blockers identified in feasibility")
    duration_weeks: Optional[int] = Field(12, ge=1, le=104, description="Project duration in weeks")
    team_size: int = Field(default=1, ge=1, le=20, description="Team size")
    available_resources: List[str] = Field(default_factory=list, description="Available hardware, datasets, compute")
    constraints: List[str] = Field(default_factory=list, description="Budget, regulatory, or technical constraints")
    clarification_answers: Optional[Dict[str, str]] = Field(default_factory=dict, description="Clarification answers if any")
    workflow_id: Optional[str] = Field(None, description="Associated orchestrator workflow ID")

    @field_validator("student_skills", "feasibility_recommendations", "identified_risks", "available_resources", "constraints", mode="before")
    @classmethod
    def normalize_list(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            return [item.strip() for item in v.split(",") if item.strip()]
        if isinstance(v, list):
            return [str(item).strip() for item in v if str(item).strip()]
        return v


class AcademicScopeReport(BaseModel):
    """
    Structured academic scope report combining Gemini curriculum synthesis
    with teammate's Reusable AI Scope Agent classification, LangGraph routing,
    domain grounding, and safety validation outputs.
    """
    project_overview: str = Field(..., min_length=10, description="Concise academic overview of the project")
    project_objectives: List[str] = Field(..., min_length=1, description="Primary measurable academic objectives")
    required_concepts: List[str] = Field(
        ..., min_length=1,
        description="Core theoretical and engineering concepts strictly necessary for this project"
    )
    core_modules: List[ProjectModule] = Field(
        ..., min_length=1, description="Architectural modules comprising the project"
    )
    functional_requirements: List[str] = Field(
        ..., min_length=1, description="Specific functionalities the system must execute"
    )
    non_functional_requirements: List[str] = Field(
        ..., min_length=1, description="Performance, security, usability, and scalability benchmarks"
    )
    in_scope_features: List[str] = Field(
        ..., min_length=1, description="Features explicitly planned and feasible within the timeline"
    )
    out_of_scope_features: List[str] = Field(
        ..., min_length=1, description="Features explicitly excluded to prevent scope creep"
    )
    project_boundaries: List[str] = Field(
        default_factory=list, description="Technical and operational boundaries of the student implementation"
    )
    limitations: List[str] = Field(
        default_factory=list, description="Recognized constraints and acceptable limitations"
    )
    assumptions: List[str] = Field(
        default_factory=list, description="Ground assumptions regarding datasets, platforms, or user environment"
    )
    dependencies: List[str] = Field(
        default_factory=list, description="External APIs, libraries, hardware, or third-party platforms required"
    )
    expected_deliverables: List[str] = Field(
        ..., min_length=1, description="Deliverables (source code, documentation, test reports, presentations)"
    )
    success_criteria: List[str] = Field(
        ..., min_length=1, description="Measurable criteria demonstrating successful project completion"
    )
    clarification_questions: List[str] = Field(
        default_factory=list, description="Follow-up clarification questions if boundaries require refinement"
    )
    unrelated_topics_excluded: List[str] = Field(
        default_factory=list, description="Explicit out-of-domain topics screened and omitted by scope enforcement"
    )

    # Teammate Reusable AI Scope Agent outputs
    agent_scope_id: Optional[str] = Field(None, description="ID of dynamic ScopeConfig in agent_scopes")
    domain_classification: Optional[str] = Field(None, description="Domain classified by Reusable Scope Agent")
    scope_classification_status: Optional[str] = Field(None, description="WITHIN_SCOPE | OUT_OF_SCOPE | NEEDS_CLARIFICATION | SAFETY_RESTRICTION")
    classification_confidence: Optional[float] = Field(None, description="Classifier confidence score")
    classification_reasoning: Optional[str] = Field(None, description="Student-facing summary of scope classification reasoning")
    allowed_topics: List[str] = Field(default_factory=list, description="Topics explicitly permitted by teammate ScopeConfig")
    restricted_topics: List[str] = Field(default_factory=list, description="Topics explicitly restricted by teammate ScopeConfig")
    safety_rules_applied: List[str] = Field(default_factory=list, description="Safety & policy rules active for this project")
    safety_check_passed: Optional[bool] = Field(True, description="Whether SafetyCheckEngine validated the proposal")
    response_validation_passed: Optional[bool] = Field(True, description="Whether ResponseValidator verified scope output")
    langgraph_routing_path: Optional[str] = Field(None, description="Execution routing trace from LangGraphWorkflow")
    knowledge_sources_used: List[str] = Field(default_factory=list, description="Approved knowledge sources/KB articles used")
    concept_check_results: List[Dict[str, Any]] = Field(default_factory=list, description="Per-concept classification audit trace")
    execution_status: str = Field(default="completed", description="Execution status of Scope pipeline")
    execution_time_ms: Optional[float] = Field(None, description="Teammate Scope Agent pipeline execution latency in ms")

    schema_version: str = Field(default="1.1")


class StoredScopeDocument(BaseModel):
    """MongoDB Atlas document schema for scope_reports collection."""
    scope_report_id: str
    student_id: str
    project_id: str
    feasibility_report_id: str
    workflow_id: Optional[str] = None
    scope_version: int = 1
    scope_status: str = "completed"  # completed | failed | stale
    generated_scope: Dict[str, Any]
    input_snapshot: Dict[str, Any]
    model_metadata: Dict[str, Any]
    schema_version: str = "1.1"
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
