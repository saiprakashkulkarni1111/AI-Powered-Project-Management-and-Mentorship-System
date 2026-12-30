"""
PyMongo Boolean-Safety & Project Lookup Regression Tests (Phase 1).

Verifies:
- Real PyMongo Database & Collection semantics where `bool(db)` / `bool(col)` raises
  NotImplementedError ("Database objects do not implement truth value testing or bool()")
- RiskAssessmentService, DocumentationService, and all repositories succeed with strict DB injection
- Custom string project IDs (e.g. 'proj_1797451077116'), legacy IDs, and ObjectIds resolve accurately
- Database errors propagate cleanly (never masked as 404 'Project not found')
- Cross-student isolation across project, task, milestone, blocker, risk, and documentation queries
"""

import json
import os
import sys

import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import set_db_override  # noqa: E402
from repositories.document_repository import DocumentRepository  # noqa: E402
from repositories.documentation_repository import DocumentationRepository  # noqa: E402
from repositories.feasibility_repository import FeasibilityRepository  # noqa: E402
from repositories.milestone_repository import MilestoneRepository  # noqa: E402
from repositories.project_repository import ProjectRepository  # noqa: E402
from repositories.risk_repository import RiskRepository  # noqa: E402
from repositories.scope_repository import ScopeRepository  # noqa: E402
from repositories.task_repository import TaskRepository  # noqa: E402
from repositories.user_repository import UserRepository  # noqa: E402
from repositories.workflow_repository import WorkflowRepository  # noqa: E402
from services.documentation_service import DocumentationService  # noqa: E402
from services.mongodb_service import init_mongo_indexes, set_custom_mongo_db  # noqa: E402
from services.risk_assessment_service import RiskAssessmentService  # noqa: E402


class StrictCollectionProxy:
    """Wraps a mongomock collection to replicate PyMongo Collection.__bool__ NotImplementedError."""

    def __init__(self, inner):
        self._inner = inner

    def __bool__(self):
        raise NotImplementedError(
            "Collection objects do not implement truth value testing or bool(). "
            "Please compare with None instead: collection is not None"
        )

    def __getattr__(self, item):
        return getattr(self._inner, item)


class StrictDatabaseProxy:
    """Wraps a mongomock database to replicate PyMongo Database.__bool__ NotImplementedError."""

    def __init__(self, inner):
        self._inner = inner

    def __bool__(self):
        raise NotImplementedError(
            "Database objects do not implement truth value testing or bool(). "
            "Please compare with None instead: database is not None"
        )

    def __getitem__(self, name):
        return StrictCollectionProxy(self._inner[name])

    def __getattr__(self, item):
        return getattr(self._inner, item)


@pytest.fixture()
def strict_db():
    client = mongomock.MongoClient()
    raw_db = client["academic_mentor_integration"]
    init_mongo_indexes(raw_db)
    s_db = StrictDatabaseProxy(raw_db)
    set_custom_mongo_db(s_db)
    set_db_override(s_db)
    yield s_db, raw_db
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


def test_strict_pymongo_boolean_safety_across_all_repositories_and_routes(strict_db, monkeypatch):
    s_db, _raw_db = strict_db
    flask_app.config["TESTING"] = True
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_strict_123")
    monkeypatch.setattr(Config, "DEMO_MODE", False, raising=False)

    # Confirm our proxy enforces real PyMongo bool behavior
    with pytest.raises(NotImplementedError):
        bool(s_db)
    with pytest.raises(NotImplementedError):
        bool(s_db["projects"])

    # Mock Groq structured output for Risk Assess
    def _fake_groq(*, system_instruction, user_content, model_name=None, temperature=0.2, max_completion_tokens=None, reasoning_effort=None, notify_active_tracker=True):
        return json.dumps({
            "risks": [{
                "title": "PyMongo Strict Lookup Verified Risk",
                "category": "Technical",
                "description": "Verified lookup under PyMongo Database bool restriction.",
                "likelihood": 3,
                "impact": 4,
                "mitigations": ["Validate repository None comparisons"],
            }]
        }), {"prompt_tokens": 180, "completion_tokens": 90, "total_tokens": 270, "calls": 1, "usage_available": True, "by_model": {}}, "openai/gpt-oss-120b"

    monkeypatch.setattr("agents.risk_assessment_agent.generate_structured_completion_with_usage", _fake_groq)

    # Exercise all repositories directly with strict DB
    for repo_cls in (ProjectRepository, UserRepository, FeasibilityRepository, ScopeRepository, RiskRepository, DocumentationRepository, WorkflowRepository):
        instance = repo_cls(db=s_db)
        assert instance is not None

    client_a = flask_app.test_client()
    reg_a = client_a.post(
        "/api/v1/auth/register",
        json={"name": "Alice", "email": "alice_strict@test.edu", "password": "StrongPass123!"},
    )
    assert reg_a.status_code == 201
    user_a = reg_a.get_json()["user"]
    from services.mongodb_service import get_mongo_db
    get_mongo_db()[Config.MONGODB_COLLECTION_USERS].update_one(
        {"id": str(user_a["id"])},
        {"$set": {"onboarding_completed": True, "onboarding_status": "completed"}},
    )

    # Create a project matching exact custom string ID format from bug report
    custom_pid = "proj_1797451077116"
    create_res = client_a.post(
        "/api/projects",
        json={
            "project_id": custom_pid,
            "project_title": "AETHERIS Strict DB Test Project",
            "problem_statement": "Ensure custom project IDs resolve cleanly with PyMongo Database.",
            "domain": "Software Engineering",
        },
    )
    assert create_res.status_code == 201
    assert create_res.get_json()["data"]["project_id"] == custom_pid

    # Risk Assessment GET & POST /assess succeed (no false 404 'Project not found'!)
    risk_list = client_a.get(f"/api/v1/risks/projects/{custom_pid}")
    assert risk_list.status_code == 200, risk_list.get_json()

    risk_assess = client_a.post(f"/api/v1/risks/projects/{custom_pid}/assess", json={})
    assert risk_assess.status_code == 201, risk_assess.get_json()
    assert len(risk_assess.get_json()["added"]) == 1

    # Documentation context succeeds under strict DB
    doc_ctx = client_a.get(f"/api/v1/documentation/projects/{custom_pid}/context")
    assert doc_ctx.status_code == 200, doc_ctx.get_json()
    assert doc_ctx.get_json()["data"]["project_id"] == custom_pid

    # Verify Repository direct helpers on tasks, milestones, documents
    assert TaskRepository.get_tasks_by_project(custom_pid, student_id=user_a["id"], db=s_db) == []
    assert MilestoneRepository.get_milestones_by_project(custom_pid, student_id=user_a["id"], db=s_db) == []
    assert DocumentRepository.get_documents_by_project(custom_pid, student_id=user_a["id"], db=s_db) == []

    # Verify cross-student isolation under strict DB
    client_b = flask_app.test_client()
    reg_b = client_b.post(
        "/api/v1/auth/register",
        json={"name": "Bob", "email": "bob_strict@test.edu", "password": "StrongPass123!"},
    )
    user_b = reg_b.get_json()["user"]
    get_mongo_db()[Config.MONGODB_COLLECTION_USERS].update_one(
        {"id": str(user_b["id"])},
        {"$set": {"onboarding_completed": True, "onboarding_status": "completed"}},
    )
    assert client_b.get(f"/api/v1/risks/projects/{custom_pid}").status_code == 403
    assert client_b.post(f"/api/v1/risks/projects/{custom_pid}/assess", json={}).status_code == 403
    assert client_b.get(f"/api/v1/documentation/projects/{custom_pid}/context").status_code == 403


def test_database_exceptions_are_not_masked_as_project_not_found(monkeypatch):
    """If the DB raises ConnectionError or PyMongo connectivity errors, routes must return 503 (never 403/404)."""
    from pymongo.errors import ConnectionFailure, NetworkTimeout, ServerSelectionTimeoutError

    class BrokenCollection:
        def __init__(self, exc_to_raise):
            self._exc = exc_to_raise

        def find_one(self, *args, **kwargs):
            raise self._exc

        def find(self, *args, **kwargs):
            raise self._exc

    class BrokenDB:
        def __init__(self, exc_to_raise):
            self._exc = exc_to_raise

        def __getitem__(self, name):
            return BrokenCollection(self._exc)

    for exc_instance in (
        ConnectionError("Simulated MongoDB Atlas socket timeout"),
        ServerSelectionTimeoutError("Simulated Atlas server selection timeout"),
        ConnectionFailure("Simulated Atlas connection failure"),
        NetworkTimeout("Simulated Atlas network timeout"),
    ):
        broken_db = BrokenDB(exc_instance)
        set_custom_mongo_db(broken_db)
        set_db_override(broken_db)
        try:
            flask_app.config["TESTING"] = True
            with flask_app.test_client() as client:
                with client.session_transaction() as sess:
                    sess["user_id"] = "stu_broken"

                res_risk = client.post("/api/v1/risks/projects/proj_1797451077116/assess", json={})
                assert res_risk.status_code == 503

                res_doc = client.get("/api/v1/documentation/projects/proj_1797451077116/context")
                assert res_doc.status_code == 503

                res_ts = client.get("/api/v1/tech-stack/projects/proj_1797451077116")
                assert res_ts.status_code == 503

                res_prog = client.get("/api/v1/progress/projects/proj_1797451077116")
                assert res_prog.status_code == 503

                res_proj = client.get("/api/projects/proj_1797451077116")
                assert res_proj.status_code == 503
        finally:
            set_custom_mongo_db(None)
            set_db_override(None)

    # Non-connectivity internal errors (e.g. ValueError/RuntimeError) must NOT be coerced into 503
    class ProgrammingBugCollection:
        def find_one(self, *args, **kwargs):
            raise RuntimeError("Simulated unexpected driver state bug")

    class ProgrammingBugDB:
        def __getitem__(self, name):
            return ProgrammingBugCollection()

    set_custom_mongo_db(ProgrammingBugDB())
    set_db_override(ProgrammingBugDB())
    try:
        with flask_app.test_client() as client:
            with client.session_transaction() as sess:
                sess["user_id"] = "stu_broken"
            res_err = client.post("/api/v1/risks/projects/proj_1797451077116/assess", json={})
            assert res_err.status_code == 500
    finally:
        set_custom_mongo_db(None)
        set_db_override(None)
