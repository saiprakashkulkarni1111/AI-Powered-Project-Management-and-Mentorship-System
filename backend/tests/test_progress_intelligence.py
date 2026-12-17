"""Tests for Phase 3 Intelligent Progress Tracking Center features."""

from datetime import datetime, timedelta, timezone
import os
import sys
from unittest.mock import patch

from bson import ObjectId
import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import ensure_indexes, set_custom_mongo_db, set_db_override  # noqa: E402


@pytest.fixture()
def test_db():
    client = mongomock.MongoClient()
    db = client[Config.MONGODB_DATABASE]
    set_db_override(db)
    set_custom_mongo_db(db)
    ensure_indexes(db)
    yield db
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


@pytest.fixture()
def rich_project(test_db):
    today = datetime.now(timezone.utc).date()
    stu_a = "stu_prog_a"
    stu_b = "stu_prog_b"
    pid = "proj_prog_intel_01"
    other_pid = "proj_prog_other_02"

    test_db["users"].insert_many([
        {
            "id": stu_a,
            "student_id": stu_a,
            "name": "Alice Owner",
            "email": "alice@test.edu",
            "password_hash": "hash",
            "role": "student",
            "skills": ["Python", "Flask"],
        },
        {
            "id": stu_b,
            "student_id": stu_b,
            "name": "Bob Outsider",
            "email": "bob@test.edu",
            "password_hash": "hash",
            "role": "student",
            "skills": ["Go"],
        },
    ])

    test_db["projects"].insert_many([
        {
            "_id": ObjectId(),
            "project_id": pid,
            "id": pid,
            "student_id": stu_a,
            "project_title": "Smart Campus Analytics",
            "domain": "Data Science",
            "start_date": (today - timedelta(days=10)).isoformat(),
            "deadline": (today + timedelta(days=20)).isoformat(),
            "duration_weeks": 4,
            "team_profiles": [
                {"id": stu_a, "name": "Alice Owner", "role": "Backend Lead", "skills": ["Python", "Flask"], "responsibility": "API & DB"},
                {"id": "mem_2", "name": "Sara Frontend", "role": "UI Engineer", "skills": ["React", "Recharts"], "responsibility": "Dashboards"},
            ],
        },
        {
            "_id": ObjectId(),
            "project_id": other_pid,
            "id": other_pid,
            "student_id": stu_b,
            "project_title": "Outsider Project",
            "domain": "Robotics",
            "start_date": today.isoformat(),
            "deadline": (today + timedelta(days=14)).isoformat(),
        },
    ])

    ms1_id = "ms_intel_1"
    ms2_id = "ms_intel_2"
    test_db["milestones"].insert_many([
        {
            "id": ms1_id,
            "project_id": pid,
            "student_id": stu_a,
            "title": "Data Pipeline",
            "status": "In Progress",
            "start_date": (today - timedelta(days=10)).isoformat(),
            "deadline": (today + timedelta(days=3)).isoformat(),
        },
        {
            "id": ms2_id,
            "project_id": pid,
            "student_id": stu_a,
            "title": "Analytics UI",
            "status": "Not Started",
            "start_date": (today + timedelta(days=4)).isoformat(),
            "deadline": (today + timedelta(days=18)).isoformat(),
        },
    ])

    test_db["tasks"].insert_many([
        {
            "id": "TASK-1",
            "task_id": "TASK-1",
            "project_id": pid,
            "student_id": stu_a,
            "title": "Schema Design",
            "status": "completed",
            "priority": "P0",
            "milestone_id": ms1_id,
            "milestone": "Data Pipeline",
            "assigned_to": stu_a,
            "assignee": {"id": stu_a, "name": "Alice Owner"},
            "start_date": (today - timedelta(days=9)).isoformat(),
            "due_date": (today - timedelta(days=4)).isoformat(),
            "dueDate": (today - timedelta(days=4)).isoformat(),
            "completed_at": (today - timedelta(days=5)).isoformat(),
            "dependencies": [],
        },
        {
            "id": "TASK-2",
            "task_id": "TASK-2",
            "project_id": pid,
            "student_id": stu_a,
            "title": "Ingest API",
            "status": "in_progress",
            "priority": "P1",
            "milestone_id": ms1_id,
            "milestone": "Data Pipeline",
            "assigned_to": stu_a,
            "assignee": {"id": stu_a, "name": "Alice Owner"},
            "start_date": (today - timedelta(days=4)).isoformat(),
            "due_date": (today - timedelta(days=1)).isoformat(),  # Overdue 1 day
            "dueDate": (today - timedelta(days=1)).isoformat(),
            "dependencies": ["TASK-1"],
        },
        {
            "id": "TASK-3",
            "task_id": "TASK-3",
            "project_id": pid,
            "student_id": stu_a,
            "title": "Charts Workspace",
            "status": "backlog",
            "priority": "P1",
            "milestone_id": ms2_id,
            "milestone": "Analytics UI",
            "assigned_to": "mem_2",
            "assignee": {"id": "mem_2", "name": "Sara Frontend"},
            "start_date": today.isoformat(),
            "due_date": (today + timedelta(days=8)).isoformat(),
            "dueDate": (today + timedelta(days=8)).isoformat(),
            "dependencies": ["TASK-2"],
        },
        {
            "id": "TASK-OTHER",
            "task_id": "TASK-OTHER",
            "project_id": other_pid,
            "student_id": stu_b,
            "title": "Outsider Task",
            "status": "backlog",
        },
    ])

    return {"stu_a": stu_a, "stu_b": stu_b, "pid": pid, "other_pid": other_pid}


def _client_as(uid: str):
    client = flask_app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = uid
    return client


def test_empty_project_and_passive_get_creates_zero_snapshots(test_db):
    stu = "stu_empty"
    pid = "proj_empty_01"
    test_db["users"].insert_one({"id": stu, "student_id": stu, "name": "Empty Owner", "email": "e@t.edu", "role": "student"})
    test_db["projects"].insert_one({"_id": ObjectId(), "project_id": pid, "id": pid, "student_id": stu, "project_title": "Empty Test"})

    client = _client_as(stu)
    r1 = client.get(f"/api/v1/progress/projects/{pid}")
    assert r1.status_code == 200
    data = r1.get_json()["data"]
    assert data["overall_completion_pct"] == 0.0
    assert data["health"]["score"] == 100
    assert data["health"]["band"] == "Healthy"
    assert data["visualizations"]["has_historical_snapshots"] is False
    assert test_db["progress_updates"].count_documents({"project_id": pid, "record_type": "snapshot"}) == 0

    # Refreshing GET multiple times never creates duplicate snapshots or LLM token usage
    r2 = client.get(f"/api/v1/progress/projects/{pid}")
    assert r2.status_code == 200
    assert test_db["progress_updates"].count_documents({"project_id": pid, "record_type": "snapshot"}) == 0
    assert test_db["ai_token_usage"].count_documents({"project_id": pid}) == 0


def test_health_score_snapshots_team_workload_and_forecast(test_db, rich_project):
    client = _client_as(rich_project["stu_a"])
    pid = rich_project["pid"]

    # Overview check
    res = client.get(f"/api/v1/progress/projects/{pid}")
    assert res.status_code == 200
    data = res.get_json()["data"]

    assert 0 <= data["health"]["score"] <= 100
    assert data["health"]["band"] in ("Healthy", "Needs attention", "At risk", "Critical")
    assert len(data["health"]["score_breakdown"]) == 5

    # Team workload reflects real team_profiles & assignments
    tw = data["team_workload"]
    assert tw["has_team_profiles"] is True
    assert tw["member_count"] == 2
    by_name = {m["name"]: m for m in tw["members"]}
    assert by_name["Alice Owner"]["assigned_tasks"] == 2
    assert by_name["Alice Owner"]["completed_tasks"] == 1
    assert by_name["Alice Owner"]["overdue_tasks"] == 1
    assert by_name["Sara Frontend"]["assigned_tasks"] == 1
    assert by_name["Sara Frontend"]["pending_tasks"] == 1

    # Forecast check
    fc = data["forecast"]
    assert fc["available"] is True
    assert fc["weekly_velocity_tasks"] is not None
    assert "calculation_explanation" in fc

    # Evaluate persists initial snapshot, duplicate evaluate does not double insert
    e1 = client.post(f"/api/v1/progress/projects/{pid}/evaluate")
    assert e1.status_code == 200
    e2 = client.post(f"/api/v1/progress/projects/{pid}/evaluate")
    assert e2.status_code == 200
    assert test_db["progress_updates"].count_documents({"project_id": pid, "record_type": "snapshot"}) == 1

    # Complete TASK-2 with optional completion evidence -> creates second distinct snapshot
    c_res = client.patch(
        f"/api/v1/progress/projects/{pid}/tasks/TASK-2/status",
        json={
            "status": "Completed",
            "reason": "Finished Ingest API",
            "completion_evidence": {
                "repo_or_commit_url": "https://github.com/example/repo/commit/abc123",
                "testing_notes": "All unit tests pass.",
                "implementation_summary": "Added Fast/Flask ingest endpoint.",
            },
        },
    )
    assert c_res.status_code == 200
    task_out = c_res.get_json()["data"]["task"]
    assert task_out["completion_evidence"]["repo_or_commit_url"].startswith("https://github.com/")
    assert test_db["progress_updates"].count_documents({"project_id": pid, "record_type": "snapshot"}) == 2


def test_dependency_validation_rejects_cycles_and_cross_project(test_db, rich_project):
    client = _client_as(rich_project["stu_a"])
    pid = rich_project["pid"]

    # Reject circular dependency (TASK-1 currently has TASK-2 depending on it, TASK-3 depends on TASK-2)
    cyc = client.patch(
        f"/api/v1/progress/projects/{pid}/tasks/TASK-1/dependencies",
        json={"dependencies": ["TASK-3"]},
    )
    assert cyc.status_code == 400
    assert "circular" in cyc.get_json()["error"].lower()

    # Reject cross-project dependency
    cross = client.patch(
        f"/api/v1/progress/projects/{pid}/tasks/TASK-3/dependencies",
        json={"dependencies": ["TASK-OTHER"]},
    )
    assert cross.status_code == 400


def test_what_if_simulation_does_not_mutate_db(test_db, rich_project):
    client = _client_as(rich_project["stu_a"])
    pid = rich_project["pid"]

    before_t3 = test_db["tasks"].find_one({"id": "TASK-3"})
    before_ms2 = test_db["milestones"].find_one({"id": "ms_intel_2"})

    sim_res = client.post(
        f"/api/v1/progress/projects/{pid}/simulate",
        json={"task_id": "TASK-2", "delay_days": 5},
    )
    assert sim_res.status_code == 200
    sim = sim_res.get_json()["simulation"]
    assert sim["is_simulation"] is True
    assert sim["persisted"] is False
    assert sim["affected_tasks_count"] == 2  # TASK-2 + downstream TASK-3
    assert sim["dependent_downstream_count"] == 1
    assert any(t["task_id"] == "TASK-3" for t in sim["impacted_tasks"])

    # Verify DB untouched
    after_t3 = test_db["tasks"].find_one({"id": "TASK-3"})
    after_ms2 = test_db["milestones"].find_one({"id": "ms_intel_2"})
    assert after_t3["due_date"] == before_t3["due_date"]
    assert after_ms2["deadline"] == before_ms2["deadline"]


def test_activity_feed_cross_student_isolation_and_explicit_insights(test_db, rich_project):
    pid = rich_project["pid"]
    outsider = _client_as(rich_project["stu_b"])

    # Cross-student isolation check across new endpoints
    assert outsider.post(f"/api/v1/progress/projects/{pid}/simulate", json={"task_id": "TASK-2", "delay_days": 3}).status_code == 403
    assert outsider.get(f"/api/v1/progress/projects/{pid}/activity-feed").status_code == 403
    assert outsider.post(f"/api/v1/progress/projects/{pid}/insights").status_code == 403

    owner = _client_as(rich_project["stu_a"])
    feed_res = owner.get(f"/api/v1/progress/projects/{pid}/activity-feed")
    assert feed_res.status_code == 200

    fake_json = (
        '{"executive_summary": "1 task overdue.", '
        '"health_explanation": "Overdue task reduces score.", '
        '"priority_actions": ["Complete Ingest API"], '
        '"team_or_risk_note": "Alice has 1 overdue task."}'
    )
    fake_usage = {"prompt_tokens": 180, "completion_tokens": 60, "total_tokens": 240}
    with patch(
        "services.groq_service.generate_structured_completion_with_usage",
        return_value=(fake_json, fake_usage, "openai/gpt-oss-120b"),
    ):
        ins_res = owner.post(f"/api/v1/progress/projects/{pid}/insights")
    assert ins_res.status_code == 200
    ins_data = ins_res.get_json()["data"]
    assert ins_data["insights"]["executive_summary"] == "1 task overdue."
    assert ins_data["token_usage"]["total_tokens"] == 240
    assert test_db["ai_token_usage"].count_documents({"project_id": pid, "agent": "progress_tracking_agent"}) == 1
