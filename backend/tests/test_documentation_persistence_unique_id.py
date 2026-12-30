"""
Regression tests for Document Library `document_id` unique index enforcement,
idempotent Documentation Agent library synchronization, version history,
concurrent creation safety, legacy compatibility, and security isolation.
"""

from concurrent.futures import ThreadPoolExecutor
import json
import os
import sys
import uuid

import mongomock
from pymongo.errors import DuplicateKeyError
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import set_db_override  # noqa: E402
from repositories.document_repository import DocumentConflictError, DocumentRepository  # noqa: E402
from repositories.documentation_repository import DocumentationRepository  # noqa: E402
from repositories.scope_repository import ScopeRepository  # noqa: E402
from scripts.migrate_atlas_consistency import audit_documents_consistency  # noqa: E402
from services.documentation_service import DocumentationService  # noqa: E402
from services.mongodb_service import init_mongo_indexes, set_custom_mongo_db  # noqa: E402
from services.report_generator_service import ReportGeneratorService  # noqa: E402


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


def _seed_project(client, db, student_id: str, title: str = "Automated Defect Detector") -> str:
    proj_res = client.post(
        "/api/projects",
        json={
            "project_title": title,
            "problem_statement": "Detect software defects automatically with interpretable telemetry.",
            "domain": "Software Engineering",
            "academic_level": "Undergraduate",
            "duration_weeks": 12,
            "team_size": 2,
            "selected_technologies": ["Python", "Flask", "React", "MongoDB"],
        },
    )
    assert proj_res.status_code == 201, proj_res.get_json()
    pid = proj_res.get_json()["data"]["project_id"]

    db[Config.MONGODB_COLLECTION_FEASIBILITY].insert_one({
        "report_id": f"feas_{uuid.uuid4().hex[:8]}",
        "project_id": pid,
        "student_id": student_id,
        "project_title": title,
        "verdict": "feasible",
        "feasibility_score": 8.5,
        "report_version": 1,
        "feasibility_report": {"refined_problem_statement": "Automated defect triage.", "concerns": []},
    })
    ScopeRepository(db=db).insert_report({
        "scope_report_id": f"scope_{uuid.uuid4().hex[:8]}",
        "project_id": pid,
        "student_id": student_id,
        "scope_version": 1,
        "scope_status": "completed",
        "generated_scope": {
            "project_overview": "Defect prediction pipeline.",
            "project_objectives": ["Extract static metrics"],
            "core_modules": [{"module_name": "Analyzer", "description": "Parses AST metrics"}],
            "in_scope_features": ["REST classification API"],
            "out_of_scope_features": ["IDE plugin"],
            "limitations": ["Python repositories only"],
        },
    })
    db[Config.MONGODB_COLLECTION_TASKS].insert_many([
        {"id": f"t1_{pid}", "project_id": pid, "student_id": student_id, "title": "Build AST parser", "status": "completed"},
        {"id": f"t2_{pid}", "project_id": pid, "student_id": student_id, "title": "Train defect classifier", "status": "in_progress"},
    ])
    return pid


def _valid_synopsis():
    return {
        "project_title": "Automated Defect Detector",
        "abstract": "Interpretable static analysis for defect prediction.",
        "introduction": "Software defects increase maintenance costs across releases.",
        "problem_statement": "Identify defect-prone modules early using Python and Flask.",
        "objectives": ["Extract static AST metrics"],
        "proposed_solution": "Flask inference service with React telemetry dashboard.",
        "project_scope": "Python source repositories.",
        "proposed_methodology": "Iterative feature engineering and cross-validation.",
        "system_requirements": ["Python 3.12", "Flask", "React", "MongoDB"],
        "expected_outcomes": ["Precision/recall benchmark report"],
        "limitations": ["Supports Python codebases only"],
        "conclusion": "Provides practical early warning signals.",
    }


def _valid_methodology():
    return {
        "proposed_system_approach": "Modular AST pipeline paired with supervised ML.",
        "development_methodology": "Iterative milestone sprints over 12 weeks.",
        "system_architecture_description": "React UI communicates with Flask REST API and MongoDB Atlas.",
        "implementation_phases": ["Phase 1: AST extraction", "Phase 2: Classifier training"],
        "module_design_breakdown": ["AST Extractor: Parses module complexity"],
        "data_collection_and_processing": "Normalized repository commit and AST metrics.",
        "testing_strategy": ["Pytest integration tests"],
        "evaluation_methodology": "5-fold stratified validation.",
        "expected_results": ["Reproducible precision benchmark"],
        "limitations": ["Scoped to Python repositories"],
    }


def _valid_progress():
    return {
        "project_overview": "Automated Defect Detector active development.",
        "reporting_period": "Weeks 1-4",
        "narrative_summary": "Verified 1 completed task and 1 in-progress task.",
        "challenges_and_blockers": ["No active critical blockers logged"],
        "mentor_feedback_summary": "Continue model validation.",
        "next_planned_activities": ["Complete defect classifier"],
    }


def test_documents_unique_document_id_index_is_enforced(mock_db):
    doc_col = mock_db[Config.MONGODB_COLLECTION_DOCUMENTS]
    indexes = doc_col.index_information()
    unique_keys = {tuple(info["key"]) for info in indexes.values() if info.get("unique")}
    assert (("id", 1),) in unique_keys
    assert (("document_id", 1),) in unique_keys

    # Confirm raw insert without document_id triggers DuplicateKeyError on 2nd null insert
    doc_col.insert_one({"id": "raw_1", "student_id": "stu_1", "project_id": "proj_1"})
    with pytest.raises(DuplicateKeyError):
        doc_col.insert_one({"id": "raw_2", "student_id": "stu_1", "project_id": "proj_1"})


@pytest.mark.parametrize("bad_doc_id", [None, "", "   ", "null", "None", "undefined"])
def test_repository_replaces_missing_and_null_document_ids_and_allows_multiple_inserts(mock_db, bad_doc_id):
    first = DocumentRepository.create_document(
        {
            "document_id": bad_doc_id,
            "project_id": "proj_100",
            "student_id": "stu_100",
            "name": "First Doc",
        },
        db=mock_db,
    )
    second = DocumentRepository.create_document(
        {
            "document_id": bad_doc_id,
            "id": bad_doc_id,
            "project_id": "proj_100",
            "student_id": "stu_100",
            "name": "Second Doc",
        },
        db=mock_db,
    )
    assert first["document_id"] and first["document_id"] == first["id"]
    assert second["document_id"] and second["document_id"] == second["id"]
    assert first["document_id"] != second["document_id"]

    # GridFS upload & metadata route also get non-null unique document_id
    uploaded = DocumentRepository.store_uploaded_file(
        file_bytes=b"hello world",
        filename="notes.txt",
        mime_type="text/plain",
        project_id="proj_100",
        student_id="stu_100",
        db=mock_db,
    )
    assert uploaded["document_id"].startswith("doc_")
    assert uploaded["document_id"] == uploaded["id"]


def test_multiple_documentation_types_and_weekly_report_for_same_project(mock_db, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_multi_docs")

    def fake_groq(*, system_instruction, user_content, model_name=None, temperature=0.2, max_completion_tokens=None, reasoning_effort=None, notify_active_tracker=True):
        if "CAPABILITY: methodology" in user_content:
            payload = _valid_methodology()
        elif "CAPABILITY: progress" in user_content:
            payload = _valid_progress()
        else:
            payload = _valid_synopsis()
        usage = {"prompt_tokens": 150, "completion_tokens": 200, "total_tokens": 350, "calls": 1, "usage_available": True, "by_model": {}}
        return json.dumps(payload), usage, (model_name or "openai/gpt-oss-120b")

    monkeypatch.setattr("services.documentation_llm_service.generate_structured_completion_with_usage", fake_groq)
    monkeypatch.setattr(
        "services.report_generator_service.generate_structured_completion",
        lambda **kwargs: json.dumps({
            "project_overview": "Automated Defect Detector progress summary.",
            "reporting_period": "Weeks 1-4",
            "recorded_issues": [],
            "next_planned_activities": ["Finish model evaluation"],
        }),
    )

    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        user = _register_user(client, "Alice", "alice_docs@example.com")
        pid = _seed_project(client, mock_db, user["id"])

        created_lib_ids = []
        for cap in ("synopsis", "methodology", "progress"):
            res = client.post(
                "/api/v1/documentation/generate",
                json={"project_id": pid, "capability": cap, "writing_style": "academic"},
            )
            assert res.status_code == 201, res.get_json()
            data = res.get_json()["data"]
            assert data["library_document_id"].startswith("doc_")
            created_lib_ids.append(data["library_document_id"])

        # Also generate a report via legacy ReportGeneratorService on the same project
        rep = ReportGeneratorService(db=mock_db).generate_report(
            project_id=pid, student_id=user["id"], report_type="progress"
        )
        rep_lib_id = f"doc_{rep['report_id']}"
        created_lib_ids.append(rep_lib_id)

        assert len(set(created_lib_ids)) == 4

        # Also ensure weekly_reports surface cleanly alongside the 4 registered documents
        mock_db[Config.MONGODB_COLLECTION_WEEKLY_REPORTS].insert_one({
            "report_id": f"wk_{uuid.uuid4().hex[:8]}",
            "project_id": pid,
            "student_id": user["id"],
            "week_number": 1,
            "summary": "Week 1 progress recorded.",
            "generated_at": "2026-12-16T00:00:00+00:00",
        })

        lib_res = client.get(f"/api/documents?project_id={pid}")
        assert lib_res.status_code == 200
        docs = lib_res.get_json()["data"]
        stored_docs = [d for d in docs if d.get("id") in created_lib_ids]
        assert len(stored_docs) == 4
        assert len(docs) >= 5  # Also surfaces feasibility, scope & weekly_reports
        for doc in stored_docs:
            assert doc.get("document_id") and isinstance(doc["document_id"], str)
            assert doc.get("id")


def test_version_history_edits_regeneration_pdf_and_idempotent_library_retry(mock_db, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_retry")
    llm_calls = []

    def fake_groq(*, system_instruction, user_content, model_name=None, temperature=0.2, max_completion_tokens=None, reasoning_effort=None, notify_active_tracker=True):
        if "MODE: SECTION REGENERATION" in user_content:
            llm_calls.append("section_regen")
            payload = {
                "section_key": "abstract",
                "updated_value": "Regenerated concise abstract grounded in static AST analysis.",
            }
        else:
            llm_calls.append("full_generate")
            payload = _valid_synopsis()
        usage = {"prompt_tokens": 100, "completion_tokens": 120, "total_tokens": 220, "calls": 1, "usage_available": True, "by_model": {}}
        return json.dumps(payload), usage, (model_name or "openai/gpt-oss-120b")

    monkeypatch.setattr("services.documentation_llm_service.generate_structured_completion_with_usage", fake_groq)

    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        user = _register_user(client, "Bob", "bob_retry@example.com")
        pid = _seed_project(client, mock_db, user["id"])

        res1 = client.post(
            "/api/v1/documentation/generate",
            json={"project_id": pid, "capability": "synopsis"},
        )
        assert res1.status_code == 201
        v1 = res1.get_json()["data"]
        assert v1["version"] == 1
        assert len(llm_calls) == 1

        # Edit creates v2 and new Document Library entry while preserving v1
        edit_res = client.patch(
            f"/api/v1/documentation/{v1['doc_id']}",
            json={"sections": {"conclusion": "Updated conclusion text for v2."}, "title": "Edited Synopsis"},
        )
        assert edit_res.status_code == 200
        v2 = edit_res.get_json()["data"]
        assert v2["version"] == 2
        assert v2["previous_doc_id"] == v1["doc_id"]

        # Regenerate section creates v3
        regen_res = client.post(
            f"/api/v1/documentation/{v2['doc_id']}/regenerate-section",
            json={"section_key": "abstract"},
        )
        assert regen_res.status_code == 201, regen_res.get_json()
        v3 = regen_res.get_json()["data"]
        assert v3["version"] == 3
        assert len(llm_calls) == 2

        # PDF download works for documentation endpoint AND Document Library endpoints
        pdf_res = client.get(f"/api/v1/documentation/{v3['doc_id']}/pdf")
        assert pdf_res.status_code == 200
        assert pdf_res.data.startswith(b"%PDF-")

        lib_dl = client.get(f"/api/documents/{v3['library_document_id']}/download")
        assert lib_dl.status_code == 200
        assert lib_dl.data.startswith(b"%PDF-")

        # Simulate partial failure where documentation report exists cleanly, failed_sections=[],
        # but Document Library entry failed to register / was missing.
        orphan_doc_id = f"docgen_syno_{uuid.uuid4().hex[:10]}"
        DocumentationRepository(db=mock_db).insert_document({
            "doc_id": orphan_doc_id,
            "project_id": pid,
            "student_id": user["id"],
            "project_title": "Automated Defect Detector",
            "capability": "synopsis",
            "title": "Orphaned Library Sync Test",
            "version": 4,
            "status": "generated",
            "failed_sections": [],
            "sections": _valid_synopsis(),
        })

        calls_before_retry = len(llm_calls)
        retry_res = client.post(f"/api/v1/documentation/{orphan_doc_id}/retry-incomplete")
        assert retry_res.status_code == 200, retry_res.get_json()
        synced = retry_res.get_json()["data"]
        assert synced["library_document_id"] == f"doc_{orphan_doc_id}"
        assert len(llm_calls) == calls_before_retry  # Zero Groq calls used for sync recovery

        # Repeated sync/save is strictly idempotent (only 1 library doc for orphan_doc_id)
        DocumentationService(db=mock_db).sync_document_to_library(orphan_doc_id, user["id"])
        lib_matches = list(
            mock_db[Config.MONGODB_COLLECTION_DOCUMENTS].find({"documentation_doc_id": orphan_doc_id})
        )
        assert len(lib_matches) == 1
        assert lib_matches[0]["document_id"] == f"doc_{orphan_doc_id}"


def test_concurrent_document_creation_produces_unique_document_ids(mock_db):
    def _create_one(idx: int):
        return DocumentRepository.create_document(
            {
                "project_id": "proj_concurrent",
                "student_id": "stu_concurrent",
                "name": f"Concurrent Deliverable {idx}",
                "document_id": None if idx % 2 == 0 else "",
            },
            db=mock_db,
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_create_one, range(8)))

    doc_ids = [r["document_id"] for r in results]
    assert len(doc_ids) == 8
    assert all(did and did.startswith("doc_") for did in doc_ids)
    assert len(set(doc_ids)) == 8


def test_cross_student_isolation_and_legacy_document_compatibility(mock_db):
    # Legacy document created with only `document_id` or looked up via `document_id`
    mock_db[Config.MONGODB_COLLECTION_DOCUMENTS].insert_one({
        "id": "legacy_doc_1",
        "document_id": "legacy_doc_1",
        "project_id": "proj_alpha",
        "student_id": "stu_owner",
        "name": "Legacy Architecture PDF",
        "annotations": [],
    })
    fetched = DocumentRepository.get_document_by_id("legacy_doc_1", db=mock_db)
    assert fetched is not None
    assert fetched["document_id"] == "legacy_doc_1"
    assert DocumentRepository.add_annotation("legacy_doc_1", {"text": "Reviewed"}, db=mock_db) is True

    # Cross-student collision on same explicit document_id must raise PermissionError
    with pytest.raises(PermissionError):
        DocumentRepository.create_document(
            {
                "id": "legacy_doc_1",
                "document_id": "legacy_doc_1",
                "project_id": "proj_beta",
                "student_id": "stu_intruder",
                "name": "Hijacked Name",
            },
            db=mock_db,
        )

    # Different student cannot delete owner's document
    assert DocumentRepository.delete_document("legacy_doc_1", student_id="stu_intruder", db=mock_db) is False
    assert DocumentRepository.get_document_by_id("legacy_doc_1", db=mock_db) is not None

    # Non-destructive audit detects legacy `{document_id: None}` record and repairs cleanly only on apply
    mock_db[Config.MONGODB_COLLECTION_DOCUMENTS].insert_one({
        "id": "legacy_broken_id",
        "document_id": None,
        "project_id": "proj_alpha",
        "student_id": "stu_owner",
        "name": "Broken Legacy Row",
    })
    dry_report = audit_documents_consistency(mock_db, dry_run=True)
    assert dry_report["documents_missing_or_null_document_id_count"] == 1
    assert dry_report["documents_repaired_count"] == 0

    apply_report = audit_documents_consistency(mock_db, dry_run=False)
    assert apply_report["documents_repaired_count"] == 1
    repaired = DocumentRepository.get_document_by_id("legacy_broken_id", db=mock_db)
    assert repaired["document_id"] == "legacy_broken_id"


def test_duplicate_key_error_returns_clean_409_without_mongo_details(mock_db, monkeypatch):
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        _register_user(client, "Carol", "carol@example.com")

        def _raise_dup(*args, **kwargs):
            raise DuplicateKeyError(
                "E11000 duplicate key error collection: academic_mentor_integration.documents index: document_id_1 dup key: { document_id: null }"
            )

        monkeypatch.setattr(DocumentRepository, "create_document", classmethod(_raise_dup))
        res = client.post("/api/documents", json={"name": "Trigger Conflict", "project_id": "proj_1"})
        assert res.status_code == 409
        body = res.get_json()
        assert body["success"] is False
        assert "E11000" not in body["error"]
        assert "keyPattern" not in body["error"]
        assert "academic_mentor_integration" not in body["error"]

        # Also check DocumentConflictError in documentation routes
        def _raise_doc_conflict(*args, **kwargs):
            raise DocumentConflictError("Unable to save document due to a duplicate identifier conflict.")

        monkeypatch.setattr("routes.documentation.DocumentationService.generate_document", _raise_doc_conflict)
        res2 = client.post(
            "/api/v1/documentation/generate",
            json={"project_id": "proj_1", "capability": "synopsis"},
        )
        assert res2.status_code == 409
        body2 = res2.get_json()
        assert body2["code"] == "DOCUMENT_CONFLICT"
        assert "E11000" not in body2["error"]
