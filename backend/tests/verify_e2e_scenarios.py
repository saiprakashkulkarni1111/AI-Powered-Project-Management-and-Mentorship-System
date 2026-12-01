"""
End-to-End Multi-Domain Pipeline Verification Script for AETHERIS.
Tests 4 realistic project domains:
1. AI-Based Phishing Website Detection (Feasible -> Auto Scope)
2. Smart Attendance System Using Face Recognition (Feasible with Changes -> Student Confirm -> Scope)
3. Automated Resume Screening Tool (Feasible with Changes -> Student Confirm -> Scope)
4. Online Healthcare Consultation and Medicine Delivery Platform (Too Vague -> Clarification Required -> Scope)
"""

import os
import sys
import uuid
import mongomock
from datetime import datetime, timezone

backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from config import Config
from schemas.workflow_schema import (
    WorkflowStatus,
    WorkflowStage,
    StudentActionType,
)
from repositories.feasibility_repository import FeasibilityRepository
from repositories.scope_repository import ScopeRepository
from repositories.workflow_repository import WorkflowRepository
from repositories.project_repository import ProjectRepository
from repositories.user_repository import UserRepository
from agents.academic_scope_agent import AcademicScopeAgent
from agents.orchestrator_agent import OrchestratorAgent


class E2EFeasibilityService:
    """Mock service simulating the Feasibility Agent for specific domain responses."""
    def __init__(self, repository, verdict, score, recommendations=None, questions=None):
        self.repository = repository
        self.verdict = verdict
        self.score = score
        self.recommendations = recommendations or []
        self.questions = questions or []

    def analyze_and_store(self, raw_input_dict, current_user_id=None):
        report_id = f"feas_{uuid.uuid4().hex[:8]}"
        doc = {
            "report_id": report_id,
            "student_id": current_user_id or raw_input_dict.get("student_id"),
            "project_id": raw_input_dict.get("project_id"),
            "report": {
                "verdict": self.verdict,
                "feasibility_score": self.score if self.verdict != "too_vague" else None,
                "refined_problem_statement": f"Refined: {raw_input_dict.get('problem_statement')}",
                "strengths": ["Well-defined domain", "Clear baseline objectives"],
                "concerns": ["High complexity if unbounded"] if self.verdict != "feasible" else [],
                "suggested_changes": self.recommendations,
                "clarifying_questions": self.questions,
                "report_version": 1,
            },
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.repository.insert_report(doc)
        return doc


class E2EScopeService:
    """Mock service simulating the Academic Scope Agent with concept boundary validation."""
    def __init__(self, repository):
        self.repository = repository
        self.scope_agent = AcademicScopeAgent(model_name="test-model")

    def generate_and_store(self, raw_input_dict, current_user_id=None):
        project_title = raw_input_dict.get("project_title", "Project")
        domain = raw_input_dict.get("project_domain", "Computer Science")

        # Define project-specific concepts + attempt an extraneous concept to test anti-creep filtering
        raw_concepts = [
            f"Core {domain} principles",
            f"Data processing and model pipelines for {project_title}",
            "Evaluation metrics and validation protocols",
            "Smart Contract Distributed Ledger Architecture",  # Extraneous concept
        ]

        from schemas.scope_schema import AcademicScopeInput, AcademicScopeReport, ProjectModule
        scope_input = AcademicScopeInput(**raw_input_dict)
        raw_report = AcademicScopeReport(
            project_overview=f"Academic scope document for {project_title}.",
            project_objectives=[f"Implement core modules for {project_title}", "Evaluate system accuracy"],
            required_concepts=raw_concepts,
            core_modules=[
                ProjectModule(
                    module_name="Ingestion & Preprocessing",
                    description=f"Handles input data for {project_title}",
                    key_features=["Data parsing", "Feature normalization"],
                    estimated_effort_weeks=3,
                ),
                ProjectModule(
                    module_name="Inference & Logic Engine",
                    description=f"Applies models or logic rules for {project_title}",
                    key_features=["Prediction", "Scoring"],
                    estimated_effort_weeks=4,
                ),
                ProjectModule(
                    module_name="User Dashboard & Reporting",
                    description="User interface for interaction",
                    key_features=["Visual reporting", "Audit export"],
                    estimated_effort_weeks=2,
                ),
            ],
            functional_requirements=["Ingest user input", "Process and return result"],
            non_functional_requirements=["Response latency < 1.5s", "Modular code architecture"],
            in_scope_features=["Core processing engine", "Interactive web UI", "Local persistence"],
            out_of_scope_features=["Cloud Kubernetes auto-scaling", "Mobile app native compilation"],
            expected_deliverables=["Source code repository", "Technical report", "Demonstration video"],
            success_criteria=["Functional completeness >= 90%"],
        )

        # Apply concept restriction filtering
        bounded_report = self.scope_agent.enforce_concept_boundaries(raw_report, scope_input)

        report_id = f"scope_{uuid.uuid4().hex[:8]}"
        doc = {
            "scope_report_id": report_id,
            "student_id": current_user_id or raw_input_dict.get("student_id"),
            "project_id": raw_input_dict.get("project_id"),
            "feasibility_report_id": raw_input_dict.get("feasibility_report_id"),
            "scope_version": 1,
            "report": bounded_report.model_dump(),
            "metadata": {"created_at": datetime.now(timezone.utc).isoformat()},
        }
        self.repository.insert_report(doc)
        return doc


def run_e2e_verification():
    print("=" * 80)
    print("AETHERIS MULTI-AGENT E2E VERIFICATION: 4 DOMAIN SCENARIOS")
    print("=" * 80)

    # Initialize in-memory MongoDB mock
    mock_client = mongomock.MongoClient()
    mock_db = mock_client[Config.MONGODB_DATABASE]

    # Initialize Repositories
    user_repo = UserRepository(db=mock_db)
    project_repo = ProjectRepository(db=mock_db)
    feasibility_repo = FeasibilityRepository(db=mock_db)
    scope_repo = ScopeRepository(db=mock_db)
    workflow_repo = WorkflowRepository(db=mock_db)

    # =========================================================================
    # SCENARIO 1: AI-Based Phishing Website Detection (Feasible)
    # =========================================================================
    print("\n--- SCENARIO 1: AI-Based Phishing Website Detection (Feasible) ---")
    student_1 = "student_cyber_01"
    proj_1 = "proj_phishing_101"

    project_repo.upsert_project(
        {
            "project_id": proj_1,
            "student_id": student_1,
            "title": "AI-Based Phishing Website Detection",
            "problem_statement": "Detect malicious phishing websites using URL lexical features and Random Forest.",
            "skills": ["Python", "Scikit-Learn", "FastAPI"],
            "domain": "Cybersecurity & Machine Learning",
            "academic_level": "Undergraduate",
            "duration_weeks": 12,
            "team_size": 2,
        },
        student_id=student_1,
    )

    feas_svc_1 = E2EFeasibilityService(
        repository=feasibility_repo,
        verdict="feasible",
        score=8.6,
        recommendations=["Utilize PhishTank dataset", "Implement lexical feature extractor"],
    )
    scope_svc_1 = E2EScopeService(repository=scope_repo)

    orch_1 = OrchestratorAgent(
        workflow_repo=workflow_repo,
        feasibility_service=feas_svc_1,
        scope_service=scope_svc_1,
        project_repo=project_repo,
        user_repo=user_repo,
    )

    # 1. Start workflow
    wf1_init = orch_1.start_or_resume_workflow(student_1, proj_1)
    wf1_id = wf1_init["workflow_id"]
    print(f"[Init] Workflow ID: {wf1_id}, Status: {wf1_init['workflow_status']}")

    # 2. Execute pipeline
    wf1_final = orch_1.execute_stage(wf1_id)
    print(f"[Execution] Status: {wf1_final['workflow_status']}")
    print(f"[Execution] Completed Stages: {wf1_final['completed_stages']}")
    print(f"[Execution] Feasibility Report: {wf1_final.get('feasibility_report_id')}")
    print(f"[Execution] Scope Report: {wf1_final.get('scope_report_id')}")

    assert wf1_final["workflow_status"] == WorkflowStatus.COMPLETED.value
    assert "feasibility_analysis" in wf1_final["completed_stages"]
    assert "scope_definition" in wf1_final["completed_stages"]
    assert wf1_final.get("scope_report_id") is not None

    # Verify Scope Report & Anti-Scope-Creep filtering
    stored_scope_1 = scope_repo.get_report_by_id(wf1_final["scope_report_id"])
    assert stored_scope_1 is not None
    concepts_1 = stored_scope_1["report"]["required_concepts"]
    print(f"[Scope Report] Concepts: {concepts_1}")
    print(f"[Scope Report] Excluded Unrelated: {stored_scope_1['report']['unrelated_topics_excluded']}")
    assert "Smart Contract Distributed Ledger Architecture" not in concepts_1
    print(">>> SCENARIO 1 PASSED: Pipeline automatically progressed from Feasibility to Scope Definition.")

    # =========================================================================
    # SCENARIO 2: Smart Attendance System Using Face Recognition (Feasible with Changes)
    # =========================================================================
    print("\n--- SCENARIO 2: Smart Attendance System (Feasible with Changes) ---")
    student_2 = "student_cv_02"
    proj_2 = "proj_attendance_202"

    project_repo.upsert_project(
        {
            "project_id": proj_2,
            "student_id": student_2,
            "title": "Smart Attendance System Using Face Recognition",
            "problem_statement": "Real-time automated classroom attendance using deep neural networks and IP camera streams.",
            "skills": ["Python", "OpenCV"],
            "domain": "Computer Vision",
            "academic_level": "Undergraduate",
            "duration_weeks": 10,
            "team_size": 3,
        },
        student_id=student_2,
    )

    feas_svc_2 = E2EFeasibilityService(
        repository=feasibility_repo,
        verdict="feasible_with_changes",
        score=6.4,
        recommendations=["Use pre-trained dlib/face_recognition embeddings instead of training deep CNN from scratch."],
    )
    scope_svc_2 = E2EScopeService(repository=scope_repo)

    orch_2 = OrchestratorAgent(
        workflow_repo=workflow_repo,
        feasibility_service=feas_svc_2,
        scope_service=scope_svc_2,
        project_repo=project_repo,
        user_repo=user_repo,
    )

    wf2_init = orch_2.start_or_resume_workflow(student_2, proj_2)
    wf2_id = wf2_init["workflow_id"]

    # Execute Stage 1
    wf2_paused = orch_2.execute_stage(wf2_id)
    print(f"[Stage 1 Result] Status: {wf2_paused['workflow_status']}")
    print(f"[Stage 1 Result] Pending Action: {wf2_paused['pending_student_action']}")
    print(f"[Stage 1 Result] Completed Stages: {wf2_paused['completed_stages']}")

    assert wf2_paused["workflow_status"] == WorkflowStatus.AWAITING_CONFIRMATION.value
    assert wf2_paused["pending_student_action"] == StudentActionType.CONFIRMATION_REQUIRED.value
    assert "scope_definition" not in wf2_paused["completed_stages"]
    assert wf2_paused.get("scope_report_id") is None
    print("[Pipeline Gate] Verified: Scope Agent execution correctly HALTED awaiting student approval.")

    # Student confirms recommendations
    wf2_resumed = orch_2.confirm_recommendations(
        workflow_id=wf2_id,
        student_id=student_2,
        action="approve",
        revised_statement="Attendance system using pre-trained dlib embeddings."
    )
    print(f"[After Confirmation] Status: {wf2_resumed['workflow_status']}")
    print(f"[After Confirmation] Scope Report: {wf2_resumed.get('scope_report_id')}")
    assert wf2_resumed["workflow_status"] == WorkflowStatus.COMPLETED.value
    assert "scope_definition" in wf2_resumed["completed_stages"]
    assert wf2_resumed.get("scope_report_id") is not None
    print(">>> SCENARIO 2 PASSED: Successfully held execution gate, received student confirmation, and completed Scope.")

    # =========================================================================
    # SCENARIO 3: Automated Resume Screening Tool (Feasible with Changes / Resource Constraints)
    # =========================================================================
    print("\n--- SCENARIO 3: Automated Resume Screening Tool (Feasible with Changes) ---")
    student_3 = "student_nlp_03"
    proj_3 = "proj_resume_303"

    project_repo.upsert_project(
        {
            "project_id": proj_3,
            "student_id": student_3,
            "title": "Automated Resume Screening Tool",
            "problem_statement": "NLP resume screening using fine-tuned LLaMA-3 70B parameter model.",
            "skills": ["Python", "NLP"],
            "domain": "Natural Language Processing",
            "academic_level": "Undergraduate",
            "duration_weeks": 8,
            "team_size": 1,
        },
        student_id=student_3,
    )

    feas_svc_3 = E2EFeasibilityService(
        repository=feasibility_repo,
        verdict="feasible_with_changes",
        score=5.8,
        recommendations=["Replace 70B LLM fine-tuning with Sentence-Transformers semantic similarity."],
    )
    scope_svc_3 = E2EScopeService(repository=scope_repo)

    orch_3 = OrchestratorAgent(
        workflow_repo=workflow_repo,
        feasibility_service=feas_svc_3,
        scope_service=scope_svc_3,
        project_repo=project_repo,
        user_repo=user_repo,
    )

    wf3_init = orch_3.start_or_resume_workflow(student_3, proj_3)
    wf3_id = wf3_init["workflow_id"]

    wf3_paused = orch_3.execute_stage(wf3_id)
    assert wf3_paused["workflow_status"] == WorkflowStatus.AWAITING_CONFIRMATION.value

    # Student confirms change
    wf3_resumed = orch_3.confirm_recommendations(
        workflow_id=wf3_id,
        student_id=student_3,
        action="approve",
        revised_statement="Resume screening using Sentence-Transformers and TF-IDF."
    )
    assert wf3_resumed["workflow_status"] == WorkflowStatus.COMPLETED.value
    assert wf3_resumed.get("scope_report_id") is not None
    print(">>> SCENARIO 3 PASSED: High-compute project successfully refactored and scoped to realistic limits.")

    # =========================================================================
    # SCENARIO 4: Online Healthcare Consultation Platform (Too Vague / Broad)
    # =========================================================================
    print("\n--- SCENARIO 4: Online Healthcare Consultation Platform (Too Vague) ---")
    student_4 = "student_health_04"
    proj_4 = "proj_telehealth_404"

    project_repo.upsert_project(
        {
            "project_id": proj_4,
            "student_id": student_4,
            "title": "Comprehensive AI Healthcare Ecosystem",
            "problem_statement": "Build an AI app that does hospital telemedicine, automated disease diagnosis, and pharmacy logistics.",
            "skills": ["Web Dev"],
            "domain": "Healthcare",
            "academic_level": "Undergraduate",
            "duration_weeks": 12,
            "team_size": 2,
        },
        student_id=student_4,
    )

    feas_svc_4 = E2EFeasibilityService(
        repository=feasibility_repo,
        verdict="too_vague",
        score=2.8,
        questions=[
            "Will the system focus on appointment booking or preliminary triage questionnaires?",
            "What specific user roles will interact with the system?",
        ],
    )
    scope_svc_4 = E2EScopeService(repository=scope_repo)

    orch_4 = OrchestratorAgent(
        workflow_repo=workflow_repo,
        feasibility_service=feas_svc_4,
        scope_service=scope_svc_4,
        project_repo=project_repo,
        user_repo=user_repo,
    )

    wf4_init = orch_4.start_or_resume_workflow(student_4, proj_4)
    wf4_id = wf4_init["workflow_id"]

    # Execute Stage 1
    wf4_paused = orch_4.execute_stage(wf4_id)
    print(f"[Stage 1 Result] Status: {wf4_paused['workflow_status']}")
    print(f"[Stage 1 Result] Pending Action: {wf4_paused['pending_student_action']}")
    print(f"[Stage 1 Result] Clarification Questions: {wf4_paused.get('pending_clarifications')}")

    assert wf4_paused["workflow_status"] == WorkflowStatus.AWAITING_CLARIFICATION.value
    assert wf4_paused["pending_student_action"] == StudentActionType.CLARIFICATION_REQUIRED.value
    assert wf4_paused.get("scope_report_id") is None
    print("[Pipeline Gate] Verified: Scope Agent execution BLOCKED on too_vague problem statement.")

    # Student submits answers and clarifies scope
    answers = {
        "Will the system focus on appointment booking or preliminary triage questionnaires?": "Doctor appointment scheduling with a simple pre-visit symptom checklist.",
        "What specific user roles will interact with the system?": "Patient and Doctor roles only.",
    }

    # Now update feasibility mock for reanalysis: feasible
    feas_svc_4.verdict = "feasible"
    feas_svc_4.score = 7.8

    wf4_resumed = orch_4.submit_clarifications(
        workflow_id=wf4_id,
        student_id=student_4,
        answers=answers,
    )

    print(f"[After Clarifications] Status: {wf4_resumed['workflow_status']}")
    print(f"[After Clarifications] Completed Stages: {wf4_resumed['completed_stages']}")
    print(f"[After Clarifications] Scope Report: {wf4_resumed.get('scope_report_id')}")

    assert wf4_resumed["workflow_status"] == WorkflowStatus.COMPLETED.value
    assert "scope_definition" in wf4_resumed["completed_stages"]
    assert wf4_resumed.get("scope_report_id") is not None
    print(">>> SCENARIO 4 PASSED: Too vague project successfully paused, collected clarifications, reanalyzed, and produced bounded scope.")

    print("\n" + "=" * 80)
    print("ALL 4 MULTI-DOMAIN END-TO-END SCENARIOS VERIFIED SUCCESSFULLY!")
    print("=" * 80)


if __name__ == "__main__":
    run_e2e_verification()
