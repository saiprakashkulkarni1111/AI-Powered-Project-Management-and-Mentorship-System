"""
Comprehensive Integration & Unit Tests for AETHERIS Risk Assessment & Mitigation Agent.

Covers:
- Deterministic L*I risk scoring and severity tiers (1-4 Low, 5-9 Medium, 10-15 High, 16-25 Critical)
- Strict invalid likelihood / impact input rejection (400)
- Groq-backed project & scenario risk identification, monitoring, and reassessment
- Duplicate risk prevention by normalized title without wiping checklist progress
- Mitigation checklist updates and status transitions (open -> mitigating -> resolved)
- Risk reassessment preserving completed mitigation steps & risk history
- Approved mitigation -> Kanban task conversion with explicit confirmation requirement
- ProgressTrackingAgent -> Risk Assessment coordinator invocation & deduplication
- Shared `ai_token_usage` accounting (zero double counting when nested)
- Authentication (401) & strict cross-student isolation (403)
"""

import json
import os
import sys

import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from agents.agent_registry import AgentRegistry  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import set_db_override  # noqa: E402
from schemas.risk_schema import compute_risk_score_and_severity  # noqa: E402
from services.mongodb_service import init_mongo_indexes, set_custom_mongo_db  # noqa: E402
from services.token_usage_service import aggregate_token_usage  # noqa: E402


@pytest.fixture()
def mock_db():
    client = mongomock.MongoClient()
    db = client["academic_mentor_integration"]
    set_custom_mongo_db(db)
    set_db_override(db)
    assert init_mongo_indexes(db) is True
    yield db
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


def _register(client, name: str, email: str):
    res = client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": "StrongPass123!"},
    )
    assert res.status_code == 201
    user_obj = res.get_json()["user"]
    from services.mongodb_service import get_mongo_db
    mdb = get_mongo_db()
    if mdb is not None:
        mdb[Config.MONGODB_COLLECTION_USERS].update_one(
            {"id": str(user_obj["id"])},
            {"$set": {"onboarding_completed": True, "onboarding_status": "completed"}},
        )
    return user_obj


def _create_project(client) -> str:
    res = client.post(
        "/api/projects",
        json={
            "project_title": "Distributed Checkout & Fraud Monitor",
            "problem_statement": "Process concurrent checkouts safely with MongoDB and Flask.",
            "domain": "FinTech",
            "academic_level": "Undergraduate",
            "duration_weeks": 10,
            "team_size": 3,
            "selected_technologies": ["Python", "Flask", "React", "MongoDB Atlas"],
        },
    )
    assert res.status_code == 201
    return res.get_json()["data"]["project_id"]


def test_deterministic_risk_scoring_and_thresholds():
    assert compute_risk_score_and_severity(1, 4) == (4, "Low")
    assert compute_risk_score_and_severity(2, 2) == (4, "Low")
    assert compute_risk_score_and_severity(1, 5) == (5, "Medium")
    assert compute_risk_score_and_severity(3, 3) == (9, "Medium")
    assert compute_risk_score_and_severity(2, 5) == (10, "High")
    assert compute_risk_score_and_severity(3, 5) == (15, "High")
    assert compute_risk_score_and_severity(4, 4) == (16, "Critical")
    assert compute_risk_score_and_severity(5, 5) == (25, "Critical")

    for bad_l, bad_i in ((0, 3), (6, 2), (3, 0), (3, 6), (2.5, 3)):
        with pytest.raises(ValueError):
            compute_risk_score_and_severity(bad_l, bad_i)


def test_risk_lifecycle_scoring_reassessment_checklist_and_isolation(mock_db, monkeypatch):
    flask_app.config["TESTING"] = True
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_risk_123")
    monkeypatch.setattr(Config, "DEMO_MODE", False, raising=False)

    llm_calls = {"count": 0}

    def _fake_groq(*, system_instruction, user_content, model_name=None, temperature=0.2, max_completion_tokens=None, reasoning_effort=None, notify_active_tracker=True):
        llm_calls["count"] += 1
        if "MODE: ASSESS" in user_content:
            payload = {
                "risks": [
                    {
                        "title": "Payment Webhook Replay Attack",
                        "category": "Security",
                        "description": "Unverified webhooks could replay charges.",
                        "likelihood": 4,
                        "impact": 5,
                        "mitigations": [
                            "Verify HMAC webhook signatures",
                            "Store unique idempotency keys in MongoDB",
                        ],
                    },
                    {
                        "title": "Unindexed Order Queries",
                        "category": "Technical",
                        "description": "Latency degradation on large order collections.",
                        "likelihood": 3,
                        "impact": 3,
                        "mitigations": ["Add compound MongoDB indexes"],
                    },
                ]
            }
        elif "MODE: MONITOR" in user_content:
            payload = {
                "status_label": "Critical",
                "summary": "1 Critical risk remains open requiring immediate HMAC verification.",
                "alerts": ["Critical exposure on Payment Webhook Replay Attack"],
                "priority_action": "Verify HMAC webhook signatures",
            }
        else:  # REASSESS
            payload = {
                "likelihood": 2,
                "impact": 5,
                "description": "HMAC signatures verified; replay likelihood reduced.",
                "mitigations": ["Verify HMAC webhook signatures", "Add replay timestamp window test"],
                "reassessment_note": "Reduced likelihood after HMAC verification deployed.",
            }
        if notify_active_tracker:
            from services.token_usage_service import report_llm_call_to_active_tracker
            report_llm_call_to_active_tracker(
                {"usage": {"prompt_tokens": 350, "completion_tokens": 150, "total_tokens": 500}},
                model_name=model_name or "openai/gpt-oss-120b",
            )
        return json.dumps(payload), {"prompt_tokens": 350, "completion_tokens": 150, "total_tokens": 500, "calls": 1, "usage_available": True, "by_model": {}}, "openai/gpt-oss-120b"

    monkeypatch.setattr("agents.risk_assessment_agent.generate_structured_completion_with_usage", _fake_groq)

    meta = AgentRegistry.get_metadata("Risk Assessment Agent")
    assert meta is not None and meta.is_available is True

    client_a = flask_app.test_client()
    user_a = _register(client_a, "Alice", "alice_risk@test.edu")
    pid = _create_project(client_a)

    # 1. Assess Risks via Groq
    assess_res = client_a.post(f"/api/v1/risks/projects/{pid}/assess", json={})
    assert assess_res.status_code == 201, assess_res.get_json()
    body = assess_res.get_json()
    assert len(body["added"]) == 2
    crit_risk = next(r for r in body["risks"] if r["title"] == "Payment Webhook Replay Attack")
    assert crit_risk["score"] == 20
    assert crit_risk["severity"] == "Critical"
    assert crit_risk["assessment_source"] == "ai_predicted"

    # 2. Repeat assess -> Duplicate risk prevention (does NOT create 4 risks)
    assess_dup = client_a.post(f"/api/v1/risks/projects/{pid}/assess", json={})
    assert assess_dup.status_code == 201
    assert len(assess_dup.get_json()["added"]) == 0
    assert len(assess_dup.get_json()["risks"]) == 2

    # 3. Reject invalid likelihood/impact on manual creation & update (400)
    bad_manual = client_a.post(
        f"/api/v1/risks/projects/{pid}/manual",
        json={"title": "Invalid Risk", "description": "Testing bounds", "likelihood": 6, "impact": 3},
    )
    assert bad_manual.status_code == 400
    bad_patch = client_a.patch(f"/api/v1/risks/{crit_risk['risk_id']}", json={"impact": 0})
    assert bad_patch.status_code == 400

    # 4. Checklist update moves status open -> mitigating
    chk1 = client_a.patch(
        f"/api/v1/risks/{crit_risk['risk_id']}/checklist",
        json={"step_index": 0, "done": True},
    )
    assert chk1.status_code == 200
    assert chk1.get_json()["risk"]["status"] == "mitigating"

    # 5. Reassessment preserves completed mitigation step[0] while updating score/history
    re_res = client_a.post(
        f"/api/v1/risks/{crit_risk['risk_id']}/reassess",
        json={"reason": "HMAC deployed in staging"},
    )
    assert re_res.status_code == 200
    re_risk = re_res.get_json()["risk"]
    assert re_risk["score"] == 10  # 2 * 5
    assert re_risk["severity"] == "High"
    assert re_risk["mitigations"][0]["done"] is True
    assert any(h.get("event") == "reassessed" for h in re_risk["history"])

    # 6. Monitor risks
    mon_res = client_a.post(f"/api/v1/risks/projects/{pid}/monitor")
    assert mon_res.status_code == 200
    assert mon_res.get_json()["report"]["status_label"] == "Critical"

    # 7. Approved mitigation -> Kanban task requires explicit confirmation
    unconf_task = client_a.post(
        f"/api/v1/risks/{crit_risk['risk_id']}/create-task",
        json={"step_index": 1, "confirmed": False},
    )
    assert unconf_task.status_code == 200
    assert unconf_task.get_json()["requires_confirmation"] is True

    conf_task = client_a.post(
        f"/api/v1/risks/{crit_risk['risk_id']}/create-task",
        json={"step_index": 1, "confirmed": True, "priority": "P0"},
    )
    assert conf_task.status_code == 201
    assert conf_task.get_json()["task"]["id"]
    assert conf_task.get_json()["risk"]["mitigations"][1]["linked_task_id"] == conf_task.get_json()["task"]["id"]

    # Completing all checklist steps moves status -> resolved
    for idx, step in enumerate(conf_task.get_json()["risk"]["mitigations"]):
        if not step["done"]:
            client_a.patch(f"/api/v1/risks/{crit_risk['risk_id']}/checklist", json={"step_index": idx, "done": True})
    final_get = client_a.get(f"/api/v1/risks/{crit_risk['risk_id']}")
    assert final_get.get_json()["risk"]["status"] == "resolved"

    # Filters on GET /projects/<pid>
    filt_res = client_a.get(f"/api/v1/risks/projects/{pid}?severity=Medium")
    assert filt_res.status_code == 200
    assert len(filt_res.get_json()["risks"]) == 1

    # Shared token usage ledger tracks risk_assessment_agent
    agg = aggregate_token_usage(mock_db, user_id=user_a["id"], project_id=pid)
    assert agg["summary"]["total_tokens"] == 2000  # 2x assess + 1x reassess + 1x monitor

    # Cross-student isolation (403)
    client_b = flask_app.test_client()
    _register(client_b, "Bob", "bob_risk@test.edu")
    assert client_b.get(f"/api/v1/risks/projects/{pid}").status_code == 403
    assert client_b.post(f"/api/v1/risks/projects/{pid}/assess", json={}).status_code == 403
    assert client_b.get(f"/api/v1/risks/{crit_risk['risk_id']}").status_code == 403
    assert client_b.patch(f"/api/v1/risks/{crit_risk['risk_id']}", json={"status": "resolved"}).status_code == 403
    assert client_b.delete(f"/api/v1/risks/{crit_risk['risk_id']}").status_code == 403


def test_progress_to_risk_coordinator_integration_and_deduplication(mock_db, monkeypatch):
    flask_app.config["TESTING"] = True
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_risk_coord")
    monkeypatch.setattr(Config, "DEMO_MODE", False, raising=False)

    assess_calls = {"count": 0}

    def _fake_groq(*, system_instruction, user_content, model_name=None, temperature=0.2, max_completion_tokens=None, reasoning_effort=None, notify_active_tracker=True):
        assess_calls["count"] += 1
        return json.dumps({
            "risks": [{
                "title": "Blocked Database TLS Handshake Risk",
                "category": "Technical",
                "description": "Reported blocker disrupts milestone schedule.",
                "likelihood": 4,
                "impact": 4,
                "mitigations": ["Verify TLS CA certificates in deployment env"],
            }]
        }), {"prompt_tokens": 200, "completion_tokens": 100, "total_tokens": 300, "calls": 1, "usage_available": True, "by_model": {}}, "openai/gpt-oss-120b"

    monkeypatch.setattr("agents.risk_assessment_agent.generate_structured_completion_with_usage", _fake_groq)

    client = flask_app.test_client()
    _register(client, "Alice", "alice_coord@test.edu")
    pid = _create_project(client)

    # Dashboard GET should NOT trigger Risk Assessment Agent unnecessarily
    dash_get = client.get(f"/api/v1/progress/projects/{pid}")
    assert dash_get.status_code == 200
    assert assess_calls["count"] == 0

    # Significant blocker triggers live Risk Assessment Agent
    blk_res = client.post(
        f"/api/v1/progress/projects/{pid}/blockers",
        json={"title": "MongoDB TLS handshake failure", "severity": "critical"},
    )
    assert blk_res.status_code == 201
    risk_exec = blk_res.get_json()["data"]["risk_assessment"]
    assert risk_exec["triggered"] is True
    assert risk_exec["available"] is True
    assert risk_exec["status"] == "completed"
    assert assess_calls["count"] == 1

    # Immediate second blocker trigger within cooldown is deduplicated (does NOT re-invoke Groq)
    blk_res_2 = client.post(
        f"/api/v1/progress/projects/{pid}/blockers",
        json={"title": "Secondary timeout", "severity": "high"},
    )
    assert blk_res_2.status_code == 201
    assert blk_res_2.get_json()["data"]["risk_assessment"]["result"]["deduplicated"] is True
    assert assess_calls["count"] == 1
