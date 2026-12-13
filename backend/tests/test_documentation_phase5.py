"""
Phase 5 Backend Tests for Document Editing, Section Regeneration, PDF Export,
and Document Library / GridFS Integration:
- Inline section editing preserves prior versions (creates new version v2, v1 untouched)
- Locked Progress Report DB metrics/lists cannot be tampered with via PATCH
- Single-section regeneration preserves all other sections, creates new version,
  and records separate token usage (`operation='regenerate_section'`)
- ReportLab PDF export streams valid %PDF- for all 3 capabilities without calling Gemini
- Document Library & GridFS integration stores metadata (project_id, document_type,
  capability, version, created_at) with zero duplicate records/GridFS files
- Deleting a Document Library entry does not affect unrelated files or documentation_reports
- Auth (401) & student ownership isolation (403) across edit, regen, PDF, and delete
"""

from datetime import datetime, timezone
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
from config import Config  # noqa: E402
from db.mongo import set_db_override  # noqa: E402
from repositories.feasibility_repository import FeasibilityRepository  # noqa: E402
from services.documentation_gemini_service import DocumentationLLMResponse  # noqa: E402
from services.documentation_service import DocumentationService  # noqa: E402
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
    monkeypatch.setattr("repositories.document_repository.get_gridfs", lambda d=None: _MockGridFS(d or db))
    monkeypatch.setattr("services.documentation_service.get_gridfs", lambda d=None: _MockGridFS(d or db))
    yield db
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


def _register_user(client, name: str, email: str):
    res = client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": "StrongPass123!"},
    )
    assert res.status_code == 201
    return res.get_json()["user"]


def _seed_project(client, db, student_id: str):
    proj_res = client.post(
        "/api/projects",
        json={
            "project_title": "Smart Campus Energy Monitor",
            "problem_statement": "Monitor and optimize campus lab power consumption.",
            "domain": "IoT & Analytics",
            "academic_level": "Undergraduate",
            "duration_weeks": 12,
            "selected_technologies": ["Python", "Flask", "React", "MongoDB"],
        },
    )
    assert proj_res.status_code == 201
    pid = proj_res.get_json()["data"]["project_id"]

    db[Config.MONGODB_COLLECTION_MILESTONES].insert_one({
        "id": "ms_p5_1",
        "project_id": pid,
        "student_id": student_id,
        "title": "Sensor Ingestion",
        "status": "completed",
        "progress": 100,
    })
    db[Config.MONGODB_COLLECTION_TASKS].insert_many([
        {"id": "t_p5_1", "project_id": pid, "student_id": student_id, "milestone_id": "ms_p5_1", "title": "Setup MQTT broker", "status": "completed"},
        {"id": "t_p5_2", "project_id": pid, "student_id": student_id, "title": "Build dashboard", "status": "in_progress"},
    ])
    return pid


def _mock_gemini(monkeypatch):
    def _fake_completion(system_instruction, user_content, model_name=None, **_kwargs):
        if "MODE: SECTION REGENERATION" in user_content:
            return DocumentationLLMResponse(
                text=json.dumps({
                    "section_key": "proposed_solution",
                    "updated_value": "Regenerated proposed solution emphasizing real-time MQTT telemetry and anomaly alerts.",
                }),
                model="gemini-3.1-flash-lite",
                provider="google_gemini",
                prompt_tokens=210,
                completion_tokens=95,
                thoughts_tokens=0,
                total_tokens=305,
                latency_ms=410,
            )

        if "CAPABILITY MODE: SYNOPSIS" in user_content:
            return DocumentationLLMResponse(
                text=json.dumps({
                    "project_title": "Smart Campus Energy Monitor",
                    "abstract": "Initial synopsis abstract for campus energy monitoring.",
                    "introduction": "Campus laboratories consume significant standby power.",
                    "problem_statement": "Monitor and optimize campus lab power consumption.",
                    "objectives": ["Collect telemetry", "Visualize energy trends"],
                    "proposed_solution": "Initial proposed solution using Flask and React.",
                    "project_scope": "Covers campus engineering labs over a 12-week semester.",
                    "proposed_methodology": "Iterative prototyping with live sensor streams.",
                    "system_requirements": ["Python", "Flask", "React", "MongoDB"],
                    "expected_outcomes": ["Real-time power dashboard"],
                    "limitations": ["Covers pilot labs only"],
                    "conclusion": "Provides actionable energy savings insights.",
                }),
                model="gemini-3.1-flash-lite",
                provider="google_gemini",
                prompt_tokens=300,
                completion_tokens=200,
                thoughts_tokens=0,
                total_tokens=500,
                latency_ms=500,
            )

        if "CAPABILITY MODE: METHODOLOGY" in user_content:
            return DocumentationLLMResponse(
                text=json.dumps({
                    "proposed_system_approach": "Event-driven telemetry collection and REST API aggregation.",
                    "development_methodology": "Agile Iterative sprints across 12 weeks.",
                    "system_architecture_description": "Sensors publish readings to Flask API backed by MongoDB.",
                    "implementation_phases": ["Phase 1: Ingestion", "Phase 2: Analytics UI"],
                    "module_design_breakdown": ["Telemetry Collector", "Analytics Dashboard"],
                    "data_collection_and_processing": "Validate JSON sensor payloads and aggregate hourly averages.",
                    "testing_strategy": ["Pytest API validation", "Load simulation"],
                    "evaluation_methodology": "Measure ingestion latency and prediction accuracy.",
                    "expected_results": ["Sub-second telemetry ingestion"],
                    "limitations": ["Simulated sensor fallback in lab tests"],
                }),
                model="gemini-3.1-flash-lite",
                provider="google_gemini",
                prompt_tokens=320,
                completion_tokens=220,
                thoughts_tokens=0,
                total_tokens=540,
                latency_ms=520,
            )

        return DocumentationLLMResponse(
            text=json.dumps({
                "project_overview": "Smart Campus Energy Monitor completed Sensor Ingestion milestone.",
                "reporting_period": "Weeks 1-4",
                "narrative_summary": "One milestone is completed and dashboard implementation is in progress.",
                "challenges_and_blockers": ["Calibrating voltage sensors"],
                "mentor_feedback_summary": "Mentor approved telemetry schema.",
                "next_planned_activities": ["Finish React dashboard components"],
            }),
            model="gemini-3.1-flash-lite",
            provider="google_gemini",
            prompt_tokens=280,
            completion_tokens=160,
            thoughts_tokens=0,
            total_tokens=440,
            latency_ms=480,
        )

    monkeypatch.setattr("agents.documentation_agent.generate_documentation_completion", _fake_completion)


def test_editing_section_regeneration_pdf_and_document_library_integration(mock_db, monkeypatch):
    flask_app.config["TESTING"] = True
    _mock_gemini(monkeypatch)

    with flask_app.test_client() as client_a:
        user_a = _register_user(client_a, "Alice Editor", "alice.p5@example.com")
        pid = _seed_project(client_a, mock_db, user_a["id"])

        # 1. Generate all 3 capabilities (v1 each)
        syn_res = client_a.post("/api/v1/documentation/generate", json={"project_id": pid, "capability": "synopsis"})
        meth_res = client_a.post("/api/v1/documentation/generate", json={"project_id": pid, "capability": "methodology"})
        prog_res = client_a.post("/api/v1/documentation/generate", json={"project_id": pid, "capability": "progress"})
        assert syn_res.status_code == 201
        assert meth_res.status_code == 201
        assert prog_res.status_code == 201

        syn_v1 = syn_res.get_json()["data"]
        meth_v1 = meth_res.get_json()["data"]
        prog_v1 = prog_res.get_json()["data"]

        assert syn_v1["library_document_id"] == f"doc_{syn_v1['doc_id']}"
        assert syn_v1["gridfs_file_id"]

        # 2. Edit Synopsis v1 -> creates v2, preserving v1 untouched!
        edit_res = client_a.patch(
            f"/api/v1/documentation/{syn_v1['doc_id']}",
            json={
                "title": "Smart Campus Energy Monitor — Edited Synopsis",
                "sections": {
                    "abstract": "User-edited executive abstract with custom capstone framing.",
                    "objectives": ["Collect telemetry", "Visualize energy trends", "Reduce idle load by 15%"],
                },
            },
        )
        assert edit_res.status_code == 200, edit_res.get_json()
        syn_v2 = edit_res.get_json()["data"]
        assert syn_v2["doc_id"] != syn_v1["doc_id"]
        assert syn_v2["version"] == 2
        assert syn_v2["previous_doc_id"] == syn_v1["doc_id"]
        assert syn_v2["previous_version"] == 1
        assert syn_v2["is_edited"] is True
        assert syn_v2["status"] == "edited"
        assert syn_v2["sections"]["abstract"] == "User-edited executive abstract with custom capstone framing."
        assert len(syn_v2["sections"]["objectives"]) == 3

        # Verify v1 remains completely intact
        v1_check = client_a.get(f"/api/v1/documentation/{syn_v1['doc_id']}").get_json()["data"]
        assert v1_check["sections"]["abstract"] == "Initial synopsis abstract for campus energy monitoring."
        assert v1_check["is_edited"] is False

        # 3. Attempt to tamper with locked Progress Report DB metrics via PATCH -> ignored!
        prog_edit = client_a.patch(
            f"/api/v1/documentation/{prog_v1['doc_id']}",
            json={
                "sections": {
                    "narrative_summary": "Updated narrative highlighting sensor calibration.",
                    "verified_metrics_summary": {"actual_progress_percentage": 100.0, "completed_tasks_count": 999},
                    "completed_tasks": ["Fake task"],
                }
            },
        )
        assert prog_edit.status_code == 200
        prog_v2 = prog_edit.get_json()["data"]
        assert prog_v2["sections"]["narrative_summary"] == "Updated narrative highlighting sensor calibration."
        assert prog_v2["sections"]["verified_metrics_summary"] == prog_v1["sections"]["verified_metrics_summary"]
        assert prog_v2["sections"]["completed_tasks"] == prog_v1["sections"]["completed_tasks"]

        # 4. Section Regeneration on Synopsis v2 -> creates v3, preserves edited abstract, logs separate tokens!
        regen_res = client_a.post(
            f"/api/v1/documentation/{syn_v2['doc_id']}/regenerate-section",
            json={"section_key": "proposed_solution", "instruction": "Emphasize MQTT and anomaly alerts"},
        )
        assert regen_res.status_code == 201, regen_res.get_json()
        syn_v3 = regen_res.get_json()["data"]
        assert syn_v3["version"] == 3
        assert syn_v3["previous_doc_id"] == syn_v2["doc_id"]
        assert syn_v3["status"] == "regenerated"
        assert syn_v3["regenerated_section"] == "proposed_solution"
        assert "Regenerated proposed solution" in syn_v3["sections"]["proposed_solution"]
        # Edited abstract from v2 must remain preserved!
        assert syn_v3["sections"]["abstract"] == "User-edited executive abstract with custom capstone framing."

        # Locked progress field regeneration must fail with 400
        bad_regen = client_a.post(
            f"/api/v1/documentation/{prog_v1['doc_id']}/regenerate-section",
            json={"section_key": "verified_metrics_summary", "instruction": "Fake 100%"},
        )
        assert bad_regen.status_code == 400

        # Verify separate token usage tracking for regeneration
        tok_res = client_a.get(f"/api/v1/documentation/token-usage?project_id={pid}").get_json()["data"]
        assert tok_res["summary"]["by_operation"]["full_generate"]["calls"] == 3
        assert tok_res["summary"]["by_operation"]["regenerate_section"]["calls"] == 1
        assert tok_res["summary"]["by_operation"]["regenerate_section"]["total_tokens"] == 305

        # 5. Export PDF for all 3 capabilities WITHOUT calling Gemini!
        monkeypatch.setattr(
            "agents.documentation_agent.generate_documentation_completion",
            lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("Gemini must not be called during PDF export")),
        )
        for doc_obj in (syn_v3, meth_v1, prog_v2):
            pdf_res = client_a.get(f"/api/v1/documentation/{doc_obj['doc_id']}/pdf")
            assert pdf_res.status_code == 200
            assert pdf_res.mimetype == "application/pdf"
            assert pdf_res.data.startswith(b"%PDF-")

        # 6. Document Library & GridFS integration + No duplicates
        docs_res = client_a.get(f"/api/documents?project_id={pid}")
        assert docs_res.status_code == 200
        lib_docs = docs_res.get_json()["data"]
        docgen_lib_docs = [d for d in lib_docs if d.get("document_type") == "documentation_agent"]
        # 5 versions created: syn v1, syn v2, syn v3, meth v1, prog v1, prog v2 => 6 versions total!
        assert len(docgen_lib_docs) == 6
        sample_lib = next(d for d in docgen_lib_docs if d["id"] == f"doc_{syn_v3['doc_id']}")
        assert sample_lib["project_id"] == pid
        assert sample_lib["capability"] == "synopsis"
        assert sample_lib["version"] == "v3.0"
        assert sample_lib["created_at"]

        # Download from Document Library endpoint -> serves valid GridFS PDF
        lib_dl = client_a.get(f"/api/documents/{sample_lib['id']}/download")
        assert lib_dl.status_code == 200
        assert lib_dl.mimetype == "application/pdf"
        assert lib_dl.data.startswith(b"%PDF-")

        # Re-syncing the same version must NOT create duplicate documents or GridFS files
        gridfs_count_before = mock_db["_mock_gridfs_files"].count_documents({})
        docs_count_before = mock_db[Config.MONGODB_COLLECTION_DOCUMENTS].count_documents({"project_id": pid})
        DocumentationService(db=mock_db)._sync_to_document_library(syn_v3)
        assert mock_db["_mock_gridfs_files"].count_documents({}) == gridfs_count_before
        assert mock_db[Config.MONGODB_COLLECTION_DOCUMENTS].count_documents({"project_id": pid}) == docs_count_before

        # 7. Upload an unrelated manual file & delete one generated Library entry -> unrelated files & documentation_reports intact
        upload_res = client_a.post(
            "/api/documents/upload",
            data={
                "project_id": pid,
                "title": "Manual Notes",
                "category": "Reference Document",
                "file": (io.BytesIO(b"hello reference file"), "notes.txt"),
            },
            content_type="multipart/form-data",
        )
        assert upload_res.status_code == 201
        manual_doc_id = upload_res.get_json()["data"]["id"]

        del_res = client_a.delete(f"/api/documents/{sample_lib['id']}")
        assert del_res.status_code == 200
        # Unrelated uploaded document still downloads cleanly!
        manual_dl = client_a.get(f"/api/documents/{manual_doc_id}/download")
        assert manual_dl.status_code == 200
        assert manual_dl.data == b"hello reference file"
        # documentation_reports v3 record still exists!
        assert client_a.get(f"/api/v1/documentation/{syn_v3['doc_id']}").status_code == 200

        # 8. Existing legacy feasibility PDF endpoint still works unaffected
        FeasibilityRepository(db=mock_db).insert_report({
            "report_id": "feas_legacy_check",
            "project_id": pid,
            "student_id": user_a["id"],
            "project_title": "Smart Campus Energy Monitor",
            "report_version": 1,
            "verdict": "feasible",
            "feasibility_score": 8.5,
            "feasibility_report": {"refined_problem_statement": "Monitor campus power.", "strengths": ["Clear"]},
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        legacy_pdf = client_a.get("/api/v1/reports/pdf/feasibility/feas_legacy_check")
        assert legacy_pdf.status_code == 200
        assert legacy_pdf.data.startswith(b"%PDF-")

    # 9. Auth & Ownership Isolation for Phase 5 endpoints
    with flask_app.test_client() as anon:
        assert anon.patch(f"/api/v1/documentation/{syn_v1['doc_id']}", json={"sections": {"abstract": "x"}}).status_code == 401
        assert anon.post(f"/api/v1/documentation/{syn_v1['doc_id']}/regenerate-section", json={"section_key": "abstract"}).status_code == 401
        assert anon.get(f"/api/v1/documentation/{syn_v1['doc_id']}/pdf").status_code == 401

    with flask_app.test_client() as client_b:
        _register_user(client_b, "Bob Intruder", "bob.p5@example.com")
        assert client_b.patch(f"/api/v1/documentation/{syn_v1['doc_id']}", json={"sections": {"abstract": "hacked abstract text"}}).status_code == 403
        assert client_b.post(f"/api/v1/documentation/{syn_v1['doc_id']}/regenerate-section", json={"section_key": "abstract"}).status_code == 403
        assert client_b.get(f"/api/v1/documentation/{syn_v1['doc_id']}/pdf").status_code == 403


def test_unique_non_null_document_id_across_all_capabilities_and_retries(mock_db, monkeypatch):
    """
    Reproduces Atlas `documents.document_id_1` unique index conflict when a legacy record
    already occupies `document_id: null`. Verifies Synopsis, Methodology, Progress Report,
    version lineage, and retry/upserts all assign unique non-null `document_id` values.
    """
    flask_app.config["TESTING"] = True
    monkeypatch.setenv("DOCUMENTATION_GEMINI_API_KEY", "doc-p5-key")
    _mock_gemini_p5(monkeypatch)

    # Confirm document_id_1 unique index is present and preserved
    indexes = mock_db[Config.MONGODB_COLLECTION_DOCUMENTS].index_information()
    assert "document_id_1" in indexes
    assert indexes["document_id_1"].get("unique") is True

    # Simulate legacy record already holding `document_id: None` in Atlas `documents`
    mock_db[Config.MONGODB_COLLECTION_DOCUMENTS].insert_one({
        "id": "doc_legacy_null_slot",
        "document_id": None,
        "project_id": "proj_other",
        "student_id": "stu_other",
        "name": "legacy.pdf",
        "title": "Legacy Synopsis (v1)",
        "document_source": "generated",
    })

    with flask_app.test_client() as client:
        user = _register_user(client, "Doc ID Tester", "docid.p5@example.com")
        pid = _seed_project(client, mock_db, user["id"])

        created_docs = {}
        for cap in ("synopsis", "methodology", "progress"):
            res = client.post(
                "/api/v1/documentation/generate",
                json={"project_id": pid, "capability": cap, "inputs": {}},
            )
            assert res.status_code == 201, f"{cap} failed: {res.get_json()}"
            doc = res.get_json()["data"]
            created_docs[cap] = doc
            lib_row = mock_db[Config.MONGODB_COLLECTION_DOCUMENTS].find_one(
                {"id": doc["library_document_id"]}
            )
            assert lib_row is not None
            assert isinstance(lib_row.get("document_id"), str) and lib_row["document_id"].strip()
            assert lib_row["document_id"] == lib_row["id"]
            assert lib_row["project_id"] == pid
            assert lib_row["student_id"] == user["id"]
            assert lib_row["capability"] == cap
            assert lib_row["document_type"] == "documentation_agent"

        # Distinct non-null document_id values across all three capabilities
        doc_ids = {d["library_document_id"] for d in created_docs.values()}
        assert len(doc_ids) == 3

        # Creating a second version of methodology preserves version lineage & assigns new document_id
        meth_v2_res = client.post(
            "/api/v1/documentation/generate",
            json={"project_id": pid, "capability": "methodology", "inputs": {}},
        )
        assert meth_v2_res.status_code == 201
        meth_v2 = meth_v2_res.get_json()["data"]
        assert meth_v2["version"] == 2
        assert meth_v2["previous_doc_id"] == created_docs["methodology"]["doc_id"]
        assert meth_v2["previous_version"] == 1
        meth_v2_lib = mock_db[Config.MONGODB_COLLECTION_DOCUMENTS].find_one(
            {"id": meth_v2["library_document_id"]}
        )
        assert meth_v2_lib["document_id"] == meth_v2["library_document_id"]
        assert meth_v2_lib["document_id"] not in doc_ids

        # Retry / repeated create_document with omitted or None document_id must NOT duplicate or raise
        docs_count_before = mock_db[Config.MONGODB_COLLECTION_DOCUMENTS].count_documents({"project_id": pid})
        retried = DocumentRepository.create_document(
            {
                "id": created_docs["progress"]["library_document_id"],
                "document_id": None,
                "project_id": pid,
                "student_id": user["id"],
                "title": "Updated Retry Progress Title",
            },
            db=mock_db,
        )
        assert retried["document_id"] == created_docs["progress"]["library_document_id"]
        assert mock_db[Config.MONGODB_COLLECTION_DOCUMENTS].count_documents({"project_id": pid}) == docs_count_before

        # Creating an explicit new document without pre-supplied id or document_id auto-assigns both
        auto_doc = DocumentRepository.create_document(
            {
                "document_id": None,
                "project_id": pid,
                "student_id": user["id"],
                "name": "auto_id.pdf",
                "title": "Auto ID Test",
            },
            db=mock_db,
        )
        assert isinstance(auto_doc["id"], str) and auto_doc["id"].startswith("doc_")
        assert auto_doc["document_id"] == auto_doc["id"]

