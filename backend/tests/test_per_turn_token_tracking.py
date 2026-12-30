"""
Regression tests for accurate Per-Turn Token Tracking across AETHERIS:
- Independent consecutive conversational turns (no cumulative leakage into turn footers)
- Multi-call aggregation within a turn (scope classification + multi-tool iterations + breakdown)
- Nested agent execution (Mentor -> Risk / Documentation) counted strictly ONCE in ai_token_usage
- Deterministic responses (proactive welcome, skip, pause, resume, confirmation, security block) = 0 tokens
- Unavailable provider usage distinguished cleanly from confirmed 0-token deterministic turns
- Clarification & confirmation turns receive independent turn_ids
- Persistence across conversation reloads & GET /api/v1/token-usage/turns
- Concurrent multi-user ContextVar isolation & standalone agent cumulative preservation
"""

from concurrent.futures import ThreadPoolExecutor
import json
import os
import sys
from types import SimpleNamespace
import uuid

import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import set_db_override  # noqa: E402
from services.documentation_service import DocumentationService  # noqa: E402
from services.mongodb_service import init_mongo_indexes, set_custom_mongo_db  # noqa: E402
from services.risk_assessment_service import RiskAssessmentService  # noqa: E402
from services.token_budget_manager import get_cumulative_tpm_tracker  # noqa: E402
from services.token_usage_service import aggregate_token_usage  # noqa: E402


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


@pytest.fixture()
def mock_db(monkeypatch):
    get_cumulative_tpm_tracker().clear()
    client = mongomock.MongoClient()
    db = client["academic_mentor_integration"]
    set_custom_mongo_db(db)
    set_db_override(db)
    assert init_mongo_indexes(db) is True
    monkeypatch.setattr("repositories.document_repository.get_gridfs", lambda d=None: _MockGridFS(d or db))
    monkeypatch.setattr("services.documentation_service.get_gridfs", lambda d=None: _MockGridFS(d or db))
    yield db
    get_cumulative_tpm_tracker().clear()
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


def _register_and_seed(client, db, name: str, email: str):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "name": name,
            "email": email,
            "password": "StrongPass123!",
            "academic_level": "Undergraduate",
            "skills": ["Python", "Flask", "React"],
        },
    )
    assert reg.status_code == 201, reg.get_json()
    uid = reg.get_json()["user"]["id"]
    db[Config.MONGODB_COLLECTION_USERS].update_one(
        {"id": str(uid)},
        {"$set": {"onboarding_completed": True, "onboarding_status": "completed"}},
    )

    proj = client.post(
        "/api/projects",
        json={
            "project_title": f"{name} Phishing Capstone",
            "problem_statement": "Detect phishing websites using lexical ML features and Flask API.",
            "domain": "Cybersecurity",
            "academic_level": "Undergraduate",
            "duration_weeks": 12,
        },
    )
    assert proj.status_code == 201
    pid = proj.get_json()["data"]["project_id"]

    db[Config.MONGODB_COLLECTION_TASKS].insert_many([
        {"id": f"task_1_{pid}", "project_id": pid, "student_id": uid, "title": "Build URL Feature Extractor", "status": "in_progress"},
        {"id": f"task_2_{pid}", "project_id": pid, "student_id": uid, "title": "Train Classifier Pipeline", "status": "backlog"},
    ])
    return uid, pid


def test_consecutive_turns_scope_multi_call_and_reload_persistence(mock_db, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_turns")

    def _fake_client():
        def _create(model=None, messages=None, tools=None, **_kwargs):
            joined = " ".join(str(m.get("content", "")) for m in (messages or []))
            last_user = next(
                (str(m.get("content", "")).lower() for m in reversed(messages or []) if m.get("role") == "user"),
                "",
            )
            # Scope classifier call
            if "Scope & safety classifier" in joined:
                payload = {
                    "classification": "in_scope",
                    "has_mixed_intent": False,
                    "in_scope_part": "",
                    "out_of_scope_part": "",
                    "reasoning": "Project mentor query",
                    "safe_refusal_message": "",
                }
                pt, ct = (180, 40) if "first question" in joined.lower() else (210, 50)
                return SimpleNamespace(
                    model=model or "openai/gpt-oss-120b",
                    choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload), tool_calls=[]))],
                    usage=SimpleNamespace(prompt_tokens=pt, completion_tokens=ct, total_tokens=pt + ct),
                )

            # Turn 1 uses a native tool call -> 2 mentor LLM calls (total 3 calls in Turn 1)
            has_tool_result = any(m.get("role") == "tool" for m in (messages or []))
            if "first question" in last_user and not has_tool_result:
                tc = SimpleNamespace(
                    id="call_tasks_1",
                    type="function",
                    function=SimpleNamespace(name="get_tasks", arguments="{}"),
                )
                return SimpleNamespace(
                    model=model or "openai/gpt-oss-120b",
                    choices=[SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[tc]))],
                    usage=SimpleNamespace(prompt_tokens=400, completion_tokens=60, total_tokens=460),
                )

            if "first question" in last_user:
                return SimpleNamespace(
                    model=model or "openai/gpt-oss-120b",
                    choices=[SimpleNamespace(message=SimpleNamespace(content="Here are your current project tasks.", tool_calls=[]))],
                    usage=SimpleNamespace(prompt_tokens=520, completion_tokens=110, total_tokens=630),
                )

            # Turn 2: direct answer without tool call (2 LLM calls total: scope + response)
            return SimpleNamespace(
                model=model or "openai/gpt-oss-120b",
                choices=[SimpleNamespace(message=SimpleNamespace(content="Start with unit tests on the URL parser.", tool_calls=[]))],
                usage=SimpleNamespace(prompt_tokens=300, completion_tokens=90, total_tokens=390),
            )

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_create)))

    monkeypatch.setattr("services.groq_service.get_groq_client", _fake_client)

    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        uid, pid = _register_and_seed(client, mock_db, "Alice", "alice_turns@example.com")

        # 1. Proactive welcome is deterministic -> 0 tokens
        init_res = client.post("/api/v1/mentor/initiate", json={"project_id": pid})
        assert init_res.status_code == 200
        init_data = init_res.get_json()["data"]
        cid = init_data["conversation"]["conversation_id"]
        assert init_data["token_usage"]["total_tokens"] == 0
        assert init_data["token_usage"]["llm_call_count"] == 0
        assert init_data["token_usage"]["is_deterministic"] is True

        # Skip check-in deterministically -> 0 tokens
        skip_res = client.post("/api/v1/mentor/chat", json={"project_id": pid, "conversation_id": cid, "message": "Skip check-in"})
        assert skip_res.status_code == 200
        skip_data = skip_res.get_json()["data"]
        assert skip_data["token_usage"]["total_tokens"] == 0
        assert skip_data["token_usage"]["is_deterministic"] is True

        # Turn 1: Scope (180+40=220) + Tool Req (400+60=460) + Final Answer (520+110=630) = 1310 total, 3 calls
        t1_res = client.post(
            "/api/v1/mentor/chat",
            json={"project_id": pid, "conversation_id": cid, "message": "First question: show my pending tasks."},
        )
        assert t1_res.status_code == 200, t1_res.get_json()
        t1 = t1_res.get_json()["data"]
        assert t1["token_usage"]["prompt_tokens"] == 1100
        assert t1["token_usage"]["completion_tokens"] == 210
        assert t1["token_usage"]["total_tokens"] == 1310
        assert t1["token_usage"]["llm_call_count"] == 3
        assert len(t1["token_usage"]["call_breakdown"]) == 3
        assert t1["token_usage"]["call_breakdown"][0]["stage"] == "scope_classification"

        # Turn 2: Scope (210+50=260) + Answer (300+90=390) = 650 total, 2 calls (completely independent of Turn 1!)
        t2_res = client.post(
            "/api/v1/mentor/chat",
            json={"project_id": pid, "conversation_id": cid, "message": "Second question: how should I test it?"},
        )
        assert t2_res.status_code == 200
        t2 = t2_res.get_json()["data"]
        assert t2["turn_id"] != t1["turn_id"]
        assert t2["assistant_message_id"] != t1["assistant_message_id"]
        assert t2["token_usage"]["prompt_tokens"] == 510
        assert t2["token_usage"]["completion_tokens"] == 140
        assert t2["token_usage"]["total_tokens"] == 650
        assert t2["token_usage"]["llm_call_count"] == 2

        # Reload conversation messages -> original per-turn totals intact on each assistant message
        reload_res = client.get(f"/api/v1/mentor/conversations/{cid}/messages")
        assert reload_res.status_code == 200
        mentor_msgs = [m for m in reload_res.get_json()["messages"] if m["role"] == "mentor"]
        by_tid = {m["turn_id"]: m for m in mentor_msgs}
        assert by_tid[t1["turn_id"]]["token_usage"]["total_tokens"] == 1310
        assert by_tid[t2["turn_id"]]["token_usage"]["total_tokens"] == 650
        assert by_tid[skip_data["turn_id"]]["token_usage"]["total_tokens"] == 0

        # Per-turn analytics endpoint vs cumulative project analytics
        turns_res = client.get(f"/api/v1/token-usage/turns?project_id={pid}")
        assert turns_res.status_code == 200
        turns_body = turns_res.get_json()
        assert turns_body["scope"] == "per_turn"
        turn_totals = {item["turn_id"]: item["total_tokens"] for item in turns_body["turns"]}
        assert turn_totals[t1["turn_id"]] == 1310
        assert turn_totals[t2["turn_id"]] == 650
        assert turns_body["summary"]["total_tokens"] == 1960  # 1310 + 650 + 0 + 0


def test_nested_agents_no_double_counting_and_standalone_retention(mock_db, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_nested")

    def _fake_client():
        def _create(model=None, messages=None, tools=None, **_kwargs):
            joined = " ".join(str(m.get("content", "")) for m in (messages or []))
            if "Scope & safety classifier" in joined:
                return SimpleNamespace(
                    model="openai/gpt-oss-120b",
                    choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({
                        "classification": "in_scope", "has_mixed_intent": False,
                        "in_scope_part": "", "out_of_scope_part": "", "reasoning": "ok", "safe_refusal_message": "",
                    }), tool_calls=[]))],
                    usage=SimpleNamespace(prompt_tokens=100, completion_tokens=30, total_tokens=130),
                )
            if "MODE: ASSESS" in joined:
                return SimpleNamespace(
                    model="openai/gpt-oss-120b",
                    choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({
                        "risks": [{
                            "title": "Dataset Shift",
                            "category": "Technical",
                            "description": "URL patterns evolve rapidly.",
                            "likelihood": 3,
                            "impact": 4,
                            "mitigations": ["Schedule monthly retraining"],
                        }]
                    }), tool_calls=[]))],
                    usage=SimpleNamespace(prompt_tokens=250, completion_tokens=120, total_tokens=370),
                )
            if "CAPABILITY: progress" in joined:
                return SimpleNamespace(
                    model="openai/gpt-oss-120b",
                    choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({
                        "project_overview": "Active phishing capstone.",
                        "reporting_period": "Weeks 1-4",
                        "narrative_summary": "Verified records indicate steady progress across active tasks.",
                        "challenges_and_blockers": ["None"],
                        "mentor_feedback_summary": "Verified.",
                        "next_planned_activities": ["Finish classifier"],
                    }), tool_calls=[]))],
                    usage=SimpleNamespace(prompt_tokens=320, completion_tokens=150, total_tokens=470),
                )

            has_tool_result = any(m.get("role") == "tool" for m in (messages or []))
            if not has_tool_result:
                calls = [
                    SimpleNamespace(id="c_risk", type="function", function=SimpleNamespace(name="assess_project_risks", arguments='{"scenario":"check"}')),
                    SimpleNamespace(id="c_doc", type="function", function=SimpleNamespace(name="generate_project_progress_report", arguments="{}")),
                ]
                return SimpleNamespace(
                    model="openai/gpt-oss-120b",
                    choices=[SimpleNamespace(message=SimpleNamespace(content="", tool_calls=calls))],
                    usage=SimpleNamespace(prompt_tokens=350, completion_tokens=80, total_tokens=430),
                )
            return SimpleNamespace(
                model="openai/gpt-oss-120b",
                choices=[SimpleNamespace(message=SimpleNamespace(content="Assessed risks and generated progress report.", tool_calls=[]))],
                usage=SimpleNamespace(prompt_tokens=450, completion_tokens=90, total_tokens=540),
            )

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_create)))

    monkeypatch.setattr("services.groq_service.get_groq_client", _fake_client)

    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        uid, pid = _register_and_seed(client, mock_db, "Bob", "bob_nested@example.com")

        # Turn triggers Scope (130) + Mentor Call 1 (430) + Nested Risk (370) + Nested Doc (470) + Mentor Call 2 (540) = 1940 tokens, 5 calls!
        res = client.post(
            "/api/v1/mentor/chat",
            json={"project_id": pid, "message": "Assess risks and generate a progress report now."},
        )
        assert res.status_code == 200, res.get_json()
        turn = res.get_json()["data"]
        assert turn["token_usage"]["total_tokens"] == 1940
        assert turn["token_usage"]["llm_call_count"] == 5

        stages = [c.get("stage") for c in turn["token_usage"]["call_breakdown"]]
        assert "scope_classification" in stages
        assert "risk_assessment" in stages
        assert "documentation_progress" in stages

        # Ensure ai_token_usage has exactly ONE record for this turn (no double-counted child rows!)
        tok_docs = list(mock_db[Config.MONGODB_COLLECTION_AI_TOKEN_USAGE].find({"project_id": pid}))
        assert len(tok_docs) == 1
        assert tok_docs[0]["turn_id"] == turn["turn_id"]
        assert tok_docs[0]["assistant_message_id"] == turn["assistant_message_id"]
        assert tok_docs[0]["total_tokens"] == 1940

        # Standalone Risk Assessment outside mentor creates its own separate execution record
        RiskAssessmentService(db=mock_db).assess_project_risks(pid, uid, scenario="standalone")
        agg = aggregate_token_usage(mock_db, user_id=uid, project_id=pid)
        assert agg["summary"]["total_tokens"] == 1940 + 370
        assert agg["summary"]["records_count"] == 2
        assert agg["total_turns_count"] == 1  # Only mentor turn has a turn_id


def test_unavailable_provider_usage_and_confirmation_turns_are_distinguished(mock_db, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_unavail")

    def _no_usage_client():
        def _create(model=None, messages=None, **_kwargs):
            joined = " ".join(str(m.get("content", "")) for m in (messages or []))
            if "Scope & safety classifier" in joined:
                content = json.dumps({
                    "classification": "in_scope", "has_mixed_intent": False,
                    "in_scope_part": "", "out_of_scope_part": "", "reasoning": "ok", "safe_refusal_message": "",
                })
            else:
                content = "Advice generated without usage header."
            # Provider returned usage=None
            return SimpleNamespace(
                model="openai/gpt-oss-120b",
                choices=[SimpleNamespace(message=SimpleNamespace(content=content, tool_calls=[]))],
                usage=None,
            )

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_create)))

    monkeypatch.setattr("services.groq_service.get_groq_client", _no_usage_client)

    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        uid, pid = _register_and_seed(client, mock_db, "Cara", "cara_unavail@example.com")
        init_r = client.post("/api/v1/mentor/initiate", json={"project_id": pid})
        cid = init_r.get_json()["data"]["conversation"]["conversation_id"]

        res = client.post("/api/v1/mentor/chat", json={"project_id": pid, "conversation_id": cid, "message": "Explain tokenization."})
        assert res.status_code == 200
        tu = res.get_json()["data"]["token_usage"]
        assert tu["llm_call_count"] == 2
        assert tu["usage_available"] is False
        assert tu["usage_unavailable_calls"] == 2
        assert tu.get("is_deterministic") is not True

        # Check-in completion + confirmation gets its own deterministic turn_id with 0 tokens
        # Off-check-in question ("Explain tokenization.") paused the check-in, so resume deterministically first
        res_resume = client.post(
            "/api/v1/mentor/chat",
            json={"project_id": pid, "conversation_id": cid, "message": "resume check-in"},
        )
        assert res_resume.status_code == 200
        res_resume_data = res_resume.get_json()["data"]
        assert res_resume_data["token_usage"]["total_tokens"] == 0
        assert res_resume_data["token_usage"]["is_deterministic"] is True

        c_res = client.post(
            "/api/v1/mentor/chat",
            json={"project_id": pid, "conversation_id": cid, "message": "I completed Build URL Feature Extractor"},
        )
        assert c_res.status_code == 200
        c_data = c_res.get_json()["data"]
        assert c_data["token_usage"]["total_tokens"] == 0
        assert c_data["token_usage"]["is_deterministic"] is True
        assert c_data["pending_confirmations"]
        conf_id = c_data["pending_confirmations"][0]["confirmation_id"]

        ok_res = client.post(f"/api/v1/mentor/confirmations/{conf_id}/confirm", json={})
        assert ok_res.status_code == 200
        ok_data = ok_res.get_json()
        assert ok_data["token_usage"]["total_tokens"] == 0
        assert ok_data["token_usage"]["is_deterministic"] is True
        assert ok_data["followup_message"]["turn_id"] != c_data["turn_id"]


def test_concurrent_users_have_isolated_token_trackers(mock_db, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_concurrent")

    def _fake_client():
        def _create(model=None, messages=None, **_kwargs):
            joined = " ".join(str(m.get("content", "")) for m in (messages or []))
            if "Scope & safety classifier" in joined:
                return SimpleNamespace(
                    model="openai/gpt-oss-120b",
                    choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({
                        "classification": "in_scope", "has_mixed_intent": False,
                        "in_scope_part": "", "out_of_scope_part": "", "reasoning": "ok", "safe_refusal_message": "",
                    }), tool_calls=[]))],
                    usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20, total_tokens=120),
                )
            toks = 700 if "USER_A_KEY" in joined else 300
            return SimpleNamespace(
                model="openai/gpt-oss-120b",
                choices=[SimpleNamespace(message=SimpleNamespace(content="Concurrent mentor response.", tool_calls=[]))],
                usage=SimpleNamespace(prompt_tokens=toks, completion_tokens=50, total_tokens=toks + 50),
            )

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_create)))

    monkeypatch.setattr("services.groq_service.get_groq_client", _fake_client)

    flask_app.config["TESTING"] = True
    c1 = flask_app.test_client()
    c2 = flask_app.test_client()
    _u1, p1 = _register_and_seed(c1, mock_db, "UserA", "usera_conc@example.com")
    _u2, p2 = _register_and_seed(c2, mock_db, "UserB", "userb_conc@example.com")

    def _run_a():
        r = c1.post("/api/v1/mentor/chat", json={"project_id": p1, "message": "Help USER_A_KEY feature"})
        return r.get_json()["data"]["token_usage"]["total_tokens"]

    def _run_b():
        r = c2.post("/api/v1/mentor/chat", json={"project_id": p2, "message": "Help USER_B_KEY feature"})
        return r.get_json()["data"]["token_usage"]["total_tokens"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_a = pool.submit(_run_a)
        f_b = pool.submit(_run_b)
        tot_a, tot_b = f_a.result(), f_b.result()

    assert tot_a == 120 + 750
    assert tot_b == 120 + 350
