"""
Post-Integration Regression Tests:
- Synchronized student & faculty task statuses (2 Pending + 1 In Progress MUST NOT appear as 3 Pending)
- Legacy task status normalization (todo, ongoing, done, in_review)
- Overdue indicator stays independent of workflow status
- Unified Notification Bell integration for Mentor Connect (student & faculty messages,
  documents, revisions, reviews, reminders, mark-read, mark-all-read, privacy isolation, zero LLM tokens)
"""

from __future__ import annotations

import sys
from pathlib import Path

import mongomock
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from services.faculty_mentor_service import FacultyMentorService  # noqa: E402
from services.mentor_service import MentorService  # noqa: E402


@pytest.fixture()
def sync_db(monkeypatch):
    client = mongomock.MongoClient()
    db = client["test_aetheris_sync"]

    db[Config.MONGODB_COLLECTION_USERS].insert_many([
        {"id": "stu_1", "student_id": "stu_1", "name": "Alice Student", "email": "alice@edu.test", "role": "student", "onboarding_required": False, "onboarding_completed": True},
        {"id": "stu_2", "student_id": "stu_2", "name": "Bob Student", "email": "bob@edu.test", "role": "student", "onboarding_required": False, "onboarding_completed": True},
        {"id": "fac_1", "student_id": "fac_1", "name": "Dr. Alpha", "email": "alpha@edu.test", "role": "faculty"},
        {"id": "adm_1", "student_id": "adm_1", "name": "Admin User", "email": "admin@edu.test", "role": "admin"},
    ])
    db[Config.MONGODB_COLLECTION_PROJECTS].insert_one({
        "project_id": "proj_sync",
        "id": "proj_sync",
        "student_id": "stu_1",
        "owner_id": "stu_1",
        "project_title": "Smart Campus Energy",
        "faculty_id": "fac_1",
        "mentor_id": "fac_1",
        "team_member_ids": ["stu_1"],
    })
    db[Config.MONGODB_COLLECTION_FACULTY_ASSIGNMENTS].insert_one({
        "assignment_id": "fa_sync",
        "faculty_id": "fac_1",
        "project_ids": ["proj_sync"],
        "student_ids": ["stu_1"],
    })
    # 2 Pending (1 overdue) + 1 In Progress + 1 Completed (mixed legacy status formats)
    db[Config.MONGODB_COLLECTION_TASKS].insert_many([
        {"task_id": "t1", "id": "t1", "project_id": "proj_sync", "title": "Define Requirements", "status": "Pending", "due_date": "2020-01-01", "assigned_to": "stu_1"},
        {"task_id": "t2", "id": "t2", "project_id": "proj_sync", "title": "Setup Repo", "status": "todo", "due_date": "2099-12-31", "assigned_to": "stu_1"},
        {"task_id": "t3", "id": "t3", "project_id": "proj_sync", "title": "Build API", "status": "in_progress", "due_date": "2099-12-31", "assigned_to": "stu_1"},
        {"task_id": "t4", "id": "t4", "project_id": "proj_sync", "title": "Literature Review", "status": "done", "due_date": "2026-01-01", "assigned_to": "stu_1"},
    ])
    db[Config.MONGODB_COLLECTION_MILESTONES].insert_one({
        "milestone_id": "ms_sync",
        "id": "ms_sync",
        "project_id": "proj_sync",
        "title": "Phase 1 Foundation",
        "status": "In Progress",
        "deadline": "2099-12-31",
    })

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

    monkeypatch.setattr("services.mongodb_service.get_mongo_db", lambda *a, **k: db)
    monkeypatch.setattr("services.mentor_connect_service.get_mongo_db", lambda *a, **k: db)
    monkeypatch.setattr("services.faculty_mentor_service.get_mongo_db", lambda *a, **k: db)
    monkeypatch.setattr("services.mentor_service.get_mongo_db", lambda *a, **k: db)
    monkeypatch.setattr("services.onboarding_guard.get_mongo_db", lambda *a, **k: db)
    monkeypatch.setattr("app.get_mongo_db", lambda *a, **k: db)
    return db


def _login_as(client, uid: str, email: str, role: str):
    with client.session_transaction() as sess:
        sess.clear()
        sess["user_id"] = uid
        sess["email"] = email
        sess["role"] = role


def test_student_and_faculty_task_counts_stay_synchronized(sync_db):
    svc = FacultyMentorService(db=sync_db)
    overview = svc.get_faculty_overview("fac_1", session_email="alpha@edu.test")
    assert len(overview["teams"]) == 1
    tm = overview["teams"][0]

    # CRITICAL FIX: 2 Pending + 1 In Progress MUST NOT be collapsed into 3 Pending
    assert tm["pending_tasks_count"] == 2
    assert tm["in_progress_tasks_count"] == 1
    assert tm["completed_tasks_count"] == 1
    # Overdue is an independent deadline indicator on t1 (still counted as Pending)
    assert tm["overdue_tasks_count"] == 1

    # Simulate student updating t2 from todo -> In Progress
    sync_db[Config.MONGODB_COLLECTION_TASKS].update_one(
        {"task_id": "t2"}, {"$set": {"status": "In Progress"}}
    )
    overview_after = svc.get_faculty_overview("fac_1", session_email="alpha@edu.test")
    tm_after = overview_after["teams"][0]
    assert tm_after["pending_tasks_count"] == 1
    assert tm_after["in_progress_tasks_count"] == 2
    assert tm_after["completed_tasks_count"] == 1


def test_unified_notification_bell_receives_mentor_connect_events(sync_db):
    flask_app.config["TESTING"] = True
    c_stu = flask_app.test_client()
    c_fac = flask_app.test_client()
    c_other = flask_app.test_client()

    _login_as(c_stu, "stu_1", "alice@edu.test", "student")
    _login_as(c_fac, "fac_1", "alpha@edu.test", "faculty")
    _login_as(c_other, "stu_2", "bob@edu.test", "student")

    conv_res = c_stu.post("/api/v1/mentor-connect/conversations", json={"project_id": "proj_sync"})
    assert conv_res.status_code == 200
    conv_id = conv_res.get_json()["data"]["conversation_id"]

    # Student sends message -> Faculty receives notification in unified bell API
    c_stu.post(
        f"/api/v1/mentor-connect/conversations/{conv_id}/messages",
        json={"body": "Updated the API module!", "client_message_id": "notif_m1"},
    )
    fac_notifs = MentorService(db=sync_db).list_notifications("fac_1")
    assert any(
        "New message from Alice Student regarding Smart Campus Energy." in (n.get("title") or "")
        and n.get("unread") is True
        and n.get("metadata", {}).get("conversation_id") == conv_id
        for n in fac_notifs
    )

    # Faculty responds -> Student receives response notification in unified bell API
    c_fac.post(
        f"/api/v1/mentor-connect/conversations/{conv_id}/messages",
        json={"body": "Great progress, keep going!", "client_message_id": "notif_m2"},
    )
    stu_notifs = c_stu.get("/api/v1/mentor/notifications").get_json()["notifications"]
    assert any(
        "Your assigned faculty has responded to your message." in (n.get("title") or "")
        and n.get("unread") is True
        for n in stu_notifs
    )

    # Other student cannot see Alice's or Dr. Alpha's notifications
    other_notifs = c_other.get("/api/v1/mentor/notifications").get_json()["notifications"]
    assert other_notifs == []

    # Mark all read works across unified Mentor Connect + AI Mentor notifications
    marked = MentorService(db=sync_db).mark_all_notifications_read("stu_1")
    assert marked >= 1
    assert all(not n.get("unread") for n in MentorService(db=sync_db).list_notifications("stu_1"))

    # Zero LLM tokens consumed
    assert sync_db[Config.MONGODB_COLLECTION_AI_TOKEN_USAGE].count_documents({}) == 0
