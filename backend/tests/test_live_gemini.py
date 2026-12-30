"""LLM connectivity & dual-provider compatibility tests (Gemini + Groq + router)."""

import json
import os
import sys

import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from config import Config  # noqa: E402
from services import gemini_service, groq_service, llm_provider_router, llm_types  # noqa: E402
from services.providers import gemini_provider  # noqa: E402


def test_legacy_gemini_shim_delegates_to_groq(monkeypatch):
    """Offline check verifying legacy gemini_service wraps the Gemini provider and dual-provider router."""
    # Gemini compatibility exports resolve to the real Gemini provider implementation
    assert gemini_service.get_gemini_client is gemini_provider.get_gemini_client
    assert gemini_service.get_gemini_api_key is gemini_provider.get_gemini_api_key
    assert gemini_service.get_gemini_model_name is gemini_provider.get_gemini_model_name
    assert gemini_service.is_gemini_configured is gemini_provider.is_configured

    # Legacy Gemini compatibility functions remain available and distinct from Groq
    assert callable(gemini_service.generate_structured_completion)
    assert callable(gemini_service.generate_structured_completion_with_usage)
    assert gemini_service.get_gemini_client is not groq_service.get_groq_client
    assert gemini_service.generate_structured_completion is not groq_service.generate_structured_completion
    assert gemini_service.generate_structured_completion_with_usage is not groq_service.generate_structured_completion_with_usage

    # Legacy Gemini exception aliases resolve to provider-independent LLM types
    assert gemini_service.GeminiAuthError is llm_types.LLMAuthError
    assert gemini_service.GeminiRateLimitError is llm_types.LLMRateLimitError
    assert gemini_service.GeminiServiceError is llm_types.LLMProviderError
    assert gemini_service.GeminiTimeoutError is llm_types.LLMTimeoutError
    assert gemini_service.GeminiUnavailableError is llm_types.LLMUnavailableError

    # Gemini completion compatibility functions delegate through the centralized LLM router
    assert gemini_service.call_routed_structured_legacy is llm_provider_router.call_routed_structured_legacy
    captured = {}

    def _fake_routed(**kwargs):
        captured.update(kwargs)
        return '{"status": "ok"}', {"total_tokens": 0, "calls": 0}, "mock-model"

    monkeypatch.setattr(gemini_service, "call_routed_structured_legacy", _fake_routed)
    text = gemini_service.generate_structured_completion(
        system_instruction="sys",
        user_content="usr",
        model_name="gemini-test-model",
        temperature=0.1,
    )
    assert text == '{"status": "ok"}'
    assert captured["agent"] == "feasibility_agent"
    assert captured["system_instruction"] == "sys"
    assert captured["user_content"] == "usr"
    assert captured["model_name"] == "gemini-test-model"
    assert captured["temperature"] == 0.1

    raw_text, usage, model_used = gemini_service.generate_structured_completion_with_usage(
        system_instruction="sys2",
        user_content="usr2",
    )
    assert raw_text == '{"status": "ok"}'
    assert usage == {"total_tokens": 0, "calls": 0}
    assert model_used == "mock-model"
    assert captured["agent"] == "feasibility_agent"

    # Groq service remains independently available with a non-empty configured model
    assert callable(groq_service.get_groq_client)
    assert callable(groq_service.generate_structured_completion)
    assert issubclass(groq_service.GroqAuthError, groq_service.GroqServiceError)
    assert isinstance(Config.GROQ_MODEL, str) and len(Config.GROQ_MODEL.strip()) > 0


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_GROQ_TESTS") != "1" or not (os.getenv("GROQ_API_KEY") or getattr(Config, "GROQ_API_KEY", None)),
    reason="Opt-in live Groq connectivity test. Set RUN_LIVE_GROQ_TESTS=1 and GROQ_API_KEY to execute.",
)
def test_live_groq_json_connectivity():
    """Opt-in live Groq completion check verifying JSON response capability."""
    raw = groq_service.generate_structured_completion(
        system_instruction="Respond strictly in JSON with key status='ok'.",
        user_content='Return JSON: {"status": "ok"}',
    )
    parsed = json.loads(raw)
    assert parsed.get("status") == "ok"


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_GEMINI_TESTS") != "1" or not (os.getenv("GEMINI_API_KEY") or getattr(Config, "GEMINI_API_KEY", None)),
    reason="Opt-in legacy Gemini connectivity test. Set RUN_LIVE_GEMINI_TESTS=1 and GEMINI_API_KEY to execute.",
)
def test_live_gemini_json_connectivity_optional():
    """Opt-in live Gemini check kept strictly conditional for teammate legacy verification."""
    from google import genai

    api_key = os.getenv("GEMINI_API_KEY") or getattr(Config, "GEMINI_API_KEY", None)
    target_model = os.getenv("GEMINI_MODEL") or getattr(Config, "GEMINI_MODEL", "gemini-2.5-flash")
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=target_model,
        contents='Say hello and respond strictly in JSON: {"status": "ok"}',
    )
    assert "ok" in (response.text or "").lower()
