"""
Regression tests for Milestone 4 pre-redesign audit fixes:
- Issue 1: Mentor Connect inline PDF preview headers & RBAC (no CSP `sandbox` on inline PDFs;
  downloads and .txt previews keep `sandbox`; unauthorized/reassigned access remains 403)
- Issue 2: Canonical progress calculation consistency across ProgressTrackingAgent,
  MilestoneRepository, and /dashboard-summary (task % vs milestone % vs phase avg %)
- Issue 4: Completion forecast minimum observation window, insufficient-data handling,
  effort-weighting, dependency-chain floor, early-burst detection, and confidence levels
"""

from __future__ import annotations

import io
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import mongomock
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agents.progress_tracking_agent import ProgressTrackingAgent  # noqa: E402
from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import set_custom_mongo_db, set_db_override  # noqa: E402
from repositories.milestone_repository import MilestoneRepository  # noqa: E402


def _make_valid_pdf() -> bytes:
    return b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"


def _login(client, user_id: str, email: str, role: str):
    with client.session_transaction() as sess:
        sess.clear()
        sess["user_id"] = user_id
        sess["email"] = email
        sess["role"] = role


@pytest.fixture()
def audit_db(monkeypatch):
    client = mongomock.MongoClient()
    db = client["test_aetheris_audit_fixes"]
    set_db_override(db)
    set_custom_mongo_db(db)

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
    monkeypatch.setattr("routes.projects.get_mongo_db", lambda *a, **k: db)

    yield db

    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


def test_mentor_connect_pdf_preview_headers_and_rbac(audit_db):
    """Inline PDF preview must NOT carry CSP `sandbox`, while downloads & .txt keep it and RBAC stays strict."""
    audit_db[Config.MONGODB_COLLECTION_USERS].insert_many([
        {"id": "s1", "student_id": "s1", "name": "Alice", "email": "alice@edu.test", "role": "student", "onboarding_required": False, "onboarding_completed": True},
        {"id": "s2", "student_id": "s2", "name": "Bob", "email": "bob@edu.test", "role": "student", "onboarding_required": False, "onboarding_completed": True},
        {"id": "fa", "student_id": "fa", "name": "Dr. Alpha", "email": "alpha@edu.test", "role": "faculty"},
        {"id": "fb", "student_id": "fb", "name": "Dr. Beta", "email": "beta@edu.test", "role": "faculty"},
        {"id": "ad", "student_id": "ad", "name": "Admin", "email": "admin@edu.test", "role": "admin"},
    ])
    audit_db[Config.MONGODB_COLLECTION_PROJECTS].insert_one({
        "project_id": "p_mc",
        "id": "p_mc",
        "student_id": "s1",
        "owner_id": "s1",
        "project_title": "Grid PDF Test",
        "faculty_id": "fa",
        "mentor_id": "fa",
        "team_member_ids": ["s1"],
    })
    audit_db[Config.MONGODB_COLLECTION_FACULTY_ASSIGNMENTS].insert_one({
        "assignment_id": "fa_1",
        "faculty_id": "fa",
        "project_ids": ["p_mc"],
        "student_ids": ["s1"],
    })

    flask_app.config["TESTING"] = True
    c_stu = flask_app.test_client()
    c_other = flask_app.test_client()
    c_fa = flask_app.test_client()
    c_fb = flask_app.test_client()
    c_adm = flask_app.test_client()

    _login(c_stu, "s1", "alice@edu.test", "student")
    _login(c_other, "s2", "bob@edu.test", "student")
    _login(c_fa, "fa", "alpha@edu.test", "faculty")
    _login(c_fb, "fb", "beta@edu.test", "faculty")
    _login(c_adm, "ad", "admin@edu.test", "admin")

    conv_id = c_stu.post("/api/v1/mentor-connect/conversations", json={"project_id": "p_mc"}).get_json()["data"]["conversation_id"]
    up = c_stu.post(
        f"/api/v1/mentor-connect/conversations/{conv_id}/attachments",
        data={
            "body": "PDF + TXT",
            "files": [
                (io.BytesIO(_make_valid_pdf()), "proposal.pdf", "application/pdf"),
                (io.BytesIO(b"Plain notes content"), "notes.txt", "text/plain"),
            ],
        },
        content_type="multipart/form-data",
    )
    assert up.status_code == 201
    atts = up.get_json()["data"]["attachments"]
    pdf_id, txt_id = atts[0]["document_id"], atts[1]["document_id"]

    # Both student and assigned faculty can preview PDF inline without CSP sandbox blocking Chrome PDF viewer
    for client in (c_stu, c_fa):
        resp = client.get(f"/api/v1/mentor-connect/documents/{pdf_id}/preview")
        assert resp.status_code == 200
        assert resp.mimetype == "application/pdf"
        assert "inline" in (resp.headers.get("Content-Disposition") or "")
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"
        assert resp.headers.get("Cache-Control") == "private, no-store"
        assert resp.headers.get("X-Frame-Options") == "SAMEORIGIN"
        csp = resp.headers.get("Content-Security-Policy") or ""
        assert "sandbox" not in csp
        assert "object-src 'self'" in csp
        assert "frame-ancestors 'self'" in csp
        assert resp.data.startswith(b"%PDF-")

    # Download STILL enforces attachment + CSP sandbox
    dl = c_fa.get(f"/api/v1/mentor-connect/documents/{pdf_id}/download")
    assert dl.status_code == 200
    assert "attachment" in (dl.headers.get("Content-Disposition") or "")
    assert "sandbox" in (dl.headers.get("Content-Security-Policy") or "")

    # Non-PDF inline preview (.txt) STILL enforces CSP sandbox
    txt_prev = c_stu.get(f"/api/v1/mentor-connect/documents/{txt_id}/preview")
    assert txt_prev.status_code == 200
    assert "sandbox" in (txt_prev.headers.get("Content-Security-Policy") or "")

    # Unauthorized callers remain blocked (403)
    for bad_client in (c_other, c_fb, c_adm):
        assert bad_client.get(f"/api/v1/mentor-connect/documents/{pdf_id}/preview").status_code == 403

    # Reassignment revokes Faculty A preview immediately
    audit_db[Config.MONGODB_COLLECTION_FACULTY_ASSIGNMENTS].update_one(
        {"faculty_id": "fa"}, {"$pull": {"project_ids": "p_mc"}}
    )
    audit_db[Config.MONGODB_COLLECTION_PROJECTS].update_one(
        {"project_id": "p_mc"}, {"$set": {"faculty_id": "fb", "mentor_id": "fb"}}
    )
    assert c_fa.get(f"/api/v1/mentor-connect/documents/{pdf_id}/preview").status_code == 403


def test_progress_percentages_consistent_across_dashboard_agent_and_repository(audit_db):
    """Dashboard summary, ProgressTrackingAgent, and MilestoneRepository must agree on canonical 71.4% / 60%."""
    today = datetime.now(timezone.utc).date()
    stu_id = "stu_sync"
    pid = "proj_sync_714"

    audit_db[Config.MONGODB_COLLECTION_USERS].insert_one({
        "id": stu_id,
        "student_id": stu_id,
        "name": "Sync Student",
        "email": "sync@edu.test",
        "role": "student",
        "onboarding_required": False,
        "onboarding_completed": True,
    })
    audit_db[Config.MONGODB_COLLECTION_PROJECTS].insert_one({
        "project_id": pid,
        "id": pid,
        "student_id": stu_id,
        "project_title": "Consistency Project",
        "start_date": (today - timedelta(days=10)).isoformat(),
        "deadline": (today + timedelta(days=74)).isoformat(),
        "duration_weeks": 12,
    })
    # 5 milestones: 3 completed, 1 with 1 in_progress + 1 backlog (25% -> avg), 1 backlog (0%)
    audit_db[Config.MONGODB_COLLECTION_MILESTONES].insert_many([
        {"id": "ms1", "project_id": pid, "student_id": stu_id, "title": "M1", "status": "completed", "progress": 100},
        {"id": "ms2", "project_id": pid, "student_id": stu_id, "title": "M2", "status": "completed", "progress": 100},
        {"id": "ms3", "project_id": pid, "student_id": stu_id, "title": "M3", "status": "completed", "progress": 100},
        {"id": "ms4", "project_id": pid, "student_id": stu_id, "title": "M4", "status": "in_progress", "progress": 33},
        {"id": "ms5", "project_id": pid, "student_id": stu_id, "title": "M5", "status": "upcoming", "progress": 0},
    ])
    # 7 tasks: 5 completed, 1 in_progress, 1 backlog -> 5/7 = 71.4%
    tasks = [
        {"id": "t1", "task_id": "t1", "project_id": pid, "student_id": stu_id, "milestone_id": "ms1", "milestone": "M1", "title": "T1", "status": "completed"},
        {"id": "t2", "task_id": "t2", "project_id": pid, "student_id": stu_id, "milestone_id": "ms1", "milestone": "M1", "title": "T2", "status": "completed"},
        {"id": "t3", "task_id": "t3", "project_id": pid, "student_id": stu_id, "milestone_id": "ms2", "milestone": "M2", "title": "T3", "status": "completed"},
        {"id": "t4", "task_id": "t4", "project_id": pid, "student_id": stu_id, "milestone_id": "ms3", "milestone": "M3", "title": "T4", "status": "completed"},
        {"id": "t5", "task_id": "t5", "project_id": pid, "student_id": stu_id, "milestone_id": "ms3", "milestone": "M3", "title": "T5", "status": "completed"},
        {"id": "t6", "task_id": "t6", "project_id": pid, "student_id": stu_id, "milestone_id": "ms4", "milestone": "M4", "title": "T6", "status": "in_progress"},
        {"id": "t7", "task_id": "t7", "project_id": pid, "student_id": stu_id, "milestone_id": "ms4", "milestone": "M4", "title": "T7", "status": "backlog"},
    ]
    audit_db[Config.MONGODB_COLLECTION_TASKS].insert_many(tasks)

    # MilestoneRepository writes canonical task-based progress (71), keeping milestone_avg_progress distinct
    repo_overall = MilestoneRepository.recalculate_project_milestones(pid, stu_id, db=audit_db)
    proj_after = audit_db[Config.MONGODB_COLLECTION_PROJECTS].find_one({"project_id": pid})
    assert repo_overall == 71
    assert proj_after["progress"] == 71
    assert proj_after["milestone_avg_progress"] == 65  # (100+100+100+25+0)/5 = 65

    # ProgressTrackingAgent produces 71.4% tasks, 60.0% milestones
    agent_eval = ProgressTrackingAgent(audit_db).evaluate_project_progress(proj_after, reference_date=today)
    assert agent_eval["overall_completion_pct"] == 71.4
    assert agent_eval["task_stats"]["completion_pct"] == 71.4
    assert agent_eval["milestone_stats"]["completion_pct"] == 60.0

    # Dashboard summary endpoint returns matching canonical values + distinct milestone avg_progress
    flask_app.config["TESTING"] = True
    client = flask_app.test_client()
    _login(client, stu_id, "sync@edu.test", "student")
    resp = client.get(f"/api/v1/projects/{pid}/dashboard-summary")
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert data["overall_completion_pct"] == 71.4
    assert data["task_counts"]["completion_pct"] == 71.4
    assert data["milestone_stats"]["completion_pct"] == 60.0
    assert data["milestone_stats"]["avg_progress"] == 65


def test_forecast_withholds_unreliable_early_prediction_on_12_week_project(audit_db):
    """A 12-week project with only 1 elapsed day and 5/7 tasks done MUST NOT predict ~1 remaining day."""
    today = date(2026, 12, 24)
    stu_id = "stu_fc"
    pid = "proj_fc_12w"

    audit_db[Config.MONGODB_COLLECTION_PROJECTS].insert_one({
        "project_id": pid,
        "id": pid,
        "student_id": stu_id,
        "project_title": "12-Week Early Burst",
        "start_date": (today - timedelta(days=1)).isoformat(),
        "deadline": (today + timedelta(days=82)).isoformat(),  # 84 days (12 weeks)
        "duration_weeks": 12,
    })
    audit_db[Config.MONGODB_COLLECTION_MILESTONES].insert_many([
        {"id": f"m{i}", "project_id": pid, "student_id": stu_id, "title": f"M{i}", "status": "Completed" if i <= 3 else "In Progress"}
        for i in range(1, 6)
    ])
    audit_db[Config.MONGODB_COLLECTION_TASKS].insert_many([
        {
            "id": f"t{i}",
            "task_id": f"t{i}",
            "project_id": pid,
            "student_id": stu_id,
            "milestone_id": f"m{min(i, 5)}",
            "title": f"Task {i}",
            "status": "Completed" if i <= 5 else "Pending",
            "completed_at": today.isoformat() if i <= 5 else None,
        }
        for i in range(1, 8)
    ])

    proj_doc = audit_db[Config.MONGODB_COLLECTION_PROJECTS].find_one({"project_id": pid})
    res = ProgressTrackingAgent(audit_db).evaluate_project_progress(proj_doc, reference_date=today)
    fc = res["forecast"]

    assert fc["available"] is False
    assert fc["insufficient_data"] is True
    assert fc["confidence"] == "insufficient"
    assert fc["is_preliminary"] is True
    assert fc["estimated_completion_date"] is None
    assert fc["estimated_remaining_days"] is None
    assert fc["weekly_velocity_tasks"] is None
    assert fc["observed_elapsed_days"] == 1
    assert fc["min_observation_days"] == 7
    assert fc["remaining_tasks"] == 2
    assert fc["remaining_milestones"] == 2
    assert fc["confirmed_deadline"] == (today + timedelta(days=82)).isoformat()
    assert "7 elapsed days" in fc["reason"]
    # Zero LLM tokens logged
    assert audit_db[Config.MONGODB_COLLECTION_AI_TOKEN_USAGE].count_documents({}) == 0


def test_forecast_respects_weights_dependency_floor_and_confidence(audit_db):
    """After sufficient observation window, forecast applies effort weights, dependency floor, and confidence."""
    today = date(2026, 12, 24)
    stu_id = "stu_fc2"
    pid = "proj_fc_dep"

    audit_db[Config.MONGODB_COLLECTION_PROJECTS].insert_one({
        "project_id": pid,
        "id": pid,
        "student_id": stu_id,
        "project_title": "Weighted & Dependent Project",
        "start_date": (today - timedelta(days=10)).isoformat(),
        "deadline": (today + timedelta(days=73)).isoformat(),
        "duration_weeks": 12,
    })
    audit_db[Config.MONGODB_COLLECTION_MILESTONES].insert_many([
        {"id": "m1", "project_id": pid, "student_id": stu_id, "title": "M1", "status": "Completed"},
        {"id": "m2", "project_id": pid, "student_id": stu_id, "title": "M2", "status": "In Progress"},
        {"id": "m3", "project_id": pid, "student_id": stu_id, "title": "M3", "status": "Not Started"},
    ])
    audit_db[Config.MONGODB_COLLECTION_TASKS].insert_many([
        {"id": "t1", "task_id": "t1", "project_id": pid, "student_id": stu_id, "milestone_id": "m1", "title": "Setup", "status": "Completed", "weight": 1.0, "completed_at": (today - timedelta(days=8)).isoformat()},
        {"id": "t2", "task_id": "t2", "project_id": pid, "student_id": stu_id, "milestone_id": "m1", "title": "Schema", "status": "Completed", "weight": 1.0, "completed_at": (today - timedelta(days=6)).isoformat()},
        {"id": "t3", "task_id": "t3", "project_id": pid, "student_id": stu_id, "milestone_id": "m1", "title": "Auth", "status": "Completed", "weight": 1.0, "completed_at": (today - timedelta(days=4)).isoformat()},
        {"id": "t4", "task_id": "t4", "project_id": pid, "student_id": stu_id, "milestone_id": "m2", "title": "ML Core", "status": "In Progress", "weight": 3.0, "duration_days": 12, "dependencies": []},
        {"id": "t5", "task_id": "t5", "project_id": pid, "student_id": stu_id, "milestone_id": "m2", "title": "Integration", "status": "Pending", "weight": 2.0, "duration_days": 10, "dependencies": ["t4"]},
    ])

    proj_doc = audit_db[Config.MONGODB_COLLECTION_PROJECTS].find_one({"project_id": pid})
    fc = ProgressTrackingAgent(audit_db).evaluate_project_progress(proj_doc, reference_date=today)["forecast"]

    assert fc["available"] is True
    assert fc["effort_basis"] == "weighted"
    assert fc["dependency_floor_applied"] is True
    assert fc["estimated_remaining_days"] >= 22  # t4 (12d) -> t5 (10d)
    assert fc["confidence"] == "low"  # only 10 elapsed days of 84-day project
    assert fc["is_preliminary"] is True
    assert fc["unmodeled_milestones_remaining"] == 1
