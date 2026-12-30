"""
Normalized Provider-Independent LLM Types, Errors, and Circuit Breaker.
Shared across Groq, Gemini, and the centralized LLMProviderRouter.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import threading
import time
from typing import Any, Optional


def _default_usage() -> dict[str, Any]:
    return {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "reasoning_tokens": 0,
        "total_tokens": 0,
        "calls": 0,
        "llm_call_count": 0,
        "retry_count": 0,
        "fallback_used": False,
        "usage_available": False,
        "usage_unavailable_calls": 0,
        "call_breakdown": [],
        "by_model": {},
        "by_provider": {},
    }


@dataclass
class LLMResponse:
    text: str
    model: str
    provider: str
    usage: dict[str, Any] = field(default_factory=_default_usage)
    finish_reason: Optional[str] = None
    latency_ms: int = 0
    fallback_used: bool = False
    fallback_from: Optional[str] = None
    retry_count: int = 0


@dataclass
class LLMToolResponse:
    message: dict[str, Any]
    model: str
    provider: str
    usage: dict[str, Any] = field(default_factory=_default_usage)
    finish_reason: Optional[str] = None
    latency_ms: int = 0
    fallback_used: bool = False
    fallback_from: Optional[str] = None
    retry_count: int = 0

    @property
    def tool_calls(self) -> list[dict[str, Any]]:
        return list((self.message or {}).get("tool_calls") or [])


class LLMProviderError(Exception):
    """Base provider-independent LLM exception."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        status_code: int = 502,
        retryable: bool = True,
        usage: Optional[dict[str, Any]] = None,
        model_used: Optional[str] = None,
        finish_reason: Optional[str] = None,
    ):
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.status_code = status_code
        self.retryable = retryable
        self.usage = usage or _default_usage()
        self.model_used = model_used
        self.finish_reason = finish_reason


class LLMTruncatedError(LLMProviderError):
    """Raised when a provider stops due to max output token limit (`length` / `MAX_TOKENS`)."""

    def __init__(self, message: str, **kwargs):
        kwargs.setdefault("status_code", 502)
        kwargs.setdefault("retryable", True)
        super().__init__(message, **kwargs)


class LLMAuthError(LLMProviderError):
    def __init__(self, message: str, **kwargs):
        kwargs.setdefault("status_code", 401)
        kwargs.setdefault("retryable", False)
        super().__init__(message, **kwargs)


class LLMRateLimitError(LLMProviderError):
    def __init__(self, message: str, **kwargs):
        kwargs.setdefault("status_code", 429)
        kwargs.setdefault("retryable", True)
        super().__init__(message, **kwargs)


class LLMTimeoutError(LLMProviderError):
    def __init__(self, message: str, **kwargs):
        kwargs.setdefault("status_code", 504)
        kwargs.setdefault("retryable", True)
        super().__init__(message, **kwargs)


class LLMUnavailableError(LLMProviderError):
    def __init__(self, message: str, **kwargs):
        kwargs.setdefault("status_code", 503)
        kwargs.setdefault("retryable", True)
        super().__init__(message, **kwargs)


class ProviderCircuitBreaker:
    """Thread-safe per-provider circuit breaker preventing repeated calls to an unhealthy provider."""

    def __init__(self, failure_threshold: int = 3, cooldown_seconds: float = 60.0):
        self.failure_threshold = max(1, int(failure_threshold))
        self.cooldown_seconds = max(1.0, float(cooldown_seconds))
        self._lock = threading.Lock()
        self._state: dict[str, dict[str, Any]] = {}

    def _entry(self, provider: str) -> dict[str, Any]:
        return self._state.setdefault(provider, {"failures": 0, "opened_at": None})

    def is_open(self, provider: str) -> bool:
        with self._lock:
            entry = self._entry(provider)
            opened_at = entry["opened_at"]
            if opened_at is None:
                return False
            if (time.monotonic() - opened_at) >= self.cooldown_seconds:
                # Half-open: allow probe call
                entry["opened_at"] = None
                entry["failures"] = max(0, self.failure_threshold - 1)
                return False
            return True

    def record_success(self, provider: str) -> None:
        with self._lock:
            entry = self._entry(provider)
            entry["failures"] = 0
            entry["opened_at"] = None

    def record_failure(self, provider: str) -> None:
        with self._lock:
            entry = self._entry(provider)
            entry["failures"] += 1
            if entry["failures"] >= self.failure_threshold:
                entry["opened_at"] = time.monotonic()

    def reset(self, provider: Optional[str] = None) -> None:
        with self._lock:
            if provider is None:
                self._state.clear()
            else:
                self._state.pop(provider, None)
