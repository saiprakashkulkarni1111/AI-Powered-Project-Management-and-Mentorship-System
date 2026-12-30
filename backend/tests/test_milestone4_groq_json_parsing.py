"""
Regression tests for Groq JSON parsing & resilient Skill Assessment generation:
- Valid JSON responses (including valid JSON containing embedded ```python code fences inside strings!)
- Outer Markdown-wrapped JSON (```json ... ```)
- Truncated JSON & finish_reason='length' detection
- Invalid response schemas & non-object JSON
- Missing required question fields
- Incorrect question counts
- Bounded retry success (with accurate merged token accounting) and retry exhaustion
- Automatic sub-batch split on truncation
- Multi-technology balanced generation without exposing answer keys
"""

import json
import os
import sys
from types import SimpleNamespace

import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import set_db_override  # noqa: E402
from services.groq_service import (  # noqa: E402
    GroqServiceError,
    _parse_json_object,
    generate_structured_completion_with_usage,
)
from services.mongodb_service import init_mongo_indexes, set_custom_mongo_db  # noqa: E402
from services.skill_assessment_service import (  # noqa: E402
    _generate_questions_for_bucket,
    create_assessment_session,
)


def _valid_questions(prefix: str, count: int, embed_fence: bool = False):
    items = []
    for i in range(count):
        q_text = (
            f"What is the output of:\n```python\nx = [{i}]\nprint(x)\n```?"
            if embed_fence and i == 0
            else f"{prefix} question number {i + 1}?"
        )
        items.append({
            "q": q_text,
            "o": [f"Opt A {i}", f"Opt B {i}", f"Opt C {i}", f"Opt D {i}"],
            "a": i % 4,
            "d": ["Beginner", "Intermediate", "Advanced"][i % 3],
            "explanation": f"Explanation for {prefix} {i + 1}.",
        })
    return items


def test_parse_json_preserves_valid_json_with_embedded_markdown_fences():
    payload = {"questions": _valid_questions("Python", 2, embed_fence=True)}
    raw = json.dumps(payload, indent=2)
    assert "```python" in raw
    parsed = _parse_json_object(raw)
    assert len(parsed["questions"]) == 2
    assert "```python" in parsed["questions"][0]["q"]


def test_parse_json_handles_outer_markdown_json_fence():
    payload = {"questions": _valid_questions("React", 2)}
    wrapped = "```json\n" + json.dumps(payload, indent=2) + "\n```"
    parsed = _parse_json_object(wrapped)
    assert len(parsed["questions"]) == 2


def test_parse_json_detects_truncated_and_non_object_payloads():
    with pytest.raises(GroqServiceError, match="truncated|incomplete"):
        _parse_json_object('{"questions": [{"q": "Unfinished')

    with pytest.raises(GroqServiceError, match="JSON object"):
        _parse_json_object('["not", "an", "object"]')

    with pytest.raises(GroqServiceError, match="malformed JSON"):
        _parse_json_object("completely invalid text without braces")


def test_generate_structured_completion_detects_finish_reason_length(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_len")
    monkeypatch.setattr("services.groq_service.Config.GROQ_API_KEY", "gsk_test_len")

    def _fake_client():
        def _create(**_kwargs):
            msg = SimpleNamespace(content='{"questions": [{"q": "cut off', tool_calls=None)
            choice = SimpleNamespace(message=msg, finish_reason="length")
            usage = SimpleNamespace(prompt_tokens=100, completion_tokens=500, total_tokens=600)
            return SimpleNamespace(choices=[choice], usage=usage, model="openai/gpt-oss-120b")

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_create)))

    monkeypatch.setattr("services.groq_service.get_groq_client", _fake_client)
    with pytest.raises(GroqServiceError, match="truncated"):
        generate_structured_completion_with_usage("sys", "user")


def test_missing_fields_wrong_schema_and_wrong_count_raise_clear_errors(monkeypatch):
    monkeypatch.setattr("services.skill_assessment_service.Config.SKILL_ASSESSMENT_GENERATION_RETRIES", 0)

    # Missing 'questions' list
    monkeypatch.setattr(
        "services.skill_assessment_service.generate_structured_completion_with_usage",
        lambda **_k: (json.dumps({"items": []}), {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20, "calls": 1}, "m"),
    )
    with pytest.raises(GroqServiceError, match="missing the required 'questions' list"):
        _generate_questions_for_bucket("Python", 3, _allow_split=False)

    # Missing required field 'a'
    bad_q = {"q": "What is a list?", "o": ["A", "B", "C", "D"]}
    monkeypatch.setattr(
        "services.skill_assessment_service.generate_structured_completion_with_usage",
        lambda **_k: (json.dumps({"questions": [bad_q, bad_q, bad_q]}), {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20, "calls": 1}, "m"),
    )
    with pytest.raises(GroqServiceError, match="missing required field"):
        _generate_questions_for_bucket("Python", 3, _allow_split=False)

    # Wrong question count (2 returned when 5 requested)
    monkeypatch.setattr(
        "services.skill_assessment_service.generate_structured_completion_with_usage",
        lambda **_k: (json.dumps({"questions": _valid_questions("Python", 2)}), {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20, "calls": 1}, "m"),
    )
    with pytest.raises(GroqServiceError, match="returned 2 question\\(s\\).*5 were requested"):
        _generate_questions_for_bucket("Python", 5, _allow_split=False)


def test_retry_success_merges_tokens_and_retry_exhaustion_reports_clear_error(monkeypatch):
    monkeypatch.setattr("services.skill_assessment_service.Config.SKILL_ASSESSMENT_GENERATION_RETRIES", 2)
    calls = {"n": 0}

    def _flaky(**_kwargs):
        calls["n"] += 1
        usage = {"prompt_tokens": 50, "completion_tokens": 60, "total_tokens": 110, "calls": 1}
        if calls["n"] == 1:
            return '{"questions": [{"q": "cut', usage, "openai/gpt-oss-120b"
        return json.dumps({"questions": _valid_questions("Python", 4, embed_fence=True)}), usage, "openai/gpt-oss-120b"

    monkeypatch.setattr("services.skill_assessment_service.generate_structured_completion_with_usage", _flaky)
    qs, usage, _model = _generate_questions_for_bucket("Python", 4, _allow_split=False)
    assert calls["n"] == 2
    assert len(qs) == 4
    assert usage["calls"] == 2
    assert usage["total_tokens"] == 220

    # Retry exhaustion
    always_bad = {"n": 0}

    def _bad(**_kwargs):
        always_bad["n"] += 1
        return json.dumps({"questions": _valid_questions("Python", 1)}), {"prompt_tokens": 20, "completion_tokens": 20, "total_tokens": 40, "calls": 1}, "m"

    monkeypatch.setattr("services.skill_assessment_service.generate_structured_completion_with_usage", _bad)
    with pytest.raises(GroqServiceError, match="returned 1 question\\(s\\).*4 were requested"):
        _generate_questions_for_bucket("Python", 4, _allow_split=False)
    assert always_bad["n"] == 3  # 1 initial + 2 retries


def test_multi_tech_generation_with_embedded_code_fences_and_no_answer_leak(monkeypatch):
    client = mongomock.MongoClient()
    db = client["test_groq_multi_tech"]
    set_custom_mongo_db(db)
    set_db_override(db)
    init_mongo_indexes(db)
    monkeypatch.setattr("services.skill_assessment_service.Config.SKILL_ASSESSMENT_GENERATION_RETRIES", 1)

    def _fake(**kwargs):
        prompt = kwargs["user_content"]
        for tech in ("Python", "React", "MongoDB"):
            if f"<TECHNOLOGY>{tech}</TECHNOLOGY>" in prompt:
                return (
                    json.dumps({"questions": _valid_questions(tech, 5, embed_fence=(tech == "Python"))}),
                    {"prompt_tokens": 80, "completion_tokens": 120, "total_tokens": 200, "calls": 1},
                    "openai/gpt-oss-120b",
                )
        raise AssertionError("Unexpected prompt")

    monkeypatch.setattr("services.skill_assessment_service.generate_structured_completion_with_usage", _fake)

    try:
        res = create_assessment_session(
            db,
            student_id="stu_test_multi",
            raw_technologies=["Python", "React", "MongoDB"],
            mode="onboarding",
        )
        assert res["total_questions"] == 15
        assert res["bucket_allocation"] == {"Python": 5, "React": 5, "MongoDB": 5}
        assert res["token_usage"]["calls"] == 3
        assert res["token_usage"]["total_tokens"] == 600
        for q in res["questions"]:
            assert "a" not in q
            assert "explanation" not in q
        tok_docs = list(db[Config.MONGODB_COLLECTION_AI_TOKEN_USAGE].find({"agent": "skill_assessment"}))
        assert len(tok_docs) == 1
        assert tok_docs[0]["total_tokens"] == 600
    finally:
        set_db_override(None)
        set_custom_mongo_db(None)
        client.close()
