"""
Pydantic Schemas for Feasibility Analysis Agent.
Defines strict data models for input validation, Gemini structured outputs,
MongoDB document persistence, and REST API responses.
"""

from enum import Enum
from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field, field_validator, model_validator
from datetime import datetime, timezone


class FeasibilityVerdict(str, Enum):
    FEASIBLE = "feasible"
    FEASIBLE_WITH_CHANGES = "feasible_with_changes"
    NOT_FEASIBLE = "not_feasible"
    TOO_VAGUE = "too_vague"


class CategoryScores(BaseModel):
    technical_feasibility: Optional[float] = Field(
        None, ge=0.0, le=10.0, description="Technical feasibility score (0 to 10)"
    )
    skill_alignment: Optional[float] = Field(
        None, ge=0.0, le=10.0, description="Student skill alignment score (0 to 10)"
    )
    timeline_feasibility: Optional[float] = Field(
        None, ge=0.0, le=10.0, description="Timeline and workload feasibility score (0 to 10)"
    )
    resource_availability: Optional[float] = Field(
        None, ge=0.0, le=10.0, description="Resource and dependency availability score (0 to 10)"
    )


class CategoryExplanations(BaseModel):
    technical_feasibility: str = Field(
        ..., description="Detailed explanation for technical feasibility score"
    )
    skill_alignment: str = Field(
        ..., description="Detailed explanation for skill alignment score"
    )
    timeline_feasibility: str = Field(
        ..., description="Detailed explanation for timeline feasibility score"
    )
    resource_availability: str = Field(
        ..., description="Detailed explanation for resource availability score"
    )


class FeasibilityAnalysisInput(BaseModel):
    """Input payload accepted from student submission or orchestrator."""
    student_id: str = Field(..., min_length=1, description="Student identifier")
    project_id: str = Field(..., min_length=1, description="Unique project or submission ID")
    project_title: str = Field(..., min_length=2, description="Project title")
    problem_statement: str = Field(
        ..., min_length=5, description="Rough project idea or problem statement"
    )
    domain: Optional[str] = Field(None, description="Domain (e.g. AI/ML, Web, IoT, Cybersecurity)")
    academic_level: Optional[str] = Field(None, description="Academic level (Diploma, Undergraduate, Postgraduate, PhD)")
    student_skills: List[str] = Field(default_factory=list, description="Existing technical skills")
    student_skill_assessment: Optional[Dict[str, Any]] = Field(
        default=None, description="Results from completed skill assessment quiz"
    )
    team_size: int = Field(default=1, ge=1, le=20, description="Number of team members")
    team_member_skills: Optional[List[Dict[str, Any]]] = Field(
        default_factory=list, description="Optional skills of other team members"
    )
    duration_weeks: Optional[int] = Field(
        default=12, ge=1, le=104, description="Project duration in weeks"
    )
    available_hours_per_week: Optional[float] = Field(
        default=15.0, ge=1.0, le=100.0, description="Available development hours per week"
    )
    preferred_technologies: Optional[List[str]] = Field(
        default_factory=list, description="Optional preferred technologies if known"
    )
    available_resources: Optional[List[str]] = Field(
        default_factory=list, description="Available datasets, hardware, APIs, compute"
    )
    constraints: Optional[List[str]] = Field(
        default_factory=list, description="Budget, regulatory, or technical constraints"
    )
    budget: Optional[str] = Field(
        default=None, description="Budget status or financial constraints"
    )
    # Context-Aware Re-analysis & Revision Fields
    previous_report_id: Optional[str] = Field(
        default=None, description="Predecessor report ID if performing a re-analysis"
    )
    is_reanalysis: bool = Field(
        default=False, description="Flag indicating if this submission is a revision of a previous proposal"
    )
    clarification_answers: Optional[Dict[str, str]] = Field(
        default_factory=dict, description="Answers to previously raised clarifying questions"
    )
    revised_problem_statement: Optional[str] = Field(
        default=None, description="Explicit revised statement if student adopted recommendations"
    )

    @field_validator("student_skills", "preferred_technologies", "available_resources", "constraints", mode="before")
    @classmethod
    def normalize_string_lists(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            return [item.strip() for item in v.split(",") if item.strip()]
        if isinstance(v, list):
            return [str(item).strip() for item in v if str(item).strip()]
        return v


class RawAgentFeasibilityOutput(BaseModel):
    """
    Structured JSON format expected directly from Gemini API before Python weighting.
    Note: The overall feasibility_score is computed in Python using the configured weights.
    """
    verdict: FeasibilityVerdict = Field(
        ..., description="Fixed verdict: feasible, feasible_with_changes, not_feasible, or too_vague"
    )
    refined_problem_statement: str = Field(
        ..., description="Refined, academic-quality problem statement to be passed to Scope Definition Agent"
    )
    strengths: List[str] = Field(
        default_factory=list, description="Identified strengths of the project idea"
    )
    concerns: List[str] = Field(
        default_factory=list, description="Identified risks, concerns, or limitations"
    )
    suggested_changes: List[str] = Field(
        default_factory=list, description="Actionable recommendations and scope adjustments"
    )
    clarifying_questions: List[str] = Field(
        default_factory=list, description="Questions for student if idea is vague or lacks vital info"
    )
    category_scores: CategoryScores = Field(
        ..., description="Individual category scores between 0 and 10 (or null if too vague)"
    )
    category_explanations: CategoryExplanations = Field(
        ..., description="Reasoning for each category score"
    )
    skill_gaps: List[str] = Field(
        default_factory=list, description="Technical skills required but missing from student profile"
    )
    learning_requirements: List[str] = Field(
        default_factory=list, description="Key topics/technologies student must learn before or during development"
    )
    critical_blockers: List[str] = Field(
        default_factory=list, description="Fatal blockers that make project not feasible as currently conceived"
    )
    missing_information: List[str] = Field(
        default_factory=list, description="Information missing to make an exhaustive evaluation"
    )
    assumptions: List[str] = Field(
        default_factory=list, description="Assumptions made by the agent during evaluation"
    )
    # Re-analysis Delta Tracking
    resolved_concerns: List[str] = Field(
        default_factory=list, description="Concerns from prior report resolved in revised submission"
    )
    remaining_concerns: List[str] = Field(
        default_factory=list, description="Concerns from prior report that remain unresolved"
    )
    new_concerns: List[str] = Field(
        default_factory=list, description="Genuinely new concerns introduced by the modified scope"
    )
    schema_version: str = Field(default="1.0")


class FeasibilityReport(BaseModel):
    """
    Final validated report including computed weighted feasibility_score.
    """
    verdict: FeasibilityVerdict
    feasibility_score: Optional[float] = Field(
        None, ge=0.0, le=10.0, description="Overall weighted feasibility score between 0 and 10"
    )
    refined_problem_statement: str
    strengths: List[str] = Field(default_factory=list)
    concerns: List[str] = Field(default_factory=list)
    suggested_changes: List[str] = Field(default_factory=list)
    clarifying_questions: List[str] = Field(default_factory=list)
    category_scores: Dict[str, Optional[float]]
    category_explanations: Dict[str, str]
    skill_gaps: List[str] = Field(default_factory=list)
    learning_requirements: List[str] = Field(default_factory=list)
    critical_blockers: List[str] = Field(default_factory=list)
    missing_information: List[str] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)
    # Re-analysis and Versioning
    resolved_concerns: List[str] = Field(default_factory=list)
    remaining_concerns: List[str] = Field(default_factory=list)
    new_concerns: List[str] = Field(default_factory=list)
    report_version: int = Field(default=1)
    previous_report_id: Optional[str] = Field(default=None)
    is_reanalysis: bool = Field(default=False)
    clarification_answers: Optional[Dict[str, str]] = Field(default_factory=dict)
    schema_version: str = "1.0"


class StoredFeasibilityDocument(BaseModel):
    """MongoDB storage schema for feasibility reports."""
    report_id: str
    student_id: str
    project_id: str
    project_title: str
    original_input: Dict[str, Any]
    student_skill_info: Dict[str, Any]
    team_size: int
    project_duration: Optional[int]
    feasibility_report: Dict[str, Any]
    feasibility_score: Optional[float]
    verdict: str
    execution_status: str = "completed"  # completed | failed | clarification_needed
    execution_mode: str = "live"        # live | demo
    gemini_model_name: str
    report_version: int = 1
    previous_report_id: Optional[str] = None
    revised_problem_statement: Optional[str] = None
    clarification_answers: Optional[Dict[str, str]] = None
    resolved_concerns: List[str] = Field(default_factory=list)
    remaining_concerns: List[str] = Field(default_factory=list)
    new_concerns: List[str] = Field(default_factory=list)
    schema_version: str = "1.0"
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class DownstreamScopeContext(BaseModel):
    """
    Integration contract payload for Milestone 2 Scope Definition Agent.
    """
    project_id: str
    project_title: str
    refined_problem_statement: str
    feasibility_score: Optional[float]
    verdict: str
    strengths: List[str]
    concerns: List[str]
    suggested_changes: List[str]
    student_skills: List[str]
    project_duration: Optional[int]
    team_size: int
    can_proceed_to_scope: bool
    policy_action: str  # 'allow' | 'require_confirmation' | 'pause_for_revision' | 'pause_for_clarification'
    resolved_concerns: List[str] = Field(default_factory=list)
    remaining_concerns: List[str] = Field(default_factory=list)
    report_version: int = Field(default=1)
