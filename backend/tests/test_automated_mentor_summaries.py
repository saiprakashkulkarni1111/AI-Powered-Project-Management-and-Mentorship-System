"""
Automated Mentor Summaries — Comprehensive Backend & Integration Test Suite.

Covers all required scenarios:
1. Team progressing normally (Low Priority / On Track)
2. Team with overdue tasks (High / Medium Priority)
3. Team with delayed milestones (High Priority)
4. Team with reported technical blockers (High Priority)
5. Student with insufficient activity data ("Insufficient data for assessment.", no fabricated inactivity)
6. Student belonging to a team (deduplicated team entries + honest member contribution caveat)
7. Multiple teams assigned to one faculty member (overview cards, filters, descending sorting)
8. Authorization & isolation (401 unauthenticated, 403 student role, 403 unassigned student/team, 404 unknown)
9. Missing project/task information handled gracefully
10. AI summary generation, caching (`source_data_hash` dedupe), refresh on change, token tracking, and AI errors (429 / 503)
"""

from datetime import date, datetime, timedelta, timezone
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
from db.mongo import ensure_indexes, set_custom_mongo_db, set_db_override  # noqa: E402
from services.groq_service import GroqRateLimitError, GroqUnavailableError  # noqa: E402


@pytest.fixture()
def mock_db():
    client = mongomock.MongoClient()
    db = client[Config.MONGODB_DATABASE]
    set_db_override(db)
    set_custom_mongo_db(db)
    ensure_indexes(db)
    yield db
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


def _seed_faculty_cohort(db):
    now = datetime.now(timezone.utc)
    today_str = now.date().isoformat()
    past_due = (now.date() - timedelta(days=5)).isoformat()
    future_due = (now.date() + timedelta(days=10)).isoformat()
    start_str = (now.date() - timedelta(days=14)).isoformat()

    db["users"].insert_many([
        {
            "id": "fac_alice",
            "name": "Dr. Alice Mentor",
            "email": "alice.mentor@edu.test",
            "role": "mentor",
            "assigned_students": ["stu_unassigned_by_proj_field"],
        },
        {
            "id": "fac_bob",
            "name": "Dr. Bob Other",
            "email": "bob.mentor@edu.test",
            "role": "faculty",
        },
        {"id": "stu_1", "student_id": "stu_1", "name": "Priya Verma", "email": "priya@edu.test", "role": "student"},
        {"id": "stu_2", "student_id": "stu_2", "name": "Kabir Nair", "email": "kabir@edu.test", "role": "student"},
        {"id": "stu_3", "student_id": "stu_3", "name": "Riya Sen", "email": "riya@edu.test", "role": "student"},
        {"id": "stu_4", "student_id": "stu_4", "name": "Arjun Das", "email": "arjun@edu.test", "role": "student"},
        {"id": "stu_5", "student_id": "stu_5", "name": "Meera Joshi", "email": "meera@edu.test", "role": "student"},
        {"id": "stu_other", "student_id": "stu_other", "name": "Other Student", "email": "other@edu.test", "role": "student"},
    ])

    # 1. Team Alpha: On Track (normal progress)
    db["projects"].insert_one({
        "project_id": "proj_on_track",
        "student_id": "stu_1",
        "mentor_id": "fac_alice",
        "team_id": "team_alpha",
        "team_name": "Team Alpha",
        "project_title": "Smart Grid Anomaly Detector",
        "problem_statement": "Detect distribution anomalies in real time.",
        "start_date": start_str,
        "deadline": future_due,
        "team_profiles": [
            {"id": "stu_1", "name": "Priya Verma", "role": "Lead"},
            {"id": "mem_alpha_2", "name": "Nikhil Rao", "role": "Frontend"},  # intentionally 0 assigned tasks
        ],
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    })
    db["milestones"].insert_one({
        "id": "ms_alpha_1",
        "project_id": "proj_on_track",
        "student_id": "stu_1",
        "title": "Model Baseline",
        "status": "In Progress",
        "start_date": start_str,
        "deadline": future_due,
        "updated_at": now.isoformat(),
    })
    db["tasks"].insert_many([
        {
            "id": "t_alpha_1",
            "project_id": "proj_on_track",
            "student_id": "stu_1",
            "milestone_id": "ms_alpha_1",
            "title": "Data Ingestion Pipeline",
            "status": "completed",
            "due_date": today_str,
            "assigned_to": "stu_1",
            "updated_at": now.isoformat(),
        },
        {
            "id": "t_alpha_2",
            "project_id": "proj_on_track",
            "student_id": "stu_1",
            "milestone_id": "ms_alpha_1",
            "title": "Train Autoencoder",
            "status": "in_progress",
            "due_date": future_due,
            "assigned_to": "stu_1",
            "updated_at": now.isoformat(),
        },
    ])

    # 2. Team Beta: High Priority (overdue tasks + delayed milestone + blocker)
    db["projects"].insert_one({
        "project_id": "proj_high_risk",
        "student_id": "stu_2",
        "faculty_id": "fac_alice",
        "team_id": "team_beta",
        "team_name": "Team Beta",
        "project_title": "Autonomous Warehouse Bot",
        "problem_statement": "SLAM navigation in indoor aisles.",
        "start_date": start_str,
        "deadline": future_due,
        "team_profiles": [
            {"id": "stu_2", "name": "Kabir Nair", "role": "Robotics Lead"},
            {"id": "mem_beta_2", "name": "Sneha Roy", "role": "Firmware"},
        ],
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    })
    db["milestones"].insert_one({
        "id": "ms_beta_1",
        "project_id": "proj_high_risk",
        "student_id": "stu_2",
        "title": "LIDAR Calibration",
        "status": "Delayed",
        "start_date": start_str,
        "deadline": past_due,
        "updated_at": now.isoformat(),
    })
    db["tasks"].insert_many([
        {
            "id": "t_beta_1",
            "project_id": "proj_high_risk",
            "student_id": "stu_2",
            "milestone_id": "ms_beta_1",
            "title": "Fix ROS2 Transform",
            "status": "in_progress",
            "due_date": past_due,
            "assigned_to": "stu_2",
            "updated_at": now.isoformat(),
        },
        {
            "id": "t_beta_2",
            "project_id": "proj_high_risk",
            "student_id": "stu_2",
            "milestone_id": "ms_beta_1",
            "title": "Calibrate IMU Drift",
            "status": "backlog",
            "due_date": past_due,
            "assigned_to": "mem_beta_2",
            "updated_at": now.isoformat(),
        },
    ])
    db["project_blockers"].insert_one({
        "blocker_id": "blk_beta_1",
        "project_id": "proj_high_risk",
        "student_id": "stu_2",
        "title": "Motor controller firmware crash",
        "description": "Board resets under full PWM load.",
        "severity": "high",
        "status": "open",
        "created_at": now.isoformat(),
    })

    # 3. Medium Priority Team Gamma: 1 overdue task only
    db["projects"].insert_one({
        "project_id": "proj_medium",
        "student_id": "stu_3",
        "mentor_id": "fac_alice",
        "team_id": "team_gamma",
        "team_name": "Team Gamma",
        "project_title": "AI Crop Health Monitor",
        "start_date": start_str,
        "deadline": future_due,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    })
    db["tasks"].insert_many([
        {
            "id": "t_gamma_1",
            "project_id": "proj_medium",
            "student_id": "stu_3",
            "title": "Collect Leaf Dataset",
            "status": "completed",
            "due_date": past_due,
            "updated_at": now.isoformat(),
        },
        {
            "id": "t_gamma_2",
            "project_id": "proj_medium",
            "student_id": "stu_3",
            "title": "Split Train/Val Sets",
            "status": "completed",
            "due_date": today_str,
            "updated_at": now.isoformat(),
        },
        {
            "id": "t_gamma_3",
            "project_id": "proj_medium",
            "student_id": "stu_3",
            "title": "Tune MobileNet Classifier",
            "status": "backlog",
            "due_date": past_due,
            "updated_at": now.isoformat(),
        },
        {
            "id": "t_gamma_4",
            "project_id": "proj_medium",
            "student_id": "stu_3",
            "title": "Export TFLite Model",
            "status": "backlog",
            "due_date": future_due,
            "updated_at": now.isoformat(),
        },
        {
            "id": "t_gamma_5",
            "project_id": "proj_medium",
            "student_id": "stu_3",
            "title": "Write Deployment Guide",
            "status": "backlog",
            "due_date": future_due,
            "updated_at": now.isoformat(),
        },
    ])

    # 4. Student with insufficient data (0 tasks, 0 milestones, 0 activity)
    db["projects"].insert_one({
        "project_id": "proj_sparse",
        "student_id": "stu_4",
        "mentor_id": "fac_alice",
        "project_title": "Zero-Trust IoT Gateway",
        "created_at": (now - timedelta(days=20)).isoformat(),
        "updated_at": (now - timedelta(days=20)).isoformat(),
    })

    # 5. Unassigned project belonging to Bob's faculty & Other student (must be inaccessible to Alice!)
    db["projects"].insert_one({
        "project_id": "proj_bob_only",
        "student_id": "stu_other",
        "mentor_id": "fac_bob",
        "team_id": "team_bob_secret",
        "team_name": "Team Secret",
        "project_title": "Confidential Bob Cohort Project",
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    })


def test_overview_priority_classification_teams_and_contributions(mock_db):
    _seed_faculty_cohort(mock_db)
    flask_app.config["TESTING"] = True

    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = "fac_alice"
            sess["role"] = "mentor"

        res = client.get("/api/v1/faculty/mentor-summaries")
        assert res.status_code == 200, res.get_json()
        data = res.get_json()["data"]

        cards = data["overview_cards"]
        assert cards["total_project_teams"] == 4
        assert cards["high_priority_count"] == 1
        assert cards["medium_priority_count"] == 2  # Team Gamma + Sparse Project
        assert cards["needs_consultation_count"] == 3
        assert cards["on_track_count"] == 1
        assert cards["total_assigned_students"] == 6  # Priya, Nikhil, Kabir, Sneha, Riya, Arjun

        # Unassigned Bob project MUST NOT leak
        team_ids = [t["team_id"] for t in data["teams"]]
        assert "team_bob_secret" not in team_ids
        # No duplicate team entries
        assert len(team_ids) == len(set(team_ids))

        # Teams Requiring Attention sorted descending by priority (High -> Medium)
        att = data["teams_requiring_attention"]
        assert len(att) == 3
        assert att[0]["team_id"] == "team_beta"
        assert att[0]["priority_level"] == "high"
        assert "delayed milestone" in att[0]["main_issue"].lower() or "overdue" in att[0]["main_issue"].lower()
        assert att[0]["recommended_action"] == "Immediate faculty consultation"

        # Verify On Track project
        alpha = next(t for t in data["teams"] if t["team_id"] == "team_alpha")
        assert alpha["priority_level"] == "low"
        assert alpha["priority_label"] == "Low Priority – On Track"
        assert alpha["needs_consultation"] is False
        assert alpha["overall_progress"] == 50.0
        # Member with 0 assigned tasks gets honest non-punitive contribution note
        nikhil = next(m for m in alpha["members"] if m["id"] == "mem_alpha_2")
        assert "absence of task assignment does not indicate lack of contribution" in nikhil["contribution_note"].lower()

        # Verify Sparse student does NOT get labeled inactive without data
        sparse = next(t for t in data["teams"] if t["project_id"] == "proj_sparse")
        assert sparse["has_sufficient_data"] is False
        assert sparse["priority_level"] == "medium"
        assert "insufficient" in sparse["main_issue"].lower()
        assert not any("no recorded task or check-in activity in the last" in r.lower() for r in sparse["priority_reasons"])

        # Filter checks
        high_only = client.get("/api/v1/faculty/mentor-summaries?priority=high").get_json()["data"]
        assert [t["team_id"] for t in high_only["teams"]] == ["team_beta"]

        on_track_only = client.get("/api/v1/faculty/mentor-summaries?on_track=true").get_json()["data"]
        assert [t["team_id"] for t in on_track_only["teams"]] == ["team_alpha"]

        search_res = client.get("/api/v1/faculty/mentor-summaries?search=Autonomous").get_json()["data"]
        assert len(search_res["teams"]) == 1
        assert search_res["teams"][0]["team_id"] == "team_beta"


def test_authorization_and_unassigned_access_enforcement(mock_db):
    _seed_faculty_cohort(mock_db)
    flask_app.config["TESTING"] = True

    # 1. Unauthenticated -> 401
    with flask_app.test_client() as anon:
        assert anon.get("/api/v1/faculty/mentor-summaries").status_code == 401
        assert anon.get("/api/v1/faculty/mentor-summaries/stu_1").status_code == 401
        assert anon.get("/api/v1/faculty/mentor-summaries/team/team_alpha").status_code == 401
        assert anon.post("/api/v1/faculty/mentor-summaries/generate", json={}).status_code == 401

    # 2. Student trying faculty endpoints -> 403 Forbidden
    with flask_app.test_client() as student_client:
        with student_client.session_transaction() as sess:
            sess["user_id"] = "stu_1"
            sess["role"] = "student"
        assert student_client.get("/api/v1/faculty/mentor-summaries").status_code == 403
        assert student_client.post("/api/v1/faculty/mentor-summaries/generate", json={}).status_code == 403

    # 3. Faculty Alice accessing Bob's unassigned student/team -> 403 Forbidden
    with flask_app.test_client() as alice_client:
        with alice_client.session_transaction() as sess:
            sess["user_id"] = "fac_alice"
            sess["role"] = "mentor"
        assert alice_client.get("/api/v1/faculty/mentor-summaries/stu_other").status_code == 403
        assert alice_client.get("/api/v1/faculty/mentor-summaries/team/team_bob_secret").status_code == 403
        assert alice_client.post(
            "/api/v1/faculty/mentor-summaries/generate",
            json={"project_id": "proj_bob_only"},
        ).status_code == 403

        # 4. Nonexistent student/team -> 404 Not Found
        assert alice_client.get("/api/v1/faculty/mentor-summaries/stu_ghost_999").status_code == 404
        assert alice_client.get("/api/v1/faculty/mentor-summaries/team/team_ghost_999").status_code == 404


def test_student_and_team_detail_and_ai_generation_caching_and_errors(mock_db, monkeypatch):
    _seed_faculty_cohort(mock_db)
    flask_app.config["TESTING"] = True

    llm_calls = {"count": 0}

    def _fake_groq(**_kwargs):
        llm_calls["count"] += 1
        payload = {
            "executive_summary": "Team Beta is delayed due to LIDAR milestone overrun and motor controller blocker.",
            "overall_project_progress": "0% task completion with 2 overdue tasks and 1 high-severity blocker.",
            "recently_completed_work": [],
            "pending_work": ["Fix ROS2 Transform", "Calibrate IMU Drift"],
            "identified_risks": ["LIDAR calibration behind schedule"],
            "reported_blockers": ["Motor controller firmware crash (high)"],
            "attention_assessment": "Immediate faculty intervention required for Team Beta.",
            "recommended_faculty_actions": ["Immediate faculty consultation", "Help resolve blockers"],
            "suggested_consultation_points": ["Inspect PWM power draw on motor controller"],
        }
        return (
            json.dumps(payload),
            {"prompt_tokens": 220, "completion_tokens": 110, "total_tokens": 330},
            "openai/gpt-oss-120b",
        )

    monkeypatch.setattr("services.faculty_mentor_service.generate_structured_completion_with_usage", _fake_groq)

    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = "fac_alice"
            sess["role"] = "mentor"

        # 1. Inspect Team Beta & Student Kabir details
        td = client.get("/api/v1/faculty/mentor-summaries/team/team_beta")
        assert td.status_code == 200
        td_data = td.get_json()["data"]
        assert td_data["project_title"] == "Autonomous Warehouse Bot"
        assert len(td_data["blockers"]) == 1

        sd = client.get("/api/v1/faculty/mentor-summaries/stu_2")
        assert sd.status_code == 200
        sd_data = sd.get_json()["data"]
        assert sd_data["student_name"] == "Kabir Nair"
        assert sd_data["primary_project"]["team_id"] == "team_beta"

        # 2. Generate AI summary for Team Beta (live LLM call = 1)
        g1 = client.post("/api/v1/faculty/mentor-summaries/generate", json={"team_id": "team_beta"})
        assert g1.status_code == 200
        g1_data = g1.get_json()["data"]
        assert g1_data["generated_count"] == 1
        assert g1_data["cached_count"] == 0
        assert llm_calls["count"] == 1
        assert g1_data["generated"][0]["content"]["suggested_consultation_points"]

        # Token usage tracked in centralized `ai_token_usage`
        tok_count = mock_db[Config.MONGODB_COLLECTION_AI_TOKEN_USAGE].count_documents(
            {"agent": "automated_mentor_summaries", "project_id": "proj_high_risk"}
        )
        assert tok_count == 1

        # 3. Repeat call with unchanged project data -> uses cache (0 new LLM calls, 0 duplicate summaries!)
        g2 = client.post("/api/v1/faculty/mentor-summaries/generate", json={"team_id": "team_beta"})
        assert g2.status_code == 200
        g2_data = g2.get_json()["data"]
        assert g2_data["cached_count"] == 1
        assert g2_data["generated_count"] == 0
        assert llm_calls["count"] == 1
        assert mock_db[Config.MONGODB_COLLECTION_MENTOR_SUMMARIES].count_documents({"team_id": "team_beta"}) == 1

        # 4. Sparse project uses deterministic insufficient-data guard (0 LLM calls!)
        g_sparse = client.post("/api/v1/faculty/mentor-summaries/generate", json={"project_id": "proj_sparse"})
        assert g_sparse.status_code == 200
        sparse_sum = g_sparse.get_json()["data"]["generated"][0]
        assert sparse_sum["has_sufficient_data"] is False
        assert "Insufficient data for assessment." in sparse_sum["content"]["executive_summary"]
        assert llm_calls["count"] == 1

        # 5. AI rate limit (429) and unavailable (503) errors propagate cleanly on force regeneration
        def _rate_limit(**_kwargs):
            raise GroqRateLimitError("Rate limit exceeded.")

        monkeypatch.setattr("services.faculty_mentor_service.generate_structured_completion_with_usage", _rate_limit)
        r429 = client.post("/api/v1/faculty/mentor-summaries/generate", json={"team_id": "team_beta", "force": True})
        assert r429.status_code == 429
        assert r429.get_json()["code"] == "AI_RATE_LIMIT"

        def _unavail(**_kwargs):
            raise GroqUnavailableError("GROQ_API_KEY missing.")

        monkeypatch.setattr("services.faculty_mentor_service.generate_structured_completion_with_usage", _unavail)
        r503 = client.post("/api/v1/faculty/mentor-summaries/generate", json={"team_id": "team_beta", "force": True})
        assert r503.status_code == 503
        assert r503.get_json()["code"] == "AI_UNAVAILABLE"

        # 6. Cache invalidates automatically when underlying project data changes
        monkeypatch.setattr("services.faculty_mentor_service.generate_structured_completion_with_usage", _fake_groq)
        mock_db["tasks"].update_one({"id": "t_beta_1"}, {"$set": {"status": "completed"}})
        g3 = client.post("/api/v1/faculty/mentor-summaries/generate", json={"team_id": "team_beta"})
        assert g3.status_code == 200
        assert g3.get_json()["data"]["generated_count"] == 1
        assert llm_calls["count"] == 2
        assert mock_db[Config.MONGODB_COLLECTION_MENTOR_SUMMARIES].count_documents({"team_id": "team_beta"}) == 1


def test_inactivity_rule_and_student_mentor_id_assignment(mock_db):
    """Verifies student->mentor_id assignment discovery and 14+ day inactivity classification when tasks exist."""
    now = datetime.now(timezone.utc)
    stale_ts = (now - timedelta(days=18)).isoformat()
    future_due = (now.date() + timedelta(days=20)).isoformat()

    mock_db["users"].insert_many([
        {"id": "fac_carol", "name": "Dr. Carol", "email": "carol@edu.test", "role": "faculty"},
        {"id": "stu_c1", "student_id": "stu_c1", "name": "Zara Ali", "email": "zara@edu.test", "role": "student", "mentor_id": "fac_carol"},
    ])
    mock_db["projects"].insert_one({
        "project_id": "proj_inactive",
        "student_id": "stu_c1",
        "project_title": "Federated Medical Imaging",
        "deadline": future_due,
        "created_at": stale_ts,
        "updated_at": stale_ts,
    })
    mock_db["tasks"].insert_one({
        "id": "t_inactive_1",
        "project_id": "proj_inactive",
        "student_id": "stu_c1",
        "title": "Prepare DICOM Loader",
        "status": "in_progress",
        "due_date": future_due,
        "updated_at": stale_ts,
    })

    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = "fac_carol"
            sess["role"] = "faculty"

        res = client.get("/api/v1/faculty/mentor-summaries")
        assert res.status_code == 200
        data = res.get_json()["data"]
        assert data["overview_cards"]["total_assigned_students"] == 1
        assert data["overview_cards"]["high_priority_count"] == 1
        team_entry = data["teams"][0]
        assert team_entry["priority_level"] == "high"
        assert any("18 day(s)" in r for r in team_entry["priority_reasons"])


def test_unresolved_legacy_owner_fallback_and_project_repo_advisor_preservation(mock_db):
    """Verifies legacy unlinked student_id handling and mentor_id/faculty_id persistence in ProjectRepository."""
    from repositories.project_repository import ProjectRepository

    now_iso = datetime.now(timezone.utc).isoformat()
    mock_db["users"].insert_many([
        {"id": "fac_1", "name": "Dr. Elena Vance", "email": "elena@edu.test", "role": "mentor"},
        {"id": "stu_real", "student_id": "stu_real", "name": "Real Student", "email": "real@edu.test", "role": "student"},
    ])
    # Legacy project whose student_id ('alex') has NO user record in users
    mock_db["projects"].insert_one({
        "project_id": "proj_legacy_alex",
        "student_id": "alex",
        "mentor_id": "fac_1",
        "project_title": "Legacy Phishing Detection",
        "created_at": now_iso,
        "updated_at": now_iso,
    })
    # Another unassigned legacy project whose owner is also missing from users
    mock_db["projects"].insert_one({
        "project_id": "proj_legacy_other",
        "student_id": "unassigned_legacy",
        "project_title": "Unassigned Legacy Project",
        "created_at": now_iso,
        "updated_at": now_iso,
    })

    # ProjectRepository preserves mentor_id & faculty_id on creation and partial update
    repo = ProjectRepository(db=mock_db)
    created = repo.upsert_project(
        {
            "project_id": "proj_repo_advisor",
            "project_title": "Advisor Tracked Capstone",
            "mentor_id": "fac_1",
            "faculty_id": "fac_1",
        },
        student_id="stu_real",
    )
    assert created["mentor_id"] == "fac_1"
    assert created["faculty_id"] == "fac_1"
    updated = repo.upsert_project(
        {"project_id": "proj_repo_advisor", "domain": "AI Security"},
        student_id="stu_real",
    )
    assert updated["mentor_id"] == "fac_1"
    assert updated["faculty_id"] == "fac_1"

    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = "fac_1"
            sess["role"] = "mentor"

        res = client.get("/api/v1/faculty/mentor-summaries")
        assert res.status_code == 200
        data = res.get_json()["data"]
        assert data["overview_cards"]["total_project_teams"] == 2
        assert data["overview_cards"]["total_assigned_students"] == 2

        legacy_team = next(t for t in data["teams"] if t["project_id"] == "proj_legacy_alex")
        assert len(legacy_team["members"]) == 1
        legacy_member = legacy_team["members"][0]
        assert legacy_member["id"] == "alex"
        assert legacy_member["is_account_user"] is False
        assert legacy_member["is_unresolved_legacy_owner"] is True
        assert "no matching registered account" in legacy_member["contribution_note"].lower()

        # Assigned legacy owner detail works cleanly; unassigned legacy owner returns 403
        assert client.get("/api/v1/faculty/mentor-summaries/alex").status_code == 200
        assert client.get("/api/v1/faculty/mentor-summaries/unassigned_legacy").status_code == 403


def test_faculty_assignment_mechanism_and_strict_scoping(mock_db):
    """Verifies admin assignment endpoints, student advisor binding, and strict non-admin/unassigned isolation."""
    now_iso = datetime.now(timezone.utc).isoformat()
    mock_db["users"].insert_many([
        {"id": "admin_1", "name": "Dept Admin", "email": "admin@edu.test", "role": "admin"},
        {"id": "fac_1", "name": "Dr. Elena Vance", "email": "elena@edu.test", "role": "mentor"},
        {"id": "fac_2", "name": "Dr. Mark Rao", "email": "mark@edu.test", "role": "faculty"},
        {"id": "stu_a", "student_id": "stu_a", "name": "Student A", "email": "a@edu.test", "role": "student"},
        {"id": "stu_b", "student_id": "stu_b", "name": "Student B", "email": "b@edu.test", "role": "student"},
    ])
    mock_db["projects"].insert_many([
        {"project_id": "proj_a", "student_id": "stu_a", "project_title": "Project A", "created_at": now_iso, "updated_at": now_iso},
        {"project_id": "proj_b", "student_id": "stu_b", "project_title": "Project B", "created_at": now_iso, "updated_at": now_iso},
    ])

    flask_app.config["TESTING"] = True

    # 1. Faculty mentor cannot access admin assignment directory or self-assign
    with flask_app.test_client() as fac_client:
        with fac_client.session_transaction() as sess:
            sess["user_id"] = "fac_1"
            sess["role"] = "mentor"

        assert fac_client.get("/api/v1/faculty/assignments").status_code == 403
        assert fac_client.post(
            "/api/v1/faculty/assignments",
            json={"faculty_id": "fac_1", "project_id": "proj_b"},
        ).status_code == 403
        # Public mentor list returns only faculty mentors (no students)
        mentors_res = fac_client.get("/api/v1/faculty/mentors")
        assert mentors_res.status_code == 200
        assert {m["id"] for m in mentors_res.get_json()["data"]} == {"fac_1", "fac_2"}
        # Initially sees 0 assigned projects
        assert fac_client.get("/api/v1/faculty/mentor-summaries").get_json()["data"]["overview_cards"]["total_project_teams"] == 0

    # 2. Student A can bind advisor fac_1 on proj_a only (403 on proj_b)
    with flask_app.test_client() as stu_client:
        with stu_client.session_transaction() as sess:
            sess["user_id"] = "stu_a"
            sess["role"] = "student"

        assert stu_client.get("/api/v1/faculty/assignments").status_code == 403
        assert stu_client.put("/api/v1/projects/proj_b/advisor", json={"mentor_id": "fac_1"}).status_code == 403
        bind_res = stu_client.put("/api/v1/projects/proj_a/advisor", json={"mentor_id": "fac_1"})
        assert bind_res.status_code == 200
        assert bind_res.get_json()["data"]["mentor_id"] == "fac_1"

    # 3. Verify fac_1 sees ONLY proj_a / stu_a, while fac_2 sees 0
    with flask_app.test_client() as fac1_client:
        with fac1_client.session_transaction() as sess:
            sess["user_id"] = "fac_1"
            sess["role"] = "mentor"
        ov1 = fac1_client.get("/api/v1/faculty/mentor-summaries").get_json()["data"]
        assert [t["project_id"] for t in ov1["teams"]] == ["proj_a"]
        assert fac1_client.get("/api/v1/faculty/mentor-summaries/stu_b").status_code == 403

    with flask_app.test_client() as fac2_client:
        with fac2_client.session_transaction() as sess:
            sess["user_id"] = "fac_2"
            sess["role"] = "faculty"
        ov2 = fac2_client.get("/api/v1/faculty/mentor-summaries").get_json()["data"]
        assert ov2["teams"] == []

    # 4. Admin assigns stu_b -> fac_2 and unassigns stu_a/proj_a -> fac_1
    with flask_app.test_client() as admin_client:
        with admin_client.session_transaction() as sess:
            sess["user_id"] = "admin_1"
            sess["role"] = "admin"

        dir_res = admin_client.get("/api/v1/faculty/assignments")
        assert dir_res.status_code == 200
        assert len(dir_res.get_json()["data"]["projects"]) == 2

        assign_res = admin_client.post(
            "/api/v1/faculty/assignments",
            json={"faculty_id": "fac_2", "project_id": "proj_b", "student_id": "stu_b"},
        )
        assert assign_res.status_code == 200

        del_res = admin_client.delete(
            "/api/v1/faculty/assignments",
            json={"faculty_id": "fac_1", "project_id": "proj_a"},
        )
        assert del_res.status_code == 200

    with flask_app.test_client() as fac2_client:
        with fac2_client.session_transaction() as sess:
            sess["user_id"] = "fac_2"
            sess["role"] = "faculty"
        ov2_after = fac2_client.get("/api/v1/faculty/mentor-summaries").get_json()["data"]
        assert [t["project_id"] for t in ov2_after["teams"]] == ["proj_b"]

    with flask_app.test_client() as fac1_client:
        with fac1_client.session_transaction() as sess:
            sess["user_id"] = "fac_1"
            sess["role"] = "mentor"
        ov1_after = fac1_client.get("/api/v1/faculty/mentor-summaries").get_json()["data"]
        assert ov1_after["teams"] == []




def test_centralized_faculty_assignments_crud_teams_and_sync(mock_db):
    """
    Verify project-based `faculty_assignments` (`project_ids` primary relationship), automatic
    derivation & deduplication of students and embedded teams (`team_<pid>`) across shared projects,
    existence validation, PUT stale-link cleanup, DELETE partial/full, Admin-only RBAC,
    `GET /api/v1/faculty/my-assignments`, legacy assignment migration safety, and dynamic
    synchronization with Automated Mentor Summaries.
    """
    db = mock_db
    now = datetime.now(timezone.utc)
    future_due = (now.date() + timedelta(days=12)).isoformat()
    start_str = (now.date() - timedelta(days=10)).isoformat()

    db["users"].insert_many([
        {"id": "admin_central", "name": "System Admin", "email": "admin.c@edu.test", "role": "admin"},
        {"id": "fac_101", "name": "Dr. Kavita Rao", "email": "kavita@edu.test", "role": "faculty"},
        {"id": "fac_102", "name": "Prof. Rohan Mehta", "email": "rohan@edu.test", "role": "mentor"},
        {"id": "stu_101", "student_id": "stu_101", "name": "Ananya Iyer", "email": "ananya@edu.test", "role": "student"},
        {"id": "stu_102", "student_id": "stu_102", "name": "Dev Patel", "email": "dev@edu.test", "role": "student"},
        {"id": "stu_103", "student_id": "stu_103", "name": "Vikram Sen", "email": "vikram@edu.test", "role": "student"},
    ])

    # Project 1 (`proj_t1`) + Project 2 (`proj_shared`) both involve `stu_101`; `proj_solo` belongs to `stu_102`.
    db["projects"].insert_many([
        {
            "project_id": "proj_t1",
            "student_id": "stu_101",
            "project_title": "Autonomous Warehouse Bot",
            "start_date": start_str,
            "deadline": future_due,
            "team_size": 2,
            "team_profiles": [
                {"id": "stu_101", "name": "Ananya Iyer", "role": "Navigation"},
                {"id": "mem_2", "name": "Tara Bose", "role": "Perception"},
            ],
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
        },
        {
            "project_id": "proj_shared",
            "student_id": "stu_103",
            "project_title": "Edge Telemetry Hub",
            "start_date": start_str,
            "deadline": future_due,
            "team_size": 2,
            "team_profiles": [
                {"id": "stu_103", "name": "Vikram Sen", "role": "Firmware"},
                {"id": "stu_101", "name": "Ananya Iyer", "role": "Analytics"},
            ],
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
        },
        {
            "project_id": "proj_solo",
            "student_id": "stu_102",
            "project_title": "Clinical Triage Assistant",
            "start_date": start_str,
            "deadline": future_due,
            "team_size": 1,
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
        },
    ])

    db["tasks"].insert_one({
        "id": "task_t1_1",
        "project_id": "proj_t1",
        "student_id": "stu_101",
        "title": "Calibrate LIDAR fusion",
        "status": "Pending",
        "due_date": future_due,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    })

    flask_app.config["TESTING"] = True

    # 1. Student and Faculty are strictly forbidden from Admin assignment APIs
    for role, uid in [("student", "stu_101"), ("faculty", "fac_101")]:
        with flask_app.test_client() as unauth_client:
            with unauth_client.session_transaction() as sess:
                sess["user_id"] = uid
                sess["role"] = role
            assert unauth_client.get("/api/v1/admin/faculty-members").status_code == 403
            assert unauth_client.get("/api/v1/admin/students").status_code == 403
            assert unauth_client.get("/api/v1/admin/teams-projects").status_code == 403
            assert unauth_client.get("/api/v1/admin/faculty-assignments").status_code == 403
            assert unauth_client.post(
                "/api/v1/admin/faculty-assignments",
                json={"faculty_id": "fac_101", "project_ids": ["proj_t1"]},
            ).status_code == 403
            assert unauth_client.put(
                "/api/v1/admin/faculty-assignments/fac_101",
                json={"project_ids": ["proj_t1"]},
            ).status_code == 403
            assert unauth_client.delete("/api/v1/admin/faculty-assignments/fac_101").status_code == 403

    # 2. Admin lists faculty, derived project details, and saves project-based mapping
    with flask_app.test_client() as admin_client:
        with admin_client.session_transaction() as sess:
            sess["user_id"] = "admin_central"
            sess["role"] = "admin"

        fac_res = admin_client.get("/api/v1/admin/faculty-members")
        assert fac_res.status_code == 200
        assert {f["id"] for f in fac_res.get_json()["data"]} == {"fac_101", "fac_102"}

        tp_res = admin_client.get("/api/v1/admin/teams-projects")
        assert tp_res.status_code == 200
        tp_data = tp_res.get_json()["data"]
        assert {p["project_id"] for p in tp_data["projects"]} == {"proj_t1", "proj_shared", "proj_solo"}
        proj_t1_meta = next(p for p in tp_data["projects"] if p["project_id"] == "proj_t1")
        assert proj_t1_meta["associated_students_count"] == 2
        assert proj_t1_meta["team_id"] == "team_proj_t1"

        # Validation rejects unknown faculty/project or missing project_ids on merge
        assert admin_client.post(
            "/api/v1/admin/faculty-assignments",
            json={"faculty_id": "fac_missing", "project_ids": ["proj_t1"]},
        ).status_code == 404
        assert admin_client.post(
            "/api/v1/admin/faculty-assignments",
            json={"faculty_id": "fac_101", "project_ids": ["proj_unknown"]},
        ).status_code == 404
        assert admin_client.post(
            "/api/v1/admin/faculty-assignments",
            json={"faculty_id": "fac_101", "project_ids": []},
        ).status_code == 400

        # Seed a legacy shape doc first to verify safe cleanup/migration upon project-based save
        db["faculty_assignments"].insert_one({
            "assignment_id": "fa_legacy_seed",
            "faculty_id": "fac_101",
            "student_ids": ["stu_102"],
            "team_ids": ["team_legacy"],
            "project_ids": [],
        })

        # Assign two projects (`proj_t1` + `proj_shared`, with duplicates in payload) sharing `stu_101`
        save_res = admin_client.post(
            "/api/v1/admin/faculty-assignments",
            json={
                "faculty_id": "fac_101",
                "project_ids": ["proj_t1", "proj_t1", "proj_shared"],
                "mode": "replace",
            },
        )
        assert save_res.status_code == 200
        saved = save_res.get_json()["data"]
        assert saved["faculty_id"] == "fac_101"
        assert saved["project_ids"] == ["proj_t1", "proj_shared"]
        # Students derived automatically without duplicating `stu_101`: {stu_101, mem_2, stu_103}
        assert set(saved["student_ids"]) == {"stu_101", "mem_2", "stu_103"}
        assert set(saved["team_ids"]) == {"team_proj_t1", "team_proj_shared"}
        assert saved["counts"] == {"projects": 2, "students": 3, "teams": 2}

        # Verify MongoDB document stores project_ids as primary relationship (no competing student_ids/team_ids)
        fa_docs = list(db["faculty_assignments"].find({"faculty_id": "fac_101"}))
        assert len(fa_docs) == 1
        assert fa_docs[0]["project_ids"] == ["proj_t1", "proj_shared"]
        assert "student_ids" not in fa_docs[0]
        assert "team_ids" not in fa_docs[0]
        assert fa_docs[0]["assigned_by"] == "admin_central"

        # Existing student ownership on `projects` is preserved untouched
        assert db["projects"].find_one({"project_id": "proj_t1"})["student_id"] == "stu_101"
        assert db["projects"].find_one({"project_id": "proj_shared"})["student_id"] == "stu_103"

        # Faculty counts updated on directory
        single_res = admin_client.get("/api/v1/admin/faculty-assignments/fac_101")
        assert single_res.status_code == 200
        assert single_res.get_json()["data"]["counts"] == {"projects": 2, "students": 3, "teams": 2}

    # 3. Logged-in Faculty fetches own assignments and deduplicated Mentor Summaries
    with flask_app.test_client() as fac101_client:
        with fac101_client.session_transaction() as sess:
            sess["user_id"] = "fac_101"
            sess["role"] = "faculty"

        # Client passing ?faculty_id=fac_102 cannot override authenticated faculty identity
        my_res = fac101_client.get("/api/v1/faculty/my-assignments?faculty_id=fac_102")
        assert my_res.status_code == 200
        my_data = my_res.get_json()["data"]
        assert my_data["faculty_id"] == "fac_101"
        assert my_data["project_ids"] == ["proj_t1", "proj_shared"]
        assert set(my_data["student_ids"]) == {"stu_101", "mem_2", "stu_103"}
        assert set(my_data["team_ids"]) == {"team_proj_t1", "team_proj_shared"}

        ov_res = fac101_client.get("/api/v1/faculty/mentor-summaries")
        assert ov_res.status_code == 200
        ov = ov_res.get_json()["data"]
        assert {t["project_id"] for t in ov["teams"]} == {"proj_t1", "proj_shared"}
        # `stu_101` appears ONLY ONCE even though shared by both assigned projects
        stu101_rows = [s for s in ov["students"] if s["student_id"] == "stu_101"]
        assert len(stu101_rows) == 1
        assert set(stu101_rows[0]["project_ids"]) == {"proj_t1", "proj_shared"}
        assert {s["student_id"] for s in ov["students"]} == {"stu_101", "mem_2", "stu_103"}

        # Unassigned student/project remains forbidden (403)
        assert fac101_client.get("/api/v1/faculty/mentor-summaries/stu_102").status_code == 403
        assert fac101_client.get("/api/v1/faculty/mentor-summaries/team/proj_solo").status_code == 403

    # Other faculty member sees 0 assignments
    with flask_app.test_client() as fac102_client:
        with fac102_client.session_transaction() as sess:
            sess["user_id"] = "fac_102"
            sess["role"] = "mentor"
        assert fac102_client.get("/api/v1/faculty/my-assignments").get_json()["data"]["counts"] == {
            "projects": 0, "students": 0, "teams": 0
        }
        assert fac102_client.get("/api/v1/faculty/mentor-summaries").get_json()["data"]["teams"] == []

    # 4. Admin updates via PUT (replaces proj_t1/proj_shared with proj_solo & clears stale project advisor links)
    with flask_app.test_client() as admin_client:
        with admin_client.session_transaction() as sess:
            sess["user_id"] = "admin_central"
            sess["role"] = "admin"

        put_res = admin_client.put(
            "/api/v1/admin/faculty-assignments/fac_101",
            json={"project_ids": ["proj_solo"]},
        )
        assert put_res.status_code == 200
        updated = put_res.get_json()["data"]
        assert updated["project_ids"] == ["proj_solo"]
        assert updated["student_ids"] == ["stu_102"]
        assert updated["team_ids"] == []

        # Stale advisor links cleared on removed projects
        assert db["projects"].find_one({"project_id": "proj_t1"}).get("mentor_id") is None
        assert db["projects"].find_one({"project_id": "proj_shared"}).get("mentor_id") is None

    # Faculty dashboard dynamically reflects updated project-based mapping
    with flask_app.test_client() as fac101_client:
        with fac101_client.session_transaction() as sess:
            sess["user_id"] = "fac_101"
            sess["role"] = "faculty"
        ov_updated = fac101_client.get("/api/v1/faculty/mentor-summaries").get_json()["data"]
        assert [t["project_id"] for t in ov_updated["teams"]] == ["proj_solo"]
        assert fac101_client.get("/api/v1/faculty/mentor-summaries/stu_101").status_code == 403
        assert fac101_client.get("/api/v1/faculty/mentor-summaries/stu_102").status_code == 200

    # 5. Admin performs partial project DELETE then full DELETE
    with flask_app.test_client() as admin_client:
        with admin_client.session_transaction() as sess:
            sess["user_id"] = "admin_central"
            sess["role"] = "admin"

        # Add proj_t1 back first via merge
        add_back = admin_client.post(
            "/api/v1/admin/faculty-assignments",
            json={"faculty_id": "fac_101", "project_ids": ["proj_t1"], "mode": "merge"},
        )
        assert add_back.status_code == 200
        assert set(add_back.get_json()["data"]["project_ids"]) == {"proj_solo", "proj_t1"}

        partial_del = admin_client.delete(
            "/api/v1/admin/faculty-assignments/fac_101",
            json={"project_ids": ["proj_t1"]},
        )
        assert partial_del.status_code == 200
        assert partial_del.get_json()["data"]["project_ids"] == ["proj_solo"]
        assert partial_del.get_json()["data"]["removed_all"] is False

        full_del = admin_client.delete("/api/v1/admin/faculty-assignments/fac_101")
        assert full_del.status_code == 200
        assert full_del.get_json()["data"]["removed_all"] is True
        assert db["faculty_assignments"].find_one({"faculty_id": "fac_101"}) is None
        assert db["projects"].find_one({"project_id": "proj_solo"}).get("mentor_id") is None
