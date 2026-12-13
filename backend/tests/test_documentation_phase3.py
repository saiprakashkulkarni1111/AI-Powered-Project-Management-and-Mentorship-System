"""
Phase 3 Backend Tests for MongoDB Persistence, Indexing, Version Lineage & Token Aggregation:
- Verifies init_mongo_indexes creates indexes on documentation_reports and documentation_token_usage
- Verifies unique constraints on doc_id and usage_id
- Verifies version lineage (previous_doc_id, previous_version) and /latest endpoint
- Verifies unbounded token aggregation (>500 records) with by_capability, by_operation, by_model
"""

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
from config import Config  # noqa: E402
from db.mongo import set_db_override  # noqa: E402
from repositories.documentation_repository import DocumentationRepository  # noqa: E402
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
    assert init_mongo_indexes(db) is True
    monkeypatch.setattr("repositories.document_repository.get_gridfs", lambda d=None: _MockGridFS(d or db))
    monkeypatch.setattr("services.documentation_service.get_gridfs", lambda d=None: _MockGridFS(d or db))
    yield db
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


def test_documentation_mongodb_indexes_and_uniqueness(mock_db):
    doc_indexes = mock_db[Config.MONGODB_COLLECTION_DOCUMENTATION_REPORTS].index_information()
    tok_indexes = mock_db[Config.MONGODB_COLLECTION_DOCUMENTATION_TOKEN_USAGE].index_information()

    doc_keys = {tuple(info["key"]) for info in doc_indexes.values()}
    tok_keys = {tuple(info["key"]) for info in tok_indexes.values()}

    assert (("doc_id", 1),) in doc_keys
    assert (("project_id", 1), ("capability", 1), ("version", -1)) in doc_keys
    assert (("student_id", 1), ("created_at", -1)) in doc_keys

    assert (("usage_id", 1),) in tok_keys
    assert (("student_id", 1), ("created_at", -1)) in tok_keys
    assert (("project_id", 1), ("capability", 1), ("created_at", -1)) in tok_keys
    assert (("doc_id", 1), ("created_at", -1)) in tok_keys

    # Verify milestones chronology index reuses existing Atlas index name idempotently
    ms_indexes = mock_db[Config.MONGODB_COLLECTION_MILESTONES].index_information()
    assert "idx_milestones_project_chronology" in ms_indexes
    assert "project_id_1_start_date_1_deadline_1" not in ms_indexes
    assert tuple(ms_indexes["idx_milestones_project_chronology"]["key"]) == (
        ("project_id", 1),
        ("start_date", 1),
        ("deadline", 1),
    )

    # Verify tasks indexes reuse existing Atlas index names without default-name conflicts
    task_indexes = mock_db[Config.MONGODB_COLLECTION_TASKS].index_information()
    for expected_name, expected_keys in (
        ("idx_tasks_project_week", (("project_id", 1), ("week_number", 1))),
        ("idx_tasks_project_due", (("project_id", 1), ("due_date", 1))),
        ("idx_tasks_project_milestone", (("project_id", 1), ("milestone_id", 1))),
    ):
        assert expected_name in task_indexes
        assert tuple(task_indexes[expected_name]["key"]) == expected_keys
    assert "project_id_1_week_number_1" not in task_indexes
    assert "project_id_1_due_date_1" not in task_indexes
    assert "project_id_1_milestone_id_1" not in task_indexes

    # Simulate repeated startup (e.g. Flask debug reloader)
    assert init_mongo_indexes(mock_db) is True

    repo = DocumentationRepository(db=mock_db)
    repo.insert_document({"doc_id": "docgen_dup_1", "project_id": "p1", "student_id": "s1", "capability": "synopsis", "version": 1})
    with pytest.raises(Exception):
        repo.insert_document({"doc_id": "docgen_dup_1", "project_id": "p1", "student_id": "s1", "capability": "synopsis", "version": 2})

    repo.insert_token_usage({"usage_id": "tok_dup_1", "student_id": "s1", "project_id": "p1", "capability": "synopsis", "model": "m", "total_tokens": 10})
    with pytest.raises(Exception):
        repo.insert_token_usage({"usage_id": "tok_dup_1", "student_id": "s1", "project_id": "p1", "capability": "synopsis", "model": "m", "total_tokens": 20})


def test_preexisting_task_and_milestone_indexes_no_conflict():
    client = mongomock.MongoClient()
    db = client["academic_mentor_integration_preexisting"]
    # Simulate pre-existing Atlas indexes created prior to app startup
    db[Config.MONGODB_COLLECTION_MILESTONES].create_index(
        [("project_id", 1), ("start_date", 1), ("deadline", 1)],
        name="idx_milestones_project_chronology",
    )
    db[Config.MONGODB_COLLECTION_TASKS].create_index(
        [("project_id", 1), ("week_number", 1)],
        name="idx_tasks_project_week",
    )
    db[Config.MONGODB_COLLECTION_TASKS].create_index(
        [("project_id", 1), ("due_date", 1)],
        name="idx_tasks_project_due",
    )
    db[Config.MONGODB_COLLECTION_TASKS].create_index(
        [("project_id", 1), ("milestone_id", 1)],
        name="idx_tasks_project_milestone",
    )
    db[Config.MONGODB_COLLECTION_WEEKLY_PLANS].create_index(
        [("project_id", 1), ("week_number", 1)],
        name="uniq_weekly_plans_project_week",
        unique=True,
    )
    db[Config.MONGODB_COLLECTION_WEEKLY_REPORTS].create_index(
        [("project_id", 1), ("week_number", 1), ("generated_at", -1)],
        name="idx_weekly_reports_project_week_date",
    )
    db[Config.MONGODB_COLLECTION_DEADLINE_ALERTS].create_index(
        [("project_id", 1), ("resolved", 1), ("due_date", 1)],
        name="idx_deadline_alerts_project_active",
    )
    db[Config.MONGODB_COLLECTION_DEADLINE_ALERTS].create_index(
        [("project_id", 1), ("entity_type", 1), ("entity_id", 1), ("severity", 1)],
        name="uniq_deadline_alerts_entity_severity",
        unique=True,
    )
    db[Config.MONGODB_COLLECTION_AI_PROPOSALS].create_index(
        [("project_id", 1), ("created_at", -1)],
        name="idx_ai_proposals_project_created",
    )
    db[Config.MONGODB_COLLECTION_AI_PROPOSALS].create_index(
        [("project_id", 1), ("status", 1)],
        name="idx_ai_proposals_project_status",
    )

    try:
        assert init_mongo_indexes(db) is True
        assert init_mongo_indexes(db) is True
        task_indexes = db[Config.MONGODB_COLLECTION_TASKS].index_information()
        assert "project_id_1_week_number_1" not in task_indexes
        assert "project_id_1_due_date_1" not in task_indexes
        assert "project_id_1_milestone_id_1" not in task_indexes
        assert "project_id_1_week_number_1" not in db[Config.MONGODB_COLLECTION_WEEKLY_PLANS].index_information()
        assert "project_id_1_week_number_1_generated_at_-1" not in db[Config.MONGODB_COLLECTION_WEEKLY_REPORTS].index_information()
        da_indexes = db[Config.MONGODB_COLLECTION_DEADLINE_ALERTS].index_information()
        assert "project_id_1_resolved_1_due_date_1" not in da_indexes
        assert "project_id_1_entity_type_1_entity_id_1_severity_1" not in da_indexes
        ap_indexes = db[Config.MONGODB_COLLECTION_AI_PROPOSALS].index_information()
        assert "project_id_1_created_at_-1" not in ap_indexes
        assert "project_id_1_status_1" not in ap_indexes
    finally:
        client.close()


def test_version_lineage_and_latest_endpoint(mock_db, monkeypatch):
    flask_app.config["TESTING"] = True

    def _mock_synopsis(*_a, **_kw):
        return DocumentationLLMResponse(
            text=json.dumps({
                "project_title": "Lineage Test Project",
                "abstract": "Abstract grounded in project records.",
                "introduction": "Introduction grounded in capstone domain.",
                "problem_statement": "Solve capstone documentation consistency.",
                "objectives": ["Objective A"],
                "proposed_solution": "Unified Documentation Agent.",
                "project_scope": "Synopsis, Methodology, Progress.",
                "proposed_methodology": "Iterative development.",
                "system_requirements": ["Python", "Flask"],
                "expected_outcomes": ["Versioned docs"],
                "limitations": ["Requires API key"],
                "conclusion": "Complete grounded academic synopsis ready for review.",
            }),
            model="gemini-3.1-flash-lite",
            provider="google_gemini",
            prompt_tokens=100,
            completion_tokens=150,
            thoughts_tokens=0,
            total_tokens=250,
            latency_ms=300,
        )

    monkeypatch.setattr("agents.documentation_agent.generate_documentation_completion", _mock_synopsis)

    with flask_app.test_client() as client_a:
        reg = client_a.post(
            "/api/v1/auth/register",
            json={"name": "Alice", "email": "alice.p3@example.com", "password": "Password123!"},
        )
        assert reg.status_code == 201
        proj = client_a.post("/api/projects", json={"project_title": "Lineage Test Project"})
        assert proj.status_code == 201
        pid = proj.get_json()["data"]["project_id"]

        r1 = client_a.post("/api/v1/documentation/generate", json={"project_id": pid, "capability": "synopsis"})
        assert r1.status_code == 201
        d1 = r1.get_json()["data"]
        assert d1["version"] == 1
        assert d1["previous_doc_id"] is None
        assert d1["previous_version"] is None

        r2 = client_a.post("/api/v1/documentation/generate", json={"project_id": pid, "capability": "synopsis"})
        assert r2.status_code == 201
        d2 = r2.get_json()["data"]
        assert d2["version"] == 2
        assert d2["previous_doc_id"] == d1["doc_id"]
        assert d2["previous_version"] == 1

        latest_all = client_a.get(f"/api/v1/documentation/projects/{pid}/latest")
        assert latest_all.status_code == 200
        all_map = latest_all.get_json()["data"]
        assert all_map["synopsis"]["doc_id"] == d2["doc_id"]
        assert all_map["methodology"] is None
        assert all_map["progress"] is None

        latest_syn = client_a.get(f"/api/v1/documentation/projects/{pid}/latest?capability=synopsis")
        assert latest_syn.status_code == 200
        assert latest_syn.get_json()["data"]["version"] == 2

    with flask_app.test_client() as client_b:
        client_b.post(
            "/api/v1/auth/register",
            json={"name": "Bob", "email": "bob.p3@example.com", "password": "Password123!"},
        )
        assert client_b.get(f"/api/v1/documentation/projects/{pid}/latest").status_code == 403


def test_unbounded_token_aggregation_over_500_records(mock_db):
    repo = DocumentationRepository(db=mock_db)
    batch = []
    for idx in range(525):
        cap = "synopsis" if idx % 2 == 0 else "methodology"
        op = "full_generate" if idx < 500 else "regenerate_section"
        batch.append({
            "usage_id": f"tok_bulk_{idx}",
            "student_id": "stu_bulk",
            "project_id": "proj_bulk",
            "doc_id": "doc_bulk",
            "capability": cap,
            "operation": op,
            "model": "gemini-3.1-flash-lite",
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "thoughts_tokens": 1,
            "total_tokens": 16,
            "created_at": f"2026-12-13T00:00:{idx % 60:02d}+00:00",
        })
    repo.token_collection.insert_many(batch)

    summary = repo.summarize_token_usage(student_id="stu_bulk", project_id="proj_bulk")
    assert summary["call_count"] == 525
    assert summary["total_prompt_tokens"] == 5250
    assert summary["total_completion_tokens"] == 2625
    assert summary["total_thoughts_tokens"] == 525
    assert summary["total_tokens"] == 525 * 16
    assert summary["by_capability"]["synopsis"]["calls"] == 263
    assert summary["by_capability"]["methodology"]["calls"] == 262
    assert summary["by_operation"]["full_generate"]["calls"] == 500
    assert summary["by_operation"]["regenerate_section"]["calls"] == 25
    assert summary["by_model"]["gemini-3.1-flash-lite"]["calls"] == 525
