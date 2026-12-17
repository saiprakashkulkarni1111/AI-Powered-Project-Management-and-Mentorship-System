"""Comprehensive tests for Milestone 3 Progress Tracking Agent, Orchestration, Security, and Reminders."""

from datetime import datetime, timedelta, timezone
import os
import sys

from bson import ObjectId
import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from agents.agent_registry import AgentRegistry  # noqa: E402
from agents.progress_tracking_agent import ProgressTrackingAgent  # noqa: E402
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
def seeded_project(test_db):
    today = datetime.now(timezone.utc).date()
    stu_a = "stu_alpha_01"
    stu_b = "stu_beta_02"
    proj_id = "proj_progress_01"
    proj_b_id = "proj_other_02"

    test_db["users"].insert_many([
        {
            "id": stu_a,
            "student_id": stu_a,
            "name": "Alice Researcher",
            "email": "alice@edu.test",
            "password_hash": "hash",
            "role": "student",
            "academic_level": "Undergraduate",
            "skills": ["Python", "Flask", "MongoDB", "React"],
        },
        {
            "id": stu_b,
            "student_id": stu_b,
            "name": "Bob Student",
            "email": "bob@edu.test",
            "password_hash": "hash",
            "role": "student",
            "academic_level": "Graduate",
            "skills": ["Java"],
        },
    ])

    test_db["projects"].insert_many([
        {
            "_id": ObjectId(),
            "project_id": proj_id,
            "id": proj_id,
            "student_id": stu_a,
            "project_title": "AI Academic Mentor Platform",
            "title": "AI Academic Mentor Platform",
            "problem_statement": "Build an intelligent project mentorship platform.",
            "domain": "Applied AI",
            "start_date": (today - timedelta(days=10)).isoformat(),
            "deadline": (today + timedelta(days=20)).isoformat(),
            "duration_weeks": 4,
            "total_weeks": 4,
            "technology_stack": ["Python", "Flask", "React", "MongoDB"],
        },
        {
            "_id": ObjectId(),
            "project_id": proj_b_id,
            "id": proj_b_id,
            "student_id": stu_b,
            "project_title": "Bob Private Project",
            "title": "Bob Private Project",
            "start_date": today.isoformat(),
            "deadline": (today + timedelta(days=14)).isoformat(),
        },
    ])

    ms1_id = "ms_foundation_01"
    ms2_id = "ms_backend_02"
    test_db["milestones"].insert_many([
        {
            "id": ms1_id,
            "project_id": proj_id,
            "student_id": stu_a,
            "title": "Phase 1: Data & Architecture",
            "start_date": (today - timedelta(days=10)).isoformat(),
            "deadline": (today + timedelta(days=5)).isoformat(),
            "priority": "High",
            "status": "In Progress",
        },
        {
            "id": ms2_id,
            "project_id": proj_id,
            "student_id": stu_a,
            "title": "Phase 2: API & Frontend",
            "start_date": (today + timedelta(days=2)).isoformat(),
            "deadline": (today + timedelta(days=18)).isoformat(),
            "priority": "High",
            "status": "Not Started",
        },
    ])

    test_db["tasks"].insert_many([
        {
            "id": "task_01",
            "task_id": "task_01",
            "project_id": proj_id,
            "student_id": stu_a,
            "milestone_id": ms1_id,
            "milestone": "Phase 1: Data & Architecture",
            "title": "Dataset Preprocessing",
            "status": "Completed",
            "priority": "High",
            "start_date": (today - timedelta(days=9)).isoformat(),
            "due_date": (today - timedelta(days=5)).isoformat(),
            "dueDate": (today - timedelta(days=5)).isoformat(),
            "dependencies": [],
        },
        {
            "id": "task_02",
            "task_id": "task_02",
            "project_id": proj_id,
            "student_id": stu_a,
            "milestone_id": ms1_id,
            "milestone": "Phase 1: Data & Architecture",
            "title": "MongoDB Schema Design",
            "status": "In Progress",
            "priority": "Critical",
            "start_date": (today - timedelta(days=6)).isoformat(),
            "due_date": (today - timedelta(days=2)).isoformat(),  # overdue!
            "dueDate": (today - timedelta(days=2)).isoformat(),
            "dependencies": ["Dataset Preprocessing"],
        },
        {
            "id": "task_03",
            "task_id": "task_03",
            "project_id": proj_id,
            "student_id": stu_a,
            "milestone_id": ms2_id,
            "milestone": "Phase 2: API & Frontend",
            "title": "Flask REST API Endpoints",
            "status": "Pending",
            "priority": "High",
            "start_date": (today - timedelta(days=1)).isoformat(),
            "due_date": (today + timedelta(days=6)).isoformat(),
            "dueDate": (today + timedelta(days=6)).isoformat(),
            "dependencies": ["MongoDB Schema Design"],
        },
        {
            "id": "task_04",
            "task_id": "task_04",
            "project_id": proj_id,
            "student_id": stu_a,
            "milestone_id": ms2_id,
            "milestone": "Phase 2: API & Frontend",
            "title": "React Dashboard Integration",
            "status": "Pending",
            "priority": "Medium",
            "start_date": (today + timedelta(days=4)).isoformat(),
            "due_date": (today + timedelta(days=12)).isoformat(),
            "dueDate": (today + timedelta(days=12)).isoformat(),
            "dependencies": ["Flask REST API Endpoints"],
        },
    ])

    return {
        "stu_a": stu_a,
        "stu_b": stu_b,
        "proj_id": proj_id,
        "proj_b_id": proj_b_id,
        "ms1_id": ms1_id,
        "ms2_id": ms2_id,
        "today": today,
    }


def test_zero_task_and_weighted_completion(test_db, seeded_project):
    proj_empty = {
        "_id": ObjectId(),
        "project_id": "proj_empty_00",
        "student_id": seeded_project["stu_a"],
        "project_title": "Empty Project",
    }
    test_db["projects"].insert_one(proj_empty)

    agent = ProgressTrackingAgent(test_db)
    empty_snap = agent.evaluate_project_progress(proj_empty)
    assert empty_snap["overall_completion_pct"] == 0.0
    assert empty_snap["calculation_mode"] == "zero_tasks"
    assert empty_snap["forecast"]["available"] is False

    # Seeded project: 1 of 4 completed => 25.0%
    proj_doc = test_db["projects"].find_one({"project_id": seeded_project["proj_id"]})
    snap = agent.evaluate_project_progress(proj_doc)
    assert snap["overall_completion_pct"] == 25.0
    assert snap["task_stats"]["total"] == 4
    assert snap["task_stats"]["completed"] == 1
    assert snap["task_stats"]["overdue"] == 1  # task_02 overdue
    assert snap["health"]["status"] in ("At Risk", "Delayed")
    assert snap["forecast"]["available"] is True
    assert snap["forecast"]["is_forecast"] is True

    # Weighted calculation check
    test_db["tasks"].update_one({"id": "task_01"}, {"$set": {"weight": 4.0}})
    test_db["tasks"].update_one({"id": "task_02"}, {"$set": {"weight": 2.0}})
    test_db["tasks"].update_one({"id": "task_03"}, {"$set": {"weight": 2.0}})
    test_db["tasks"].update_one({"id": "task_04"}, {"$set": {"weight": 2.0}})
    weighted_snap = agent.evaluate_project_progress(proj_doc)
    assert weighted_snap["calculation_mode"] == "weighted"
    assert weighted_snap["overall_completion_pct"] == 40.0


def test_task_transitions_milestone_guard_and_override(test_db, seeded_project):
    flask_app.config["TESTING"] = True
    pid = seeded_project["proj_id"]
    ms1 = seeded_project["ms1_id"]

    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = seeded_project["stu_a"]

        # Attempt to mark ms1 Completed while task_02 is incomplete -> blocked (400)
        res_block = client.patch(
            f"/api/v1/progress/projects/{pid}/milestones/{ms1}/status",
            json={"status": "Completed"},
        )
        assert res_block.status_code == 400
        assert "incomplete" in res_block.get_json()["error"].lower()

        # Authorized manual override with explicit reason -> succeeds & records audit trail
        res_override = client.patch(
            f"/api/v1/progress/projects/{pid}/milestones/{ms1}/status",
            json={"status": "Completed", "override": True, "override_reason": "Faculty approved partial phase closure"},
        )
        assert res_override.status_code == 200
        assert res_override.get_json()["data"]["milestone"]["status"] == "Completed"
        assert res_override.get_json()["data"]["audit_record"]["extra"]["manual_override"] is True

        # Transition task_02 -> Completed and verify progress recalculates to 50.0%
        res_t2 = client.patch(
            f"/api/v1/progress/projects/{pid}/tasks/task_02/status",
            json={"status": "Completed", "reason": "Schema verified"},
        )
        assert res_t2.status_code == 200
        assert res_t2.get_json()["data"]["progress"]["overall_completion_pct"] == 50.0

        # Concurrent modification check with stale updated_at -> 400 conflict
        res_stale = client.patch(
            f"/api/v1/progress/projects/{pid}/tasks/task_02/status",
            json={"status": "Pending", "expected_updated_at": "1999-01-01T00:00:00Z"},
        )
        assert res_stale.status_code == 400


def test_blocker_risk_orchestration_and_timeline_adjustment(test_db, seeded_project):
    flask_app.config["TESTING"] = True
    pid = seeded_project["proj_id"]

    # Register a clean test executor for Risk Assessment Agent temporarily, then restore
    prev_meta = AgentRegistry.get_metadata("Risk Assessment Agent")
    prev_exec = AgentRegistry.get_executor("Risk Assessment Agent")
    risk_called = {"count": 0}

    def _mock_risk_exec(payload):
        risk_called["count"] += 1
        return {"risk_level": "HIGH", "recommendations": ["Add retry backoff"]}

    try:
        # 1. Test honest unavailable reporting first (when registry entry is unavailable)
        AgentRegistry.register(
            prev_meta.model_copy(
                update={
                    "is_available": False,
                    "status_label": "awaiting_integration",
                    "execution_method": "awaiting_teammate_adapter",
                }
            ),
            executor=None,
        )
        res_unavail = None
        with flask_app.test_client() as client:
            with client.session_transaction() as sess:
                sess["user_id"] = seeded_project["stu_a"]

            res_unavail = client.post(
                f"/api/v1/progress/projects/{pid}/blockers",
                json={
                    "title": "Cannot connect Flask backend to MongoDB Atlas",
                    "description": "TLS handshake timeout",
                    "severity": "high",
                    "affected_task_id": "task_03",
                },
            )
            assert res_unavail.status_code == 201
            body = res_unavail.get_json()["data"]
            assert body["blocker"]["status"] == "open"
            assert body["risk_assessment"]["triggered"] is True
            assert body["risk_assessment"]["available"] is False
            assert body["risk_assessment"]["status"] == "awaiting_teammate_integration"
            # Affected task automatically marked Blocked
            assert any(t["id"] == "task_03" and t["status"] == "Blocked" for t in body["progress"]["tasks"])

            # Dependency conflict detected for task_04 (depends on task_03 which is Blocked!)
            # Wait: task_03 is Blocked (not Completed), let's propose timeline adjustment
            prop_res = client.post(
                f"/api/v1/progress/projects/{pid}/timeline-adjustments/propose",
                json={"reason": "Recover overdue task_02 and blocked task_03"},
            )
            assert prop_res.status_code == 201
            proposal = prop_res.get_json()["proposal"]
            adj_id = proposal["adjustment_id"]
            assert proposal["status"] == "pending_approval"
            assert len(proposal["proposed_timeline"]["items"]) >= 2

            # Approve adjustment -> updates MongoDB tasks & records progress_updates audit trail
            app_res = client.post(
                f"/api/v1/progress/projects/{pid}/timeline-adjustments/{adj_id}/approve",
                json={"authorize_final_deadline_extension": True},
            )
            assert app_res.status_code == 200
            assert app_res.get_json()["data"]["adjustment"]["status"] == "approved"

            # Re-approving same adjustment is idempotent (does not duplicate writes)
            app_res_2 = client.post(
                f"/api/v1/progress/projects/{pid}/timeline-adjustments/{adj_id}/approve",
                json={"authorize_final_deadline_extension": True},
            )
            assert app_res_2.status_code == 200
            assert app_res_2.get_json()["data"]["already_applied"] is True

            # Verify audit history persisted
            hist_res = client.get(f"/api/v1/progress/projects/{pid}/history")
            assert hist_res.status_code == 200
            assert hist_res.get_json()["count"] >= 3

        # 2. Now register an active Risk Assessment Agent executor and verify conditional invocation
        AgentRegistry.register(prev_meta.model_copy(update={"is_available": True, "status_label": "active"}), executor=_mock_risk_exec)
        with flask_app.test_client() as client:
            with client.session_transaction() as sess:
                sess["user_id"] = seeded_project["stu_a"]
            res_live_risk = client.post(
                f"/api/v1/progress/projects/{pid}/blockers",
                json={"title": "Critical auth token failure", "severity": "critical"},
            )
            assert res_live_risk.status_code == 201
            assert risk_called["count"] == 1
            assert res_live_risk.get_json()["data"]["risk_assessment"]["available"] is True
            assert res_live_risk.get_json()["data"]["risk_assessment"]["status"] == "completed"
    finally:
        AgentRegistry.register(prev_meta, executor=prev_exec)


def test_student_isolation_and_cron_reminders(test_db, seeded_project):
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        # Unauthenticated rejected
        assert client.get(f"/api/v1/progress/projects/{seeded_project['proj_id']}").status_code == 401
        assert client.post("/api/v1/cron/reminders").status_code == 401

        # Student A cannot access Student B's project
        with client.session_transaction() as sess:
            sess["user_id"] = seeded_project["stu_a"]

        assert client.get(f"/api/v1/progress/projects/{seeded_project['proj_b_id']}").status_code == 403
        assert client.post(
            f"/api/v1/progress/projects/{seeded_project['proj_b_id']}/timeline-adjustments/propose",
            json={},
        ).status_code == 403

        # Authenticated cron reminder trigger scoped to Student A
        cron_res = client.post("/api/v1/cron/reminders", json={"project_id": seeded_project["proj_id"]})
        assert cron_res.status_code == 200
        assert cron_res.get_json()["notifications_created"] >= 1

        notif_res = client.get("/api/v1/mentor/notifications")
        assert notif_res.status_code == 200
        assert notif_res.get_json()["count"] >= 1
