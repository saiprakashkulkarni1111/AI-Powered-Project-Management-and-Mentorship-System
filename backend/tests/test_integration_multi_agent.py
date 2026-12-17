"""
AETHERIS Multi-Agent Integration & Orchestrator Test Suite.
Comprehensive unit, integration, and security tests for:
- Feasibility Analysis Agent preservation
- Scope Agent MongoDB Atlas migration
- Academic Scope Definition Agent with concept restriction
- Centralized Orchestrator Agent and deterministic state machine
- Conditional agent routing (feasible, feasible_with_changes, not_feasible, too_vague)
- Atomic concurrency leasing & duplicate execution prevention
- Workflow persistence, resume, retry, and crash recovery
- Downstream invalidation on upstream changes
- Student data isolation and security authorization
"""

import pytest
import mongomock
import uuid
import os
import sys
from datetime import datetime, timezone

# Add backend directory to sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from config import Config
from schemas.feasibility_schema import FeasibilityVerdict
from schemas.scope_schema import AcademicScopeInput, AcademicScopeReport, ProjectModule
from schemas.workflow_schema import (
    WorkflowStateDocument,
    WorkflowStatus,
    WorkflowStage,
    ExecutionStatus,
    StudentActionType,
)
from repositories.feasibility_repository import FeasibilityRepository
from repositories.scope_repository import ScopeRepository
from repositories.workflow_repository import WorkflowRepository
from repositories.project_repository import ProjectRepository
from repositories.user_repository import UserRepository
from agents.academic_scope_agent import AcademicScopeAgent, UNRELATED_DOMAIN_TAXONOMY
from agents.orchestrator_agent import OrchestratorAgent
from agents.agent_registry import AgentRegistry
from services.feasibility_service import FeasibilityService
from services.scope_service import ScopeService
from services.workflow_runner import WorkflowRunner


@pytest.fixture
def mock_db():
    """Provides an isolated mock MongoDB database for integration testing."""
    client = mongomock.MongoClient()
    db = client["academic_mentor_integration"]
    return db


@pytest.fixture
def test_repos(mock_db):
    feas_repo = FeasibilityRepository(db=mock_db)
    scope_repo = ScopeRepository(db=mock_db)
    wf_repo = WorkflowRepository(db=mock_db)
    proj_repo = ProjectRepository(db=mock_db)
    user_repo = UserRepository(db=mock_db)
    return {
        "db": mock_db,
        "feas_repo": feas_repo,
        "scope_repo": scope_repo,
        "wf_repo": wf_repo,
        "proj_repo": proj_repo,
        "user_repo": user_repo,
    }


# =============================================================================
# PART 1: SCOPE AGENT MONGODB ATLAS & ACADEMIC SCOPE TESTS (Tests 8 - 17)
# =============================================================================

class TestScopeAgentMigrationAndGeneration:
    def test_scope_configuration_persistence(self, test_repos):
        """Test 9: Verifies scope reports collection supports CRUD on MongoDB."""
        repo: ScopeRepository = test_repos["scope_repo"]
        doc = {
            "scope_report_id": "scope_test_01",
            "student_id": "student_101",
            "project_id": "proj_phishing_01",
            "feasibility_report_id": "feas_rep_01",
            "scope_version": 1,
            "scope_status": "completed",
            "generated_scope": {
                "project_overview": "AI phishing detection system",
                "objectives": ["Classify URLs with 95% accuracy"],
                "required_concepts": ["Feature extraction", "Binary classification"],
            },
        }
        res_id = repo.insert_report(doc)
        assert res_id == "scope_test_01"

        retrieved = repo.get_report_by_id("scope_test_01")
        assert retrieved is not None
        assert retrieved["student_id"] == "student_101"
        assert retrieved["generated_scope"]["required_concepts"] == ["Feature extraction", "Binary classification"]

    def test_scope_version_increment(self, test_repos):
        """Test 16: Tests versioning and history tracking for scope reports."""
        repo: ScopeRepository = test_repos["scope_repo"]
        p_id = "proj_phishing_01"

        v1 = repo.get_next_scope_version(p_id)
        assert v1 == 1

        repo.insert_report({
            "scope_report_id": "scope_v1",
            "student_id": "s1",
            "project_id": p_id,
            "feasibility_report_id": "feas_1",
            "scope_version": 1,
            "scope_status": "completed",
            "generated_scope": {"overview": "v1"},
        })

        v2 = repo.get_next_scope_version(p_id)
        assert v2 == 2

        history = repo.get_history_by_project(p_id)
        assert len(history) == 1

    def test_academic_scope_input_validation(self):
        """Test 13: Verifies strict input validation mapped from Feasibility output."""
        valid_input = AcademicScopeInput(
            student_id="student_101",
            project_id="proj_phishing_01",
            feasibility_report_id="feas_001",
            project_title="AI-Based Phishing Website Detection",
            original_problem_statement="Detect phishing URLs using ML",
            approved_problem_statement="URL feature extraction and ML binary classification",
            academic_level="Undergraduate",
            project_domain="Cybersecurity & AI",
            student_skills=["Python", "Scikit-Learn"],
            feasibility_score=8.5,
            feasibility_verdict="feasible",
            feasibility_recommendations=["Use Kaggle phishing dataset"],
            identified_risks=["Imbalanced dataset"],
            duration_weeks=12,
            team_size=1,
            available_resources=["Google Colab GPU"],
            constraints=["Semester deadline"],
        )
        assert valid_input.student_id == "student_101"
        assert valid_input.duration_weeks == 12

    def test_concept_restriction_and_scope_enforcement(self):
        """Test 14: Verifies that unrelated topics (e.g. blockchain, robotics) are screened out."""
        agent = AcademicScopeAgent(model_name="test-model")
        scope_input = AcademicScopeInput(
            student_id="student_101",
            project_id="proj_phishing_01",
            feasibility_report_id="feas_001",
            project_title="AI-Based Phishing Website Detection",
            original_problem_statement="Detect phishing websites with ML",
            approved_problem_statement="Build URL feature extraction and binary classifier",
            project_domain="Cybersecurity & Machine Learning",
            student_skills=["Python"],
            feasibility_score=8.5,
            feasibility_verdict="feasible",
        )

        mock_generated_report = AcademicScopeReport(
            project_overview="AI-driven phishing website classification system.",
            project_objectives=["Classify suspicious URLs"],
            required_concepts=[
                "Lexical URL Feature Extraction",
                "Binary Classification Algorithms",
                "Smart Contract Deployment on Ethereum",  # Unrelated domain!
                "Drone Flight Kinematics and ROS",       # Unrelated domain!
            ],
            core_modules=[
                ProjectModule(
                    module_name="Feature Extractor",
                    description="Extracts URL characteristics",
                    key_features=["Length", "Entropy"],
                    estimated_effort_weeks=3,
                )
            ],
            functional_requirements=["Parse incoming URL"],
            non_functional_requirements=["Latency under 200ms"],
            in_scope_features=["URL classifier"],
            out_of_scope_features=["Browser plugin"],
            expected_deliverables=["Model artifact", "Documentation"],
            success_criteria=["Accuracy > 92%"],
        )

        bounded = agent.enforce_concept_boundaries(mock_generated_report, scope_input)

        # Verified: Blockchain and Robotics concepts removed!
        assert "Lexical URL Feature Extraction" in bounded.required_concepts
        assert "Binary Classification Algorithms" in bounded.required_concepts
        assert "Smart Contract Deployment on Ethereum" not in bounded.required_concepts
        assert "Drone Flight Kinematics and ROS" not in bounded.required_concepts
        assert len(bounded.unrelated_topics_excluded) >= 2


# =============================================================================
# PART 2: ORCHESTRATOR & CONDITIONAL ROUTING TESTS (Tests 18 - 33)
# =============================================================================

class MockFeasibilityService:
    def __init__(self, verdict: str = "feasible", score: float = 8.5):
        self.verdict = verdict
        self.score = score
        self.repository = None

    def analyze_and_store(self, raw_input_dict, current_user_id=None):
        return {
            "report_id": f"feas_{uuid.uuid4().hex[:8]}",
            "report": {
                "verdict": self.verdict,
                "feasibility_score": self.score if self.verdict != "too_vague" else None,
                "refined_problem_statement": f"Refined: {raw_input_dict.get('problem_statement')}",
                "strengths": ["Clear objectives", "Feasible timeline"],
                "concerns": ["Dataset size"] if self.verdict != "feasible" else [],
                "suggested_changes": ["Use Kaggle dataset"] if self.verdict == "feasible_with_changes" else [],
                "clarifyingQuestions": ["Which dataset will be utilized?"] if self.verdict == "too_vague" else [],
                "clarifying_questions": ["Which dataset will be utilized?"] if self.verdict == "too_vague" else [],
                "report_version": 1,
            },
        }


class MockScopeService:
    def generate_and_store(self, raw_input_dict, current_user_id=None):
        return {
            "scope_report_id": f"scope_{uuid.uuid4().hex[:8]}",
            "scope_version": 1,
            "report": {
                "project_overview": "Academic scope for project",
                "project_objectives": ["Objective 1"],
                "required_concepts": ["Concept 1", "Concept 2"],
                "core_modules": [{"module_name": "Core Engine", "description": "Processing", "key_features": ["F1"]}],
                "functional_requirements": ["FR1"],
                "non_functional_requirements": ["NFR1"],
                "in_scope_features": ["Feature 1"],
                "out_of_scope_features": ["Feature Out"],
                "expected_deliverables": ["Source Code", "Report"],
                "success_criteria": ["Accuracy 95%"],
            },
            "metadata": {"created_at": datetime.now(timezone.utc).isoformat()},
        }


class TestOrchestratorStateAndRouting:
    def test_workflow_creation(self, test_repos):
        """Test 18: Verifies workflow creation and initial state."""
        wf_repo = test_repos["wf_repo"]
        orch = OrchestratorAgent(workflow_repo=wf_repo, project_repo=test_repos["proj_repo"], user_repo=test_repos["user_repo"])
        wf = orch.start_or_resume_workflow("student_1", "proj_1", {"project_title": "Test Proj"})

        assert wf["workflow_id"].startswith("wf_")
        assert wf["student_id"] == "student_1"
        assert wf["workflow_status"] == WorkflowStatus.RUNNING.value
        assert wf["current_stage"] == WorkflowStage.FEASIBILITY.value

    def test_feasible_verdict_automatic_routing(self, test_repos):
        """Test 20 & 25 & 26: Verdict 'feasible' routes directly to Scope Agent and completes."""
        wf_repo = test_repos["wf_repo"]
        feas_svc = MockFeasibilityService(verdict="feasible", score=9.0)
        scope_svc = MockScopeService()
        feas_svc.repository = test_repos["feas_repo"]

        orch = OrchestratorAgent(
            workflow_repo=wf_repo,
            feasibility_service=feas_svc,
            scope_service=scope_svc,
            project_repo=test_repos["proj_repo"],
            user_repo=test_repos["user_repo"],
        )

        wf = orch.start_or_resume_workflow("student_1", "proj_1")
        wf_id = wf["workflow_id"]

        final_wf = orch.execute_stage(wf_id)

        # Both stages completed!
        assert "feasibility_analysis" in final_wf["completed_stages"]
        assert "scope_definition" in final_wf["completed_stages"]
        assert final_wf["scope_report_id"] is not None
        assert final_wf["workflow_status"] == WorkflowStatus.COMPLETED.value
        assert final_wf["pending_student_action"] == StudentActionType.NONE.value

    def test_feasible_with_changes_routing_and_confirmation(self, test_repos):
        """Test 21 & 24: Verdict 'feasible_with_changes' pauses for student approval, then proceeds."""
        wf_repo = test_repos["wf_repo"]
        feas_svc = MockFeasibilityService(verdict="feasible_with_changes", score=6.5)
        scope_svc = MockScopeService()
        feas_svc.repository = test_repos["feas_repo"]

        orch = OrchestratorAgent(
            workflow_repo=wf_repo,
            feasibility_service=feas_svc,
            scope_service=scope_svc,
            project_repo=test_repos["proj_repo"],
            user_repo=test_repos["user_repo"],
        )

        wf = orch.start_or_resume_workflow("student_1", "proj_2")
        wf_id = wf["workflow_id"]

        paused_wf = orch.execute_stage(wf_id)

        # Stage 1 complete, but pipeline paused for confirmation
        assert "feasibility_analysis" in paused_wf["completed_stages"]
        assert "scope_definition" not in paused_wf["completed_stages"]
        assert paused_wf["workflow_status"] == WorkflowStatus.AWAITING_CONFIRMATION.value
        assert paused_wf["pending_student_action"] == StudentActionType.CONFIRMATION_REQUIRED.value

        # Student confirms recommendations:
        resumed_wf = orch.confirm_recommendations(wf_id, student_id="student_1", action="approve")

        assert "scope_definition" in resumed_wf["completed_stages"]
        assert resumed_wf["workflow_status"] == WorkflowStatus.COMPLETED.value
        assert resumed_wf["scope_report_id"] is not None

    def test_too_vague_routing_and_clarification_submission(self, test_repos):
        """Test 22 & 23: Verdict 'too_vague' pauses for clarifying answers, then re-analyzes."""
        wf_repo = test_repos["wf_repo"]
        feas_svc = MockFeasibilityService(verdict="too_vague", score=3.0)
        feas_svc.repository = test_repos["feas_repo"]
        scope_svc = MockScopeService()

        orch = OrchestratorAgent(
            workflow_repo=wf_repo,
            feasibility_service=feas_svc,
            scope_service=scope_svc,
            project_repo=test_repos["proj_repo"],
            user_repo=test_repos["user_repo"],
        )

        wf = orch.start_or_resume_workflow("student_1", "proj_3")
        wf_id = wf["workflow_id"]

        paused_wf = orch.execute_stage(wf_id)
        assert paused_wf["workflow_status"] == WorkflowStatus.AWAITING_CLARIFICATION.value
        assert paused_wf["pending_student_action"] == StudentActionType.CLARIFICATION_REQUIRED.value

        # Now student submits answers and feasibility succeeds
        feas_svc.verdict = "feasible"
        feas_svc.score = 8.8

        updated_wf = orch.submit_clarifications(
            wf_id, student_id="student_1", answers={"Which dataset will be utilized?": "PhishTank 2026"}
        )

        assert "scope_definition" in updated_wf["completed_stages"]
        assert updated_wf["workflow_status"] == WorkflowStatus.COMPLETED.value

    def test_not_feasible_routing_halts_downstream(self, test_repos):
        """Test 22: Verdict 'not_feasible' pauses workflow and blocks downstream Scope Agent."""
        wf_repo = test_repos["wf_repo"]
        feas_svc = MockFeasibilityService(verdict="not_feasible", score=2.5)
        feas_svc.repository = test_repos["feas_repo"]
        scope_svc = MockScopeService()

        orch = OrchestratorAgent(
            workflow_repo=wf_repo,
            feasibility_service=feas_svc,
            scope_service=scope_svc,
            project_repo=test_repos["proj_repo"],
            user_repo=test_repos["user_repo"],
        )

        wf = orch.start_or_resume_workflow("student_1", "proj_4")
        wf_id = wf["workflow_id"]

        halted_wf = orch.execute_stage(wf_id)

        assert halted_wf["workflow_status"] == WorkflowStatus.PAUSED_NOT_FEASIBLE.value
        assert "scope_definition" not in halted_wf["completed_stages"]
        assert halted_wf.get("scope_report_id") is None

    def test_duplicate_execution_prevention_via_atomic_lease(self, test_repos):
        """Test 30: Ensures two workers cannot execute the same workflow simultaneously."""
        repo: WorkflowRepository = test_repos["wf_repo"]
        wf_id = "wf_concurrent_test"
        repo.create_workflow({
            "workflow_id": wf_id,
            "student_id": "s1",
            "project_id": "p1",
            "workflow_status": "pending",
        })

        # Worker 1 acquires lease
        lease1 = repo.acquire_lease(wf_id, lease_duration_seconds=300)
        assert lease1 is not None

        # Worker 2 attempts to acquire lease while held
        lease2 = repo.acquire_lease(wf_id, lease_duration_seconds=300)
        assert lease2 is None  # Blocked!

        # Worker 1 releases lease
        repo.release_lease(wf_id, lease1)

        # Worker 2 can now acquire lease
        lease3 = repo.acquire_lease(wf_id, lease_duration_seconds=300)
        assert lease3 is not None
        repo.release_lease(wf_id, lease3)

    def test_backend_restart_crash_recovery(self, test_repos):
        """Test 32: Verifies expired leases are automatically recovered on backend startup."""
        repo: WorkflowRepository = test_repos["wf_repo"]
        wf_id = "wf_crashed"
        repo.create_workflow({
            "workflow_id": wf_id,
            "student_id": "s1",
            "project_id": "p1",
            "workflow_status": "running",
            "lease_token": "token_dead_worker",
            "lease_expires_at": "2020-01-01T00:00:00Z",  # Expired lease
        })

        recovered_count = repo.recover_expired_leases()
        assert recovered_count >= 1

        recovered_wf = repo.get_workflow(wf_id)
        assert recovered_wf["workflow_status"] == "pending"
        assert recovered_wf["lease_token"] is None

    def test_downstream_invalidation_after_upstream_changes(self, test_repos):
        """Test 33: Stale downstream reports are marked as stale when inputs change."""
        scope_repo: ScopeRepository = test_repos["scope_repo"]
        scope_repo.insert_report({
            "scope_report_id": "scope_stale_test",
            "student_id": "s1",
            "project_id": "proj_change",
            "feasibility_report_id": "feas_old",
            "scope_version": 1,
            "scope_status": "completed",
            "generated_scope": {"overview": "Initial"},
        })

        modified = scope_repo.mark_reports_stale("proj_change", student_id="s1")
        assert modified == 1

        doc = scope_repo.get_report_by_id("scope_stale_test")
        assert doc["scope_status"] == "stale"

    def test_missing_and_future_agent_handling(self):
        """Test 31: Verifies registry marks Tech Stack & Milestone active, removes redundant Roadmap Agent, and rejects unknown agents."""
        tech_meta = AgentRegistry.get_metadata("Tech Stack Recommendation Agent")
        assert tech_meta is not None
        assert tech_meta.is_available is True
        assert tech_meta.status_label == "active"

        ms_meta = AgentRegistry.get_metadata("Milestone and Timeline Planning Agent")
        assert ms_meta is not None
        assert ms_meta.is_available is True
        assert ms_meta.status_label == "active"

        assert AgentRegistry.get_metadata("Roadmap Agent") is None
        assert AgentRegistry.get_metadata("Nonexistent Future Agent") is None
        assert AgentRegistry.is_available("Nonexistent Future Agent") is False


# =============================================================================
# PART 3: SECURITY & DATA ISOLATION TESTS (Tests 34 - 38)
# =============================================================================

class TestMultiAgentSecurityAndIsolation:
    def test_cross_student_report_isolation(self, test_repos):
        """Test 35: A student cannot access or retrieve another student's scope reports."""
        scope_repo: ScopeRepository = test_repos["scope_repo"]
        scope_repo.insert_report({
            "scope_report_id": "scope_private_1",
            "student_id": "student_alice",
            "project_id": "proj_alice",
            "feasibility_report_id": "feas_1",
            "scope_version": 1,
            "scope_status": "completed",
            "generated_scope": {"overview": "Alice's proprietary research"},
        })

        svc = ScopeService(repository=scope_repo)

        # Alice accesses her report: Allowed
        alice_view = svc.get_report_by_id("scope_private_1", current_user_id="student_alice")
        assert alice_view is not None

        # Bob attempts to access Alice's report: Denied
        bob_view = svc.get_report_by_id("scope_private_1", current_user_id="student_bob")
        assert bob_view is None

    def test_cross_student_workflow_confirmation_prevention(self, test_repos):
        """Test 36: A student cannot modify or confirm another student's workflow."""
        wf_repo: WorkflowRepository = test_repos["wf_repo"]
        wf_repo.create_workflow({
            "workflow_id": "wf_alice_01",
            "student_id": "student_alice",
            "project_id": "proj_alice",
            "workflow_status": "awaiting_confirmation",
            "current_stage": "scope_definition",
        })

        orch = OrchestratorAgent(workflow_repo=wf_repo, project_repo=test_repos["proj_repo"], user_repo=test_repos["user_repo"])

        # Bob attempts to approve Alice's workflow: Exception
        with pytest.raises(PermissionError):
            orch.confirm_recommendations("wf_alice_01", student_id="student_bob", action="approve")

    def test_integration_database_isolation(self, mock_db):
        """Test 38: Confirms that test records are isolated in academic_mentor_integration."""
        assert mock_db.name == "academic_mentor_integration"
        assert mock_db.name != "academic_mentor"
