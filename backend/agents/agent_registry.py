"""
Agent Registry and Adapter Interface.
Provides unified discovery, contract documentation, input validation, and execution
adapters for all current and future multi-agent pipeline participants.
"""

from typing import Dict, Any, Optional, Callable
from schemas.workflow_schema import AgentContractMetadata


class AgentRegistry:
    """
    Central registry for academic mentoring agents.
    Allows dynamic registration of agent adapters without restructuring the orchestrator.
    """
    _agents: Dict[str, AgentContractMetadata] = {}
    _executors: Dict[str, Callable] = {}

    @classmethod
    def register(
        cls,
        metadata: AgentContractMetadata,
        executor: Optional[Callable] = None,
    ):
        cls._agents[metadata.agent_name] = metadata
        if executor:
            cls._executors[metadata.agent_name] = executor

    @classmethod
    def get_metadata(cls, agent_name: str) -> Optional[AgentContractMetadata]:
        return cls._agents.get(agent_name)

    @classmethod
    def is_available(cls, agent_name: str) -> bool:
        meta = cls._agents.get(agent_name)
        return meta.is_available if meta else False

    @classmethod
    def get_all_agents(cls) -> Dict[str, Dict[str, Any]]:
        return {name: meta.model_dump() for name, meta in cls._agents.items()}

    @classmethod
    def get_executor(cls, agent_name: str) -> Optional[Callable]:
        return cls._executors.get(agent_name)


# Initialize standard registry contracts
def init_default_registry():
    # 1. Skill Assessment Agent
    AgentRegistry.register(
        AgentContractMetadata(
            agent_name="Skill Assessment Agent",
            description="Evaluates student technical proficiencies, confidence levels, and learning goals.",
            required_inputs=["student_id", "answers", "quiz_results"],
            output_schema="SkillAssessmentSummary",
            execution_method="internal_service",
            dependencies=[],
            is_available=True,
            status_label="active",
        )
    )

    # 2. Feasibility Analysis Agent
    AgentRegistry.register(
        AgentContractMetadata(
            agent_name="Feasibility Analysis Agent",
            description="Performs dynamic feasibility evaluation on problem statements across technical, skill, timeline, and resource dimensions.",
            required_inputs=[
                "student_id", "project_id", "project_title", "problem_statement",
                "student_skills", "duration_weeks", "team_size"
            ],
            output_schema="FeasibilityReport",
            execution_method="analyze_feasibility",
            dependencies=["Skill Assessment Agent"],
            is_available=True,
            status_label="active",
        )
    )

    # 3. Scope Definition Agent
    AgentRegistry.register(
        AgentContractMetadata(
            agent_name="Scope Definition Agent",
            description="Transforms validated feasibility findings into a strictly bounded academic scope report.",
            required_inputs=[
                "student_id", "project_id", "feasibility_report_id", "project_title",
                "approved_problem_statement", "academic_level", "project_domain",
                "student_skills", "feasibility_score", "feasibility_verdict", "feasibility_recommendations"
            ],
            output_schema="AcademicScopeReport",
            execution_method="generate_academic_scope",
            dependencies=["Feasibility Analysis Agent"],
            is_available=True,
            status_label="active",
        )
    )

    # 4. Tech Stack Recommendation Agent (Active - Connected to Groq + MongoDB)
    from services.tech_stack_service import tech_stack_registry_executor

    AgentRegistry.register(
        AgentContractMetadata(
            agent_name="Tech Stack Recommendation Agent",
            description="Generates structured academic technology stack recommendations grounded in domain, team skills, duration, budget, feasibility, and scope.",
            required_inputs=[
                "project_id", "student_id"
            ],
            output_schema="TechStackRecommendationReport",
            execution_method="recommend_tech_stack",
            dependencies=["Scope Definition Agent"],
            is_available=True,
            status_label="active",
        ),
        executor=tech_stack_registry_executor,
    )

    # 5. Milestone and Timeline Planning Agent (Integrated)
    AgentRegistry.register(
        AgentContractMetadata(
            agent_name="Milestone and Timeline Planning Agent",
            description="Decomposes approved project scope, constraints, and selected technologies into weekly sprints, academic milestones, adaptive schedules, and measurable deliverables.",
            required_inputs=[
                "project_id", "project_title", "feasibility_report_id", "scope_report_id",
                "technology_stack", "duration_weeks", "team_size", "available_resources", "constraints"
            ],
            output_schema="GeneratedProjectPlanSchema",
            execution_method="generate_ai_project_plan",
            dependencies=["Scope Definition Agent"],
            is_available=True,
            status_label="active",
        )
    )

    # 6. Risk Assessment Agent (Active - Milestone 3 Integrated)
    from services.risk_assessment_service import risk_assessment_coordinator_executor

    AgentRegistry.register(
        AgentContractMetadata(
            agent_name="Risk Assessment Agent",
            description="Evaluates technical blockers, delays, security, schedule, and project risks with deterministic L*I scoring, mitigation checklists, monitoring, and Groq analysis.",
            required_inputs=[
                "project_id", "student_id", "blockers", "delayed_tasks", "feasibility_concerns"
            ],
            output_schema="RiskAssessmentReport",
            execution_method="assess_project_risks",
            dependencies=["Progress Tracking Agent"],
            is_available=True,
            status_label="active",
        ),
        executor=risk_assessment_coordinator_executor,
    )

    # 8. Progress Tracking Agent (Active - Milestone 3)
    AgentRegistry.register(
        AgentContractMetadata(
            agent_name="Progress Tracking Agent",
            description="Monitors task/milestone execution, computes deterministic completion, evaluates health, forecasts completion, detects delays/blockers, and proposes approved timeline adjustments.",
            required_inputs=["project_id", "student_id"],
            output_schema="ProgressEvaluationSnapshot",
            execution_method="evaluate_project_progress",
            dependencies=["Milestone and Timeline Planning Agent"],
            is_available=True,
            status_label="active",
        )
    )

    # 9. Conversational Mentor Agent (Active - Milestone 3)
    AgentRegistry.register(
        AgentContractMetadata(
            agent_name="Conversational Mentor Agent",
            description="Context-aware, guardrail-enforced academic mentor using native Groq function calling for check-ins, guidance, task/milestone actions, blockers, and summaries.",
            required_inputs=["project_id", "student_id", "message"],
            output_schema="MentorChatTurnResponse",
            execution_method="process_student_turn",
            dependencies=["Progress Tracking Agent", "Scope Definition Agent"],
            is_available=True,
            status_label="active",
        )
    )

    # 10. Documentation Generation Agent (Active - Milestone 3)
    AgentRegistry.register(
        AgentContractMetadata(
            agent_name="Documentation Generation Agent",
            description="Generates academic Synopsis, Methodology, and Progress Reports backed by Groq, Progress Tracking metrics, Project Risks, version history, and PDF export.",
            required_inputs=["project_id", "student_id", "capability"],
            output_schema="GeneratedDocumentationRecord",
            execution_method="generate_document",
            dependencies=["Feasibility Agent", "Scope Definition Agent", "Progress Tracking Agent"],
            is_available=True,
            status_label="active",
        )
    )


init_default_registry()
