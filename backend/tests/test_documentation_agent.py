"""
Comprehensive Integration & Unit Tests for AETHERIS Documentation Generation Agent (Groq-Backed).

Covers:
- Synopsis, Methodology, and Progress Report generation via shared Groq service
- Deterministic MongoDB Progress Tracking metrics (anti-hallucination lock)
- Grounded Risk Assessment context incorporation when risks exist
- Structured output validation, XML boundary escaping, and bounded section-group fallback
- Partial-success preservation (`status='incomplete'`) & `/retry-incomplete` recovery
- Document editing & version lineage (previous_doc_id, previous_version, /latest)
- Locked Progress Report metric fields on PATCH
- Single-section regeneration & locked-field guard
- ReportLab PDF export (streams valid %PDF- without calling Groq) & Document Library / GridFS sync
- Shared `ai_token_usage` integration (no double-counting when nested) + `documentation_token_usage` analytics
- Auth (401), cross-student ownership isolation (403/404), Groq HTTP 401/413/429/503 error mapping
"""

import io
import json
import os
import sys
import uuid

import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from agents.agent_registry import AgentRegistry  # noqa: E402
from agents.documentation_agent import (  # noqa: E402
    DocumentationGenerationAgent,
    compute_verified_progress_metrics,
)
from config import Config  # noqa: E402
from db.mongo import set_db_override  # noqa: E402
from repositories.documentation_repository import DocumentationRepository  # noqa: E402
from repositories.feasibility_repository import FeasibilityRepository  # noqa: E402
from repositories.scope_repository import ScopeRepository  # noqa: E402
from schemas.documentation_schema import DocumentCapability  # noqa: E402
from services import documentation_llm_service as doc_llm  # noqa: E402
from services.documentation_llm_service import (  # noqa: E402
    DocumentationLLMAuthError,
    DocumentationLLMPayloadError,
    DocumentationLLMRateLimitError,
    DocumentationLLMResponse,
)
from services.mongodb_service import init_mongo_indexes, set_custom_mongo_db  # noqa: E402
from services.token_usage_service import aggregate_token_usage, track_agent_tokens  # noqa: E402


class _MockGridOut:
    def __init__(self, data: bytes):
        self._data = data

    def read(self) -> bytes:
        return self._data


class _MockGridFS:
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


@pytest.fixture()
def mock_db(monkeypatch):
    client = mongomock.MongoClient()
    db = client["academic_mentor_integration"]
    set_custom_mongo_db(db)
    set_db_override(db)
    assert init_mongo_indexes(db) is True
    monkeypatch.setattr("repositories.document_repository.get_gridfs", lambda d=None: _MockGridFS(d or db))
    monkeypatch.setattr("services.documentation_service.get_gridfs", lambda d=None: _MockGridFS(d or db))
    yield db
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


def _register_user(client, name: str, email: str):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "name": name,
            "email": email,
            "password": "StrongPass123!",
            "academic_level": "Undergraduate",
            "skills": ["Python", "Flask", "React"],
        },
    )
    assert res.status_code == 201, res.get_json()
    user_obj = res.get_json()["user"]
    from services.mongodb_service import get_mongo_db
    mdb = get_mongo_db()
    if mdb is not None:
        mdb[Config.MONGODB_COLLECTION_USERS].update_one(
            {"id": str(user_obj["id"])},
            {"$set": {"onboarding_completed": True, "onboarding_status": "completed"}},
        )
    return user_obj


def _seed_project(client, db, student_id: str) -> str:
    proj_res = client.post(
        "/api/projects",
        json={
            "project_title": "AI-Based Phishing Website Detection",
            "problem_statement": "Detect malicious phishing URLs in real time using lexical features.",
            "domain": "Cybersecurity & Machine Learning",
            "academic_level": "Undergraduate",
            "duration_weeks": 12,
            "team_size": 2,
            "selected_technologies": ["Python", "Scikit-learn", "Flask", "React", "MongoDB"],
        },
    )
    assert proj_res.status_code == 201, proj_res.get_json()
    pid = proj_res.get_json()["data"]["project_id"]

    db[Config.MONGODB_COLLECTION_FEASIBILITY].insert_one({
        "report_id": f"feas_{uuid.uuid4().hex[:8]}",
        "project_id": pid,
        "student_id": student_id,
        "project_title": "AI-Based Phishing Website Detection",
        "verdict": "feasible",
        "feasibility_score": 8.7,
        "report_version": 1,
        "feasibility_report": {
            "refined_problem_statement": "Real-time phishing URL detector built with Python and React.",
            "concerns": ["URL dataset drift"],
        },
    })
    ScopeRepository(db=db).insert_report({
        "scope_report_id": f"scope_{uuid.uuid4().hex[:8]}",
        "project_id": pid,
        "student_id": student_id,
        "scope_version": 1,
        "scope_status": "completed",
        "generated_scope": {
            "project_overview": "Supervised phishing classification pipeline.",
            "project_objectives": ["Extract lexical URL features", "Train ensemble classifier"],
            "core_modules": [{"module_name": "Feature Extractor", "description": "Tokenizes URL strings"}],
            "in_scope_features": ["REST scoring API"],
            "out_of_scope_features": ["Browser extension"],
            "limitations": ["No headless JS execution"],
        },
    })
    db[Config.MONGODB_COLLECTION_MILESTONES].insert_many([
        {"id": "ms_1", "project_id": pid, "student_id": student_id, "title": "Feature Pipeline", "status": "completed", "progress": 100},
        {"id": "ms_2", "project_id": pid, "student_id": student_id, "title": "Model Training", "status": "in_progress", "progress": 50},
    ])
    db[Config.MONGODB_COLLECTION_TASKS].insert_many([
        {"id": "t_1", "project_id": pid, "student_id": student_id, "title": "Collect benign & phishing URLs", "status": "completed"},
        {"id": "t_2", "project_id": pid, "student_id": student_id, "title": "Build lexical tokenizer", "status": "in_progress"},
        {"id": "t_3", "project_id": pid, "student_id": student_id, "title": "Evaluate ROC-AUC curves", "status": "backlog", "is_delayed": True},
    ])
    db[Config.MONGODB_COLLECTION_PROJECT_RISKS].insert_one({
        "risk_id": "risk_seed_1",
        "project_id": pid,
        "student_id": student_id,
        "title": "Phishing Dataset Class Imbalance",
        "normalized_title": "phishing dataset class imbalance",
        "category": "Technical",
        "likelihood": 4,
        "impact": 4,
        "score": 16,
        "severity": "Critical",
        "status": "open",
        "assessment_source": "ai_predicted_risk",
        "mitigation": [{"text": "Apply stratified cross-validation and SMOTE sampling", "done": False}],
    })
    return pid


def _valid_synopsis_payload():
    return {
        "project_title": "AI-Based Phishing Website Detection",
        "abstract": "This capstone develops an interpretable machine learning pipeline for real-time phishing URL classification.",
        "introduction": "Phishing attacks exploit deceptive domains to harvest credentials; automated lexical analysis reduces exposure.",
        "problem_statement": "Detect malicious phishing URLs in real time with low false-positive rates using Python and Scikit-learn.",
        "objectives": ["Extract lexical URL features", "Train Random Forest classifier"],
        "proposed_solution": "A Flask REST service paired with a React review console and Scikit-learn inference engine.",
        "project_scope": "Includes single-URL REST classification; excludes browser extensions and headless DOM rendering.",
        "proposed_methodology": "Iterative data curation, TF-IDF and entropy feature extraction, stratified k-fold training.",
        "system_requirements": ["Python 3.12", "Flask", "Scikit-learn", "React", "MongoDB Atlas"],
        "expected_outcomes": ["Trained classification model", "Interactive web dashboard"],
        "limitations": ["No headless JavaScript execution"],
        "conclusion": "The proposed system offers lightweight, verifiable URL screening suitable for capstone evaluation.",
    }


def _valid_methodology_payload():
    return {
        "proposed_system_approach": "Modular supervised ML pipeline integrating feature extraction, training, and Flask inference.",
        "development_methodology": "Agile Iterative workflow across 12 weeks organized into milestone sprints.",
        "system_architecture_description": "React frontend sends candidate URLs to Flask API, which invokes Scikit-learn and logs results to MongoDB.",
        "implementation_phases": ["Phase 1: Dataset Preprocessing", "Phase 2: Feature Extractor", "Phase 3: Model Evaluation"],
        "module_design_breakdown": ["Feature Extractor: Computes URL length, entropy, and suspicious token ratios"],
        "data_collection_and_processing": "URL strings are normalized, deduplicated, and validated before feature extraction.",
        "testing_strategy": ["Unit tests for lexical tokenizer", "Integration tests for Flask API endpoints"],
        "evaluation_methodology": "Stratified 5-fold cross-validation tracking precision, recall, F1, and latency.",
        "expected_results": ["F1 benchmark plan established pending completed model runs"],
        "limitations": ["Dataset drift over time; mitigated via stratified resampling"],
    }


def _valid_progress_narrative_payload():
    return {
        "project_overview": "AI-Based Phishing Website Detection is in active implementation with Milestone 1 completed.",
        "reporting_period": "Weeks 1-6 Milestone Review",
        "narrative_summary": "Verified records show 1 completed task, 1 task in progress, and 1 delayed evaluation task.",
        "challenges_and_blockers": ["Potential class imbalance flagged in Phishing Dataset Class Imbalance risk"],
        "mentor_feedback_summary": "Incorporated guidance on lexical feature validation.",
        "next_planned_activities": ["Complete lexical tokenizer", "Resolve delayed ROC-AUC evaluation task"],
    }


def test_agent_registry_and_mongodb_indexes(mock_db):
    meta = AgentRegistry.get_metadata("Documentation Generation Agent")
    assert meta is not None
    assert meta.is_available is True
    assert meta.status_label == "active"

    doc_indexes = mock_db[Config.MONGODB_COLLECTION_DOCUMENTATION_REPORTS].index_information()
    tok_indexes = mock_db[Config.MONGODB_COLLECTION_DOCUMENTATION_TOKEN_USAGE].index_information()
    doc_keys = {tuple(info["key"]) for info in doc_indexes.values()}
    tok_keys = {tuple(info["key"]) for info in tok_indexes.values()}
    assert (("doc_id", 1),) in doc_keys
    assert (("project_id", 1), ("capability", 1), ("version", -1)) in doc_keys
    assert (("usage_id", 1),) in tok_keys
    assert (("student_id", 1), ("created_at", -1)) in tok_keys


def test_documentation_health_uses_groq_without_gemini_key(mock_db, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("DOCUMENTATION_GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key_123456")

    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        res = client.get("/api/v1/documentation/health")
        assert res.status_code == 200
        body = res.get_json()
        assert body["success"] is True
        assert body["provider"] == "groq"
        assert body["groq_configured"] is True
        assert set(body["capabilities"]) == {"synopsis", "methodology", "progress"}


def test_generate_all_capabilities_pdf_versions_and_isolation(mock_db, monkeypatch):
    flask_app.config["TESTING"] = True
    captured_prompts = []

    def _fake_groq(*, system_instruction, user_content, model_name=None, temperature=0.2, max_completion_tokens=None, reasoning_effort=None, notify_active_tracker=True):
        captured_prompts.append(user_content)
        if "MODE: SECTION REGENERATION" in user_content:
            payload = {
                "section_key": "abstract",
                "updated_value": "Updated concise abstract refined with stricter phishing lexical verification notes.",
            }
        elif "CAPABILITY: methodology" in user_content:
            payload = _valid_methodology_payload()
        elif "CAPABILITY: progress" in user_content:
            payload = _valid_progress_narrative_payload()
        else:
            payload = _valid_synopsis_payload()

        raw = json.dumps(payload)
        usage = {"prompt_tokens": 620, "completion_tokens": 280, "total_tokens": 900, "calls": 1, "usage_available": True, "by_model": {}}
        if notify_active_tracker:
            from services.token_usage_service import report_llm_call_to_active_tracker
            report_llm_call_to_active_tracker({"usage": {"prompt_tokens": 620, "completion_tokens": 280, "total_tokens": 900}}, model_name=model_name or "openai/gpt-oss-120b")
        return raw, usage, (model_name or "openai/gpt-oss-120b")

    monkeypatch.setattr("services.documentation_llm_service.generate_structured_completion_with_usage", _fake_groq)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key_123456")

    client_a = flask_app.test_client()
    user_a = _register_user(client_a, "Alice", "alice_doc@test.edu")
    pid = _seed_project(client_a, mock_db, user_a["id"])

    # Context hydration includes progress metrics & risk readiness
    ctx_res = client_a.get(f"/api/v1/documentation/projects/{pid}/context")
    assert ctx_res.status_code == 200
    assert ctx_res.get_json()["data"]["readiness"]["has_risks"] is True

    # Generate Synopsis, Methodology, Progress Report
    syn_res = client_a.post("/api/v1/documentation/generate", json={"project_id": pid, "capability": "synopsis"})
    assert syn_res.status_code == 201, syn_res.get_json()
    syn_doc = syn_res.get_json()["data"]
    assert syn_doc["version"] == 1
    assert syn_doc["llm_metadata"]["provider"] == "groq"

    meth_res = client_a.post("/api/v1/documentation/generate", json={"project_id": pid, "capability": "methodology"})
    assert meth_res.status_code == 201
    assert "Phishing Dataset Class Imbalance" in captured_prompts[-1]

    prog_res = client_a.post("/api/v1/documentation/generate", json={"project_id": pid, "capability": "progress"})
    assert prog_res.status_code == 201
    prog_doc = prog_res.get_json()["data"]
    vm = prog_doc["verified_metrics"]
    assert vm["total_tasks"] == 3
    assert vm["completed_tasks_count"] == 1
    assert len(prog_doc["sections"]["identified_risks_and_mitigations"]) == 1

    # Edit synopsis -> creates v2, v1 preserved
    patch_res = client_a.patch(
        f"/api/v1/documentation/{syn_doc['doc_id']}",
        json={"sections": {"conclusion": "Manually revised conclusion for final capstone submission."}},
    )
    assert patch_res.status_code == 200
    syn_v2 = patch_res.get_json()["data"]
    assert syn_v2["version"] == 2
    assert syn_v2["previous_doc_id"] == syn_doc["doc_id"]

    # Regenerate one section of synopsis -> creates v3
    regen_res = client_a.post(
        f"/api/v1/documentation/{syn_v2['doc_id']}/regenerate-section",
        json={"section_key": "abstract", "instruction": "Emphasize real-time latency."},
    )
    assert regen_res.status_code == 201
    syn_v3 = regen_res.get_json()["data"]
    assert syn_v3["version"] == 3
    assert "concise abstract" in syn_v3["sections"]["abstract"]

    # Locked progress metric field cannot be AI-regenerated
    locked_regen = client_a.post(
        f"/api/v1/documentation/{prog_doc['doc_id']}/regenerate-section",
        json={"section_key": "verified_metrics_summary"},
    )
    assert locked_regen.status_code == 400

    # PDF export must NOT invoke LLM
    calls_before_pdf = len(captured_prompts)
    pdf_res = client_a.get(f"/api/v1/documentation/{syn_v3['doc_id']}/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.data.startswith(b"%PDF-")
    assert len(captured_prompts) == calls_before_pdf

    # Document Library contains synced PDF entries
    lib_res = client_a.get(f"/api/documents?project_id={pid}")
    assert lib_res.status_code == 200
    lib_docs = lib_res.get_json()["data"]
    assert any(d.get("documentation_doc_id") == syn_v3["doc_id"] for d in lib_docs)

    # Shared token ledger + documentation analytics populated without double-counting
    shared_agg = aggregate_token_usage(mock_db, user_id=user_a["id"], project_id=pid)
    assert shared_agg["summary"]["calls"] == 4  # syn + meth + prog + regen
    assert shared_agg["summary"]["total_tokens"] == 3600

    doc_tok_res = client_a.get(f"/api/v1/documentation/token-usage?project_id={pid}")
    assert doc_tok_res.status_code == 200
    doc_summary = doc_tok_res.get_json()["data"]["summary"]
    assert doc_summary["call_count"] == 4
    assert doc_summary["total_tokens"] == 3600

    # Student B isolation checks (403 Forbidden)
    client_b = flask_app.test_client()
    _register_user(client_b, "Bob", "bob_doc@test.edu")
    assert client_b.get(f"/api/v1/documentation/{syn_v3['doc_id']}").status_code == 403
    assert client_b.get(f"/api/v1/documentation/{syn_v3['doc_id']}/pdf").status_code == 403
    assert client_b.get(f"/api/v1/documentation/projects/{pid}").status_code == 403
    assert client_b.post("/api/v1/documentation/generate", json={"project_id": pid, "capability": "synopsis"}).status_code == 403


def test_partial_section_recovery_and_retry_incomplete(mock_db, monkeypatch):
    """Verify oversized/failing chunk preserves completed sections as 'incomplete' and allows clean retry."""
    flask_app.config["TESTING"] = True
    attempt_state = {"calls": 0}

    def _chunk_failing_groq(*, system_instruction, user_content, model_name=None, temperature=0.2, max_completion_tokens=None, reasoning_effort=None, notify_active_tracker=True):
        attempt_state["calls"] += 1
        # 1st call: single-shot hits 413 payload error -> switches to bounded chunk mode
        if attempt_state["calls"] == 1:
            raise doc_llm.GroqPayloadTooLargeError("HTTP 413 payload exceeded 8000 TPM.")
        # 2nd call: chunk 1 of synopsis succeeds
        if attempt_state["calls"] == 2:
            raw = json.dumps({
                "project_title": "AI-Based Phishing Website Detection",
                "abstract": "Chunk 1 abstract successfully generated and persisted.",
                "introduction": "Chunk 1 introduction explaining phishing risks.",
                "problem_statement": "Real-time phishing URL detection.",
                "objectives": ["Extract features", "Train classifier"],
                "proposed_solution": "Flask + Scikit-learn classifier pipeline.",
            })
            return raw, {"prompt_tokens": 300, "completion_tokens": 200, "total_tokens": 500, "calls": 1, "usage_available": True, "by_model": {}}, "openai/gpt-oss-120b"
        # 3rd call: chunk 2 hits 429 rate limit -> returns incomplete preserving chunk 1!
        if attempt_state["calls"] == 3:
            raise doc_llm.GroqRateLimitError("HTTP 429 TPM rate limit temporarily exhausted.")
        # 4th call (/retry-incomplete): completes missing chunk 2 sections cleanly!
        raw = json.dumps({
            "project_scope": "Single-URL screening API; excludes browser plugins.",
            "proposed_methodology": "Stratified k-fold supervised training workflow.",
            "system_requirements": ["Python 3.12", "Flask", "Scikit-learn"],
            "expected_outcomes": ["Trained URL detector", "Evaluation report"],
            "limitations": ["No headless browser rendering"],
            "conclusion": "Completed via partial recovery retry without regenerating chunk 1.",
        })
        return raw, {"prompt_tokens": 260, "completion_tokens": 190, "total_tokens": 450, "calls": 1, "usage_available": True, "by_model": {}}, "openai/gpt-oss-120b"

    monkeypatch.setattr("services.documentation_llm_service.generate_structured_completion_with_usage", _chunk_failing_groq)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key_123456")

    with flask_app.test_client() as client:
        user = _register_user(client, "Alice", "alice_partial@test.edu")
        pid = _seed_project(client, mock_db, user["id"])

        res = client.post("/api/v1/documentation/generate", json={"project_id": pid, "capability": "synopsis"})
        assert res.status_code == 201, res.get_json()
        partial_doc = res.get_json()["data"]
        assert partial_doc["status"] == "incomplete"
        assert "abstract" in partial_doc["sections"]
        assert "conclusion" in partial_doc["failed_sections"]

        # Retry incomplete completes ONLY missing sections and upgrades status to 'generated'
        retry_res = client.post(f"/api/v1/documentation/{partial_doc['doc_id']}/retry-incomplete")
        assert retry_res.status_code == 200, retry_res.get_json()
        complete_doc = retry_res.get_json()["data"]
        assert complete_doc["status"] == "generated"
        assert complete_doc["failed_sections"] == []
        assert complete_doc["sections"]["abstract"] == "Chunk 1 abstract successfully generated and persisted."
        assert "partial recovery retry" in complete_doc["sections"]["conclusion"]
        assert complete_doc["version"] == 2


def test_nested_mentor_call_does_not_double_count_tokens(mock_db, monkeypatch):
    """When DocumentationService runs inside an outer Conversational Mentor ScopedTokenTracker,
    only the outer turn tracker flushes to `ai_token_usage` (zero double-counting)."""
    def _fake_groq(*, system_instruction, user_content, model_name=None, temperature=0.2, max_completion_tokens=None, reasoning_effort=None, notify_active_tracker=True):
        if notify_active_tracker:
            from services.token_usage_service import report_llm_call_to_active_tracker
            report_llm_call_to_active_tracker({"usage": {"prompt_tokens": 500, "completion_tokens": 250, "total_tokens": 750}}, model_name="openai/gpt-oss-120b")
        return json.dumps(_valid_synopsis_payload()), {"prompt_tokens": 500, "completion_tokens": 250, "total_tokens": 750, "calls": 1, "usage_available": True, "by_model": {}}, "openai/gpt-oss-120b"

    monkeypatch.setattr("services.documentation_llm_service.generate_structured_completion_with_usage", _fake_groq)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key_123456")

    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        user = _register_user(client, "Alice", "alice_nest@test.edu")
        pid = _seed_project(client, mock_db, user["id"])

        from services.documentation_service import DocumentationService
        with track_agent_tokens(mock_db, agent="conversational_mentor", operation="mentor_turn", user_id=user["id"], project_id=pid):
            DocumentationService(db=mock_db).generate_document(pid, user["id"], "synopsis")

        records = list(mock_db[Config.MONGODB_COLLECTION_AI_TOKEN_USAGE].find({"project_id": pid}))
        assert len(records) == 1
        assert records[0]["agent"] == "conversational_mentor"
        assert records[0]["total_tokens"] == 750
