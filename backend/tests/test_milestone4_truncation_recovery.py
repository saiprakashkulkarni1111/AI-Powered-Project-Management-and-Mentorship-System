"""
Regression tests for Milestone 4 live Groq JSON truncation recovery across:
- Truthful GroqTruncatedError (carries usage/model/finish_reason without misleading batch text)
- TechStackRecommendationAgent bounded retry & completion token escalation (no double counting)
- RiskAssessmentAgent bounded retry even when RISK_MAX_COMPLETION_TOKENS=1400 is set in env
- SkillAssessmentService initial batch size <= 5 across all supported counts (1..5 + foundational)
- Adaptive splitting on truncation for batches < 6 (5 -> [2, 3] -> [1, 2] preserving successful sub-batches!)
- Duplicate prevention across split batches
- Bounded total call budget & retry exhaustion without returning incomplete assessments
- Accurate token usage aggregation across failed truncated attempts, retries, and split batches
"""

import json
import os
import re
import sys
from types import SimpleNamespace

import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from agents.risk_assessment_agent import RiskAssessmentAgent  # noqa: E402
from agents.tech_stack_agent import TechStackRecommendationAgent  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import set_db_override  # noqa: E402
from services.groq_service import (  # noqa: E402
    GroqTruncatedError,
    generate_structured_completion_with_usage,
)
from services.mongodb_service import init_mongo_indexes, set_custom_mongo_db  # noqa: E402
from services.skill_assessment_service import (  # noqa: E402
    _generate_questions_for_bucket,
    create_assessment_session,
)
from services.token_budget_manager import get_cumulative_tpm_tracker  # noqa: E402
from services.token_usage_service import track_agent_tokens  # noqa: E402


def _make_q(label: str, idx: int):
    return {
        "q": f"{label} adaptive unique question #{idx}?",
        "o": [f"A{idx}", f"B{idx}", f"C{idx}", f"D{idx}"],
        "a": idx % 4,
        "d": ["Beginner", "Intermediate", "Advanced"][idx % 3],
        "explanation": f"Explanation {idx}.",
    }


def test_truncated_error_is_truthful_and_preserves_usage_with_reasoning(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_trunc")
    monkeypatch.setattr("services.groq_service.Config.GROQ_API_KEY", "gsk_test_trunc")

    def _fake_client():
        def _create(**_kwargs):
            msg = SimpleNamespace(content='{"recommended_core_stack": ["Python", "Flas', tool_calls=None)
            details = SimpleNamespace(reasoning_tokens=180)
            usage = SimpleNamespace(
                prompt_tokens=650,
                completion_tokens=1400,
                total_tokens=2050,
                completion_tokens_details=details,
            )
            choice = SimpleNamespace(message=msg, finish_reason="length")
            return SimpleNamespace(choices=[choice], usage=usage, model="openai/gpt-oss-120b")

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_create)))

    monkeypatch.setattr("services.groq_service.get_groq_client", _fake_client)
    with pytest.raises(GroqTruncatedError) as exc_info:
        generate_structured_completion_with_usage("sys", "user", max_completion_tokens=1400)

    err = exc_info.value
    assert "fewer questions per batch" not in err.message.lower()
    assert "completion_tokens=1400" in err.message
    assert err.finish_reason == "length"
    assert err.usage["completion_tokens"] == 1400
    assert err.usage["total_tokens"] == 2050


def test_tech_stack_agent_recovers_from_truncation_without_double_counting(monkeypatch):
    get_cumulative_tpm_tracker().clear()
    client = mongomock.MongoClient()
    db = client["test_tech_trunc"]
    set_custom_mongo_db(db)
    set_db_override(db)
    init_mongo_indexes(db)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_ts")
    monkeypatch.setattr("services.groq_service.Config.GROQ_API_KEY", "gsk_test_ts")
    monkeypatch.setattr("services.groq_service.Config.DEMO_MODE", False)
    monkeypatch.setenv("TECH_STACK_MAX_COMPLETION_TOKENS", "1400")

    sent_limits = []
    valid_report = {
        "architecture_overview": "React SPA calling Flask REST API backed by MongoDB Atlas.",
        "recommended_core_stack": ["Python", "Flask", "React", "MongoDB Atlas"],
        "categories": [
            {
                "category": "Backend",
                "primary_choice": "Python Flask",
                "technologies": ["Python", "Flask"],
                "reason": "Simple REST API pairing well with Python beginners.",
                "alternatives": ["FastAPI"],
                "trade_offs": "WSGI sync by default.",
                "skill_match_note": "Matches Python Beginner profile.",
            }
        ],
        "skill_gaps_and_learning": ["React state management basics"],
        "resource_and_budget_fit": "Free tier sufficient.",
    }

    def _fake_client():
        def _create(**kwargs):
            sent_limits.append(kwargs.get("max_completion_tokens"))
            if len(sent_limits) == 1:
                msg = SimpleNamespace(content='{"executive_summary": "cut', tool_calls=None)
                choice = SimpleNamespace(message=msg, finish_reason="length")
                usage = SimpleNamespace(prompt_tokens=600, completion_tokens=1400, total_tokens=2000)
                return SimpleNamespace(choices=[choice], usage=usage, model="openai/gpt-oss-120b")
            msg = SimpleNamespace(content=json.dumps(valid_report), tool_calls=None)
            choice = SimpleNamespace(message=msg, finish_reason="stop")
            usage = SimpleNamespace(prompt_tokens=640, completion_tokens=500, total_tokens=1140)
            return SimpleNamespace(choices=[choice], usage=usage, model="openai/gpt-oss-120b")

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_create)))

    monkeypatch.setattr("services.groq_service.get_groq_client", _fake_client)
    try:
        with track_agent_tokens(db, agent="tech_stack", operation="recommend", user_id="u1", project_id="p1") as tracker:
            res = TechStackRecommendationAgent().recommend_stack({
                "project": {"project_title": "Attendance App", "problem_statement": "Track attendance.", "domain": "Web"},
                "student_skills": ["Python"],
            })
        assert len(sent_limits) == 2
        assert sent_limits[1] > sent_limits[0]
        assert res["usage"]["calls"] == 2
        assert res["usage"]["total_tokens"] == 3140
        assert tracker.usage["total_tokens"] == 3140
        docs = list(db[Config.MONGODB_COLLECTION_AI_TOKEN_USAGE].find({"agent": "tech_stack"}))
        assert len(docs) == 1
        assert docs[0]["total_tokens"] == 3140
    finally:
        set_db_override(None)
        set_custom_mongo_db(None)
        client.close()


def test_risk_agent_recovers_from_1400_env_override_truncation(monkeypatch):
    get_cumulative_tpm_tracker().clear()
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_risk")
    monkeypatch.setattr("services.groq_service.Config.GROQ_API_KEY", "gsk_test_risk")
    monkeypatch.setattr("services.groq_service.Config.DEMO_MODE", False)
    monkeypatch.setenv("RISK_MAX_COMPLETION_TOKENS", "1400")

    sent_limits = []

    def _fake_client():
        def _create(**kwargs):
            sent_limits.append(kwargs.get("max_completion_tokens"))
            if len(sent_limits) == 1:
                return SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content='{"risks": [{"title": "cut', tool_calls=None), finish_reason="length")],
                    usage=SimpleNamespace(prompt_tokens=700, completion_tokens=1400, total_tokens=2100),
                    model="openai/gpt-oss-120b",
                )
            good = {
                "risks": [
                    {
                        "title": "Tight deployment schedule",
                        "category": "Timeline",
                        "description": "Limited buffer before final demo.",
                        "likelihood": 4,
                        "impact": 4,
                        "mitigations": ["Freeze features one week early"],
                    }
                ]
            }
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(good), tool_calls=None), finish_reason="stop")],
                usage=SimpleNamespace(prompt_tokens=740, completion_tokens=250, total_tokens=990),
                model="openai/gpt-oss-120b",
            )

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_create)))

    monkeypatch.setattr("services.groq_service.get_groq_client", _fake_client)
    res = RiskAssessmentAgent().assess_project_risks(
        {"project": {"project_title": "Demo App", "problem_statement": "Build demo app."}},
        allow_heuristic_fallback=False,
    )
    assert sent_limits[0] == 1400
    assert sent_limits[1] >= 2200
    assert res["usage"]["calls"] == 2
    assert res["usage"]["total_tokens"] == 3090
    assert len(res["risks"]) == 1


def test_skill_batch_under_six_splits_adaptively_preserving_successful_subbatch_and_tokens(monkeypatch):
    monkeypatch.setattr("services.skill_assessment_service.Config.SKILL_ASSESSMENT_MAX_QUESTIONS_PER_CALL", 5)
    monkeypatch.setattr("services.skill_assessment_service.Config.SKILL_ASSESSMENT_GENERATION_RETRIES", 1)
    monkeypatch.setattr("services.skill_assessment_service.Config.SKILL_ASSESSMENT_MAX_TOTAL_CALLS", 12)

    seq = {"idx": 0}
    call_sizes = []
    truncated_three_once = {"done": False}

    def _fake(**kwargs):
        m = re.search(r"Generate exactly (\d+) unique multiple-choice questions", kwargs["user_content"])
        n = int(m.group(1))
        call_sizes.append(n)
        # Truncate initial 5-question batch -> splits into [2, 3]
        if n == 5:
            raise GroqTruncatedError(
                "truncated at 5",
                usage={"prompt_tokens": 300, "completion_tokens": 1400, "total_tokens": 1700, "calls": 1},
                model_used="openai/gpt-oss-120b",
            )
        # Preserve the successful 2-question batch; truncate the 3-question batch once -> splits into [1, 2]
        if n == 3 and not truncated_three_once["done"]:
            truncated_three_once["done"] = True
            raise GroqTruncatedError(
                "truncated at 3",
                usage={"prompt_tokens": 250, "completion_tokens": 1000, "total_tokens": 1250, "calls": 1},
                model_used="openai/gpt-oss-120b",
            )
        qs = []
        for _ in range(n):
            seq["idx"] += 1
            qs.append(_make_q("Python", seq["idx"]))
        return (
            json.dumps({"questions": qs}),
            {"prompt_tokens": 100, "completion_tokens": 120 * n, "total_tokens": 100 + 120 * n, "calls": 1},
            "openai/gpt-oss-120b",
        )

    monkeypatch.setattr("services.skill_assessment_service.generate_structured_completion_with_usage", _fake)
    qs, usage, _model = _generate_questions_for_bucket("Python", 5)

    assert len(qs) == 5
    assert len({q["q"] for q in qs}) == 5  # zero duplicates
    # Exact sequence: 5 (trunc) -> 2 (OK, preserved!) -> 3 (trunc) -> 1 (OK) -> 2 (OK)
    assert call_sizes == [5, 2, 3, 1, 2]
    assert usage["calls"] == 5
    # 1700 + 340 + 1250 + 220 + 340 = 3850 tokens (failed truncated calls included, zero double counting!)
    assert usage["total_tokens"] == 3850


def test_skill_batch_retry_exhaustion_is_bounded(monkeypatch):
    monkeypatch.setattr("services.skill_assessment_service.Config.SKILL_ASSESSMENT_MAX_TOTAL_CALLS", 6)
    monkeypatch.setattr("services.skill_assessment_service.Config.SKILL_ASSESSMENT_GENERATION_RETRIES", 2)
    calls = {"n": 0}

    def _always_trunc(**_kwargs):
        calls["n"] += 1
        raise GroqTruncatedError(
            "always truncated",
            usage={"prompt_tokens": 100, "completion_tokens": 1400, "total_tokens": 1500, "calls": 1},
            model_used="openai/gpt-oss-120b",
        )

    monkeypatch.setattr("services.skill_assessment_service.generate_structured_completion_with_usage", _always_trunc)
    with pytest.raises(Exception):
        _generate_questions_for_bucket("Python", 3)
    assert calls["n"] <= 6


@pytest.mark.parametrize(
    "techs,no_prior,expected_total",
    [
        (["Python"], False, 10),
        (["Python", "React"], False, 12),
        (["Python", "React", "MongoDB"], False, 15),
        (["Python", "React", "MongoDB", "Flask"], False, 20),
        (["Python", "React", "MongoDB", "Flask", "Docker"], False, 25),
        ([], True, 10),
    ],
)
def test_all_supported_tech_counts_batch_at_max_five_questions(monkeypatch, techs, no_prior, expected_total):
    client = mongomock.MongoClient()
    db = client[f"test_counts_{expected_total}_{no_prior}"]
    set_custom_mongo_db(db)
    set_db_override(db)
    init_mongo_indexes(db)
    monkeypatch.setattr("services.skill_assessment_service.Config.SKILL_ASSESSMENT_MAX_QUESTIONS_PER_CALL", 5)

    requested_sizes = []
    counter = {"i": 0}

    def _fake(**kwargs):
        m = re.search(r"Generate exactly (\d+) unique multiple-choice questions", kwargs["user_content"])
        n = int(m.group(1))
        requested_sizes.append(n)
        qs = []
        for _ in range(n):
            counter["i"] += 1
            qs.append(_make_q("Tech", counter["i"]))
        return (
            json.dumps({"questions": qs}),
            {"prompt_tokens": 100, "completion_tokens": 100 * n, "total_tokens": 100 + 100 * n, "calls": 1},
            "openai/gpt-oss-120b",
        )

    monkeypatch.setattr("services.skill_assessment_service.generate_structured_completion_with_usage", _fake)
    try:
        res = create_assessment_session(
            db,
            student_id="stu_batch_test",
            raw_technologies=techs,
            no_prior_knowledge=no_prior,
            mode="onboarding",
        )
        assert res["total_questions"] == expected_total
        assert len(res["questions"]) == expected_total
        assert all(sz <= 5 for sz in requested_sizes), f"Batch exceeded 5 questions: {requested_sizes}"
        assert all("a" not in q and "explanation" not in q for q in res["questions"])
    finally:
        set_db_override(None)
        set_custom_mongo_db(None)
        client.close()
