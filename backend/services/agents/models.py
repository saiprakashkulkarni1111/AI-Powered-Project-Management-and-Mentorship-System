from pydantic import BaseModel, Field
from typing import Literal


class FeasibilityOutput(BaseModel):
    feasibility_score: int = Field(ge=0, le=100)
    summary_verdict: str
    technical_feasibility: str
    time_feasibility: str
    resource_feasibility: str


class ScopeOutput(BaseModel):
    objective: str
    in_scope: list[str]
    out_of_scope: list[str]


class TechnologyRecommendation(BaseModel):
    layer: str
    chosen_tech: str
    reasoning: str
    learning_curve: str
    rejected_alternatives: list[str]


class TechStackOutput(BaseModel):
    recommendations: list[TechnologyRecommendation]


class MilestoneWeek(BaseModel):
    week_number: int = Field(ge=1)
    phase_name: str
    objectives: list[str]
    deliverables: list[str]
    verification_criteria: list[str]
    estimated_hours: int = Field(ge=1)
    status: str = "pending"


class MilestonePlanOutput(BaseModel):
    weeks: list[MilestoneWeek]


class ProjectRisk(BaseModel):
    severity: str
    title: str
    category: str
    probability: float = Field(ge=0, le=1)
    early_warning_sign: str
    mitigation_steps: list[str]
    fallback_plan: str


class RiskAssessmentOutput(BaseModel):
    risks: list[ProjectRisk]


class MentorCheckinOutput(BaseModel):
    mentor_reply: str
    progress_assessment: Literal["On Track", "At Risk", "Delayed"]
    action_items: list[str]
    requires_plan_adjustment: bool


class ProjectDocumentOutput(BaseModel):
    title: str
    summary: str
    full_markdown: str


class SkillQuestion(BaseModel):
    q: str
    o: list[str] = Field(min_length=4, max_length=4)
    a: int = Field(ge=0, le=3)
    d: str
    explanation: str


class SkillQuestionsOutput(BaseModel):
    questions: list[SkillQuestion]