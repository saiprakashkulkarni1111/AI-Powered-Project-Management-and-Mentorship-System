"""
Milestone 3 Complete Multi-Agent Inter-Agent & Token Optimization Verification Tests.

Verifies unified integration of all four Milestone 3 agents:
1. Conversational Mentor Agent (existing)
2. Progress Tracking Agent (existing)
3. Risk Assessment & Mitigation Agent (ported)
4. Documentation Generation Agent (integrated & migrated to Groq)
"""

import json
import os
import sys
import uuid

import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from agents.agent_registry import AgentRegistry  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import set_db_override  # noqa: E402
from services.mentor_tool_registry import TOOL_REGISTRY, select_relevant_tool_schemas  # noqa: E402
from services.mongodb_service import init_mongo_indexes, set_custom_mongo_db  # noqa: E402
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

    def delete(self, file_id):
        self._col.delete_one({"_id": str(file_id)})


@pytest.fixture()
def mock_db(monkeypatch):
    client = mongomock.MongoClient()
    db = client["academic_mentor_integration"]
    set_custom_mongo_db(db)
    set_db_override(db)
    assert init_mongo_indexes(db) is True
    monkeypatch.setattr("repositories.document_repository.get_gridfs", lambda d=None: _MockGridFS(d or db))
    monkeypatch.setattr("services.documentation_service.get_gridfs", lambda d=None: _MockGridFS(d or db))
    yield db
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


def _register(client, name: str, email: str):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "name": name,
            "email": email,
            "password": "StrongPass123!",
            "academic_level": "Undergraduate",
            "skills": ["Python", "Flask", "React", "MongoDB"],
        },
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


def test_all_four_milestone3_agents_active_and_dynamic_tool_cap(mock_db):
    for name in (
        "Conversational Mentor Agent",
        "Progress Tracking Agent",
        "Risk Assessment Agent",
        "Documentation Generation Agent",
    ):
        meta = AgentRegistry.get_metadata(name)
        assert meta is not None, f"Missing {name} in registry"
        assert meta.is_available is True
        assert meta.status_label == "active"

    # Total registered tools include all Milestone 3 mentor, progress, risk & documentation tools
    assert len(TOOL_REGISTRY) >= 35

    # Dynamic tool selection respects max_tools budget cap per turn
    risk_tools = select_relevant_tool_schemas("What are my critical security risks and how do I mitigate them?")
    assert 1 <= len(risk_tools) <= 7
    risk_names = {t["function"]["name"] for t in risk_tools}
    assert {"get_project_risks", "get_mitigation_recommendations"}.issubset(risk_names)

    doc_tools = select_relevant_tool_schemas("Generate my project synopsis and show saved documents")
    assert 1 <= len(doc_tools) <= 7
    doc_names = {t["function"]["name"] for t in doc_tools}
    assert {"generate_project_synopsis", "list_project_documents"}.issubset(doc_names)


def test_end_to_end_inter_agent_mentor_risk_documentation_confirmation_and_tokens(mock_db, monkeypatch):
    """Verifies Mentor <-> Risk <-> Documentation <-> Progress <-> Kanban tasks + single-count token aggregation."""
    flask_app.config["TESTING"] = True
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_milestone3_123")
    monkeypatch.setattr(Config, "DEMO_MODE", False, raising=False)

    # 1. Mock structured completions (used by Scope Guard, Risk Assessment & Documentation agents)
    def _fake_structured(*, system_instruction, user_content, model_name=None, temperature=0.2, max_completion_tokens=None, reasoning_effort=None, notify_active_tracker=True, messages=None):
        if "Scope & safety classifier" in system_instruction:
            payload = {
                "classification": "in_scope",
                "has_mixed_intent": False,
                "in_scope_part": "",
                "out_of_scope_part": "",
                "reasoning": "In-scope project risk/documentation query.",
                "safe_refusal_message": "",
            }
            toks = {"prompt_tokens": 60, "completion_tokens": 20, "total_tokens": 80}
        elif "MODE: ASSESS" in user_content:
            payload = {
                "risks": [{
                    "title": "JWT Secret Exposure Risk",
                    "category": "Security",
                    "description": "Hardcoded session secret could compromise student auth.",
                    "likelihood": 4,
                    "impact": 5,
                    "mitigations": ["Load SECRET_KEY strictly from env variables", "Rotate signing secrets"],
                }]
            }
            toks = {"prompt_tokens": 220, "completion_tokens": 110, "total_tokens": 330}
        elif "CAPABILITY: synopsis" in user_content:
            payload = {
                "project_title": "Unified AETHERIS Platform",
                "abstract": "Academic multi-agent platform integrating risk and documentation generation.",
                "introduction": "Capstone projects require proactive risk monitoring and verifiable documentation.",
                "problem_statement": "Fragmented student workflows hinder timely academic delivery.",
                "objectives": ["Automate grounded synopsis generation", "Mitigate high-severity technical risks"],
                "proposed_solution": "Flask + React + MongoDB multi-agent orchestration via Groq.",
                "project_scope": "Covers synopsis, methodology, progress tracking, and risk workflows.",
                "proposed_methodology": "Agile iterative development with deterministic verification.",
                "system_requirements": ["Python 3.12", "Flask", "React", "MongoDB Atlas"],
                "expected_outcomes": ["Unified platform", "Exportable PDF deliverables"],
                "limitations": ["Dependent on Groq TPM budget"],
                "conclusion": "Delivers unified grounded academic project governance.",
            }
            toks = {"prompt_tokens": 400, "completion_tokens": 200, "total_tokens": 600}
        else:
            payload = {"status": "ok"}
            toks = {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}

        if notify_active_tracker:
            from services.token_usage_service import report_llm_call_to_active_tracker
            report_llm_call_to_active_tracker({"usage": toks}, model_name="openai/gpt-oss-120b")
        return json.dumps(payload), {**toks, "calls": 1, "usage_available": True, "by_model": {}}, "openai/gpt-oss-120b"

    monkeypatch.setattr("services.groq_service.generate_structured_completion_with_usage", _fake_structured)
    monkeypatch.setattr("agents.risk_assessment_agent.generate_structured_completion_with_usage", _fake_structured)
    monkeypatch.setattr("services.documentation_llm_service.generate_structured_completion_with_usage", _fake_structured)

    # 2. Mock native Groq tool calling inside ConversationalMentorAgent
    mentor_turn_stage = {"step": 0}

    def _fake_tool_completion(*, messages, tools, tool_choice="auto", model_name=None, temperature=0.2, max_tokens=None, reasoning_effort=None, payload_reducer=None, notify_active_tracker=True):
        last_role = messages[-1]["role"]
        user_txt = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "").lower()

        if notify_active_tracker:
            from services.token_usage_service import report_llm_call_to_active_tracker
            report_llm_call_to_active_tracker(
                {"usage": {"prompt_tokens": 300, "completion_tokens": 80, "total_tokens": 380}},
                model_name="openai/gpt-oss-120b",
            )

        if last_role == "user":
            if "generate" in user_txt and "synopsis" in user_txt:
                return (
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [{
                            "id": "call_syn_1",
                            "type": "function",
                            "function": {"name": "generate_project_synopsis", "arguments": '{"detail_level":"standard"}'},
                        }],
                    },
                    {"prompt_tokens": 300, "completion_tokens": 80, "total_tokens": 380, "calls": 1},
                    "openai/gpt-oss-120b",
                )
            if "convert" in user_txt or "task" in user_txt:
                return (
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [{
                            "id": "call_task_1",
                            "type": "function",
                            "function": {
                                "name": "create_task_from_risk_mitigation",
                                "arguments": '{"risk_query":"JWT Secret","step_index":0,"priority":"P0"}',
                            },
                        }],
                    },
                    {"prompt_tokens": 300, "completion_tokens": 80, "total_tokens": 380, "calls": 1},
                    "openai/gpt-oss-120b",
                )
            # Risk advice turn
            return (
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [{
                        "id": "call_risk_1",
                        "type": "function",
                        "function": {"name": "get_mitigation_recommendations", "arguments": "{}"},
                    }],
                },
                {"prompt_tokens": 300, "completion_tokens": 80, "total_tokens": 380, "calls": 1},
                "openai/gpt-oss-120b",
            )

        # Tool result follow-up
        last_tool_name = messages[-1].get("name", "")
        if last_tool_name == "generate_project_synopsis":
            reply = "Generated Project Synopsis v1 and stored its PDF in your Document Library."
        elif last_tool_name == "create_task_from_risk_mitigation":
            reply = "Please confirm creating the P0 Kanban task from the JWT Secret mitigation step."
        else:
            reply = "Top Critical risk is JWT Secret Exposure Risk (Score 20/25). Start by loading SECRET_KEY strictly from env."
        return (
            {"role": "assistant", "content": reply, "tool_calls": []},
            {"prompt_tokens": 300, "completion_tokens": 80, "total_tokens": 380, "calls": 1},
            "openai/gpt-oss-120b",
        )

    monkeypatch.setattr("agents.conversational_mentor_agent.generate_tool_completion_with_usage", _fake_tool_completion)

    client = flask_app.test_client()
    user = _register(client, "Alice", "alice_m3@test.edu")
    proj_res = client.post(
        "/api/projects",
        json={
            "project_title": "Unified AETHERIS Platform",
            "problem_statement": "Capstone project management.",
            "domain": "Software Engineering",
            "selected_technologies": ["Python", "Flask", "React", "MongoDB"],
        },
    )
    assert proj_res.status_code == 201
    pid = proj_res.get_json()["data"]["project_id"]

    # Step A: Assess Risks directly via Risk Agent (creates JWT Secret Exposure Risk = Critical 20/25)
    risk_res = client.post(f"/api/v1/risks/projects/{pid}/assess", json={})
    assert risk_res.status_code == 201
    assert risk_res.get_json()["summary"]["critical"] == 1

    # Step B: Proactive mentor session initiation uses deterministic 0-LLM tokens
    init_res = client.post("/api/v1/mentor/initiate", json={"project_id": pid})
    assert init_res.status_code == 200
    init_data = init_res.get_json()["data"]
    cid = init_data["conversation"]["conversation_id"]
    assert init_data["messages"][-1]["token_usage"]["total_tokens"] == 0

    # Step C: Risk -> Mentor via native tool calling (retrieves mitigation plan)
    chat_risk = client.post(
        "/api/v1/mentor/chat",
        json={"project_id": pid, "conversation_id": cid, "message": "Explain my critical security risk and how to mitigate it."},
    )
    assert chat_risk.status_code == 200
    cr_data = chat_risk.get_json()["data"]
    assert cr_data["tools_invoked"][0]["tool"] == "get_mitigation_recommendations"
    assert cr_data["tools_invoked"][0]["ok"] is True
    assert "JWT Secret" in cr_data["reply"]

    # Step D: Mentor -> Mitigation -> Task creation confirmation workflow
    chat_task = client.post(
        "/api/v1/mentor/chat",
        json={"project_id": pid, "conversation_id": cid, "message": "Convert my JWT risk mitigation into a task."},
    )
    assert chat_task.status_code == 200
    confs = chat_task.get_json()["data"]["pending_confirmations"]
    assert len(confs) == 1
    conf_id = confs[0]["confirmation_id"]

    # Confirm pending action -> creates Kanban task and links it to risk mitigation step
    conf_exec = client.post(
        f"/api/v1/mentor/confirmations/{conf_id}/confirm",
        json={"idempotency_key": "idem_risk_task_1"},
    )
    assert conf_exec.status_code == 200
    assert conf_exec.get_json()["result"]["task"]["priority"] == "P0"

    tasks_res = client.get(f"/api/tasks?project_id={pid}")
    assert tasks_res.status_code == 200
    assert len(tasks_res.get_json()["data"]) == 1

    # Step E: Mentor -> Documentation Generation (generates synopsis & syncs Document Library + nested token aggregation!)
    chat_doc = client.post(
        "/api/v1/mentor/chat",
        json={"project_id": pid, "conversation_id": cid, "message": "Generate my project synopsis."},
    )
    assert chat_doc.status_code == 200
    cd_data = chat_doc.get_json()["data"]
    assert cd_data["tools_invoked"][0]["tool"] == "generate_project_synopsis"
    # Nested Documentation LLM call (600) + Scope guard (80) + 2 Mentor LLM calls (380 + 380) = 1440 tokens aggregated ONCE cleanly!
    assert cd_data["token_usage"]["total_tokens"] == 1440

    # Verify Document Library has the synced PDF generated via Mentor
    docs_res = client.get(f"/api/documents?project_id={pid}")
    assert docs_res.status_code == 200
    assert any(d.get("capability") == "synopsis" for d in docs_res.get_json()["data"])

    # Verify NO double-counting across ai_token_usage records:
    # 1 risk assess (330) + 2 mentor risk turns (840 + 840) + 1 mentor doc turn (1440) + 1 deterministic welcome (0) = 3450 tokens
    agg = aggregate_token_usage(mock_db, user_id=user["id"], project_id=pid)
    assert agg["summary"]["total_tokens"] == 3450
