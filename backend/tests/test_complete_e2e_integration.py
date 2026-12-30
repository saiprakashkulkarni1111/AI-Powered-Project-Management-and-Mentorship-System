"""
Comprehensive End-to-End Integration Test Suite for AETHERIS.
Tests full application execution flows across:
1. Student registration (personal email/Gmail), login, logout, re-login ID persistence, profile skills
2. Multi-project creation & multi-student ownership isolation (403/404)
3. Orchestrator -> Feasibility Analysis -> Academic Scope Definition + Reusable_AI_Scope_Agent adapter
   (ScopeClassificationEngine, SafetyCheckEngine, LangGraphWorkflow, ResponseValidator, audit/chat persistence)
4. Synopsis, Methodology, Progress Report generation & ReportLab PDF download (without calling Gemini)
5. MongoDB GridFS binary upload, preview, download, delete & auto-surfaced generated reports
6. Milestone CRUD + Kanban task create/move/subtask/activity logs + dynamic Dashboard Summary
7. Non-destructive Atlas consistency migration script (--dry-run & --apply) + 503/504 failure handling
"""

import io
import json
import os
import sys
import uuid
from unittest.mock import patch

import mongomock
import pytest

backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app import app as flask_app
from services.mongodb_service import set_custom_mongo_db
from services.groq_service import GroqTimeoutError
from scripts.migrate_atlas_consistency import run_migration


# =============================================================================
# TEST HELPERS & IN-MEMORY GRIDFS SHIM (only for mongomock tests)
# =============================================================================

class _MockGridOut:
    def __init__(self, data: bytes):
        self._data = data

    def read(self) -> bytes:
        return self._data


class MockGridFS:
    """Drop-in GridFS interface backed by a dict in test memory since mongomock is not a pymongo.Database."""

    def __init__(self, db):
        self._col = db["_mock_gridfs_files"]

    def put(self, data: bytes, **kwargs):
        fid = uuid.uuid4().hex[:24]
        self._col.insert_one({"_id": fid, "data": data, **kwargs})
        return fid

    def exists(self, file_id) -> bool:
        return self._col.find_one({"_id": str(file_id)}) is not None

    def get(self, file_id):
        doc = self._col.find_one({"_id": str(file_id)})
        if not doc:
            raise FileNotFoundError(str(file_id))
        return _MockGridOut(doc["data"])

    def delete(self, file_id):
        self._col.delete_one({"_id": str(file_id)})


def _smart_mock_gemini(*args, **kwargs):
    """Returns realistic schema-valid JSON matching the caller's prompt."""
    sys_inst = (kwargs.get("system_instruction") or (args[0] if args else "")).lower()
    user_content = (kwargs.get("user_content") or (args[1] if len(args) > 1 else "")).lower()

    if "category_scores" in sys_inst or "clarifying_questions" in sys_inst:
        return json.dumps({
            "verdict": "feasible",
            "refined_problem_statement": "Build an automated URL phishing detection classifier using lexical URL features and TF-IDF + Logistic Regression evaluated on PhishTank datasets.",
            "strengths": [
                "Well-scoped classification pipeline fits a 12-week student capstone.",
                "Aligns directly with student Python and scikit-learn skills.",
            ],
            "concerns": [
                "Needs careful dataset deduplication between phishing and benign URLs.",
            ],
            "suggested_changes": [
                "Evaluate precision-recall metrics across unseen temporal splits.",
            ],
            "clarifying_questions": [],
            "category_scores": {
                "technical_feasibility": 8.8,
                "skill_alignment": 8.5,
                "timeline_feasibility": 8.2,
                "resource_availability": 9.0,
            },
            "category_explanations": {
                "technical_feasibility": "Standard supervised NLP/URL pipeline is realistic.",
                "skill_alignment": "Student skills cover Python & Flask APIs.",
                "timeline_feasibility": "Feasible within 12 weeks.",
                "resource_availability": "Public datasets and CPU training suffice.",
            },
            "missing_information": [],
            "reanalysis_summary": "Initial structured evaluation completed cleanly.",
            "recommended_adjustments": [
                "Keep web crawler latency bounded during URL lexical extraction.",
            ],
        })

    if "synopsis" in user_content or "project_synopsis" in sys_inst or "proposed_solution" in sys_inst:
        return json.dumps({
            "project_title": "AI Phishing URL Detection Engine",
            "abstract": "This capstone designs a supervised phishing URL detection engine combining lexical URL heuristics with TF-IDF character n-grams.",
            "introduction": "Phishing attacks exploit spoofed URLs to steal credentials. Automated lightweight detection assists end users in real time.",
            "problem_statement": "Detect phishing URLs accurately with low false positive rates under academic compute constraints.",
            "objectives": [
                "Extract lexical and host-based URL features cleanly.",
                "Train and benchmark Logistic Regression and Random Forest models.",
                "Expose low-latency classification via Flask API.",
            ],
            "proposed_solution": "Two-stage URL tokenization + scikit-learn pipeline backed by MongoDB Atlas audit logging.",
            "project_scope": "Binary benign-vs-phishing classification on URLs without distributed blockchain ledgers.",
            "proposed_methodology": "Data curation, stratified split evaluation, model calibration, and REST API wrapping.",
            "expected_outcomes": [
                "Reproducible phishing classifier benchmarked with F1 and ROC-AUC.",
                "Exportable Flask API endpoint.",
            ],
            "required_technologies": ["Python", "scikit-learn", "Flask", "MongoDB Atlas"],
            "limitations": [
                "Limited to URL strings rather than full DOM visual screenshot analysis.",
            ],
            "conclusion": "Delivers a practical academic cybersecurity detection prototype within scope.",
        })

    if "methodology" in user_content or "development_methodology" in sys_inst:
        return json.dumps({
            "proposed_system_approach": "Modular feature extraction -> scikit-learn classifier -> REST inference service.",
            "development_methodology": "Iterative agile 2-week academic sprints with empirical validation gates.",
            "system_architecture_description": "Client request hits Flask API, invokes URL Feature Extractor, evaluates calibrated classifier, logs result to MongoDB.",
            "implementation_phases": [
                "Phase 1: Dataset ingestion & cleaning",
                "Phase 2: Lexical & n-gram feature pipeline",
                "Phase 3: Cross-validation & calibration",
                "Phase 4: Flask endpoint & dashboard reporting",
            ],
            "required_modules": [
                "URL Lexer",
                "TF-IDF Vectorizer",
                "Model Evaluator",
                "Inference Service",
            ],
            "data_collection_and_input_processing": "Public PhishTank and Tranco benign URLs sanitized and deduplicated by domain.",
            "testing_strategy": [
                "Unit tests on URL parser edge cases",
                "Temporal train/test split evaluation",
            ],
            "evaluation_methodology": "Precision, Recall, F1-score, and FPR reported across stratified folds.",
            "expected_results": [
                "Baseline metrics documented objectively after experimental runs.",
            ],
            "limitations": [
                "Shortened URLs require expansion checks before classification.",
            ],
        })

    if '"answer"' in sys_inst:
        return json.dumps({
            "answer": "Focus first on clean stratified splits between PhishTank and benign domains before tuning hyperparameters."
        })

    # Academic Scope Definition output
    return json.dumps({
        "project_overview": "A focused academic phishing detection system analyzing lexical URL patterns and domain statistics without distributed blockchain or multi-tenant enterprise SIEM overhead.",
        "project_objectives": [
            "Curate balanced phishing and benign URL datasets.",
            "Build reproducible lexical + n-gram feature extraction.",
            "Validate false-positive thresholds in REST inference.",
        ],
        "in_scope_features": [
            "URL lexical tokenization",
            "TF-IDF character n-gram classification",
            "Confusion matrix evaluation report",
        ],
        "out_of_scope_features": [
            "Blockchain ledger audit trail",
            "Browser extension C++ zero-day kernel sandboxing",
        ],
        "required_concepts": [
            "Supervised Classification",
            "Feature Engineering",
            "Precision-Recall Evaluation",
            "Cross-Validation",
        ],
        "core_modules": [
            {
                "module_name": "Dataset Normalizer",
                "description": "Cleans and deduplicates labeled phishing/benign URL corpora.",
                "key_features": ["Domain canonicalization", "Train/test leak check"],
                "estimated_effort_weeks": 2,
            },
            {
                "module_name": "Feature & Classifier Pipeline",
                "description": "Extracts lexical & TF-IDF features and evaluates Logistic Regression.",
                "key_features": ["URL lexical lexer", "TF-IDF n-gram vectorizer", "ROC-AUC scorer"],
                "estimated_effort_weeks": 4,
            },
            {
                "module_name": "REST Inference API",
                "description": "Flask API serving classification predictions cleanly.",
                "key_features": ["/predict endpoint", "Latency logging"],
                "estimated_effort_weeks": 3,
            },
        ],
        "functional_requirements": [
            "Accept a candidate URL and return phishing risk score with explanation.",
            "Persist classification metrics and logs.",
        ],
        "non_functional_requirements": [
            "Deterministic preprocessing under 100ms per URL.",
            "Reproducible seed configuration.",
        ],
        "project_boundaries": [
            "URL text classification only; no autonomous kernel hooks.",
        ],
        "constraints": [
            "12-week semester timeline",
            "Single-node CPU training",
        ],
        "assumptions": [
            "Public labeled phishing datasets remain accessible offline.",
        ],
        "dependencies": [
            "Python 3.12",
            "scikit-learn",
            "Flask",
        ],
        "expected_deliverables": [
            "Cleaned URL dataset script",
            "Trained classification model & evaluation report",
            "Capstone synopsis and REST prototype",
        ],
        "success_criteria": [
            "F1 >= 0.90 on unseen URL split with documented confusion matrix.",
        ],
        "clarification_questions": [],
        "unrelated_topics_excluded": ["blockchain", "cryptocurrency", "NFT minting"],
        "limitations": [
            "Does not execute live suspicious payloads in sandboxes.",
        ],
    })


@pytest.fixture
def isolated_env(monkeypatch):
    """Provides isolated mongomock database + MockGridFS + mocked Groq boundary."""
    from types import SimpleNamespace
    from db.mongo import set_db_override
    from services.mentor_scope_guard import ScopeClassificationResult
    from services.token_usage_service import report_llm_call_to_active_tracker

    client = mongomock.MongoClient()
    mock_db = client["academic_mentor_integration"]
    set_custom_mongo_db(mock_db)
    set_db_override(mock_db)

    # Patch GridFS helper inside document_repository so binary upload/download works with mongomock
    monkeypatch.setattr("repositories.document_repository.get_gridfs", lambda db=None: MockGridFS(db or mock_db))

    # Patch Groq completion calls at all module import sites so no external network call is required
    monkeypatch.setenv("GROQ_API_KEY", "test-mock-groq-key")
    monkeypatch.setattr("config.Config.GROQ_API_KEY", "test-mock-groq-key")
    monkeypatch.setattr("config.Config.DEMO_MODE", False)
    for target in (
        "services.groq_service.generate_structured_completion",
        "agents.feasibility_agent.generate_structured_completion",
        "agents.academic_scope_agent.generate_structured_completion",
        "services.report_generator_service.generate_structured_completion",
        "routes.reports.generate_structured_completion",
    ):
        monkeypatch.setattr(target, _smart_mock_gemini)

    def _mock_invoke_groq_structured(
        prompt,
        schema_cls=None,
        system_instruction="",
        model_name="openai/gpt-oss-120b",
        temperature=0.0,
        notify_active_tracker=True,
        **_kwargs,
    ):
        usage = {
            "provider": "groq",
            "model_name": model_name or "openai/gpt-oss-120b",
            "input_tokens": 60,
            "output_tokens": 20,
            "total_tokens": 80,
            "token_usage_available": True,
        }
        if notify_active_tracker:
            report_llm_call_to_active_tracker(usage)
        if schema_cls is ScopeClassificationResult:
            validated = ScopeClassificationResult(
                classification="in_scope",
                reasoning="Academic project mentoring question regarding dataset risk.",
            )
            return validated, validated.model_dump_json(), usage["model_name"], usage
        raw_text = _smart_mock_gemini(system_instruction=system_instruction, user_content=prompt)
        validated = schema_cls.model_validate_json(raw_text) if schema_cls else json.loads(raw_text)
        return validated, raw_text, usage["model_name"], usage

    def _mock_tool_completion(
        messages,
        tools,
        tool_choice="auto",
        model_name=None,
        temperature=0.25,
        notify_active_tracker=True,
        **_kwargs,
    ):
        model_used = model_name or "openai/gpt-oss-120b"
        has_tool_result = any(m.get("role") == "tool" for m in messages)
        if not has_tool_result and tools and tool_choice != "none":
            assistant_msg = {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call_e2e_proj_1",
                        "type": "function",
                        "function": {"name": "get_project_details", "arguments": "{}"},
                    }
                ],
            }
            usage = {
                "provider": "groq",
                "model_name": model_used,
                "input_tokens": 110,
                "output_tokens": 18,
                "total_tokens": 128,
                "token_usage_available": True,
            }
        else:
            assistant_msg = {
                "role": "assistant",
                "content": "Focus first on clean stratified splits between PhishTank and benign domains before tuning hyperparameters.",
                "tool_calls": [],
            }
            usage = {
                "provider": "groq",
                "model_name": model_used,
                "input_tokens": 150,
                "output_tokens": 25,
                "total_tokens": 175,
                "token_usage_available": True,
            }
        if notify_active_tracker:
            report_llm_call_to_active_tracker(usage)
        return assistant_msg, usage, model_used

    for target in (
        "services.groq_service.invoke_groq_structured",
        "services.mentor_scope_guard.invoke_groq_structured",
    ):
        monkeypatch.setattr(target, _mock_invoke_groq_structured)

    for target in (
        "services.groq_service.generate_tool_completion_with_usage",
        "agents.conversational_mentor_agent.generate_tool_completion_with_usage",
    ):
        monkeypatch.setattr(target, _mock_tool_completion)

    # Preload teammate modules once safely
    from agents.reusable_scope_adapter import load_teammate_scope_modules
    load_teammate_scope_modules()

    flask_app.config["TESTING"] = True
    flask_app.config["SECRET_KEY"] = "test-secret-key"

    yield mock_db
    set_db_override(None)
    set_custom_mongo_db(None)


def _register_and_login(test_client, name, email, password="Password123!", skills=None):
    resp = test_client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": password, "skills": skills or ["Python", "Flask"]},
    )
    assert resp.status_code in (200, 201), f"Register failed: {resp.get_json()}"
    user_obj = resp.get_json()["user"]
    from config import Config as _Cfg
    from services.mongodb_service import get_mongo_db
    mdb = get_mongo_db()
    if mdb is not None:
        mdb[_Cfg.MONGODB_COLLECTION_USERS].update_one(
            {"id": str(user_obj["id"])},
            {"$set": {"onboarding_completed": True, "onboarding_status": "completed"}},
        )
    return user_obj


# =============================================================================
# 1. AUTHENTICATION, PERSONAL EMAIL, PERMANENT ID & HISTORY RESTORATION
# =============================================================================

class TestAuthenticationAndHistoryRestoration:
    def test_personal_email_registration_relogin_id_stability_and_profile(self, isolated_env):
        client = flask_app.test_client()

        # 1. Register personal Gmail address
        reg_user = _register_and_login(
            client, "Aarav Sharma", "  Aarav.Capstone@Gmail.com ", "SecurePass99!", skills=["Python", "React"]
        )
        permanent_id = reg_user["id"]
        assert permanent_id == reg_user["student_id"]
        assert permanent_id.startswith("stu_")
        assert reg_user["email"] == "aarav.capstone@gmail.com"

        # Verify session /me returns same identity
        me_resp = client.get("/api/v1/auth/me")
        assert me_resp.status_code == 200
        assert me_resp.get_json()["user"]["id"] == permanent_id

        # Update profile skills & academic level
        prof_put = client.put(
            "/api/v1/auth/profile",
            json={"skills": ["Python", "React", "Scikit-Learn"], "interests": "Cybersecurity"},
        )
        assert prof_put.status_code == 200
        assert "Scikit-Learn" in prof_put.get_json()["user"]["skills"]

        # Create project before logout
        p_resp = client.post(
            "/api/projects",
            json={
                "project_title": "AI Phishing Detection",
                "problem_statement": "Detect phishing URLs using lexical ML models cleanly.",
                "domain": "Cybersecurity",
            },
        )
        assert p_resp.status_code == 201
        project_id = p_resp.get_json()["data"]["project_id"]

        # 2. Logout clears session
        assert client.post("/api/v1/auth/logout").status_code == 200
        logged_out_me = client.get("/api/v1/auth/me")
        assert logged_out_me.status_code == 200
        assert logged_out_me.get_json()["authenticated"] is False
        assert logged_out_me.get_json()["user"] is None

        # 3. Re-login with different casing restores EXACT same student_id, profile, and project
        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": "aarav.capstone@gmail.com", "password": "SecurePass99!"},
        )
        assert login_resp.status_code == 200
        logged_user = login_resp.get_json()["user"]
        assert logged_user["id"] == permanent_id
        assert logged_user["last_selected_project_id"] == project_id
        assert "Scikit-Learn" in logged_user["skills"]

        # Retrieve previous projects cleanly
        plist = client.get("/api/projects")
        assert plist.status_code == 200
        assert plist.get_json()["count"] == 1
        assert plist.get_json()["data"][0]["project_id"] == project_id

    def test_cross_student_isolation_across_all_endpoints(self, isolated_env):
        alice = flask_app.test_client()
        bob = flask_app.test_client()

        _register_and_login(alice, "Alice", "alice@gmail.com")
        _register_and_login(bob, "Bob", "bob@gmail.com")

        # Alice creates project, milestone, task, document, scope check
        proj = alice.post(
            "/api/projects",
            json={"project_title": "Alice Private Capstone", "problem_statement": "Private AI healthcare classifier."},
        ).get_json()["data"]
        pid = proj["project_id"]

        ms = alice.post("/api/v1/milestones", json={"project_id": pid, "title": "Literature Review"}).get_json()["data"]
        task = alice.post("/api/tasks", json={"project_id": pid, "title": "Draft schema", "status": "backlog"}).get_json()["data"]
        upload = alice.post(
            "/api/documents/upload",
            data={"project_id": pid, "file": (io.BytesIO(b"secret paper bytes"), "alice_notes.txt")},
            content_type="multipart/form-data",
        ).get_json()["data"]

        # Bob cannot view Alice's project, dashboard summary, milestone, task, or document
        assert bob.get(f"/api/projects/{pid}").status_code == 404
        assert bob.get(f"/api/v1/projects/{pid}/dashboard-summary").status_code == 404
        assert bob.patch(f"/api/v1/milestones/{ms['id']}", json={"title": "Hacked"}).status_code == 404
        assert bob.patch(f"/api/tasks/{task['id']}", json={"status": "completed"}).status_code == 404
        assert bob.get(f"/api/documents/{upload['id']}/preview").status_code == 403
        assert bob.get(f"/api/documents/{upload['id']}/download").status_code == 403
        assert bob.delete(f"/api/documents/{upload['id']}").status_code in (403, 404)

        # Unauthenticated client gets 401
        anon = flask_app.test_client()
        assert anon.get("/api/projects").status_code == 401
        assert anon.post("/api/v1/reports/generate", json={"project_id": pid, "report_type": "synopsis"}).status_code == 401


# =============================================================================
# 2. FULL ORCHESTRATOR -> FEASIBILITY -> GENUINE TEAMMATE SCOPE ADAPTER
# =============================================================================

class TestOrchestratorAndTeammateScopeAdapter:
    def test_end_to_end_pipeline_with_teammate_scope_check_chat_and_reports(self, isolated_env):
        client = flask_app.test_client()
        user = _register_and_login(client, "Dev Patel", "dev.patel@gmail.com", skills=["Python", "Flask", "scikit-learn"])

        # 1. Create project first, then start workflow via Orchestrator endpoint
        proj_res = client.post(
            "/api/projects",
            json={
                "project_title": "AI Phishing URL Detection",
                "problem_statement": "Detect phishing URLs automatically using lexical features and machine learning.",
                "student_skills": ["Python", "Flask", "scikit-learn"],
                "duration_weeks": 12,
            },
        )
        assert proj_res.status_code == 201
        pid = proj_res.get_json()["data"]["project_id"]

        wf_resp = client.post(
            "/api/v1/workflows/start",
            json={
                "project_id": pid,
                "project_title": "AI Phishing URL Detection",
                "problem_statement": "Detect phishing URLs automatically using lexical features and machine learning.",
                "student_skills": ["Python", "Flask", "scikit-learn"],
                "duration_weeks": 12,
            },
        )
        assert wf_resp.status_code in (200, 201), wf_resp.get_json()
        wf_payload = wf_resp.get_json()
        assert wf_payload["success"] is True
        wf = wf_payload.get("workflow") or wf_payload.get("data") or wf_payload
        wf_id = wf["workflow_id"]

        # Poll /api/v1/workflows/{wf_id} cleanly as frontend does while WorkflowRunner runs async
        import time
        deadline = time.time() + 10.0
        while wf.get("workflow_status") in ("pending", "running") and time.time() < deadline:
            time.sleep(0.05)
            poll_res = client.get(f"/api/v1/workflows/{wf_id}")
            assert poll_res.status_code == 200
            wf = poll_res.get_json().get("workflow") or poll_res.get_json().get("data") or poll_res.get_json()

        assert wf["workflow_status"] == "completed", f"Unexpected workflow state: {wf}"
        assert "feasibility_analysis" in wf["completed_stages"]
        assert "scope_definition" in wf["completed_stages"]

        # Retrieve complete aggregated workflow results
        res_resp = client.get(f"/api/v1/workflows/{wf_id}/results")
        assert res_resp.status_code == 200
        res_data = res_resp.get_json()
        feas_report = res_data["feasibility_report"]
        scope_report = res_data["scope_report"]
        assert feas_report is not None
        assert scope_report is not None

        # Verify genuine Reusable_AI_Scope_Agent telemetry populated in AcademicScopeReport
        gen_scope = scope_report.get("generated_scope") or scope_report
        assert gen_scope.get("agent_scope_id")
        assert gen_scope.get("domain_classification")
        assert gen_scope.get("scope_classification_status") == "WITHIN_SCOPE"
        assert gen_scope.get("safety_check_passed") is True
        assert gen_scope.get("response_validation_passed") is True
        assert gen_scope.get("langgraph_routing_path")

        # Verify teammate collections in MongoDB Atlas (mock_db) received records
        assert isolated_env["agent_scopes"].count_documents({"project_id": pid}) >= 1
        assert isolated_env["classification_audit_logs"].count_documents({"project_id": pid}) >= 1

        # 2. Interactive Teammate Scope Check: IN-SCOPE vs OUT-OF-SCOPE vs CHAT
        in_scope = client.post(
            "/api/v1/scope/check",
            json={"project_id": pid, "question": "Can we include URL feature extraction and TF-IDF cross-validation?"},
        )
        assert in_scope.status_code == 200
        in_data = in_scope.get_json()["data"]
        assert in_data["classification"] == "WITHIN_SCOPE"

        out_scope = client.post(
            "/api/v1/scope/check",
            json={"project_id": pid, "question": "Can we add blockchain NFT minting and cryptocurrency smart contracts?"},
        )
        assert out_scope.status_code == 200
        out_data = out_scope.get_json()["data"]
        assert out_data["classification"] == "OUT_OF_SCOPE"

        chat_resp = client.post(
            "/api/v1/scope/chat",
            json={"project_id": pid, "question": "How should we bound URL lexical feature extraction in this scope?"},
        )
        assert chat_resp.status_code == 200
        chat_data = chat_resp.get_json()["data"]
        assert chat_data["response"]
        assert chat_data["classification"] in ("WITHIN_SCOPE", "NEEDS_CLARIFICATION", "REQUIRES_CLARIFICATION", "OUT_OF_SCOPE")

        # Interactions persisted & restored cleanly
        hist_resp = client.get(f"/api/v1/projects/{pid}/scope/interactions")
        assert hist_resp.status_code == 200
        hist_data = hist_resp.get_json()["data"]
        assert len(hist_data["audit_logs"]) >= 3
        assert len(hist_data["chat_messages"]) >= 2

        # 3. Generate Synopsis, Methodology, Progress Report + Download ReportLab PDFs
        syn = client.post("/api/v1/reports/generate", json={"project_id": pid, "report_type": "synopsis"})
        assert syn.status_code == 201
        syn_id = syn.get_json()["data"]["report_id"]

        meth = client.post("/api/v1/reports/generate", json={"project_id": pid, "report_type": "methodology"})
        assert meth.status_code == 201
        meth_id = meth.get_json()["data"]["report_id"]

        prog = client.post("/api/v1/reports/generate", json={"project_id": pid, "report_type": "progress"})
        assert prog.status_code == 201
        prog_id = prog.get_json()["data"]["report_id"]

        # Verify PDFs build deterministically WITHOUT calling Groq!
        with patch("services.groq_service.generate_structured_completion", side_effect=RuntimeError("Must not call Groq during PDF download!")):
            for r_type, r_id in [
                ("feasibility", feas_report["report_id"]),
                ("scope", scope_report["scope_report_id"]),
                ("synopsis", syn_id),
                ("methodology", meth_id),
                ("progress", prog_id),
            ]:
                pdf_resp = client.get(f"/api/v1/reports/pdf/{r_type}/{r_id}")
                assert pdf_resp.status_code == 200, f"PDF failed for {r_type}/{r_id}: {pdf_resp.data}"
                assert pdf_resp.mimetype == "application/pdf"
                assert pdf_resp.data.startswith(b"%PDF")
                assert len(pdf_resp.data) > 1000

        # Conversational mentor ask + persisted history
        mentor_ask = client.post("/api/v1/mentor/ask", json={"project_id": pid, "message": "What dataset risk should I tackle first?"})
        assert mentor_ask.status_code == 200, mentor_ask.get_json()
        assert "PhishTank" in mentor_ask.get_json()["data"]["message"]
        mentor_hist = client.get(f"/api/v1/projects/{pid}/mentor/history")
        assert mentor_hist.status_code == 200
        assert len(mentor_hist.get_json()["data"]) == 2


# =============================================================================
# 3. GRIDFS DOCUMENT LIBRARY, MILESTONES, KANBAN BOARD & DASHBOARD SUMMARY
# =============================================================================

class TestGridFSDocumentsMilestonesAndKanban:
    def test_gridfs_upload_preview_download_delete_and_dashboard_sync(self, isolated_env):
        client = flask_app.test_client()
        _register_and_login(client, "Meera Nair", "meera@gmail.com")

        pid = client.post(
            "/api/projects",
            json={"project_title": "Smart Crop Advisory", "problem_statement": "Plant leaf disease detection via CNN."},
        ).get_json()["data"]["project_id"]

        # 1. GridFS binary file upload
        sample_pdf_bytes = b"%PDF-1.4\n%Mock test dataset doc\n%%EOF"
        up_resp = client.post(
            "/api/documents/upload",
            data={
                "project_id": pid,
                "title": "Dataset Specification",
                "category": "Dataset Notes",
                "summary": "PlantVillage subset breakdown",
                "file": (io.BytesIO(sample_pdf_bytes), "dataset_spec.pdf"),
            },
            content_type="multipart/form-data",
        )
        assert up_resp.status_code == 201, up_resp.get_json()
        doc_id = up_resp.get_json()["data"]["id"]

        # List, search & source filter
        all_docs = client.get(f"/api/documents?project_id={pid}").get_json()["data"]
        assert len(all_docs) == 1
        assert all_docs[0]["document_source"] == "uploaded"

        filtered_empty = client.get(f"/api/documents?project_id={pid}&source=generated").get_json()["data"]
        assert len(filtered_empty) == 0

        # Preview & exact binary download
        prev = client.get(f"/api/documents/{doc_id}/preview")
        assert prev.status_code == 200
        dl = client.get(f"/api/documents/{doc_id}/download")
        assert dl.status_code == 200
        assert dl.data == sample_pdf_bytes

        # 2. Milestones CRUD + Kanban Tasks + Activity Logs + Automatic Progress Calculation
        ms = client.post(
            "/api/v1/milestones",
            json={"project_id": pid, "title": "Model Prototyping", "due_date": "2026-12-20"},
        ).get_json()["data"]
        ms_id = ms["id"]

        t1 = client.post(
            "/api/tasks",
            json={
                "project_id": pid,
                "title": "Normalize leaf images",
                "status": "backlog",
                "priority": "high",
                "milestone": ms["title"],
                "milestone_id": ms_id,
                "subtasks": [{"id": "s1", "title": "Resize 224x224", "done": False}],
            },
        ).get_json()["data"]
        t2 = client.post(
            "/api/tasks",
            json={
                "project_id": pid,
                "title": "Train baseline MobileNet",
                "status": "backlog",
                "priority": "medium",
                "milestone": ms["title"],
                "milestone_id": ms_id,
            },
        ).get_json()["data"]

        # Move t1 to completed and toggle subtask
        patch_res = client.patch(
            f"/api/tasks/{t1['id']}",
            json={"status": "completed", "subtasks": [{"id": "s1", "title": "Resize 224x224", "done": True}]},
        )
        assert patch_res.status_code == 200
        assert patch_res.get_json()["data"]["checklist_percentage"] == 100

        # Verify task activity logs recorded creation + status move
        act_logs = client.get(f"/api/tasks/{t1['id']}/activity").get_json()["data"]
        assert len(act_logs) >= 2

        # Verify milestone completion automatically calculated to 50% (1 of 2 completed)
        ms_list = client.get(f"/api/v1/projects/{pid}/milestones").get_json()
        assert ms_list["data"][0]["progress"] == 50
        assert ms_list["overall_progress"] == 50

        # Dashboard summary reflects real counts
        dash = client.get(f"/api/v1/projects/{pid}/dashboard-summary").get_json()["data"]
        assert dash["task_counts"]["total"] == 2
        assert dash["task_counts"]["completed"] == 1
        assert dash["task_counts"]["pending"] == 1
        assert dash["milestone_stats"]["progress"] == 50
        assert len(dash["recent_documents"]) == 1

        # Clean up uploaded document
        assert client.delete(f"/api/documents/{doc_id}").status_code == 200
        assert client.get(f"/api/documents/{doc_id}/preview").status_code == 404


# =============================================================================
# 4. MIGRATION CONSISTENCY & FAILURE HANDLING TESTS
# =============================================================================

class TestMigrationAndErrorHandling:
    def test_migration_script_dry_run_and_apply_is_non_destructive(self):
        mock_db = mongomock.MongoClient()["academic_mentor_integration"]
        # Seed legacy mixed int/str student IDs & unnormalized email
        mock_db["users"].insert_one({
            "id": 42,
            "name": "Legacy Student",
            "email": "Legacy.Student@Gmail.Com ",
            "password_hash": "hash123",
        })
        mock_db["projects"].insert_one({
            "project_id": "proj_legacy_1",
            "student_id": 42,
            "project_title": "Legacy Research Project",
        })

        dry = run_migration(dry_run=True, db=mock_db)
        assert dry["dry_run"] is True
        assert dry["users_id_normalized"] >= 1
        # Dry run must NOT modify DB
        assert isinstance(mock_db["users"].find_one({"name": "Legacy Student"})["id"], int)

        applied = run_migration(dry_run=False, db=mock_db)
        assert applied["dry_run"] is False
        user_after = mock_db["users"].find_one({"email": "legacy.student@gmail.com"})
        proj_after = mock_db["projects"].find_one({"project_id": "proj_legacy_1"})
        assert user_after["id"] == "42"
        assert user_after["student_id"] == "42"
        assert proj_after["student_id"] == "42"

    def test_mongodb_unavailable_returns_503_cleanly(self, monkeypatch):
        set_custom_mongo_db(None)
        monkeypatch.setattr("services.mongodb_service.get_mongo_db", lambda: None)
        monkeypatch.setattr("repositories.user_repository.get_mongo_db", lambda: None)
        monkeypatch.setattr("routes.auth.user_repo._db", None)

        client = flask_app.test_client()
        resp = client.post("/api/v1/auth/login", json={"email": "test@gmail.com", "password": "Password123!"})
        assert resp.status_code == 503
        assert resp.get_json()["success"] is False

    def test_gemini_timeout_returns_504_on_report_generation(self, isolated_env, monkeypatch):
        client = flask_app.test_client()
        _register_and_login(client, "Timeout User", "timeout@gmail.com")
        pid = client.post(
            "/api/projects",
            json={"project_title": "Timeout Handling Test", "problem_statement": "Validate 504 timeout error response."},
        ).get_json()["data"]["project_id"]

        def _raise_timeout(*args, **kwargs):
            raise GroqTimeoutError("Groq API timed out cleanly.")

        monkeypatch.setattr("services.report_generator_service.generate_structured_completion", _raise_timeout)
        resp = client.post("/api/v1/reports/generate", json={"project_id": pid, "report_type": "synopsis"})
        assert resp.status_code == 504
        assert resp.get_json()["success"] is False
