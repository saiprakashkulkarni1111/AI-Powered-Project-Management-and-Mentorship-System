"""
Comprehensive regression tests for the Dual-LLM Provider Router (Google Gemini + Groq):
- Groq-only mode
- Gemini-only mode
- Hybrid agent-wise routing policy (no dual-call on success!)
- Groq failure (rate limit/truncation) -> automatic Gemini fallback
- Gemini failure (timeout/truncation/malformed schema) -> automatic Groq fallback
- Both providers failing -> meaningful combined error
- Missing GEMINI_API_KEY -> graceful Groq-only operation
- Circuit breaker skips repeatedly failing provider
- Tool-calling fallback across providers without repeating executed tools
- Unified per-turn token aggregation across providers (prompt, completion, reasoning, retries, fallback)
- Existing project workflow compatibility
"""

import json
import os
import sys

import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from config import Config  # noqa: E402
from db.mongo import set_db_override  # noqa: E402
from services import llm_provider_router as router  # noqa: E402
from services.llm_types import (  # noqa: E402
    LLMRateLimitError,
    LLMResponse,
    LLMTimeoutError,
    LLMToolResponse,
    LLMTruncatedError,
    LLMUnavailableError,
)
from services.mongodb_service import init_mongo_indexes, set_custom_mongo_db  # noqa: E402
from services.providers import gemini_provider, groq_provider  # noqa: E402
from services.token_usage_service import track_agent_tokens  # noqa: E402


def _usage(provider: str, model: str, p: int, c: int, r: int = 0):
    tot = p + c + r if provider == "gemini" else p + c
    return {
        "prompt_tokens": p,
        "completion_tokens": c,
        "reasoning_tokens": r,
        "total_tokens": tot,
        "calls": 1,
        "llm_call_count": 1,
        "retry_count": 0,
        "fallback_used": False,
        "provider": provider,
        "usage_available": True,
        "usage_unavailable_calls": 0,
        "call_breakdown": [{"call_index": 1, "provider": provider, "model": model, "prompt_tokens": p, "completion_tokens": c, "reasoning_tokens": r, "total_tokens": tot, "usage_available": True}],
        "by_model": {model: {"prompt_tokens": p, "completion_tokens": c, "total_tokens": tot, "calls": 1, "usage_available": True}},
        "by_provider": {provider: {"prompt_tokens": p, "completion_tokens": c, "reasoning_tokens": r, "total_tokens": tot, "calls": 1, "usage_available": True}},
    }


def _enable_both(monkeypatch, mode="hybrid", fallback="true"):
    monkeypatch.setenv("LLM_PROVIDER", mode)
    monkeypatch.setenv("LLM_FALLBACK_ENABLED", fallback)
    monkeypatch.setattr(groq_provider, "is_configured", lambda: True)
    monkeypatch.setattr(gemini_provider, "is_configured", lambda: True)
    router.get_circuit_breaker().reset()


def test_agent_routing_policy_hybrid_assignment(monkeypatch):
    _enable_both(monkeypatch, mode="hybrid", fallback="true")
    # Gemini primary, Groq fallback
    for agent in (
        "skill_assessment",
        "feasibility_agent",
        "scope_agent",
        "tech_stack_agent",
        "milestone_planning_agent",
        "risk_assessment_agent",
        "documentation_agent",
        "report_generator",
    ):
        assert router.get_agent_provider_chain(agent) == ["gemini", "groq"]

    # Groq primary, Gemini fallback
    for agent in (
        "conversational_mentor",
        "progress_tracking_agent",
        "orchestrator_agent",
        "scope_guardrail",
    ):
        assert router.get_agent_provider_chain(agent) == ["groq", "gemini"]


def test_groq_only_and_gemini_only_modes(monkeypatch):
    _enable_both(monkeypatch, mode="groq", fallback="true")
    assert router.get_agent_provider_chain("feasibility_agent") == ["groq"]
    assert router.get_agent_provider_chain("conversational_mentor") == ["groq"]

    _enable_both(monkeypatch, mode="gemini", fallback="true")
    assert router.get_agent_provider_chain("feasibility_agent") == ["gemini"]
    assert router.get_agent_provider_chain("conversational_mentor") == ["gemini"]


def test_hybrid_does_not_call_both_providers_on_success(monkeypatch):
    _enable_both(monkeypatch, mode="hybrid", fallback="true")
    called = []

    def _gem(**_k):
        called.append("gemini")
        return LLMResponse(text='{"ok": true}', model="gemini-3.1-flash-lite", provider="gemini", usage=_usage("gemini", "gemini-3.1-flash-lite", 50, 20))

    def _groq(**_k):
        called.append("groq")
        return LLMResponse(text='{"ok": true}', model="openai/gpt-oss-120b", provider="groq", usage=_usage("groq", "openai/gpt-oss-120b", 60, 25))

    monkeypatch.setattr(gemini_provider, "generate_structured", _gem)
    monkeypatch.setattr(groq_provider, "generate_structured", _groq)

    res = router.route_structured_completion(agent="feasibility_agent", system_instruction="s", user_content="u")
    assert res.provider == "gemini"
    assert res.fallback_used is False
    assert called == ["gemini"]  # Groq MUST NOT be called when Gemini succeeds!


def test_gemini_truncation_falls_back_to_groq_and_merges_usage(monkeypatch):
    _enable_both(monkeypatch, mode="hybrid", fallback="true")

    def _gem_trunc(**_k):
        raise LLMTruncatedError("Gemini truncated", provider="gemini", usage=_usage("gemini", "gemini-3.1-flash-lite", 100, 500, 50))

    def _groq_ok(**_k):
        return LLMResponse(text='{"ok": true}', model="openai/gpt-oss-120b", provider="groq", usage=_usage("groq", "openai/gpt-oss-120b", 120, 80, 10))

    monkeypatch.setattr(gemini_provider, "generate_structured", _gem_trunc)
    monkeypatch.setattr(groq_provider, "generate_structured", _groq_ok)

    res = router.route_structured_completion(agent="tech_stack_agent", system_instruction="s", user_content="u")
    assert res.provider == "groq"
    assert res.fallback_used is True
    assert res.fallback_from == "gemini"
    assert res.retry_count == 1
    assert res.usage["calls"] == 2
    assert res.usage["total_tokens"] == 850  # 650 (gemini incl thoughts) + 200 (groq)
    assert res.usage["reasoning_tokens"] == 60
    assert set(res.usage["by_provider"].keys()) == {"gemini", "groq"}


def test_groq_rate_limit_falls_back_to_gemini(monkeypatch):
    _enable_both(monkeypatch, mode="hybrid", fallback="true")

    def _groq_429(**_k):
        raise LLMRateLimitError("Groq 429", provider="groq")

    def _gem_ok(**_k):
        return LLMResponse(text='{"classification": "in_scope"}', model="gemini-3.1-flash-lite", provider="gemini", usage=_usage("gemini", "gemini-3.1-flash-lite", 40, 15))

    monkeypatch.setattr(groq_provider, "generate_structured", _groq_429)
    monkeypatch.setattr(gemini_provider, "generate_structured", _gem_ok)

    res = router.route_structured_completion(agent="scope_guardrail", system_instruction="s", user_content="u")
    assert res.provider == "gemini"
    assert res.fallback_used is True
    assert res.fallback_from == "groq"


def test_schema_validation_failure_triggers_fallback(monkeypatch):
    _enable_both(monkeypatch, mode="hybrid", fallback="true")

    def _gem_bad_schema(**_k):
        return LLMResponse(text='{"wrong_key": 123}', model="gemini-3.1-flash-lite", provider="gemini", usage=_usage("gemini", "gemini-3.1-flash-lite", 30, 10))

    def _groq_good(**_k):
        return LLMResponse(text='{"required_key": "ok"}', model="openai/gpt-oss-120b", provider="groq", usage=_usage("groq", "openai/gpt-oss-120b", 35, 12))

    monkeypatch.setattr(gemini_provider, "generate_structured", _gem_bad_schema)
    monkeypatch.setattr(groq_provider, "generate_structured", _groq_good)

    def _validator(raw):
        data = json.loads(raw)
        if "required_key" not in data:
            raise ValueError("missing required_key")

    res = router.route_structured_completion(
        agent="skill_assessment",
        system_instruction="s",
        user_content="u",
        validator=_validator,
    )
    assert res.provider == "groq"
    assert res.fallback_used is True
    assert res.usage["calls"] == 2


def test_both_providers_failing_raises_clear_combined_error(monkeypatch):
    _enable_both(monkeypatch, mode="hybrid", fallback="true")
    monkeypatch.setattr(gemini_provider, "generate_structured", lambda **_k: (_ for _ in ()).throw(LLMTimeoutError("gem timeout", provider="gemini")))
    monkeypatch.setattr(groq_provider, "generate_structured", lambda **_k: (_ for _ in ()).throw(LLMUnavailableError("groq down", provider="groq")))

    with pytest.raises(LLMUnavailableError, match="gem timeout.*groq down"):
        router.route_structured_completion(agent="risk_assessment_agent", system_instruction="s", user_content="u")


def test_missing_gemini_key_gracefully_uses_groq(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "hybrid")
    monkeypatch.setenv("LLM_FALLBACK_ENABLED", "true")
    monkeypatch.setattr(gemini_provider, "is_configured", lambda: False)
    monkeypatch.setattr(groq_provider, "is_configured", lambda: True)
    monkeypatch.setattr(
        groq_provider,
        "generate_structured",
        lambda **_k: LLMResponse(text='{"ok": true}', model="openai/gpt-oss-120b", provider="groq", usage=_usage("groq", "openai/gpt-oss-120b", 20, 10)),
    )

    assert router.get_agent_provider_chain("feasibility_agent") == ["groq"]
    res = router.route_structured_completion(agent="feasibility_agent", system_instruction="s", user_content="u")
    assert res.provider == "groq"


def test_circuit_breaker_skips_unhealthy_provider(monkeypatch):
    _enable_both(monkeypatch, mode="hybrid", fallback="true")
    cb = router.get_circuit_breaker()
    cb.failure_threshold = 2
    cb.record_failure("gemini")
    cb.record_failure("gemini")
    assert cb.is_open("gemini") is True
    # Chain automatically prioritizes healthy groq ahead of open-circuit gemini!
    assert router.get_agent_provider_chain("feasibility_agent")[0] == "groq"


def test_tool_calling_fallback_from_groq_to_gemini_and_db_token_persistence(monkeypatch):
    _enable_both(monkeypatch, mode="hybrid", fallback="true")
    client = mongomock.MongoClient()
    db = client["test_dual_tool_tok"]
    set_custom_mongo_db(db)
    set_db_override(db)
    init_mongo_indexes(db)

    def _groq_fail(**_k):
        raise LLMTimeoutError("Groq timeout", provider="groq")

    def _gem_tool(**_k):
        return LLMToolResponse(
            message={
                "role": "assistant",
                "content": "",
                "tool_calls": [{"id": "gem_1", "type": "function", "function": {"name": "get_tasks", "arguments": "{}"}}],
            },
            model="gemini-3.1-flash-lite",
            provider="gemini",
            usage=_usage("gemini", "gemini-3.1-flash-lite", 90, 25, 10),
        )

    monkeypatch.setattr(groq_provider, "generate_tool_completion", _groq_fail)
    monkeypatch.setattr(gemini_provider, "generate_tool_completion", _gem_tool)

    try:
        with track_agent_tokens(db, agent="conversational_mentor", operation="mentor_turn", user_id="u1", project_id="p1", metadata={"turn_id": "t_dual"}) as tr:
            resp = router.route_tool_completion(agent="conversational_mentor", messages=[{"role": "user", "content": "tasks"}], tools=[])
            tr.add_call(resp.usage, model_name=resp.model)

        assert resp.provider == "gemini"
        assert resp.fallback_used is True
        assert resp.tool_calls[0]["function"]["name"] == "get_tasks"
        doc = db[Config.MONGODB_COLLECTION_AI_TOKEN_USAGE].find_one({"turn_id": "t_dual"})
        assert doc is not None
        assert doc["provider"] == "gemini"
        assert doc["fallback_used"] is True
        assert doc["reasoning_tokens"] == 10
        assert doc["total_tokens"] == 125
    finally:
        set_db_override(None)
        set_custom_mongo_db(None)
        client.close()
