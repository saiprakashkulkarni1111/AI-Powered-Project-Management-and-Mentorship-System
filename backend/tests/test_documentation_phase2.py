"""
Phase 2 Backend Tests for the AETHERIS Documentation Generation Agent:
- Flask routes & authentication enforcement (401)
- Strict student ownership isolation (403 / 404)
- Grounded MongoDB project context retrieval
- End-to-end generation for all 3 capabilities (synopsis, methodology, progress)
- Verified database progress metrics (zero AI number fabrication)
- Document persistence & versioning in `documentation_reports`
- Isolated Gemini token telemetry in `documentation_token_usage`
- Error handling (missing DOCUMENTATION_GEMINI_API_KEY, 401 auth, 429 rate limit, 400 invalid capability/JSON)
"""

from datetime import datetime, timezone
import json
import os
import sys
from types import SimpleNamespace
import uuid

from google.genai.errors import APIError
import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import set_db_override  # noqa: E402
from repositories.feasibility_repository import FeasibilityRepository  # noqa: E402
from repositories.scope_repository import ScopeRepository  # noqa: E402
from services import documentation_gemini_service as doc_gem  # noqa: E402
from services.documentation_gemini_service import DocumentationLLMResponse  # noqa: E402
from services.mongodb_service import init_mongo_indexes, set_custom_mongo_db  # noqa: E402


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
    init_mongo_indexes(db)
    monkeypatch.setattr(
        "repositories.document_repository.get_gridfs",
        lambda d=None: _MockGridFS(d if d is not None else db),
    )
    monkeypatch.setattr(
        "services.documentation_service.get_gridfs",
        lambda d=None: _MockGridFS(d if d is not None else db),
    )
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
    return res.get_json()["user"]


def _seed_project_with_records(client, db, student_id: str):
    proj_res = client.post(
        "/api/projects",
        json={
            "project_title": "AETHERIS Academic Copilot",
            "problem_statement": "Help students manage capstone feasibility, scope, and milestones.",
            "domain": "Artificial Intelligence & EdTech",
            "academic_level": "Undergraduate",
            "duration_weeks": 12,
            "team_size": 2,
            "selected_technologies": ["Python", "Flask", "React", "MongoDB"],
        },
    )
    assert proj_res.status_code == 201
    pid = proj_res.get_json()["data"]["project_id"]

    FeasibilityRepository(db=db).insert_report({
        "report_id": "feas_seed_01",
        "project_id": pid,
        "student_id": student_id,
        "project_title": "AETHERIS Academic Copilot",
        "report_version": 1,
        "verdict": "feasible",
        "feasibility_score": 8.8,
        "feasibility_report": {
            "refined_problem_statement": "AI-assisted capstone workflow and documentation system.",
            "concerns": ["LLM API latency during peak hours"],
        },
        "created_at": datetime.now(timezone.utc).isoformat(),
    })

    ScopeRepository(db=db).insert_report({
        "scope_report_id": "scope_seed_01",
        "project_id": pid,
        "student_id": student_id,
        "scope_version": 1,
        "scope_status": "completed",
        "generated_scope": {
            "project_overview": "Multi-agent mentorship and documentation platform.",
            "project_objectives": ["Automate feasibility checks", "Track milestone progress"],
            "core_modules": [{"module_name": "Documentation Agent", "description": "Generates academic reports"}],
            "functional_requirements": ["Export academic reports as PDF"],
            "non_functional_requirements": ["Enforce strict student isolation"],
            "in_scope_features": ["Synopsis, Methodology, Progress generation"],
            "out_of_scope_features": ["Automated grading"],
            "limitations": ["Requires internet for Gemini API"],
            "success_criteria": ["All unit tests passing"],
        },
        "created_at": datetime.now(timezone.utc).isoformat(),
    })

    # Seed 4 tasks (1 completed, 1 in_progress, 1 backlog, 1 delayed) and 2 milestones (100%, 40%)
    db[Config.MONGODB_COLLECTION_MILESTONES].insert_many([
        {"id": "ms_1", "project_id": pid, "student_id": student_id, "title": "Architecture", "status": "completed", "progress": 100},
        {"id": "ms_2", "project_id": pid, "student_id": student_id, "title": "Implementation", "status": "in_progress", "progress": 40},
    ])
    db[Config.MONGODB_COLLECTION_TASKS].insert_many([
        {"id": "task_1", "project_id": pid, "student_id": student_id, "milestone_id": "ms_1", "title": "Design schemas", "status": "completed", "is_delayed": False},
        {"id": "task_2", "project_id": pid, "student_id": student_id, "milestone_id": "ms_2", "title": "Build backend API", "status": "in_progress", "is_delayed": False},
        {"id": "task_3", "project_id": pid, "student_id": student_id, "milestone_id": "ms_2", "title": "Build frontend UI", "status": "backlog", "is_delayed": False},
        {"id": "task_4", "project_id": pid, "student_id": student_id, "milestone_id": "ms_2", "title": "Security audit", "status": "delayed", "is_delayed": True},
    ])
    return pid


def _mock_agent_gemini(monkeypatch):
    def _fake_completion(system_instruction, user_content, model_name=None, **_kwargs):
        if "CAPABILITY MODE: SYNOPSIS" in user_content:
            return DocumentationLLMResponse(
                text=json.dumps({
                    "project_title": "AETHERIS Academic Copilot",
                    "abstract": "Formal synopsis abstract grounded in project records.",
                    "introduction": "Academic capstones require structured planning and documentation.",
                    "problem_statement": "AI-assisted capstone workflow and documentation system.",
                    "objectives": ["Automate feasibility checks", "Track milestone progress"],
                    "proposed_solution": "Multi-agent Flask and React workspace backed by MongoDB Atlas.",
                    "project_scope": "Covers Synopsis, Methodology, and Progress generation.",
                    "proposed_methodology": "Agile iterative development with Pydantic validation.",
                    "system_requirements": ["Python", "Flask", "React", "MongoDB"],
                    "expected_outcomes": ["Academic deliverables exported as PDF"],
                    "limitations": ["Requires Gemini API key"],
                    "conclusion": "Provides grounded documentation support for capstone teams.",
                }),
                model="gemini-3.1-flash-lite",
                provider="google_gemini",
                prompt_tokens=500,
                completion_tokens=300,
                thoughts_tokens=0,
                total_tokens=800,
                latency_ms=650,
            )

        if "CAPABILITY MODE: METHODOLOGY" in user_content:
            return DocumentationLLMResponse(
                text=json.dumps({
                    "proposed_system_approach": "Modular REST API with dedicated Documentation Generation Agent.",
                    "development_methodology": "Agile Iterative workflow across 12 weeks.",
                    "system_architecture_description": "React UI communicates with Flask blueprint and MongoDB Atlas.",
                    "implementation_phases": ["Phase 1: Backend Agent", "Phase 2: Routes & Persistence"],
                    "module_design_breakdown": ["Documentation Agent: Handles 3 capabilities"],
                    "data_collection_and_processing": "Aggregates verified project, feasibility, scope, and task records.",
                    "testing_strategy": ["Pytest integration tests with mongomock"],
                    "evaluation_methodology": "Verify schema validity, grounding, and test pass rate.",
                    "expected_results": ["Accurate synopsis, methodology, and progress reports"],
                    "limitations": ["Dependent on external LLM latency"],
                }),
                model="gemini-3.1-flash-lite",
                provider="google_gemini",
                prompt_tokens=520,
                completion_tokens=340,
                thoughts_tokens=0,
                total_tokens=860,
                latency_ms=720,
            )

        # Progress Report: even if LLM includes extra bogus numbers, backend ignores them
        return DocumentationLLMResponse(
            text=json.dumps({
                "project_overview": "AETHERIS Academic Copilot is in the Implementation phase.",
                "reporting_period": "Weeks 1-4",
                "narrative_summary": "Architecture milestone is completed while Implementation is at 40% with one delayed task.",
                "challenges_and_blockers": ["Security audit task is currently delayed", "LLM API latency during peak hours"],
                "mentor_feedback_summary": "Aligned scope and backend architecture with faculty mentor.",
                "next_planned_activities": ["Resolve delayed security audit task", "Complete backend and frontend tasks"],
                "actual_progress_percentage": 99.9,  # Must NEVER overwrite DB-computed 70.0%
                "completed_tasks_count": 99,       # Must NEVER overwrite DB-computed 1
            }),
            model="gemini-3.1-flash-lite",
            provider="google_gemini",
            prompt_tokens=450,
            completion_tokens=210,
            thoughts_tokens=15,
            total_tokens=675,
            latency_ms=590,
        )

    monkeypatch.setattr("agents.documentation_agent.generate_documentation_completion", _fake_completion)


def test_documentation_health_and_unauthenticated_rejection(mock_db, monkeypatch):
    flask_app.config["TESTING"] = True
    monkeypatch.setenv("GEMINI_API_KEY", "shared-key-only")
    monkeypatch.delenv("DOCUMENTATION_GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(Config, "DOCUMENTATION_GEMINI_API_KEY", None, raising=False)

    with flask_app.test_client() as client:
        h1 = client.get("/api/v1/documentation/health")
        assert h1.status_code == 200
        assert h1.get_json()["gemini_configured"] is False

        monkeypatch.setenv("DOCUMENTATION_GEMINI_API_KEY", "doc-key-ready")
        h2 = client.get("/api/v1/documentation/health")
        assert h2.status_code == 200
        assert h2.get_json()["gemini_configured"] is True

        # Unauthenticated requests must be rejected with 401
        assert client.get("/api/v1/documentation/projects/proj_x/context").status_code == 401
        assert client.post("/api/v1/documentation/generate", json={"project_id": "p", "capability": "synopsis"}).status_code == 401
        assert client.get("/api/v1/documentation/projects/proj_x").status_code == 401
        assert client.get("/api/v1/documentation/docgen_123").status_code == 401
        assert client.get("/api/v1/documentation/token-usage").status_code == 401


def test_all_three_capabilities_versioning_and_token_tracking(mock_db, monkeypatch):
    flask_app.config["TESTING"] = True
    _mock_agent_gemini(monkeypatch)

    with flask_app.test_client() as client_a:
        user_a = _register_user(client_a, "Alice Doc", "alice.doc@example.com")
        pid = _seed_project_with_records(client_a, mock_db, user_a["id"])

        # 1. Pre-hydrated context retrieval
        ctx_res = client_a.get(f"/api/v1/documentation/projects/{pid}/context")
        assert ctx_res.status_code == 200
        ctx_data = ctx_res.get_json()["data"]
        assert ctx_data["readiness"]["has_feasibility"] is True
        assert ctx_data["readiness"]["has_scope"] is True
        assert ctx_data["readiness"]["has_milestones"] is True
        assert ctx_data["readiness"]["has_tasks"] is True
        assert ctx_data["verified_metrics"]["total_tasks"] == 4
        assert ctx_data["verified_metrics"]["delayed_tasks_count"] == 1

        # 2. Generate Synopsis v1
        syn1 = client_a.post(
            "/api/v1/documentation/generate",
            json={
                "project_id": pid,
                "capability": "synopsis",
                "inputs": {"academic_style": "IEEE Technical", "detail_level": "standard"},
            },
        )
        assert syn1.status_code == 201, syn1.get_json()
        syn1_doc = syn1.get_json()["data"]
        assert syn1_doc["version"] == 1
        assert syn1_doc["capability"] == "synopsis"
        assert syn1_doc["agent_name"] == "Documentation Generation Agent"
        assert syn1_doc["llm_metadata"]["total_tokens"] == 800

        # 3. Generate Methodology v1
        meth1 = client_a.post(
            "/api/v1/documentation/generate",
            json={
                "project_id": pid,
                "capability": "methodology",
                "inputs": {"research_or_sdlc_model": "Agile Iterative"},
            },
        )
        assert meth1.status_code == 201
        meth1_doc = meth1.get_json()["data"]
        assert meth1_doc["version"] == 1
        assert meth1_doc["capability"] == "methodology"
        assert meth1_doc["llm_metadata"]["total_tokens"] == 860

        # 4. Generate Progress Report v1 — verify DB metrics override bogus AI figures
        prog1 = client_a.post(
            "/api/v1/documentation/generate",
            json={
                "project_id": pid,
                "capability": "progress",
                "inputs": {"reporting_period_label": "Weeks 1-4"},
            },
        )
        assert prog1.status_code == 201
        prog1_doc = prog1.get_json()["data"]
        assert prog1_doc["version"] == 1
        vm = prog1_doc["sections"]["verified_metrics_summary"]
        # MilestoneRepository recalculates ms_1=100% (1 completed task) and ms_2=17% ((50+0+0)/3) -> 58.5% avg;
        # Tasks: 1 of 4 completed => 25.0%, 1 in_progress, 1 pending, 1 delayed
        assert vm["actual_progress_percentage"] == 58.5
        assert vm["task_progress_percentage"] == 25.0
        assert vm["completed_tasks_count"] == 1
        assert vm["in_progress_tasks_count"] == 1
        assert vm["pending_tasks_count"] == 1
        assert vm["delayed_tasks_count"] == 1
        assert vm["completed_milestones_count"] == 1

        # 5. Regenerate Synopsis -> v2 (v1 preserved)
        syn2 = client_a.post(
            "/api/v1/documentation/generate",
            json={"project_id": pid, "capability": "synopsis", "inputs": {"detail_level": "comprehensive"}},
        )
        assert syn2.status_code == 201
        assert syn2.get_json()["data"]["version"] == 2

        list_syn = client_a.get(f"/api/v1/documentation/projects/{pid}?capability=synopsis")
        assert list_syn.status_code == 200
        assert list_syn.get_json()["count"] == 2
        assert [d["version"] for d in list_syn.get_json()["data"]] == [2, 1]

        single_doc = client_a.get(f"/api/v1/documentation/{syn1_doc['doc_id']}")
        assert single_doc.status_code == 200
        assert single_doc.get_json()["data"]["version"] == 1

        # 6. Verify isolated `documentation_token_usage` collection & endpoint
        tok_res = client_a.get(f"/api/v1/documentation/token-usage?project_id={pid}")
        assert tok_res.status_code == 200
        tok_data = tok_res.get_json()["data"]
        assert tok_data["summary"]["call_count"] == 4
        assert tok_data["summary"]["total_tokens"] == (800 + 860 + 675 + 800)
        assert tok_data["summary"]["by_capability"]["synopsis"]["calls"] == 2
        assert tok_data["summary"]["by_capability"]["methodology"]["calls"] == 1
        assert tok_data["summary"]["by_capability"]["progress"]["calls"] == 1
        assert mock_db[Config.MONGODB_COLLECTION_DOCUMENTATION_TOKEN_USAGE].count_documents({}) == 4

    # 7. Student B isolation check
    with flask_app.test_client() as client_b:
        _register_user(client_b, "Bob Intruder", "bob.doc@example.com")
        assert client_b.get(f"/api/v1/documentation/projects/{pid}/context").status_code == 403
        assert client_b.post("/api/v1/documentation/generate", json={"project_id": pid, "capability": "synopsis"}).status_code == 403
        assert client_b.get(f"/api/v1/documentation/projects/{pid}").status_code == 403
        assert client_b.get(f"/api/v1/documentation/{syn1_doc['doc_id']}").status_code == 403
        assert client_b.get(f"/api/v1/documentation/token-usage?project_id={pid}").status_code == 403


def test_error_handling_missing_key_rate_limit_auth_and_invalid_responses(mock_db, monkeypatch):
    flask_app.config["TESTING"] = True

    with flask_app.test_client() as client:
        user = _register_user(client, "Error Tester", "err.doc@example.com")
        pid = _seed_project_with_records(client, mock_db, user["id"])

        # Invalid capability -> 400
        bad_cap = client.post(
            "/api/v1/documentation/generate",
            json={"project_id": pid, "capability": "unknown_doc"},
        )
        assert bad_cap.status_code == 400

        # Missing DOCUMENTATION_GEMINI_API_KEY (even with shared GEMINI_API_KEY set) -> 503
        monkeypatch.setenv("GEMINI_API_KEY", "shared-key-ignored")
        monkeypatch.delenv("DOCUMENTATION_GEMINI_API_KEY", raising=False)
        monkeypatch.setattr(Config, "DOCUMENTATION_GEMINI_API_KEY", None, raising=False)
        missing_key = client.post(
            "/api/v1/documentation/generate",
            json={"project_id": pid, "capability": "synopsis"},
        )
        assert missing_key.status_code == 503
        assert missing_key.get_json()["code"] == "DOCUMENTATION_GEMINI_NOT_CONFIGURED"

        # Rate limit (429) -> 429
        monkeypatch.setenv("DOCUMENTATION_GEMINI_API_KEY", "doc-key-valid")
        monkeypatch.setenv("DOCUMENTATION_GEMINI_RETRY_ATTEMPTS", "0")
        monkeypatch.setattr(
            doc_gem,
            "get_documentation_gemini_client",
            lambda: SimpleNamespace(
                models=SimpleNamespace(
                    generate_content=lambda **_kw: (_ for _ in ()).throw(
                        APIError(429, {"error": {"message": "Quota exceeded"}}, None)
                    )
                )
            ),
        )
        rate_res = client.post(
            "/api/v1/documentation/generate",
            json={"project_id": pid, "capability": "methodology"},
        )
        assert rate_res.status_code == 429
        assert rate_res.get_json()["code"] == "DOCUMENTATION_GEMINI_RATE_LIMIT"

        # Invalid API key (401) -> 401
        monkeypatch.setattr(
            doc_gem,
            "get_documentation_gemini_client",
            lambda: SimpleNamespace(
                models=SimpleNamespace(
                    generate_content=lambda **_kw: (_ for _ in ()).throw(
                        APIError(401, {"error": {"message": "API_KEY_INVALID"}}, None)
                    )
                )
            ),
        )
        auth_res = client.post(
            "/api/v1/documentation/generate",
            json={"project_id": pid, "capability": "progress"},
        )
        assert auth_res.status_code == 401
        assert auth_res.get_json()["code"] == "DOCUMENTATION_GEMINI_AUTH_ERROR"

        # Malformed LLM JSON -> 400
        monkeypatch.setattr(
            "agents.documentation_agent.generate_documentation_completion",
            lambda *_a, **_kw: DocumentationLLMResponse(
                text="not valid json at all",
                model="gemini-3.1-flash-lite",
                provider="google_gemini",
                prompt_tokens=50,
                completion_tokens=10,
                thoughts_tokens=0,
                total_tokens=60,
                latency_ms=100,
            ),
        )
        bad_json = client.post(
            "/api/v1/documentation/generate",
            json={"project_id": pid, "capability": "synopsis"},
        )
        assert bad_json.status_code == 400


def test_pymongo_database_truthiness_guard_for_context_and_generation(mock_db, monkeypatch):
    """
    Reproduces real PyMongo Database behavior where `bool(db)` raises NotImplementedError.
    Verifies DocumentationService context hydration and all 3 capabilities resolve owned projects,
    report missing related records cleanly, and reject invalid project IDs with 404.
    """
    from services.documentation_service import DocumentationService

    class _NoBoolDatabaseProxy:
        def __init__(self, inner):
            self._inner = inner

        def __bool__(self):
            raise NotImplementedError(
                "Database objects do not implement truth value testing or bool(). "
                "Please compare with None instead: database is not None"
            )

        def __getitem__(self, name):
            return self._inner[name]

        def __getattr__(self, name):
            return getattr(self._inner, name)

    flask_app.config["TESTING"] = True
    _mock_agent_gemini(monkeypatch)
    guarded_db = _NoBoolDatabaseProxy(mock_db)

    with flask_app.test_client() as client:
        user = _register_user(client, "Health Tester", "health.doc@example.com")
        pid = _seed_project_with_records(client, mock_db, user["id"])

        # Direct service verification with PyMongo-strict bool guard
        svc = DocumentationService(db=guarded_db)
        summary = svc.get_project_context_summary(pid, user["id"])
        assert summary["project_id"] == pid
        assert summary["project_title"] == "AETHERIS Academic Copilot"
        assert summary["domain"] == "Artificial Intelligence & EdTech"
        assert summary["academic_level"] == "Undergraduate"
        assert summary["selected_technologies"] == ["Python", "Flask", "React", "MongoDB"]
        assert summary["readiness"] == {
            "has_feasibility": True,
            "has_scope": True,
            "has_milestones": True,
            "has_tasks": True,
        }
        assert summary["verified_metrics"]["total_tasks"] == 4

        # Invalid project ID must raise 404 FileNotFoundError
        with pytest.raises(FileNotFoundError):
            svc.get_project_context_summary("proj_does_not_exist_999", user["id"])

        # Project with missing related records & optional fields must return False readiness and no fabricated defaults
        bare_pid = f"proj_bare_{uuid.uuid4().hex[:8]}"
        mock_db[Config.MONGODB_COLLECTION_PROJECTS].insert_one({
            "project_id": bare_pid,
            "student_id": user["id"],
            "project_title": "Bare Healthcare Study",
            "problem_statement": "Minimal problem statement.",
        })
        bare_summary = svc.get_project_context_summary(bare_pid, user["id"])
        assert bare_summary["project_title"] == "Bare Healthcare Study"
        assert bare_summary["domain"] == ""
        assert bare_summary["academic_level"] == "Undergraduate"  # from persisted users record
        mock_db[Config.MONGODB_COLLECTION_USERS].update_one(
            {"student_id": user["id"]}, {"$unset": {"academic_level": ""}}
        )
        bare_summary_no_lvl = svc.get_project_context_summary(bare_pid, user["id"])
        assert bare_summary_no_lvl["academic_level"] == ""
        assert bare_summary["readiness"] == {
            "has_feasibility": False,
            "has_scope": False,
            "has_milestones": False,
            "has_tasks": False,
        }

        # All 3 generators must hydrate and succeed against guarded_db
        for cap in ("synopsis", "methodology", "progress"):
            generated = svc.generate_document(pid, user["id"], cap, {})
            assert generated["capability"] == cap
            assert generated["project_id"] == pid

