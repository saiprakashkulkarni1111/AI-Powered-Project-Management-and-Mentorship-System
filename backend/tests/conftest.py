"""
Shared pytest configuration for offline AETHERIS backend regression tests.

Isolates tests from live Gemini API calls (since backend/.env has GEMINI_API_KEY + LLM_PROVIDER=hybrid)
and resets the Dual-LLM circuit breaker before every test.
Tests that explicitly verify hybrid/Gemini routing override `LLM_PROVIDER` and `GEMINI_API_KEY` via monkeypatch.
"""

import os
import sys
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)


@pytest.fixture(autouse=True)
def _isolate_llm_provider_for_tests(monkeypatch):
    from services.llm_provider_router import get_circuit_breaker
    get_circuit_breaker().reset()
    # Keep existing offline Groq-mocked tests deterministic without touching production code
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("LLM_FALLBACK_ENABLED", "false")
    yield
    get_circuit_breaker().reset()
