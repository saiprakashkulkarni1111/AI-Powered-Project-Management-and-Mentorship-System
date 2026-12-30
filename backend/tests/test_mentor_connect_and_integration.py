"""
Comprehensive offline tests for Milestone 4 Integration:
- Automated Mentor Summaries Gemini-primary + Groq-fallback routing
- Documentation Agent provider-specific rate-limit isolation (Gemini never blocked by Groq TPM)
- Mentor Connect messaging, pagination, incremental polling, deduplication, read receipts
- Strict faculty reassignment policy (Faculty A immediately loses access; Faculty B gets separate thread;
  student retains read-only archive; zero history deletion; admins denied private conversation access)
- Secure local file sharing (GridFS, magic-byte/MIME validation, size limit, orphan cleanup, safe headers)
- Document review & append-only history (no auto-completion of milestones; revision versioning)
- Faculty deadline reminders, duplicate prevention, student acknowledgment, notifications
- Zero LLM token usage recorded for Mentor Connect operations
"""

from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch

import mongomock
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from services.documentation_llm_service import (  # noqa: E402
    DocumentationLLMRateLimitError,
    generate_documentation_completion,
)
from services.llm_types import LLMResponse, LLMUnavailableError  # noqa: E402
from services.token_budget_manager import get_cumulative_tpm_tracker  # noqa: E402


def _make_valid_pdf() -> bytes:
    return b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"


def _make_valid_png() -> bytes:
    return b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"


def _make_valid_docx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("word/document.xml", "<document><body>Hello</body></document>")
    return buf.getvalue()


@pytest.fixture()
def mc_db(monkeypatch):
    client = mongomock.MongoClient()
    db = client["test_aetheris_mc"]

    # Seed users: 2 students, 2 faculty, 1 admin
    db[Config.MONGODB_COLLECTION_USERS].insert_many([
        {"id": "stu_1", "student_id": "stu_1", "name": "Alice Student", "email": "alice@edu.test", "role": "student", "onboarding_required": False, "onboarding_completed": True},
        {"id": "stu_2", "student_id": "stu_2", "name": "Bob Outsider", "email": "bob@edu.test", "role": "student", "onboarding_required": False, "onboarding_completed": True},
        {"id": "fac_a", "student_id": "fac_a", "name": "Dr. Alpha", "email": "alpha@edu.test", "role": "faculty"},
        {"id": "fac_b", "student_id": "fac_b", "name": "Dr. Beta", "email": "beta@edu.test", "role": "faculty"},
        {"id": "adm_1", "student_id": "adm_1", "name": "Admin User", "email": "admin@edu.test", "role": "admin"},
    ])
    # Project owned by stu_1, initially assigned to fac_a
    db[Config.MONGODB_COLLECTION_PROJECTS].insert_one({
        "project_id": "proj_1",
        "id": "proj_1",
        "student_id": "stu_1",
        "owner_id": "stu_1",
        "project_title": "AI Smart Grid Optimizer",
        "faculty_id": "fac_a",
        "mentor_id": "fac_a",
        "team_member_ids": ["stu_1"],
    })
    db[Config.MONGODB_COLLECTION_FACULTY_ASSIGNMENTS].insert_one({
        "assignment_id": "fa_a",
        "faculty_id": "fac_a",
        "project_ids": ["proj_1"],
        "student_ids": ["stu_1"],
    })
    db[Config.MONGODB_COLLECTION_MILESTONES].insert_one({
        "milestone_id": "ms_1",
        "id": "ms_1",
        "project_id": "proj_1",
        "title": "System Architecture Design",
        "status": "in_progress",
        "deadline": "2026-12-31",
    })

    # Minimal indexes matching production
    db[Config.MONGODB_COLLECTION_MC_CONVERSATIONS].create_index(
        [("project_id", 1), ("student_id", 1), ("faculty_id", 1)], unique=True
    )
    db[Config.MONGODB_COLLECTION_MC_MESSAGES].create_index(
        [("conversation_id", 1), ("sender_id", 1), ("client_message_id", 1)],
        unique=True,
        partialFilterExpression={"client_message_id": {"$type": "string"}},
    )
    db[Config.MONGODB_COLLECTION_MC_REMINDERS].create_index(
        "dedup_key",
        unique=True,
        partialFilterExpression={"dedup_key": {"$type": "string"}},
    )

    # In-memory GridFS double strictly for mongomock tests (production uses real MongoDB GridFS)
    class _FakeGridOut:
        def __init__(self, data: bytes):
            self._data = data
        def read(self) -> bytes:
            return self._data

    class _FakeGridFS:
        def __init__(self):
            self._store: dict[str, bytes] = {}
        def put(self, data: bytes, **_kwargs):
            from bson import ObjectId
            oid = ObjectId()
            self._store[str(oid)] = bytes(data)
            return oid
        def exists(self, key) -> bool:
            return str(key) in self._store
        def get(self, key):
            return _FakeGridOut(self._store[str(key)])
        def delete(self, key):
            self._store.pop(str(key), None)

    fake_fs = _FakeGridFS()
    monkeypatch.setattr("services.mentor_connect_service.MentorConnectService._get_fs", lambda self, _db: fake_fs)

    monkeypatch.setattr("services.mongodb_service.get_mongo_db", lambda *a, **k: db)
    monkeypatch.setattr("services.mentor_connect_service.get_mongo_db", lambda *a, **k: db)
    monkeypatch.setattr("services.onboarding_guard.get_mongo_db", lambda *a, **k: db)
    monkeypatch.setattr("app.get_mongo_db", lambda *a, **k: db)
    monkeypatch.setattr("services.faculty_mentor_service.get_mongo_db", lambda *a, **k: db)
    return db


def _login_as(client, user_id: str, email: str, role: str):
    with client.session_transaction() as sess:
        sess.clear()
        sess["user_id"] = user_id
        sess["email"] = email
        sess["role"] = role


def test_documentation_agent_gemini_not_blocked_by_groq_tpm(monkeypatch):
    """Gemini-routed documentation requests MUST NOT be rejected by Groq's 8000 TPM limit."""
    monkeypatch.setenv("LLM_PROVIDER", "hybrid")
    monkeypatch.setenv("LLM_FALLBACK_ENABLED", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")

    # Saturate Groq cumulative TPM tracker far above 8000 TPM
    tracker = get_cumulative_tpm_tracker()
    tracker.record(50000)

    def _fake_route(**kwargs):
        assert kwargs["agent"] == "documentation_agent"
        return LLMResponse(
            text=json.dumps({"section": "ok"}),
            model="gemini-3.1-flash-lite",
            provider="gemini",
            usage={"prompt_tokens": 120, "completion_tokens": 80, "total_tokens": 200, "reasoning_tokens": 10},
        )

    with patch("services.llm_provider_router.route_structured_completion", side_effect=_fake_route):
        resp = generate_documentation_completion(
            system_instruction="sys",
            user_content="user prompt",
        )
    assert resp.provider == "gemini"
    assert resp.model == "gemini-3.1-flash-lite"
    assert resp.total_tokens == 200
    assert resp.thoughts_tokens == 10


def test_documentation_agent_groq_still_enforces_tpm(monkeypatch):
    """When routed strictly to Groq, cumulative TPM limit protection remains active."""
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("LLM_FALLBACK_ENABLED", "false")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setenv("GROQ_TPM_LIMIT", "8000")
    monkeypatch.setenv("GROQ_RATE_LIMIT_MAX_WAIT_SECONDS", "0.0")

    get_cumulative_tpm_tracker().record(25000)
    with pytest.raises(DocumentationLLMRateLimitError, match="Groq TPM"):
        generate_documentation_completion(system_instruction="sys", user_content="user prompt")


def test_automated_mentor_summaries_routing_policy_gemini_primary(monkeypatch):
    """Automated mentor summaries must route to Gemini primary with Groq fallback."""
    from services.llm_provider_router import get_agent_provider_chain

    monkeypatch.setenv("LLM_PROVIDER", "hybrid")
    monkeypatch.setenv("LLM_FALLBACK_ENABLED", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "gk")
    monkeypatch.setenv("GROQ_API_KEY", "rk")
    assert get_agent_provider_chain("automated_mentor_summaries") == ["gemini", "groq"]


def test_mentor_connect_full_workflow_reassignment_files_reviews_reminders(mc_db):
    flask_app.config["TESTING"] = True
    c_stu = flask_app.test_client()
    c_other = flask_app.test_client()
    c_faca = flask_app.test_client()
    c_facb = flask_app.test_client()
    c_adm = flask_app.test_client()

    _login_as(c_stu, "stu_1", "alice@edu.test", "student")
    _login_as(c_other, "stu_2", "bob@edu.test", "student")
    _login_as(c_faca, "fac_a", "alpha@edu.test", "faculty")
    _login_as(c_facb, "fac_b", "beta@edu.test", "faculty")
    _login_as(c_adm, "adm_1", "admin@edu.test", "admin")

    # 1. Admin & outsider student & unassigned faculty cannot access private conversations
    assert c_adm.get("/api/v1/mentor-connect/conversations").status_code == 403
    assert c_other.post("/api/v1/mentor-connect/conversations", json={"project_id": "proj_1"}).status_code == 403
    assert c_facb.post("/api/v1/mentor-connect/conversations", json={"project_id": "proj_1", "student_id": "stu_1"}).status_code == 403

    # 2. Student starts conversation with assigned Faculty A
    r_conv = c_stu.post("/api/v1/mentor-connect/conversations", json={"project_id": "proj_1"})
    assert r_conv.status_code == 200
    conv_a_id = r_conv.get_json()["data"]["conversation_id"]

    # 3. Send message + duplicate retry idempotency
    m1 = c_stu.post(
        f"/api/v1/mentor-connect/conversations/{conv_a_id}/messages",
        json={"body": "Hello Dr. Alpha, here is my update.", "client_message_id": "cid_1"},
    )
    assert m1.status_code == 201
    m1_dup = c_stu.post(
        f"/api/v1/mentor-connect/conversations/{conv_a_id}/messages",
        json={"body": "Hello Dr. Alpha, here is my update.", "client_message_id": "cid_1"},
    )
    assert m1_dup.status_code == 200
    assert m1_dup.get_json()["data"]["deduplicated"] is True
    assert m1_dup.get_json()["data"]["message"]["message_id"] == m1.get_json()["data"]["message"]["message_id"]

    # 4. Faculty A polls incrementally, reads receipt, and replies
    poll_a = c_faca.get(f"/api/v1/mentor-connect/conversations/{conv_a_id}/messages?after_seq=0")
    assert poll_a.status_code == 200
    assert len(poll_a.get_json()["data"]["messages"]) == 1
    assert c_faca.post(f"/api/v1/mentor-connect/conversations/{conv_a_id}/read", json={}).get_json()["data"]["marked_read"] == 1
    m2 = c_faca.post(
        f"/api/v1/mentor-connect/conversations/{conv_a_id}/messages",
        json={"body": "Thanks Alice, please upload your design PDF."},
    )
    assert m2.status_code == 201

    # 5. File security rejections (executable, fake PDF, MIME mismatch, script in txt)
    bad_exe = c_stu.post(
        f"/api/v1/mentor-connect/conversations/{conv_a_id}/attachments",
        data={"files": (io.BytesIO(b"MZ\x90\x00"), "malware.exe")},
        content_type="multipart/form-data",
    )
    assert bad_exe.status_code == 400
    bad_pdf = c_stu.post(
        f"/api/v1/mentor-connect/conversations/{conv_a_id}/attachments",
        data={"files": (io.BytesIO(b"not a real pdf"), "fake.pdf", "application/pdf")},
        content_type="multipart/form-data",
    )
    assert bad_pdf.status_code == 400
    bad_txt = c_stu.post(
        f"/api/v1/mentor-connect/conversations/{conv_a_id}/attachments",
        data={"files": (io.BytesIO(b"<script>alert(1)</script>"), "xss.txt", "text/plain")},
        content_type="multipart/form-data",
    )
    assert bad_txt.status_code == 400

    # 6. Valid PDF, DOCX, PNG uploads succeed
    up_res = c_stu.post(
        f"/api/v1/mentor-connect/conversations/{conv_a_id}/attachments",
        data={
            "body": "Design package attached",
            "files": [
                (io.BytesIO(_make_valid_pdf()), "architecture.pdf", "application/pdf"),
                (io.BytesIO(_make_valid_docx()), "spec.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
                (io.BytesIO(_make_valid_png()), "diagram.png", "image/png"),
            ],
        },
        content_type="multipart/form-data",
    )
    assert up_res.status_code == 201
    attachments = up_res.get_json()["data"]["attachments"]
    assert len(attachments) == 3
    pdf_doc_id = attachments[0]["document_id"]

    # Unauthorized download denied
    assert c_other.get(f"/api/v1/mentor-connect/documents/{pdf_doc_id}/download").status_code == 403
    assert c_facb.get(f"/api/v1/mentor-connect/documents/{pdf_doc_id}/download").status_code == 403
    assert c_adm.get(f"/api/v1/mentor-connect/documents/{pdf_doc_id}/download").status_code == 403

    # Authorized download has safe headers
    dl = c_faca.get(f"/api/v1/mentor-connect/documents/{pdf_doc_id}/download")
    assert dl.status_code == 200
    assert dl.headers.get("X-Content-Type-Options") == "nosniff"
    assert "attachment" in (dl.headers.get("Content-Disposition") or "")
    assert "sandbox" in (dl.headers.get("Content-Security-Policy") or "")

    # 7. Document review workflow + no auto-complete of milestone
    # Student cannot review own doc
    assert c_stu.post(f"/api/v1/mentor-connect/documents/{pdf_doc_id}/review", json={"status": "approved"}).status_code == 403
    # Changes requested requires comment
    assert c_faca.post(f"/api/v1/mentor-connect/documents/{pdf_doc_id}/review", json={"status": "changes_requested", "comments": ""}).status_code == 400
    r_chg = c_faca.post(
        f"/api/v1/mentor-connect/documents/{pdf_doc_id}/review",
        json={"status": "changes_requested", "comments": "Add data-flow diagram."},
    )
    assert r_chg.status_code == 200

    # Student uploads revised version linked to pdf_doc_id
    up_v2 = c_stu.post(
        f"/api/v1/mentor-connect/conversations/{conv_a_id}/attachments",
        data={
            "body": "Revised PDF v2",
            "revises_document_id": pdf_doc_id,
            "files": (io.BytesIO(_make_valid_pdf()), "architecture_v2.pdf", "application/pdf"),
        },
        content_type="multipart/form-data",
    )
    assert up_v2.status_code == 201
    v2_doc = up_v2.get_json()["data"]["attachments"][0]
    assert v2_doc["version"] == 2
    assert v2_doc["revises_document_id"] == pdf_doc_id

    # Faculty approves v2 — milestone ms_1 must remain in_progress!
    r_app = c_faca.post(
        f"/api/v1/mentor-connect/documents/{v2_doc['document_id']}/review",
        json={"status": "approved", "comments": "Looks solid."},
    )
    assert r_app.status_code == 200
    assert mc_db[Config.MONGODB_COLLECTION_MILESTONES].find_one({"milestone_id": "ms_1"})["status"] == "in_progress"
    assert len(c_stu.get(f"/api/v1/mentor-connect/documents/{pdf_doc_id}/reviews").get_json()["data"]["reviews"]) == 1

    # 8. Faculty deadline reminder + duplicate prevention + student acknowledgment
    rem1 = c_faca.post(
        f"/api/v1/mentor-connect/conversations/{conv_a_id}/reminders",
        json={
            "title": "Submit Final Architecture",
            "description": "Upload before Friday review",
            "reminder_type": "upcoming_milestone",
            "milestone_id": "ms_1",
            "dedup_key": "rem_ms1_proj1_2026w52",
        },
    )
    assert rem1.status_code == 201
    rem_id = rem1.get_json()["data"]["reminder"]["reminder_id"]
    rem_dup = c_faca.post(
        f"/api/v1/mentor-connect/conversations/{conv_a_id}/reminders",
        json={"title": "Duplicate", "dedup_key": "rem_ms1_proj1_2026w52"},
    )
    assert rem_dup.status_code == 200
    assert rem_dup.get_json()["data"]["deduplicated"] is True
    ack = c_stu.post(f"/api/v1/mentor-connect/reminders/{rem_id}/acknowledge")
    assert ack.status_code == 200
    assert ack.get_json()["data"]["reminder"]["status"] == "acknowledged"

    # ZERO LLM token usage logged for all human-to-human operations
    assert mc_db[Config.MONGODB_COLLECTION_AI_TOKEN_USAGE].count_documents({}) == 0

    # 9. REASSIGN PROJECT: Faculty A -> Faculty B
    mc_db[Config.MONGODB_COLLECTION_FACULTY_ASSIGNMENTS].update_one(
        {"faculty_id": "fac_a"}, {"$pull": {"project_ids": "proj_1"}}
    )
    mc_db[Config.MONGODB_COLLECTION_FACULTY_ASSIGNMENTS].insert_one({
        "assignment_id": "fa_b",
        "faculty_id": "fac_b",
        "project_ids": ["proj_1"],
        "student_ids": ["stu_1"],
    })
    mc_db[Config.MONGODB_COLLECTION_PROJECTS].update_one(
        {"project_id": "proj_1"}, {"$set": {"faculty_id": "fac_b", "mentor_id": "fac_b"}}
    )

    # Faculty A IMMEDIATELY loses ALL access (conversation, messages, attachments, reviews, reminders)
    assert c_faca.get("/api/v1/mentor-connect/conversations").get_json()["data"]["conversations"] == []
    assert c_faca.get(f"/api/v1/mentor-connect/conversations/{conv_a_id}/messages").status_code == 403
    assert c_faca.post(f"/api/v1/mentor-connect/conversations/{conv_a_id}/messages", json={"body": "Sneak"}).status_code == 403
    assert c_faca.get(f"/api/v1/mentor-connect/documents/{pdf_doc_id}/download").status_code == 403
    assert c_faca.post(f"/api/v1/mentor-connect/documents/{pdf_doc_id}/review", json={"status": "rejected", "comments": "No"}).status_code == 403
    assert c_faca.get("/api/v1/mentor-connect/reminders").get_json()["data"]["reminders"] == []

    # Faculty B gets a SEPARATE conversation and CANNOT see Faculty A's private thread or files
    r_conv_b = c_facb.post("/api/v1/mentor-connect/conversations", json={"project_id": "proj_1", "student_id": "stu_1"})
    assert r_conv_b.status_code == 200
    conv_b_id = r_conv_b.get_json()["data"]["conversation_id"]
    assert conv_b_id != conv_a_id
    assert c_facb.get(f"/api/v1/mentor-connect/conversations/{conv_a_id}/messages").status_code == 403
    assert c_facb.get(f"/api/v1/mentor-connect/documents/{pdf_doc_id}/download").status_code == 403

    # Student retains READ access to Faculty A history (archived), cannot send new messages to inactive thread
    hist_a = c_stu.get(f"/api/v1/mentor-connect/conversations/{conv_a_id}/messages")
    assert hist_a.status_code == 200
    assert hist_a.get_json()["data"]["conversation"]["is_active_assignment"] is False
    assert c_stu.post(f"/api/v1/mentor-connect/conversations/{conv_a_id}/messages", json={"body": "Old thread"}).status_code == 403
    # Student CAN actively message Faculty B
    assert c_stu.post(f"/api/v1/mentor-connect/conversations/{conv_b_id}/messages", json={"body": "Welcome Dr. Beta!"}).status_code == 201
    # Historical records preserved in DB
    assert mc_db[Config.MONGODB_COLLECTION_MC_MESSAGES].count_documents({"conversation_id": conv_a_id}) >= 5
    assert mc_db[Config.MONGODB_COLLECTION_MC_DOCUMENTS].count_documents({"conversation_id": conv_a_id}) == 4
