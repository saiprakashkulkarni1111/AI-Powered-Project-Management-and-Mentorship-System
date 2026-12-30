"""
Final End-to-End Cross-Agent Integration Tests for Unified AETHERIS Platform.
Verifies:
- Unified MongoDB database (`academic_mentor_integration`) and E11000 unique index safety
- Auth & cross-student isolation across Projects, Feasibility, Scope, Tech Stack, and Milestone endpoints
- Orchestrator handoff: Feasibility -> Scope (Reusable_AI_Scope_Agent) -> Tech Stack (frontend-only/optional) -> Milestone Agent
- Sample project ("AI-Based Phishing Website Detection") end-to-end flow
- Scope classification, assistant guardrails, persisted history across sessions, and PDF downloads
- Bidirectional Kanban <-> Milestone sync, progress rollup, Weekly Report PDF, and Document Library surfacing
"""

from datetime import datetime, timedelta, timezone
import json
import os
import sys
from types import SimpleNamespace

import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from agents.agent_registry import AgentRegistry  # noqa: E402
from agents.orchestrator_agent import OrchestratorAgent  # noqa: E402
from db.mongo import ensure_indexes, set_db_override  # noqa: E402
from repositories.feasibility_repository import FeasibilityRepository  # noqa: E402
from repositories.project_repository import ProjectRepository  # noqa: E402
from repositories.scope_repository import ScopeRepository  # noqa: E402
from repositories.user_repository import UserRepository  # noqa: E402
from repositories.workflow_repository import WorkflowRepository  # noqa: E402
from services.mongodb_service import init_mongo_indexes, set_custom_mongo_db  # noqa: E402


@pytest.fixture()
def unified_mock_db():
    client = mongomock.MongoClient()
    db = client["academic_mentor_integration"]
    set_custom_mongo_db(db)
    set_db_override(db)
    init_mongo_indexes()
    ensure_indexes(db)
    yield db
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


def _register_and_login(client, name: str, email: str, password: str = "StrongPass123!"):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "name": name,
            "email": email,
            "password": password,
            "academic_level": "Undergraduate",
            "skills": ["Python", "Scikit-learn", "Flask", "React"],
        },
    )
    assert reg.status_code == 201, reg.get_json()
    user_obj = reg.get_json()["user"]
    from config import Config as _Cfg
    from services.mongodb_service import get_mongo_db
    mdb = get_mongo_db()
    if mdb is not None:
        mdb[_Cfg.MONGODB_COLLECTION_USERS].update_one(
            {"id": str(user_obj["id"])},
            {"$set": {"onboarding_completed": True, "onboarding_status": "completed"}},
        )
    return user_obj


def test_agent_registry_reflects_final_integration_state():
    tech = AgentRegistry.get_metadata("Tech Stack Recommendation Agent")
    assert tech is not None
    assert tech.is_available is True
    assert tech.status_label == "active"
    assert tech.execution_method == "recommend_tech_stack"
    assert callable(AgentRegistry.get_executor("Tech Stack Recommendation Agent"))

    assert AgentRegistry.get_metadata("Roadmap Agent") is None

    milestone = AgentRegistry.get_metadata("Milestone and Timeline Planning Agent")
    assert milestone is not None
    assert milestone.is_available is True
    assert milestone.status_label == "active"
    assert milestone.execution_method == "generate_ai_project_plan"


def test_phishing_project_full_e2e_integration_and_isolation(unified_mock_db, monkeypatch):
    flask_app.config["TESTING"] = True
    today = datetime.now(timezone.utc).date()

    # Track prompts passed to Gemini across Feasibility, Scope, and Milestone agents
    captured_prompts = []

    def _mock_feasibility_eval(raw_input_dict, current_user_id=None):
        import uuid
        report_id = f"feas_phish_{uuid.uuid4().hex[:6]}"
        pid = raw_input_dict["project_id"]
        sid = current_user_id or raw_input_dict["student_id"]
        doc = {
            "report_id": report_id,
            "project_id": pid,
            "student_id": sid,
            "project_title": raw_input_dict["project_title"],
            "report_version": 1,
            "verdict": "feasible",
            "feasibility_score": 8.7,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "feasibility_report": {
                "verdict": "feasible",
                "feasibility_score": 8.7,
                "refined_problem_statement": (
                    "Build a machine learning web pipeline that extracts lexical and host URL features "
                    "to classify phishing websites in real time using Python and Scikit-learn."
                ),
                "category_scores": {
                    "technical_feasibility": 9.0,
                    "skill_alignment": 8.5,
                    "timeline_feasibility": 8.5,
                    "resource_availability": 8.8,
                },
                "category_explanations": {
                    "technical_feasibility": "Clear supervised binary classification architecture."
                },
                "strengths": ["Public PhishTank/Kaggle datasets available", "Strong Python & Flask team fit"],
                "concerns": ["Class imbalance between phishing and benign URLs"],
                "suggested_changes": ["Apply stratified split and precision-recall evaluation"],
                "clarifying_questions": [],
                "skill_gaps": [],
                "learning_requirements": [],
                "critical_blockers": [],
            },
        }
        FeasibilityRepository(db=unified_mock_db).insert_report(doc)
        return {"report_id": report_id, "report": doc["feasibility_report"]}

    def _mock_gemini_scope_completion(system_instruction, user_content, model_name=None, **_kwargs):
        captured_prompts.append(("scope", user_content))
        return json.dumps({
            "project_overview": "Academic ML pipeline detecting malicious phishing URLs using lexical and WHOIS heuristics.",
            "project_objectives": [
                "Extract lexical and domain features from candidate URLs",
                "Train and evaluate Random Forest & XGBoost phishing classifiers",
                "Expose REST inference endpoint for verification UI",
            ],
            "required_concepts": [
                "URL Lexical Feature Engineering",
                "Supervised Binary Classification",
                "Precision-Recall Evaluation Metrics",
            ],
            "core_modules": [
                {
                    "module_name": "URL Feature Extractor",
                    "description": "Parses URL length, entropy, subdomains, and suspicious tokens.",
                    "key_features": ["Lexical parser", "SSL/Host feature validator"],
                    "estimated_effort_weeks": 3,
                },
                {
                    "module_name": "Phishing Classifier Service",
                    "description": "Trains Random Forest / Gradient Boosting pipeline with Flask inference API.",
                    "key_features": ["Model training", "REST prediction endpoint"],
                    "estimated_effort_weeks": 4,
                },
            ],
            "functional_requirements": [
                "Accept arbitrary HTTP/HTTPS URL for phishing risk scoring",
                "Return binary label, probability score, and top contributing features",
            ],
            "non_functional_requirements": [
                "Inference latency under 300ms per URL",
                "Zero credential exposure and sanitized URL logging",
            ],
            "in_scope_features": [
                "Real-time single URL phishing classification",
                "Evaluation dashboard with confusion matrix metrics",
            ],
            "out_of_scope_features": [
                "Enterprise browser extension store deployment",
                "Cryptocurrency smart contract auditing",
            ],
            "project_boundaries": ["Focus exclusively on HTTP/HTTPS URL and static HTML signals within 12 weeks."],
            "assumptions": ["Clean labeled phishing benchmark CSV is accessible offline."],
            "limitations": ["Zero-day cloaked pages requiring interactive CAPTCHA are excluded."],
            "dependencies": ["Python", "Scikit-learn", "Flask"],
            "expected_deliverables": ["Trained Phishing Model", "Flask Inference API", "Academic Final Report"],
            "success_criteria": ["F1-Score >= 0.92 on held-out test dataset"],
        })

    monkeypatch.setattr("agents.academic_scope_agent.generate_structured_completion", _mock_gemini_scope_completion)

    def _mock_planning_groq_client():
        def _create(model=None, messages=None, temperature=None, **_kwargs):
            contents = " ".join(str(m.get("content", "")) for m in (messages or []))
            captured_prompts.append(("milestone_planner", contents))
            # Extract real member id from prompt line `- id: <id> |`
            member_ids = []
            for line in contents.splitlines():
                if line.strip().startswith("- id: "):
                    member_ids.append(line.split("- id: ")[1].split("|")[0].strip())
            assignee = member_ids[0] if member_ids else "unknown"
            payload = {
                "executive_summary": "12-week execution roadmap for AI-Based Phishing Website Detection.",
                "workload_notes": "Tasks balanced cleanly across feature extraction, ML training, API integration, and evaluation.",
                "milestones": [
                    {
                        "key": "M1",
                        "title": "Dataset Preparation & URL Feature Extraction",
                        "description": "Ingest URL datasets and build lexical/domain extractors.",
                        "deliverables": ["Cleaned URL Dataset", "Feature Extractor Module"],
                        "completion_criteria": "100% unit test pass rate on lexical extractor.",
                        "start_date": today.isoformat(),
                        "deadline": (today + timedelta(days=20)).isoformat(),
                        "priority": "High",
                        "why_recommended": "Establishes reliable ML input features aligned with approved Scope.",
                    },
                    {
                        "key": "M2",
                        "title": "Classifier Training & Flask REST API",
                        "description": "Train binary classifier and connect React dashboard.",
                        "deliverables": ["Serialized ML Pipeline", "Flask Inference Endpoint"],
                        "completion_criteria": "F1 >= 0.92 and API response < 300ms.",
                        "start_date": (today + timedelta(days=21)).isoformat(),
                        "deadline": (today + timedelta(days=41)).isoformat(),
                        "priority": "Critical",
                        "why_recommended": "Delivers core in-scope detection engine.",
                    },
                ],
                "weekly_tasks": [
                    {
                        "key": "T1",
                        "title": "Implement Lexical URL Entropy & Token Extractor",
                        "description": "Extract domain depth, special characters, and IP patterns.",
                        "milestone_key": "M1",
                        "week_number": 1,
                        "duration_days": 4,
                        "estimated_hours": 10,
                        "start_date": today.isoformat(),
                        "due_date": (today + timedelta(days=4)).isoformat(),
                        "priority": "High",
                        "dependencies": [],
                        "suggested_assignee_id": assignee,
                        "why_recommended": "Matches Python/Scikit-learn student profile.",
                    },
                    {
                        "key": "T2",
                        "title": "Train & Validate Phishing Classifier Pipeline",
                        "description": "Evaluate Random Forest vs Logistic Regression on stratified split.",
                        "milestone_key": "M2",
                        "week_number": 4,
                        "duration_days": 5,
                        "estimated_hours": 12,
                        "start_date": (today + timedelta(days=21)).isoformat(),
                        "due_date": (today + timedelta(days=26)).isoformat(),
                        "priority": "Critical",
                        "dependencies": ["T1"],
                        "suggested_assignee_id": assignee,
                        "why_recommended": "Addresses Feasibility concern around class imbalance.",
                    },
                ],
            }
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))],
                usage=SimpleNamespace(prompt_tokens=220, completion_tokens=180, total_tokens=400),
            )

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_create)))

    monkeypatch.setattr("services.groq_service.get_groq_client", _mock_planning_groq_client)
    monkeypatch.setenv("GROQ_API_KEY", "test-e2e-key")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")

    with flask_app.test_client() as client_a:
        student_a = _register_and_login(client_a, "Alice Security", "alice.sec@gmail.com")
        uid_a = student_a["id"]

        # 1. Create sample project: AI-Based Phishing Website Detection
        proj_res = client_a.post(
            "/api/projects",
            json={
                "project_title": "AI-Based Phishing Website Detection",
                "problem_statement": "Detect phishing websites in real time using URL lexical features and ML.",
                "domain": "Cybersecurity & Machine Learning",
                "academic_level": "Undergraduate",
                "duration_weeks": 12,
                "team_size": 1,
                "student_skills": ["Python", "Scikit-learn", "Flask", "React"],
                "constraints": ["Zero budget / Free datasets only", "12-week semester deadline"],
                "available_resources": ["Kaggle Phishing URL Dataset", "Local Python Environment"],
            },
        )
        assert proj_res.status_code == 201
        pid = proj_res.get_json()["data"]["project_id"]

        # 2. Verify Technology Stack PATCH saves student-selected technologies cleanly
        patch_res = client_a.patch(
            f"/api/projects/{pid}",
            json={"selected_technologies": ["Python", "Scikit-learn", "Flask", "React", "MongoDB"]},
        )
        assert patch_res.status_code == 200
        assert "Scikit-learn" in patch_res.get_json()["data"]["selected_technologies"]

        # 3. Execute Orchestrator Feasibility -> Scope -> Milestone handoff
        feas_res = _mock_feasibility_eval(
            {
                "project_id": pid,
                "project_title": "AI-Based Phishing Website Detection",
                "student_id": uid_a,
            },
            current_user_id=uid_a,
        )
        assert feas_res["report"]["verdict"] == "feasible"

        from services.feasibility_service import FeasibilityService
        from services.scope_service import ScopeService

        mock_feas_svc = SimpleNamespace(
            repository=FeasibilityRepository(db=unified_mock_db),
            analyze_and_store=_mock_feasibility_eval,
        )
        orch = OrchestratorAgent(
            workflow_repo=WorkflowRepository(db=unified_mock_db),
            feasibility_service=mock_feas_svc,
            scope_service=ScopeService(repository=ScopeRepository(db=unified_mock_db)),
            project_repo=ProjectRepository(db=unified_mock_db),
            user_repo=UserRepository(db=unified_mock_db),
        )
        wf = orch.start_or_resume_workflow(uid_a, pid)
        after_scope = orch.execute_stage(wf["workflow_id"])
        assert "feasibility_analysis" in after_scope["completed_stages"]
        assert "scope_definition" in after_scope["completed_stages"]
        assert "tech_stack_recommendation" in after_scope["unavailable_stages"]
        assert after_scope["tech_stack_status"] == "frontend_preview_only"
        assert after_scope["milestone_handoff"]["ready_for_milestone_planning"] is True

        # Absence of Tech Stack backend MUST NOT block Milestone Agent!
        after_ms = orch.run_milestone_stage(wf["workflow_id"], uid_a)
        assert "milestone_timeline_planning" in after_ms["completed_stages"]
        assert after_ms["workflow_status"] == "completed"
        proposal_id = after_ms["milestone_proposal_id"]
        assert proposal_id

        # Verify Milestone prompt received Feasibility, Scope, Tech Stack, and Constraints context
        ms_prompts = [p for kind, p in captured_prompts if kind == "milestone_planner"]
        assert ms_prompts
        assert "URL Lexical Feature Engineering" in ms_prompts[-1]
        assert "Scikit-learn" in ms_prompts[-1]
        assert "Zero budget / Free datasets only" in ms_prompts[-1]

        # 4. Scope Questions & Assistant Classification (7-section backend verification)
        in_scope_chk = client_a.post(
            "/api/v1/scope/check",
            json={"project_id": pid, "question": "URL Lexical Feature Engineering and Binary Classification"},
        )
        assert in_scope_chk.status_code == 200
        assert in_scope_chk.get_json()["data"]["classification"] == "WITHIN_SCOPE"

        out_scope_chk = client_a.post(
            "/api/v1/scope/check",
            json={"project_id": pid, "question": "Cryptocurrency smart contract trading bot"},
        )
        assert out_scope_chk.status_code == 200
        assert out_scope_chk.get_json()["data"]["classification"] in ("OUT_OF_SCOPE", "SAFETY_RESTRICTION")

        chat_res = client_a.post(
            "/api/v1/scope/chat",
            json={"project_id": pid, "question": "How should we organize URL Lexical Feature Engineering?"},
        )
        assert chat_res.status_code == 200
        assert chat_res.get_json()["data"]["response_validation_passed"] is True

        # Scope PDF downloads cleanly
        scope_id = after_scope["scope_report_id"]
        scope_pdf = client_a.get(f"/api/v1/reports/pdf/scope/{scope_id}")
        assert scope_pdf.status_code == 200
        assert scope_pdf.data.startswith(b"%PDF-")

        # 5. Approve Milestone Proposal & Test Kanban <-> Milestone Bidirectional Sync (NO E11000!)
        approve_res = client_a.post(
            f"/api/v1/milestone-agent/projects/{pid}/ai/proposals/{proposal_id}/approve",
            json={},
        )
        assert approve_res.status_code == 200
        created_tasks = approve_res.get_json()["applied"]["created_tasks"]
        assert len(created_tasks) == 2
        t1_id = created_tasks[0]["id"]

        # Visible on Kanban /api/tasks right away!
        kanban_res = client_a.get(f"/api/tasks?project_id={pid}")
        assert kanban_res.status_code == 200
        assert len(kanban_res.get_json()["data"]) == 2

        # Update T1 to completed via Kanban endpoint -> progress rolls up in Milestone Agent!
        k_patch = client_a.patch(f"/api/tasks/{t1_id}", json={"status": "completed"})
        assert k_patch.status_code == 200
        prog_res = client_a.get(f"/api/v1/milestone-agent/projects/{pid}/progress")
        assert prog_res.status_code == 200
        assert prog_res.get_json()["progress"]["overall_completion_pct"] == 50.0

        # Generate Weekly Milestone Report + PDF + check Document Library auto-surfacing
        wk_rep = client_a.post(f"/api/v1/milestone-agent/projects/{pid}/reports/generate", json={"week_number": 1})
        assert wk_rep.status_code == 201
        wk_rep_id = wk_rep.get_json()["report"]["id"]

        wk_pdf = client_a.get(f"/api/v1/milestone-agent/projects/{pid}/reports/{wk_rep_id}/pdf")
        assert wk_pdf.status_code == 200
        assert wk_pdf.data.startswith(b"%PDF-")

        docs_res = client_a.get(f"/api/documents?project_id={pid}")
        assert docs_res.status_code == 200
        doc_categories = {d.get("category") for d in docs_res.get_json()["data"]}
        assert "Feasibility Report" in doc_categories
        assert "Scope Definition Report" in doc_categories
        assert "Weekly Milestone Report" in doc_categories

    # 6. Simulate logout + fresh login -> persisted Scope Interactions & Milestone Overview remain intact
    with flask_app.test_client() as client_relogin:
        login_res = client_relogin.post(
            "/api/v1/auth/login",
            json={"email": "alice.sec@gmail.com", "password": "StrongPass123!"},
        )
        assert login_res.status_code == 200

        hist_res = client_relogin.get(f"/api/v1/projects/{pid}/scope/interactions")
        assert hist_res.status_code == 200
        hist_data = hist_res.get_json()["data"]
        assert len(hist_data["audit_logs"]) >= 2
        assert len(hist_data["chat_messages"]) >= 2

        ms_ov = client_relogin.get(f"/api/v1/milestone-agent/projects/{pid}/overview")
        assert ms_ov.status_code == 200
        assert len(ms_ov.get_json()["milestones"]) == 2
        assert ms_ov.get_json()["project"]["scope_context"] is not None

    # 7. Security Isolation: Student B cannot access or mutate Student A's project
    with flask_app.test_client() as client_b:
        _register_and_login(client_b, "Bob Intruder", "bob.intruder@gmail.com")
        assert client_b.get(f"/api/projects/{pid}").status_code in (403, 404)
        assert client_b.patch(f"/api/projects/{pid}", json={"selected_technologies": ["Hacked"]}).status_code in (403, 404)
        assert client_b.get(f"/api/v1/projects/{pid}/scope/interactions").status_code in (403, 404)
        assert client_b.get(f"/api/v1/milestone-agent/projects/{pid}/overview").status_code in (403, 404)
