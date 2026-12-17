"""Comprehensive tests for Proactive Mentor Initiation, Conversational Check-in State Machine,
Timezone Rules, Groq Token Optimization, HTTP 413/429 Resilience, and Unlimited-Duration Conversations.
"""

from datetime import datetime, timedelta, timezone
import json
import os
import sys
from types import SimpleNamespace

from bson import ObjectId
import groq
import httpx
import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import ensure_indexes, set_custom_mongo_db, set_db_override  # noqa: E402
from services.mentor_service import MentorService  # noqa: E402
from services.mentor_tool_registry import get_groq_tool_schemas, select_relevant_tool_schemas  # noqa: E402
from services.token_budget_manager import (  # noqa: E402
    estimate_request_tokens,
    get_cumulative_tpm_tracker,
    get_effective_reasoning_effort,
    get_model_token_budget,
)
from services.token_usage_service import aggregate_token_usage  # noqa: E402


@pytest.fixture()
def mentor_opt_db(monkeypatch):
    client = mongomock.MongoClient()
    db = client[Config.MONGODB_DATABASE]
    set_db_override(db)
    set_custom_mongo_db(db)
    ensure_indexes(db)
    get_cumulative_tpm_tracker().clear()
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setenv("GROQ_RETRY_ATTEMPTS", "0")
    monkeypatch.setenv("GROQ_BACKOFF_BASE_SECONDS", "0.01")
    monkeypatch.setenv("GROQ_RATE_LIMIT_MAX_WAIT_SECONDS", "0.05")
    monkeypatch.setattr("services.groq_service.Config.GROQ_API_KEY", "test-groq-key")
    yield db
    get_cumulative_tpm_tracker().clear()
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


@pytest.fixture()
def seeded_env(mentor_opt_db):
    today = datetime.now(timezone.utc).date()
    stu_a = "stu_opt_a"
    stu_b = "stu_opt_b"
    proj_a = "proj_opt_a"
    proj_b = "proj_opt_b"

    mentor_opt_db["users"].insert_many([
        {
            "id": stu_a,
            "student_id": stu_a,
            "name": "Aarav Sharma",
            "email": "aarav.opt@edu.test",
            "password_hash": "hash",
            "role": "student",
            "academic_level": "Undergraduate",
            "skills": ["Python", "Flask", "MongoDB", "React"],
            "timezone": "Asia/Kolkata",
        },
        {
            "id": stu_b,
            "student_id": stu_b,
            "name": "Priya Nair",
            "email": "priya.opt@edu.test",
            "password_hash": "hash",
            "role": "student",
            "academic_level": "Graduate",
            "skills": ["Java"],
            "timezone": "UTC",
        },
    ])

    mentor_opt_db["projects"].insert_many([
        {
            "_id": ObjectId(),
            "project_id": proj_a,
            "id": proj_a,
            "student_id": stu_a,
            "project_title": "AI Phishing Detection Platform",
            "title": "AI Phishing Detection Platform",
            "problem_statement": "Detect phishing URLs with Python ML and Flask REST API.",
            "domain": "Cybersecurity / AI",
            "start_date": (today - timedelta(days=2)).isoformat(),
            "deadline": (today + timedelta(days=25)).isoformat(),
            "duration_weeks": 4,
            "technology_stack": ["Python", "Flask", "MongoDB", "React"],
        },
        {
            "_id": ObjectId(),
            "project_id": proj_b,
            "id": proj_b,
            "student_id": stu_b,
            "project_title": "Private Distributed Cache",
            "title": "Private Distributed Cache",
            "start_date": today.isoformat(),
            "deadline": (today + timedelta(days=14)).isoformat(),
        },
    ])

    mentor_opt_db["milestones"].insert_one({
        "id": "ms_opt_1",
        "project_id": proj_a,
        "student_id": stu_a,
        "title": "Core Backend & ML",
        "start_date": (today - timedelta(days=2)).isoformat(),
        "deadline": (today + timedelta(days=10)).isoformat(),
        "status": "In Progress",
    })

    mentor_opt_db["tasks"].insert_many([
        {
            "id": "t_prep",
            "task_id": "t_prep",
            "project_id": proj_a,
            "student_id": stu_a,
            "milestone_id": "ms_opt_1",
            "title": "Dataset Preprocessing",
            "status": "In Progress",
            "priority": "High",
            "due_date": (today + timedelta(days=2)).isoformat(),
        },
        {
            "id": "t_api",
            "task_id": "t_api",
            "project_id": proj_a,
            "student_id": stu_a,
            "milestone_id": "ms_opt_1",
            "title": "Flask API Authentication",
            "status": "Pending",
            "priority": "Critical",
            "due_date": (today - timedelta(days=1)).isoformat(),  # overdue
        },
        {
            "id": "t_feat_1",
            "task_id": "t_feat_1",
            "project_id": proj_a,
            "student_id": stu_a,
            "milestone_id": "ms_opt_1",
            "title": "Feature Extraction Pipeline",
            "status": "Pending",
            "priority": "Medium",
            "due_date": (today + timedelta(days=4)).isoformat(),
        },
        {
            "id": "t_feat_2",
            "task_id": "t_feat_2",
            "project_id": proj_a,
            "student_id": stu_a,
            "milestone_id": "ms_opt_1",
            "title": "Feature Extraction Benchmark",
            "status": "Pending",
            "priority": "Low",
            "due_date": (today + timedelta(days=6)).isoformat(),
        },
    ])

    return {"stu_a": stu_a, "stu_b": stu_b, "proj_a": proj_a, "proj_b": proj_b, "today": today}


def _groq_msg_resp(
    *,
    content: str = "",
    tool_calls: list | None = None,
    prompt_tokens: int = 120,
    completion_tokens: int = 40,
    model: str = "openai/gpt-oss-120b",
):
    tc_objs = [
        SimpleNamespace(
            id=tc["id"],
            type="function",
            function=SimpleNamespace(name=tc["name"], arguments=json.dumps(tc.get("arguments", {}))),
        )
        for tc in (tool_calls or [])
    ]
    resp = SimpleNamespace(
        model=model,
        choices=[SimpleNamespace(message=SimpleNamespace(content=content, tool_calls=tc_objs))],
        usage=SimpleNamespace(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        ),
    )
    return resp


def _scope_json(cls="in_scope", refusal=""):
    return json.dumps({
        "classification": cls,
        "has_mixed_intent": False,
        "in_scope_part": "",
        "out_of_scope_part": "",
        "reasoning": "Test classification",
        "safe_refusal_message": refusal,
    })


def test_proactive_welcome_duplicate_prevention_and_zero_tokens(mentor_opt_db, seeded_env, monkeypatch):
    """Automatic personalized welcome fires once per day with 0 LLM calls and prevents duplicates on refresh/re-login."""
    llm_calls = {"count": 0}
    monkeypatch.setattr(
        "services.groq_service.get_groq_client",
        lambda: SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(
                    create=lambda **kw: (llm_calls.__setitem__("count", llm_calls["count"] + 1), _groq_msg_resp(content="x"))[1]
                )
            )
        ),
    )

    flask_app.config["TESTING"] = True
    pid = seeded_env["proj_a"]

    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = seeded_env["stu_a"]

        # 1. Opening Conversational Mentor initiates conversation automatically
        r1 = client.post("/api/v1/mentor/initiate", json={"project_id": pid})
        assert r1.status_code == 200
        d1 = r1.get_json()["data"]
        assert d1["initiated"] is True
        assert d1["duplicate_prevented"] is False
        assert len(d1["messages"]) == 1
        welcome_msg = d1["messages"][0]
        assert "Aarav" in welcome_msg["content"]
        assert "AI Phishing Detection Platform" in welcome_msg["content"]
        assert d1["checkin_state"]["current_state"] == "awaiting_progress_response"
        assert d1["checkin_state"]["checkin_type"] == "daily"
        assert welcome_msg["token_usage"]["total_tokens"] == 0
        assert welcome_msg["token_usage"]["calls"] == 0
        assert llm_calls["count"] == 0
        cid = d1["conversation"]["conversation_id"]

        # 2. Refresh / React re-render / repeated navigation -> NO duplicate welcome
        r2 = client.post("/api/v1/mentor/initiate", json={"project_id": pid, "conversation_id": cid})
        assert r2.status_code == 200
        d2 = r2.get_json()["data"]
        assert d2["initiated"] is False
        assert d2["duplicate_prevented"] is True
        assert len(d2["messages"]) == 1
        assert llm_calls["count"] == 0

        # 3. Verify 0-token, 0-call record in ai_token_usage & accurate aggregation
        agg = aggregate_token_usage(mentor_opt_db, user_id=seeded_env["stu_a"], project_id=pid)
        assert agg["summary"]["total_tokens"] == 0
        assert agg["summary"]["calls"] == 0
        assert agg["summary"]["records_count"] == 1


def test_conversational_daily_checkin_task_clarification_confirmation_and_no_blockers(mentor_opt_db, seeded_env, monkeypatch):
    """Full conversational daily check-in: task clarification -> confirmation -> DB update -> no blockers -> recommendations -> completed."""
    llm_calls = {"count": 0}
    monkeypatch.setattr(
        "services.groq_service.get_groq_client",
        lambda: SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(
                    create=lambda **kw: (llm_calls.__setitem__("count", llm_calls["count"] + 1), _groq_msg_resp(content="x"))[1]
                )
            )
        ),
    )

    flask_app.config["TESTING"] = True
    pid = seeded_env["proj_a"]

    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = seeded_env["stu_a"]

        init_res = client.post("/api/v1/mentor/initiate", json={"project_id": pid}).get_json()["data"]
        cid = init_res["conversation"]["conversation_id"]

        # 1. Ambiguous task mention -> awaiting_task_clarification (single question)
        r1 = client.post("/api/v1/mentor/chat", json={"project_id": pid, "conversation_id": cid, "message": "I completed feature extraction"})
        assert r1.status_code == 200
        d1 = r1.get_json()["data"]
        assert d1["checkin_state"]["current_state"] == "awaiting_task_clarification"
        assert "Feature Extraction Pipeline" in d1["reply"]
        assert "Feature Extraction Benchmark" in d1["reply"]

        # 2. Student picks "1" -> awaiting_task_confirmation (DB not yet updated!)
        r2 = client.post("/api/v1/mentor/chat", json={"project_id": pid, "conversation_id": cid, "message": "1"})
        assert r2.status_code == 200
        d2 = r2.get_json()["data"]
        assert d2["checkin_state"]["current_state"] == "awaiting_task_confirmation"
        assert len(d2["pending_confirmations"]) == 1
        assert mentor_opt_db["tasks"].find_one({"id": "t_feat_1"})["status"] == "Pending"

        # 3. Student confirms conversationally ("yes") -> task marked Completed, moves to awaiting_blocker_response
        r3 = client.post("/api/v1/mentor/chat", json={"project_id": pid, "conversation_id": cid, "message": "yes"})
        assert r3.status_code == 200
        d3 = r3.get_json()["data"]
        assert d3["checkin_state"]["current_state"] == "awaiting_blocker_response"
        assert mentor_opt_db["tasks"].find_one({"id": "t_feat_1"})["status"] == "Completed"

        # 4. Student has no blockers -> recommends next tasks & records daily check-in -> checkin_completed
        r4 = client.post("/api/v1/mentor/chat", json={"project_id": pid, "conversation_id": cid, "message": "No blockers"})
        assert r4.status_code == 200
        d4 = r4.get_json()["data"]
        assert d4["checkin_state"]["current_state"] == "checkin_completed"
        assert d4["checkin_state"]["completion_status"] == "completed"
        assert any(s["type"] == "recommended_tasks" for s in d4["structured_results"])
        assert any(s["type"] == "checkin" for s in d4["structured_results"])
        assert mentor_opt_db["student_checkins"].count_documents({"student_id": seeded_env["stu_a"], "project_id": pid, "checkin_type": "daily"}) == 1

        # Entire predictable daily check-in consumed ZERO LLM tokens!
        assert llm_calls["count"] == 0

        # 5. Same-day re-login / re-open -> does NOT repeat daily check-in!
        re_init = client.post("/api/v1/mentor/initiate", json={"project_id": pid, "conversation_id": cid}).get_json()["data"]
        assert re_init["initiated"] is False
        assert re_init["checkin_state"]["completion_status"] == "completed"

        # Manual request same day informs already completed
        r_dup = client.post("/api/v1/mentor/chat", json={"project_id": pid, "conversation_id": cid, "message": "start daily check-in"})
        assert "already completed" in r_dup.get_json()["data"]["reply"].lower()


def test_blocker_technical_guidance_and_delay_timeline_proposal(mentor_opt_db, seeded_env, monkeypatch):
    """Blocker triggers personalized LLM guidance; delay triggers timeline impact analysis & proposal."""
    def _fake_create(**kwargs):
        msgs = kwargs.get("messages") or []
        tools = kwargs.get("tools")
        if not tools:
            return _groq_msg_resp(content=_scope_json("in_scope"), prompt_tokens=40, completion_tokens=15)
        if msgs[-1].get("role") == "tool":
            return _groq_msg_resp(
                content="Check your MongoDB Atlas TLS CA bundle with `certifi` and ensure your IP is allowlisted.",
                prompt_tokens=180,
                completion_tokens=45,
            )
        return _groq_msg_resp(
            content="",
            tool_calls=[{
                "id": "tc_blk_1",
                "name": "report_blocker",
                "arguments": {"title": "MongoDB TLS handshake error", "severity": "high", "affected_task_query": "Flask API Authentication"},
            }],
            prompt_tokens=150,
            completion_tokens=35,
        )

    monkeypatch.setattr(
        "services.groq_service.get_groq_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_fake_create))),
    )

    flask_app.config["TESTING"] = True
    pid = seeded_env["proj_a"]

    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = seeded_env["stu_a"]

        init_res = client.post("/api/v1/mentor/initiate", json={"project_id": pid}).get_json()["data"]
        cid = init_res["conversation"]["conversation_id"]

        # Progress update -> moves to awaiting_blocker_response
        r1 = client.post("/api/v1/mentor/chat", json={"project_id": pid, "conversation_id": cid, "message": "Working on Flask API auth today"})
        assert r1.get_json()["data"]["checkin_state"]["current_state"] == "awaiting_blocker_response"

        # Technical difficulty -> providing_guidance via LLM + report_blocker confirmation card
        r2 = client.post("/api/v1/mentor/chat", json={"project_id": pid, "conversation_id": cid, "message": "I am stuck on a MongoDB TLS handshake error"})
        d2 = r2.get_json()["data"]
        assert d2["checkin_state"]["current_state"] == "providing_guidance"
        assert "certifi" in d2["reply"] or "TLS" in d2["reply"]
        assert len(d2["pending_confirmations"]) == 1
        assert d2["token_usage"]["total_tokens"] > 0

        # Wrap up -> completes check-in
        r3 = client.post("/api/v1/mentor/chat", json={"project_id": pid, "conversation_id": cid, "message": "Thanks, that helps!"})
        assert r3.get_json()["data"]["checkin_state"]["current_state"] == "checkin_completed"

        # Delay scenario in a fresh conversation next day -> timeline adjustment proposal
        c2 = client.post("/api/v1/mentor/conversations", json={"project_id": pid, "title": "Delay Flow"}).get_json()["conversation"]["conversation_id"]
        # Remove today's check-in so daily starts cleanly
        mentor_opt_db["student_checkins"].delete_many({"project_id": pid})
        client.post("/api/v1/mentor/initiate", json={"project_id": pid, "conversation_id": c2})
        r_delay = client.post(
            "/api/v1/mentor/chat",
            json={"project_id": pid, "conversation_id": c2, "message": "My Flask API task is delayed by 3 days"},
        )
        d_delay = r_delay.get_json()["data"]
        assert d_delay["checkin_state"]["current_state"] == "awaiting_timeline_clarification"
        assert len(d_delay["timeline_proposals"]) == 1


def test_weekly_checkin_skip_pause_resume_and_persistence_across_restart(mentor_opt_db, seeded_env, monkeypatch):
    """Tests weekly check-in via natural language, skip/pause/resume, normal chat mid-check-in, and persistence across fresh service restart."""
    monkeypatch.setattr(
        "services.groq_service.get_groq_client",
        lambda: SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(
                    create=lambda **kw: _groq_msg_resp(
                        content=_scope_json("in_scope") if not kw.get("tools") else "Your project is 0% complete with 1 overdue task."
                    )
                )
            )
        ),
    )

    pid = seeded_env["proj_a"]
    uid = seeded_env["stu_a"]

    svc1 = MentorService(db=mentor_opt_db)
    init_data = svc1.initiate_session(student_id=uid, project_id=pid)
    cid = init_data["conversation"]["conversation_id"]
    assert init_data["checkin_state"]["current_state"] == "awaiting_progress_response"

    # Student asks a normal project question mid-check-in -> pauses check-in and answers normally!
    res_q = svc1.send_message(student_id=uid, project_id=pid, conversation_id=cid, message="Show my project progress")
    assert res_q["checkin_state"]["current_state"] == "checkin_paused"
    assert "0%" in res_q["reply"]

    # Simulate backend restart with a brand-new MentorService instance -> state persisted in MongoDB!
    svc2 = MentorService(db=mentor_opt_db)
    res_resume = svc2.send_message(student_id=uid, project_id=pid, conversation_id=cid, message="resume check-in")
    assert res_resume["checkin_state"]["current_state"] == "awaiting_progress_response"

    # Skip check-in -> transitions to checkin_skipped
    res_skip = svc2.send_message(student_id=uid, project_id=pid, conversation_id=cid, message="skip check-in")
    assert res_skip["checkin_state"]["current_state"] == "checkin_skipped"
    assert res_skip["checkin_state"]["completion_status"] == "skipped"

    # Manual weekly check-in via natural language
    w1 = svc2.send_message(student_id=uid, project_id=pid, conversation_id=cid, message="start my weekly check-in")
    assert w1["checkin_state"]["checkin_type"] == "weekly"
    assert w1["checkin_state"]["current_state"] == "awaiting_progress_response"

    w2 = svc2.send_message(student_id=uid, project_id=pid, conversation_id=cid, message="Reviewed literature survey and architecture notes")
    assert w2["checkin_state"]["current_state"] == "awaiting_blocker_response"

    w3 = svc2.send_message(student_id=uid, project_id=pid, conversation_id=cid, message="No blockers")
    assert w3["checkin_state"]["current_state"] == "recommending_next_activities"

    w4 = svc2.send_message(student_id=uid, project_id=pid, conversation_id=cid, message="Finish Flask API next week")
    assert w4["checkin_state"]["current_state"] == "checkin_completed"
    assert mentor_opt_db["student_checkins"].count_documents({"student_id": uid, "project_id": pid, "checkin_type": "weekly"}) == 1


def test_next_day_timezone_rollover_and_student_isolation(mentor_opt_db, seeded_env):
    """New day in student's configured timezone (Asia/Kolkata) unlocks a fresh daily check-in; students are strictly isolated."""
    svc = MentorService(db=mentor_opt_db)
    uid_a = seeded_env["stu_a"]
    uid_b = seeded_env["stu_b"]
    pid_a = seeded_env["proj_a"]

    # Day 1 in UTC & IST: 2026-12-16 10:00 UTC (15:30 IST -> 2026-12-16)
    day1_utc = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
    d1 = svc.initiate_session(student_id=uid_a, project_id=pid_a, reference_utc=day1_utc)
    assert d1["initiated"] is True
    assert d1["checkin_state"]["checkin_date"] == "2026-12-16"
    cid_a = d1["conversation"]["conversation_id"]

    # Same day later in UTC (17:00 UTC = 22:30 IST -> still 2026-12-16) -> no duplicate welcome
    d1_later = svc.initiate_session(
        student_id=uid_a,
        project_id=pid_a,
        conversation_id=cid_a,
        reference_utc=datetime(2026, 12, 16, 17, 0, tzinfo=timezone.utc),
    )
    assert d1_later["initiated"] is False
    assert d1_later["duplicate_prevented"] is True

    # 2026-12-16 20:00 UTC is 2026-12-17 01:30 IST! New day in student's timezone -> new daily check-in initiated!
    day2_ist = datetime(2026, 12, 16, 20, 0, tzinfo=timezone.utc)
    d2 = svc.initiate_session(student_id=uid_a, project_id=pid_a, conversation_id=cid_a, reference_utc=day2_ist)
    assert d2["initiated"] is True
    assert d2["checkin_state"]["checkin_date"] == "2026-12-17"

    # Student isolation: Student B cannot access Student A's project or conversation
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = uid_b
        assert client.post("/api/v1/mentor/initiate", json={"project_id": pid_a}).status_code == 403
        assert client.get(f"/api/v1/mentor/conversations/{cid_a}/messages").status_code == 403


def test_dynamic_tools_413_recovery_429_retries_and_long_history_token_budgeting(mentor_opt_db, seeded_env, monkeypatch):
    """Tests dynamic tool selection, model-aware budgets, HTTP 413 payload reduction recovery,
    HTTP 429 bounded retry + guidance, and long conversations exceeding 8000 lifetime tokens.
    """
    # 1. Dynamic tool selection reduces tool schema payload significantly
    all_tools = get_groq_tool_schemas()
    focused_tools = select_relevant_tool_schemas("What are my pending tasks?")
    assert len(focused_tools) < len(all_tools)
    assert any(t["function"]["name"] == "get_tasks" for t in focused_tools)

    # Model-aware reasoning effort & configurable budget
    assert get_effective_reasoning_effort("openai/gpt-oss-120b") == "low"
    assert get_effective_reasoning_effort("llama-3.1-8b-instant") is None
    monkeypatch.setenv("GROQ_TPM_LIMIT", "12000")
    monkeypatch.setenv("MENTOR_REQUEST_TOKEN_BUDGET", "9000")
    assert get_model_token_budget("openai/gpt-oss-120b")["request_budget"] == 9000
    monkeypatch.setenv("GROQ_TPM_LIMIT", "8000")
    monkeypatch.setenv("MENTOR_REQUEST_TOKEN_BUDGET", "6000")
    assert get_model_token_budget("openai/gpt-oss-120b")["request_budget"] == 6000

    pid = seeded_env["proj_a"]
    uid = seeded_env["stu_a"]
    svc = MentorService(db=mentor_opt_db)

    # Seed a long conversation with 18 historical messages & >10,000 lifetime tokens
    conv = svc.create_conversation(student_id=uid, project_id=pid, title="Long Session")
    cid = conv["conversation_id"]
    now = datetime.now(timezone.utc)
    long_msgs = []
    for i in range(18):
        long_msgs.append({
            "message_id": f"hist_{i}",
            "conversation_id": cid,
            "student_id": uid,
            "project_id": pid,
            "role": "student" if i % 2 == 0 else "mentor",
            "content": f"Historical turn {i}: discussing Flask API authentication and MongoDB indexes. " + ("detail " * 80),
            "token_usage": {"prompt_tokens": 500, "completion_tokens": 200, "total_tokens": 700, "calls": 1},
            "created_at": (now - timedelta(minutes=30 - i)).isoformat(),
        })
    mentor_opt_db["ai_messages"].insert_many(long_msgs)
    mentor_opt_db["ai_conversations"].update_one({"conversation_id": cid}, {"$set": {"message_count": 18}})

    # 2. HTTP 413 Recovery: first tool-completion attempt raises 413, reduced payload succeeds!
    captured_payloads = []
    state = {"tool_attempts": 0}

    def _413_then_recover(**kwargs):
        tools = kwargs.get("tools")
        msgs = kwargs.get("messages") or []
        if not tools:
            return _groq_msg_resp(content=_scope_json("in_scope"), prompt_tokens=120, completion_tokens=30)
        state["tool_attempts"] += 1
        captured_payloads.append({
            "msg_count": len(msgs),
            "tools_count": len(tools),
            "est_tokens": estimate_request_tokens(msgs, tools, kwargs.get("max_completion_tokens") or 0),
            "reasoning_effort": kwargs.get("reasoning_effort"),
        })
        if state["tool_attempts"] == 1:
            raise groq.APIStatusError(
                "Error code: 413 - Request too large for model openai/gpt-oss-120b (TPM limit 8000)",
                response=httpx.Response(413, request=httpx.Request("POST", "https://api.groq.com")),
                body=None,
            )
        return _groq_msg_resp(content="Recovered from 413 with compressed context.", prompt_tokens=1400, completion_tokens=150)

    monkeypatch.setattr(
        "services.groq_service.get_groq_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_413_then_recover))),
    )

    res_long = svc.send_message(student_id=uid, project_id=pid, conversation_id=cid, message="What should I focus on for Flask API?")
    assert "Recovered from 413" in res_long["reply"]
    assert state["tool_attempts"] == 2
    assert captured_payloads[0]["reasoning_effort"] == "low"
    # Second attempt had reduced message count & estimated tokens well under 6000
    assert captured_payloads[1]["est_tokens"] <= 6000
    assert captured_payloads[1]["msg_count"] <= captured_payloads[0]["msg_count"]
    # Complete history preserved in MongoDB (18 seeded + 2 new = 20)
    assert mentor_opt_db["ai_messages"].count_documents({"conversation_id": cid}) == 20
    # Rolling summary persisted on conversation
    updated_conv = mentor_opt_db["ai_conversations"].find_one({"conversation_id": cid})
    assert updated_conv.get("rolling_summary")

    # 3. HTTP 429 Bounded Retry succeeds on retry, and raises clear 429 guidance when exhausted
    monkeypatch.setenv("GROQ_RETRY_ATTEMPTS", "1")
    rl_state = {"calls": 0}

    def _429_then_ok(**kwargs):
        if not kwargs.get("tools"):
            return _groq_msg_resp(content=_scope_json("in_scope"), prompt_tokens=50, completion_tokens=20)
        rl_state["calls"] += 1
        if rl_state["calls"] == 1:
            raise groq.RateLimitError(
                "Rate limit reached",
                response=httpx.Response(429, headers={"retry-after": "0.01"}, request=httpx.Request("POST", "https://api.groq.com")),
                body=None,
            )
        return _groq_msg_resp(content="Succeeded after 429 backoff.", prompt_tokens=400, completion_tokens=80)

    monkeypatch.setattr(
        "services.groq_service.get_groq_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_429_then_ok))),
    )
    res_429 = svc.send_message(student_id=uid, project_id=pid, conversation_id=cid, message="Check my project health")
    assert "Succeeded after 429" in res_429["reply"]
    assert rl_state["calls"] == 2

    # Exhausted 429 returns 429 HTTP error with TPM guidance
    def _always_429(**kwargs):
        if not kwargs.get("tools"):
            return _groq_msg_resp(content=_scope_json("in_scope"), prompt_tokens=50, completion_tokens=20)
        raise groq.RateLimitError(
            "Rate limit reached",
            response=httpx.Response(429, headers={"retry-after": "0.01"}, request=httpx.Request("POST", "https://api.groq.com")),
            body=None,
        )

    monkeypatch.setattr(
        "services.groq_service.get_groq_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_always_429))),
    )
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = uid
        r_fail = client.post("/api/v1/mentor/chat", json={"project_id": pid, "conversation_id": cid, "message": "Check my tasks"})
        assert r_fail.status_code == 429
        assert "8000 TPM" in r_fail.get_json()["error"]
