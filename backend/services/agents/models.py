from pydantic import BaseModel, ConfigDict, Field
from typing import Literal


class AgentOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class FeasibilityOutput(AgentOutput):
    feasibility_score: int = Field(ge=0, le=100)
    summary_verdict: str = Field(min_length=1, max_length=200)
    technical_feasibility: str = Field(min_length=1, max_length=600)
    time_feasibility: str = Field(min_length=1, max_length=600)
    resource_feasibility: str = Field(min_length=1, max_length=600)


class ScopeOutput(AgentOutput):
    objective: str
    in_scope: list[str]
    out_of_scope: list[str]


class TechnologyRecommendation(AgentOutput):
    layer: str
    chosen_tech: str
    reasoning: str
    learning_curve: str
    rejected_alternatives: list[str]


class TechStackOutput(AgentOutput):
    recommendations: list[TechnologyRecommendation]


class MilestoneWeek(AgentOutput):
    week_number: int = Field(ge=1)
    phase_name: str
    objectives: list[str]
    deliverables: list[str]
    verification_criteria: list[str]
    estimated_hours: int = Field(ge=1)
    status: Literal["pending", "in_progress", "completed", "adjusted"] = "pending"


class MilestonePlanOutput(AgentOutput):
    weeks: list[MilestoneWeek]


class ProjectRisk(AgentOutput):
    severity: Literal["low", "medium", "high"]
    title: str = Field(min_length=3, max_length=160)
    category: str = Field(min_length=2, max_length=100)
    probability: float = Field(ge=0, le=1)
    early_warning_sign: str = Field(min_length=3, max_length=500)
    mitigation_steps: list[str] = Field(min_length=1, max_length=8)
    fallback_plan: str = Field(min_length=3, max_length=800)


class RiskAssessmentOutput(AgentOutput):
    risks: list[ProjectRisk] = Field(min_length=1, max_length=10)


class MentorCheckinOutput(AgentOutput):
    mentor_reply: str = Field(min_length=1, max_length=2400)
    progress_assessment: Literal["On Track", "At Risk", "Delayed"]
    action_items: list[str] = Field(min_length=1, max_length=10)
    requires_plan_adjustment: bool


class ProjectDocumentOutput(AgentOutput):
    title: str
    summary: str
    full_markdown: str


class SkillQuestion(AgentOutput):
    q: str
    o: list[str] = Field(min_length=4, max_length=4)
    a: int = Field(ge=0, le=3)
    d: str
    explanation: str


class SkillQuestionsOutput(AgentOutput):
    questions: list[SkillQuestion]