"""Comprehensive tests for centralized AI Token Usage Tracking, Agent Integration, Authz, and MongoDB Persistence."""

from datetime import datetime, timedelta, timezone
import json
import os
import sys
from types import SimpleNamespace

from bson import ObjectId
import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import ensure_indexes, set_custom_mongo_db, set_db_override  # noqa: E402
from services.feasibility_service import FeasibilityService  # noqa: E402
from services.report_generator_service import ReportGeneratorService  # noqa: E402
from services.scope_service import ScopeService  # noqa: E402
from services.token_usage_service import (  # noqa: E402
    aggregate_token_usage,
    empty_usage,
    extract_usage_metadata,
    merge_usage,
    record_token_usage,
)


@pytest.fixture()
def token_db():
    client = mongomock.MongoClient()
    # Match Config.MONGODB_DATABASE so get_mongo_db() returns the isolated mock DB
    db = client[Config.MONGODB_DATABASE]
    set_db_override(db)
    set_custom_mongo_db(db)
    ensure_indexes(db)
    yield db
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


def _groq_response(text: str, prompt_tok: int | None = 100, cand_tok: int | None = 50, total_tok: int | None = 150):
    msg = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])
    if prompt_tok is None and cand_tok is None and total_tok is None:
        return msg
    msg.usage = SimpleNamespace(
        prompt_tokens=prompt_tok,
        completion_tokens=cand_tok,
        total_tokens=total_tok,
    )
    return msg


def test_usage_extraction_missing_metadata_and_merge(token_db):
    # Actual Groq usage metadata extraction
    resp = _groq_response("{}", prompt_tok=120, cand_tok=45, total_tok=165)
    u1 = extract_usage_metadata(resp, model_name="openai/gpt-oss-120b")
    assert u1["prompt_tokens"] == 120
    assert u1["completion_tokens"] == 45
    assert u1["total_tokens"] == 165
    assert u1["calls"] == 1
    assert u1["usage_available"] is True

    # Missing usage metadata must safely yield 0 and usage_available=False (never estimate)
    no_meta = extract_usage_metadata(SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="hello world"))]), model_name="openai/gpt-oss-120b")
    assert no_meta["prompt_tokens"] == 0
    assert no_meta["completion_tokens"] == 0
    assert no_meta["total_tokens"] == 0
    assert no_meta["calls"] == 1
    assert no_meta["usage_available"] is False

    # Accumulation across calls
    combined = merge_usage(u1, no_meta)
    assert combined["prompt_tokens"] == 120
    assert combined["completion_tokens"] == 45
    assert combined["total_tokens"] == 165
    assert combined["calls"] == 2
    assert combined["usage_available"] is True

    # MongoDB persistence failure must not raise or crash AI operations
    class _FailingCollection:
        def insert_one(self, _doc):
            raise RuntimeError("Simulated write failure")

    class _FailingDb:
        def __getitem__(self, _name):
            return _FailingCollection()

    res = record_token_usage(
        _FailingDb(),
        agent="feasibility_agent",
        operation="analyze_feasibility",
        model_used="openai/gpt-oss-120b",
        usage=u1,
        user_id="std_1",
        project_id="proj_1",
    )
    assert res is None

    # Successful MongoDB persistence + index presence
    saved = record_token_usage(
        token_db,
        agent="feasibility_agent",
        operation="analyze_feasibility",
        model_used="openai/gpt-oss-120b",
        usage=u1,
        user_id="std_1",
        project_id="proj_1",
    )
    assert saved is not None
    assert saved["provider"] == "groq"
    assert saved["total_tokens"] == 165
    indexes = token_db["ai_token_usage"].index_information()
    assert any("usage_id" in name for name in indexes)


def test_skill_assessment_multi_skill_token_accumulation_and_resilience(token_db, monkeypatch):
    user_oid = ObjectId()
    flask_app.config["TESTING"] = True
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_RETRY_ATTEMPTS", "0")
    monkeypatch.setattr("services.groq_service.Config.GROQ_API_KEY", "test-key")

    call_count = {"n": 0}

    class _FakeCompletions:
        def create(self, **_kwargs):
            call_count["n"] += 1
            questions = [
                {
                    "q": f"Skill Q{i + 1}",
                    "o": ["A", "B", "C", "D"],
                    "a": 0,
                    "d": "Intermediate",
                    "explanation": "Exp",
                }
                for i in range(10)
            ]
            return _groq_response(
                json.dumps({"questions": questions}),
                prompt_tok=90,
                cand_tok=110,
                total_tok=200,
            )

    monkeypatch.setattr(
        "services.groq_service.get_groq_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions())),
    )

    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = str(user_oid)

        res = client.post(
            "/api/v1/skill-assessment/generate",
            json={"skills": ["Python", "MongoDB"], "project_id": "proj_skill_01"},
        )
        assert res.status_code == 200
        body = res.get_json()
        assert call_count["n"] == 2
        assert body["token_usage"]["calls"] == 2
        assert body["token_usage"]["prompt_tokens"] == 180
        assert body["token_usage"]["completion_tokens"] == 220
        assert body["token_usage"]["total_tokens"] == 400

        # Single aggregated record in MongoDB ai_token_usage (no double-counting)
        docs = list(token_db["ai_token_usage"].find({"agent": "skill_assessment"}))
        assert len(docs) == 1
        assert docs[0]["total_tokens"] == 400
        assert docs[0]["project_id"] == "proj_skill_01"
        assert docs[0]["user_id"] == str(user_oid)


def test_feasibility_retries_and_planning_agent_no_double_counting(token_db, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_RETRY_ATTEMPTS", "0")
    monkeypatch.setattr("services.groq_service.Config.GROQ_API_KEY", "test-key")
    monkeypatch.setattr("services.groq_service.Config.DEMO_MODE", False)

    # 1. Feasibility: attempt 1 returns bad JSON (still spent tokens!), attempt 2 succeeds
    feas_calls = {"n": 0}

    class _FeasCompletions:
        def create(self, **_kwargs):
            feas_calls["n"] += 1
            if feas_calls["n"] == 1:
                return _groq_response("{bad-json", prompt_tok=50, cand_tok=10, total_tok=60)
            payload = {
                "verdict": "feasible",
                "refined_problem_statement": "Automated phishing detection pipeline using URL heuristics.",
                "strengths": ["Clear domain scope"],
                "concerns": [],
                "suggested_changes": [],
                "clarifying_questions": [],
                "category_scores": {
                    "technical_feasibility": 8,
                    "skill_readiness": 8,
                    "timeline_realism": 8,
                    "resource_availability": 9,
                },
                "category_explanations": {
                    "technical_feasibility": "Strong alignment",
                    "skill_alignment": "Matching skills",
                    "timeline_feasibility": "Realistic 12 weeks",
                    "resource_availability": "Available datasets",
                },
                "skill_gaps": [],
                "learning_requirements": [],
                "critical_blockers": [],
                "missing_information": [],
                "assumptions": ["Standard dataset"],
                "resolved_concerns": [],
                "remaining_concerns": [],
                "new_concerns": [],
                "schema_version": "1.0",
            }
            return _groq_response(json.dumps(payload), prompt_tok=200, cand_tok=150, total_tok=350)

    monkeypatch.setattr(
        "services.groq_service.get_groq_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=_FeasCompletions())),
    )

    from repositories.feasibility_repository import FeasibilityRepository

    svc = FeasibilityService(repository=FeasibilityRepository(db=token_db))
    feas_res = svc.analyze_and_store(
        {
            "student_id": "std_alpha",
            "project_id": "proj_alpha",
            "project_title": "Phishing Detector",
            "problem_statement": "Detect phishing URLs with Python ML classifiers.",
            "student_skills": ["Python", "Flask"],
            "duration_weeks": 12,
        },
        current_user_id="std_alpha",
    )
    assert feas_res["metadata"]["token_usage"]["calls"] == 2
    assert feas_res["metadata"]["token_usage"]["prompt_tokens"] == 250
    assert feas_res["metadata"]["token_usage"]["completion_tokens"] == 160
    assert feas_res["metadata"]["token_usage"]["total_tokens"] == 410
    feas_tok_docs = list(token_db["ai_token_usage"].find({"agent": "feasibility_agent"}))
    assert len(feas_tok_docs) == 1
    assert feas_tok_docs[0]["total_tokens"] == 410

    # 2. Milestone Planning Agent: verify single ai_token_usage record on AI plan + missing metadata tolerance
    lead_oid = ObjectId()
    proj_oid = ObjectId()
    token_db["users"].insert_one(
        {"_id": lead_oid, "id": str(lead_oid), "student_id": str(lead_oid), "name": "Alice", "email": "alice@ms.com", "role": "student"}
    )
    token_db["projects"].insert_one(
        {
            "_id": proj_oid,
            "project_id": str(proj_oid),
            "id": str(proj_oid),
            "student_id": str(lead_oid),
            "title": "Plan Token Test",
            "start_date": "2026-01-01",
            "deadline": "2026-01-29",
        }
    )

    plan_payload = {
        "executive_summary": "4-week milestone execution schedule.",
        "workload_notes": "Balanced across team.",
        "milestones": [
            {
                "key": "M1",
                "title": "Setup & Architecture",
                "description": "Core scaffold",
                "start_date": "2026-01-01",
                "deadline": "2026-01-28",
                "priority": "High",
                "why_recommended": "Foundation phase.",
            }
        ],
        "weekly_tasks": [
            {
                "key": "T1",
                "title": "Initialize Flask & MongoDB",
                "description": "Configure endpoints",
                "milestone_key": "M1",
                "week_number": 1,
                "duration_days": 3,
                "estimated_hours": 6,
                "start_date": "2026-01-01",
                "due_date": "2026-01-05",
                "priority": "High",
                "dependencies": [],
                "suggested_assignee_id": str(lead_oid),
                "why_recommended": "Required base setup.",
            }
        ],
    }

    class _PlanCompletions:
        def create(self, **_kwargs):
            return _groq_response(json.dumps(plan_payload), prompt_tok=310, cand_tok=140, total_tok=450)

    monkeypatch.setattr(
        "services.groq_service.get_groq_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=_PlanCompletions())),
    )

    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = str(lead_oid)
        ms_res = client.post(
            f"/api/v1/milestone-agent/projects/{proj_oid}/ai/plan",
            json={"title": "Plan Token Test", "duration_weeks": 4},
        )
        assert ms_res.status_code == 201
        ms_json = ms_res.get_json()
        assert ms_json["token_usage"]["total_tokens"] == 450
        assert ms_json["proposal"]["token_usage"]["total_tokens"] == 450
        assert token_db["ai_token_usage"].count_documents(
            {"agent": "milestone_planning_agent", "project_id": str(proj_oid)}
        ) == 1

    # 3. Failed AI request (network error before response) records zero records
    class _BrokenCompletions:
        def create(self, **_kwargs):
            raise RuntimeError("Network failure")

    monkeypatch.setattr(
        "services.groq_service.get_groq_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=_BrokenCompletions())),
    )
    with pytest.raises(Exception):
        svc.analyze_and_store(
            {
                "student_id": "std_alpha",
                "project_id": "proj_fail",
                "project_title": "Broken Run",
                "problem_statement": "Should fail before creating usage records.",
            },
            current_user_id="std_alpha",
        )
    assert token_db["ai_token_usage"].count_documents({"project_id": "proj_fail"}) == 0


def test_token_usage_api_authorization_and_dashboard_aggregation(token_db):
    user_a = ObjectId()
    user_b = ObjectId()
    mentor_id = ObjectId()
    proj_a = ObjectId()
    proj_b = ObjectId()

    token_db["users"].insert_many(
        [
            {"_id": user_a, "id": str(user_a), "student_id": str(user_a), "name": "Alice", "email": "a@test.com", "role": "student"},
            {"_id": user_b, "id": str(user_b), "student_id": str(user_b), "name": "Bob", "email": "b@test.com", "role": "student"},
            {"_id": mentor_id, "id": str(mentor_id), "student_id": str(mentor_id), "name": "Dr. Mentor", "email": "m@test.com", "role": "mentor"},
        ]
    )
    token_db["projects"].insert_many(
        [
            {"_id": proj_a, "project_id": str(proj_a), "id": str(proj_a), "student_id": str(user_a), "title": "Project A"},
            {"_id": proj_b, "project_id": str(proj_b), "id": str(proj_b), "student_id": str(user_b), "title": "Project B"},
        ]
    )

    record_token_usage(
        token_db,
        agent="feasibility_agent",
        operation="analyze_feasibility",
        model_used="openai/gpt-oss-120b",
        usage={"prompt_tokens": 300, "completion_tokens": 120, "total_tokens": 420, "calls": 1, "usage_available": True},
        user_id=str(user_a),
        project_id=str(proj_a),
    )
    record_token_usage(
        token_db,
        agent="milestone_planning_agent",
        operation="generate_plan",
        model_used="openai/gpt-oss-120b",
        usage={"prompt_tokens": 500, "completion_tokens": 250, "total_tokens": 750, "calls": 1, "usage_available": True},
        user_id=str(user_a),
        project_id=str(proj_a),
    )
    record_token_usage(
        token_db,
        agent="scope_agent",
        operation="generate_scope",
        model_used="openai/gpt-oss-120b",
        usage={"prompt_tokens": 900, "completion_tokens": 400, "total_tokens": 1300, "calls": 1, "usage_available": True},
        user_id=str(user_b),
        project_id=str(proj_b),
    )

    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        # Unauthenticated requests rejected with 401
        assert client.get("/api/v1/token-usage/summary").status_code == 401
        assert client.get("/api/v1/token-usage/by-agent").status_code == 401
        assert client.get(f"/api/v1/token-usage/projects/{proj_a}").status_code == 401
        assert client.get("/api/v1/token-usage/history").status_code == 401

        # Authenticate as Student Alice
        with client.session_transaction() as sess:
            sess["user_id"] = str(user_a)
            sess["role"] = "student"

        sum_res = client.get("/api/v1/token-usage/summary")
        assert sum_res.status_code == 200
        sum_json = sum_res.get_json()
        assert sum_json["summary"]["prompt_tokens"] == 800
        assert sum_json["summary"]["completion_tokens"] == 370
        assert sum_json["summary"]["total_tokens"] == 1170
        assert sum_json["summary"]["calls"] == 2
        assert len(sum_json["by_agent"]) == 2
        assert len(sum_json["history"]) == 2

        by_ag_res = client.get("/api/v1/token-usage/by-agent")
        assert by_ag_res.status_code == 200
        assert {item["agent"] for item in by_ag_res.get_json()["by_agent"]} == {
            "feasibility_agent",
            "milestone_planning_agent",
        }

        proj_res = client.get(f"/api/v1/token-usage/projects/{proj_a}")
        assert proj_res.status_code == 200
        assert proj_res.get_json()["summary"]["total_tokens"] == 1170

        hist_res = client.get("/api/v1/token-usage/history?agent=milestone_planning_agent")
        assert hist_res.status_code == 200
        assert hist_res.get_json()["total"] == 1
        assert hist_res.get_json()["history"][0]["total_tokens"] == 750

        # Authorization: Alice cannot view Bob's project or Bob's user_id
        assert client.get(f"/api/v1/token-usage/projects/{proj_b}").status_code == 403
        assert client.get(f"/api/v1/token-usage/summary?user_id={user_b}").status_code == 403
        assert client.get(f"/api/v1/token-usage/projects/{ObjectId()}").status_code == 404

        # Mentor role can view global cohort usage
        with client.session_transaction() as sess:
            sess["user_id"] = str(mentor_id)
            sess["role"] = "mentor"

        mentor_res = client.get("/api/v1/token-usage/summary")
        assert mentor_res.status_code == 200
        assert mentor_res.get_json()["summary"]["total_tokens"] == 2470
