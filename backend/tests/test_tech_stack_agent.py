"""Tests for Phase 4 Technology Stack Recommendation Agent, Registry, Persistence, and Orchestration."""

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

from agents.agent_registry import AgentRegistry  # noqa: E402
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
def tech_project(test_db):
    stu_a = "stu_ts_owner"
    stu_b = "stu_ts_other"
    pid = "proj_ts_01"

    test_db["users"].insert_many([
        {
            "id": stu_a,
            "student_id": stu_a,
            "name": "Maya Builder",
            "email": "maya@edu.test",
            "role": "student",
            "skills": ["Python", "React"],
            "academic_level": "Undergraduate",
        },
        {
            "id": stu_b,
            "student_id": stu_b,
            "name": "Other User",
            "email": "other@edu.test",
            "role": "student",
        },
    ])

    test_db["projects"].insert_one({
        "_id": ObjectId(),
        "project_id": pid,
        "id": pid,
        "student_id": stu_a,
        "project_title": "Automated Exam Grader",
        "domain": "EdTech / NLP",
        "problem_statement": "Build an automated rubric-based grading assistant.",
        "duration_weeks": 10,
        "student_skills": ["Python", "React"],
        "team_profiles": [
            {"id": stu_a, "name": "Maya Builder", "role": "Full Stack", "skills": ["Python", "React"]},
            {"id": "mem_2", "name": "Ravi ML", "role": "ML Engineer", "skills": ["PyTorch"]},
        ],
        "constraints": ["Zero budget cloud hosting"],
    })
    return {"stu_a": stu_a, "stu_b": stu_b, "pid": pid}


def _client_as(uid: str):
    client = flask_app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = uid
    return client


def test_agent_registry_reports_tech_stack_and_milestone_active_without_roadmap_placeholder():
    ts_meta = AgentRegistry.get_metadata("Tech Stack Recommendation Agent")
    assert ts_meta is not None
    assert ts_meta.is_available is True
    assert ts_meta.status_label == "active"
    assert AgentRegistry.get_executor("Tech Stack Recommendation Agent") is not None

    ms_meta = AgentRegistry.get_metadata("Milestone and Timeline Planning Agent")
    assert ms_meta is not None
    assert ms_meta.is_available is True
    assert ms_meta.status_label == "active"

    # Redundant Roadmap Agent placeholder removed
    assert AgentRegistry.get_metadata("Roadmap Agent") is None


def test_recommend_persist_and_ownership_isolation(test_db, tech_project, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key_valid_format")
    monkeypatch.setattr(Config, "DEMO_MODE", False, raising=False)

    pid = tech_project["pid"]
    owner = _client_as(tech_project["stu_a"])
    outsider = _client_as(tech_project["stu_b"])

    # Passive GET returns empty report and consumes 0 LLM tokens
    g_res = owner.get(f"/api/v1/tech-stack/projects/{pid}")
    assert g_res.status_code == 200
    assert test_db["ai_token_usage"].count_documents({"project_id": pid}) == 0

    # Outsider rejected (403)
    assert outsider.get(f"/api/v1/tech-stack/projects/{pid}").status_code == 403
    assert outsider.post(f"/api/v1/tech-stack/projects/{pid}/recommend").status_code == 403
    assert outsider.put(f"/api/v1/tech-stack/projects/{pid}/select", json={"selected_technologies": ["Go"]}).status_code == 403

    mock_stack_payload = json.dumps({
        "architecture_overview": "React UI with Flask API and PyTorch NLP inference backed by MongoDB Atlas.",
        "categories": [
            {
                "category": "Frontend",
                "primary_choice": "React + Vite + Tailwind CSS",
                "technologies": ["React", "Tailwind CSS"],
                "reason": "Matches Maya's React skill and builds fast SPA.",
                "alternatives": ["Vue.js"],
                "trade_offs": "Requires client-side build step.",
                "skill_match_note": "Strong match with Maya's React background.",
            },
            {
                "category": "Backend",
                "primary_choice": "Python Flask",
                "technologies": ["Python", "Flask"],
                "reason": "Lightweight REST API pairing cleanly with Python NLP models.",
                "alternatives": ["FastAPI"],
                "trade_offs": "WSGI sync by default.",
                "skill_match_note": "Matches Python experience.",
            },
        ],
        "recommended_core_stack": ["React", "Python", "Flask", "PyTorch", "MongoDB"],
        "skill_gaps_and_learning": ["Docker deployment basics"],
        "resource_and_budget_fit": "Fits free tier Vercel + Render/MongoDB Atlas.",
    })
    fake_usage = {"prompt_tokens": 310, "completion_tokens": 190, "total_tokens": 500}

    with patch(
        "agents.tech_stack_agent.generate_structured_completion_with_usage",
        return_value=(mock_stack_payload, fake_usage, "openai/gpt-oss-120b"),
    ):
        rec_res = owner.post(
            f"/api/v1/tech-stack/projects/{pid}/recommend",
            json={"preferences": {"budget": "Free tier"}},
        )

    assert rec_res.status_code == 201
    rec_data = rec_res.get_json()["data"]
    assert rec_data["report"]["recommended_core_stack"] == ["React", "Python", "Flask", "PyTorch", "MongoDB"]
    assert test_db["tech_stack_reports"].count_documents({"project_id": pid}) == 1
    assert test_db["ai_token_usage"].count_documents({"project_id": pid, "agent": "tech_stack_agent"}) == 1

    # Save selection and verify downstream availability (project record + documentation summary)
    sel_res = owner.put(
        f"/api/v1/tech-stack/projects/{pid}/select",
        json={"selected_technologies": ["React", "Flask", "MongoDB", "PyTorch"], "assess_tech_risks": False},
    )
    assert sel_res.status_code == 200
    assert sel_res.get_json()["data"]["selected_technologies"] == ["React", "Flask", "MongoDB", "PyTorch"]

    saved_proj = test_db["projects"].find_one({"project_id": pid})
    assert saved_proj["selected_technologies"] == ["React", "Flask", "MongoDB", "PyTorch"]

    # Tech Stack -> Risk Assessment bounded trigger & Documentation context propagation
    with patch(
        "agents.risk_assessment_agent.RiskAssessmentAgent.assess_project_risks",
        return_value={
            "risks": [
                {
                    "title": "PyTorch GPU Hosting Risk",
                    "category": "Resource",
                    "description": "Free tier deployment may lack GPU for PyTorch inference.",
                    "likelihood": 3,
                    "impact": 4,
                    "mitigations": ["Quantize model or use ONNX CPU runtime."],
                }
            ],
            "engine": "groq",
            "usage": {"prompt_tokens": 140, "completion_tokens": 90, "total_tokens": 230},
        },
    ):
        risk_sel = owner.put(
            f"/api/v1/tech-stack/projects/{pid}/select",
            json={"selected_technologies": ["React", "Flask", "PyTorch"], "assess_tech_risks": True},
        )
    assert risk_sel.status_code == 200
    assert test_db["project_risks"].count_documents({"project_id": pid}) == 1

    from services.documentation_service import DocumentationService

    doc_ctx = DocumentationService(db=test_db).get_project_context_summary(pid, tech_project["stu_a"])
    assert doc_ctx["selected_technologies"] == ["React", "Flask", "PyTorch"]
