"""LLM connectivity & compatibility shim tests (Groq primary + opt-in live Gemini check)."""

import json
import os
import sys

import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from config import Config  # noqa: E402
from services import gemini_service, groq_service  # noqa: E402


def test_legacy_gemini_shim_delegates_to_groq():
    """Offline check verifying backwards-compatibility shim maps cleanly to Groq without requiring Gemini config."""
    assert gemini_service.get_gemini_client is groq_service.get_groq_client
    assert gemini_service.GeminiAuthError is groq_service.GroqAuthError
    assert gemini_service.generate_structured_completion is groq_service.generate_structured_completion
    assert gemini_service.generate_structured_completion_with_usage is groq_service.generate_structured_completion_with_usage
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
