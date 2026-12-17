"""Tests for Phase 5 Team-Aware Conversational Mentor, Native Team Tools, Team Profiles CRUD, and Check-ins."""

import json
import os
import sys
from unittest.mock import patch

from bson import ObjectId
import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from agents.conversational_mentor_agent import ConversationalMentorAgent  # noqa: E402
from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import ensure_indexes, set_custom_mongo_db, set_db_override  # noqa: E402
from services.mentor_checkin_workflow import (  # noqa: E402
    STATE_AWAITING_BLOCKER,
    _build_question_for_state,
)
from services.mentor_tool_registry import (  # noqa: E402
    TOOL_REGISTRY,
    ToolExecutionContext,
    confirm_pending_action,
    execute_registered_tool,
    select_relevant_tool_schemas,
)
from services.milestone_service import get_authenticated_user, get_project_context  # noqa: E402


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
def team_project(test_db):
    stu_a = "stu_team_a"
    stu_b = "stu_team_b"
    pid = "proj_team_01"

    test_db["users"].insert_many([
        {
            "id": stu_a,
            "student_id": stu_a,
            "name": "Neha Lead",
            "email": "neha@edu.test",
            "role": "student",
            "skills": ["Python", "Flask"],
            "timezone": "UTC",
        },
        {
            "id": stu_b,
            "student_id": stu_b,
            "name": "Rohan Outsider",
            "email": "rohan@edu.test",
            "role": "student",
        },
    ])

    test_db["projects"].insert_one({
        "_id": ObjectId(),
        "project_id": pid,
        "id": pid,
        "student_id": stu_a,
        "project_title": "Medical Triage Assistant",
        "domain": "Healthcare AI",
        "selected_technologies": ["React", "Flask", "PyTorch", "MongoDB"],
        "team_profiles": [
            {"id": stu_a, "name": "Neha Lead", "role": "Backend Lead", "skills": ["Python", "Flask", "MongoDB"], "responsibility": "API & DB"},
            {"id": "mem_arjun", "name": "Arjun ML", "role": "ML Engineer", "skills": ["PyTorch", "NLP"], "responsibility": "Model Training"},
        ],
    })

    test_db["tasks"].insert_many([
        {
            "id": "TASK-T1",
            "task_id": "TASK-T1",
            "project_id": pid,
            "student_id": stu_a,
            "title": "Build Flask Auth Endpoint",
            "status": "completed",
            "priority": "P0",
            "assigned_to": stu_a,
            "assignee": {"id": stu_a, "name": "Neha Lead"},
        },
        {
            "id": "TASK-T2",
            "task_id": "TASK-T2",
            "project_id": pid,
            "student_id": stu_a,
            "title": "Train PyTorch Triage Classifier",
            "status": "in_progress",
            "priority": "P1",
            "assigned_to": "mem_arjun",
            "assignee": {"id": "mem_arjun", "name": "Arjun ML"},
        },
        {
            "id": "TASK-T3",
            "task_id": "TASK-T3",
            "project_id": pid,
            "student_id": stu_a,
            "title": "Create React Dashboard Views",
            "status": "backlog",
            "priority": "P1",
            "assigned_to": "",
            "assignee": None,
        },
    ])
    return {"stu_a": stu_a, "stu_b": stu_b, "pid": pid}


def _client_as(uid: str):
    client = flask_app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = uid
    return client


def test_team_endpoints_and_isolation(test_db, team_project):
    pid = team_project["pid"]
    owner = _client_as(team_project["stu_a"])
    outsider = _client_as(team_project["stu_b"])

    assert outsider.get(f"/api/projects/{pid}/team").status_code == 403
    assert outsider.put(f"/api/projects/{pid}/team", json={"team_members": [{"name": "Hack"}]}).status_code == 403

    get_res = owner.get(f"/api/projects/{pid}/team")
    assert get_res.status_code == 200
    members = get_res.get_json()["data"]["members"]
    assert len(members) == 2
    by_name = {m["name"]: m for m in members}
    assert by_name["Neha Lead"]["is_account_user"] is True
    assert by_name["Arjun ML"]["is_account_user"] is False

    upd_res = owner.put(
        f"/api/projects/{pid}/team",
        json={
            "team_members": [
                {"id": team_project["stu_a"], "name": "Neha Lead", "role": "Backend Lead", "skills": ["Python", "Flask"]},
                {"id": "mem_arjun", "name": "Arjun ML", "role": "ML Engineer", "skills": ["PyTorch"]},
                {"name": "Sana Frontend", "role": "Frontend UI", "skills": ["React", "Tailwind"], "availability": "Weekdays"},
            ]
        },
    )
    assert upd_res.status_code == 200
    assert upd_res.get_json()["data"]["team_size"] == 3


def test_dynamic_tool_selection_and_read_only_team_tools(test_db, team_project):
    # Dynamic selection includes team tools ONLY for team queries
    team_schemas = select_relevant_tool_schemas("Who has the highest workload on my team?")
    team_tool_names = [s["function"]["name"] for s in team_schemas]
    assert "get_team_workload" in team_tool_names
    assert "get_project_team" in team_tool_names

    non_team_schemas = select_relevant_tool_schemas("What are my project's overdue milestones?")
    non_team_names = [s["function"]["name"] for s in non_team_schemas]
    assert "get_team_workload" not in non_team_names

    # All 10 team tools + tech stack registered
    for name in (
        "get_project_team",
        "get_team_member_details",
        "get_team_member_tasks",
        "get_team_workload",
        "get_team_progress_summary",
        "recommend_task_assignment",
        "add_project_team_member",
        "update_team_member_details",
        "assign_task_to_team_member",
        "reassign_project_task",
        "get_tech_stack_recommendations",
    ):
        assert name in TOOL_REGISTRY

    user_doc = get_authenticated_user(test_db, team_project["stu_a"])
    proj_doc, members, mmap = get_project_context(test_db, team_project["pid"], user_doc)
    ctx = ToolExecutionContext(
        db=test_db,
        student_id=team_project["stu_a"],
        user_doc=user_doc,
        project_id=team_project["pid"],
        project_doc=proj_doc,
        members=members,
        member_map=mmap,
        turn_id="turn_t1",
    )

    wl_res = execute_registered_tool(ctx, "get_team_workload", {})
    assert wl_res["ok"] is True
    assert wl_res["result"]["workload_calculable"] is True
    assert wl_res["result"]["unassigned_tasks_count"] == 1

    rec_res = execute_registered_tool(ctx, "recommend_task_assignment", {"task_query": "PyTorch"})
    assert rec_res["ok"] is True
    assert rec_res["result"]["is_recommendation"] is True
    assert rec_res["result"]["recommendations"][0]["recommended_member"] == "Arjun ML"

    tasks_res = execute_registered_tool(ctx, "get_team_member_tasks", {"member_query": "Arjun"})
    assert tasks_res["ok"] is True
    assert tasks_res["result"]["count"] == 1


def test_confirmation_gated_team_add_update_and_task_reassignment(test_db, team_project):
    user_doc = get_authenticated_user(test_db, team_project["stu_a"])
    proj_doc, members, mmap = get_project_context(test_db, team_project["pid"], user_doc)
    ctx = ToolExecutionContext(
        db=test_db,
        student_id=team_project["stu_a"],
        user_doc=user_doc,
        project_id=team_project["pid"],
        project_doc=proj_doc,
        members=members,
        member_map=mmap,
        turn_id="turn_mut_1",
    )

    # 1. Add team member requires confirmation before writing
    add_res = execute_registered_tool(
        ctx,
        "add_project_team_member",
        {"name": "Zara UI", "role": "Frontend Developer", "skills": ["React", "CSS"]},
    )
    assert add_res["ok"] is True
    assert add_res["result"]["status"] == "confirmation_required"
    assert len(test_db["projects"].find_one({"project_id": team_project["pid"]})["team_profiles"]) == 2

    conf_id = add_res["result"]["confirmation"]["confirmation_id"]
    exec_add = confirm_pending_action(
        db=test_db,
        student_id=team_project["stu_a"],
        user_doc=user_doc,
        confirmation_id=conf_id,
    )
    assert exec_add["result"]["status"] == "executed"
    assert len(test_db["projects"].find_one({"project_id": team_project["pid"]})["team_profiles"]) == 3

    # 2. Assign TASK-T3 to Zara UI requires confirmation
    assign_res = execute_registered_tool(
        ctx,
        "assign_task_to_team_member",
        {"task_id": "TASK-T3", "member_query": "Zara UI"},
    )
    assert assign_res["ok"] is True
    assert assign_res["result"]["status"] == "confirmation_required"
    assign_conf_id = assign_res["result"]["confirmation"]["confirmation_id"]
    confirm_pending_action(
        db=test_db,
        student_id=team_project["stu_a"],
        user_doc=user_doc,
        confirmation_id=assign_conf_id,
    )
    t3 = test_db["tasks"].find_one({"id": "TASK-T3"})
    assert t3["assignee"]["name"] == "Zara UI"

    # 3. Missing team member query clarifies instead of fabricating
    miss = execute_registered_tool(ctx, "get_team_member_details", {"member_query": "Nonexistent"})
    assert miss["ok"] is True
    assert miss["result"]["status"] == "not_found"


def test_team_aware_checkin_question_and_mentor_tool_turn(test_db, team_project, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key_valid")
    monkeypatch.setattr(Config, "DEMO_MODE", False, raising=False)

    # Weekly blocker question adapts naturally when multi-member team exists
    q_team = _build_question_for_state(
        {"current_state": STATE_AWAITING_BLOCKER, "checkin_type": "weekly", "student_responses": {}},
        has_team=True,
    )
    assert "team" in q_team.lower()

    # Full mentor turn with native Groq tool call for team workload
    user_doc = get_authenticated_user(test_db, team_project["stu_a"])
    proj_doc, members, mmap = get_project_context(test_db, team_project["pid"], user_doc)

    calls = {"n": 0}

    from services.token_usage_service import _ACTIVE_TRACKER

    def fake_tool_completion(*args, **kwargs):
        calls["n"] += 1
        tracker = _ACTIVE_TRACKER.get()
        if calls["n"] == 1:
            u1 = {"prompt_tokens": 220, "completion_tokens": 25, "total_tokens": 245, "calls": 1, "usage_available": True}
            if tracker is not None:
                tracker.add_call(u1, model_name="openai/gpt-oss-120b")
            return (
                {
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {"name": "get_team_workload", "arguments": "{}"},
                        }
                    ],
                },
                u1,
                "openai/gpt-oss-120b",
            )
        u2 = {"prompt_tokens": 260, "completion_tokens": 45, "total_tokens": 305, "calls": 1, "usage_available": True}
        if tracker is not None:
            tracker.add_call(u2, model_name="openai/gpt-oss-120b")
        return (
            {
                "content": "Arjun ML currently has 1 in-progress task (`Train PyTorch Triage Classifier`) and `Create React Dashboard Views` is unassigned.",
                "tool_calls": [],
            },
            u2,
            "openai/gpt-oss-120b",
        )

    mentor = ConversationalMentorAgent(test_db)
    with patch("agents.conversational_mentor_agent.generate_tool_completion_with_usage", side_effect=fake_tool_completion), patch(
        "services.groq_service.generate_structured_completion_with_usage",
        return_value=(
            '{"classification":"in_scope","has_mixed_intent":false,"in_scope_part":"","out_of_scope_part":"","reasoning":"Team project query","safe_refusal_message":""}',
            {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "openai/gpt-oss-120b",
        ),
    ):
        turn_out = mentor.process_turn(
            student_id=team_project["stu_a"],
            user_doc=user_doc,
            project_doc=proj_doc,
            members=members,
            member_map=mmap,
            message="Which teammate has tasks in progress on our team?",
        )

    assert "Arjun ML" in turn_out["reply"]
    assert any(t["tool"] == "get_team_workload" and t["ok"] is True for t in turn_out["tools_invoked"])
    assert turn_out["token_usage"]["total_tokens"] == 550
