"""
Pydantic Schemas for Multi-Agent Orchestrator and Workflow State Machine.
Defines strict models for workflow state persistence, agent registry,
execution audit tracking, and student action requests.
"""

from enum import Enum
from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field
from datetime import datetime, timezone


class WorkflowStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    AWAITING_CLARIFICATION = "awaiting_clarification"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    PAUSED_NOT_FEASIBLE = "paused_not_feasible"
    COMPLETED = "completed"
    FAILED = "failed"


class WorkflowStage(str, Enum):
    FEASIBILITY = "feasibility_analysis"
    FEASIBILITY_VERDICT_CHECK = "feasibility_verdict_check"
    SCOPE = "scope_definition"
    TECH_STACK = "tech_stack_recommendation"
    MILESTONES = "milestone_timeline_planning"
    ROADMAP = "roadmap_generation"


class ExecutionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class StudentActionType(str, Enum):
    NONE = "none"
    CLARIFICATION_REQUIRED = "clarification_required"
    CONFIRMATION_REQUIRED = "confirmation_required"


class WorkflowStateDocument(BaseModel):
    """MongoDB storage schema for agent_workflows collection."""
    workflow_id: str
    student_id: str
    project_id: str
    workflow_version: int = 1
    workflow_status: WorkflowStatus = WorkflowStatus.PENDING
    current_stage: str = WorkflowStage.FEASIBILITY.value
    completed_stages: List[str] = Field(default_factory=list)
    pending_stages: List[str] = Field(default_factory=lambda: [
        WorkflowStage.FEASIBILITY.value,
        WorkflowStage.SCOPE.value,
        WorkflowStage.TECH_STACK.value,
        WorkflowStage.MILESTONES.value,
        WorkflowStage.ROADMAP.value,
    ])
    failed_stages: List[str] = Field(default_factory=list)
    unavailable_stages: List[str] = Field(default_factory=lambda: [WorkflowStage.TECH_STACK.value])
    tech_stack_status: str = "frontend_preview_only"
    pending_student_action: StudentActionType = StudentActionType.NONE
    clarification_questions: List[str] = Field(default_factory=list)
    clarification_answers: Dict[str, str] = Field(default_factory=dict)
    feasibility_report_id: Optional[str] = None
    scope_report_id: Optional[str] = None
    milestone_proposal_id: Optional[str] = None
    feasibility_summary: Optional[Dict[str, Any]] = None
    scope_summary: Optional[Dict[str, Any]] = None
    milestone_summary: Optional[Dict[str, Any]] = None
    milestone_handoff: Optional[Dict[str, Any]] = None
    input_hash: Optional[str] = None
    lease_token: Optional[str] = None
    lease_expires_at: Optional[str] = None
    error_details: Optional[str] = None
    retry_count: int = 0
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed_at: Optional[str] = None


class AgentExecutionRecord(BaseModel):
    """MongoDB storage schema for agent_executions collection."""
    execution_id: str
    workflow_id: str
    student_id: str
    project_id: str
    agent_name: str
    execution_status: ExecutionStatus = ExecutionStatus.PENDING
    input_version: int = 1
    input_report_references: Dict[str, Any] = Field(default_factory=dict)
    output_report_reference: Optional[str] = None
    started_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed_at: Optional[str] = None
    duration_ms: Optional[float] = None
    retry_count: int = 0
    sanitized_error_details: Optional[str] = None


class AgentContractMetadata(BaseModel):
    """Metadata specification for agents in the Orchestrator Registry."""
    agent_name: str
    description: str
    required_inputs: List[str]
    output_schema: str
    execution_method: str
    dependencies: List[str]
    is_available: bool
    status_label: str  # 'active' | 'awaiting_integration' | 'deprecated'
