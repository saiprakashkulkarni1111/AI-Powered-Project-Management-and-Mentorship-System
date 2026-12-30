"""
Groq Provider Adapter.
Delegates directly to the existing battle-tested `services.groq_service` so all existing
TPM pacing, retries, embedded-code-fence JSON parsing, and unit-test monkeypatches remain intact.
"""

from __future__ import annotations

import time
from typing import Any, Callable, Optional

from services import groq_service
from services.llm_types import (
    LLMAuthError,
    LLMProviderError,
    LLMRateLimitError,
    LLMResponse,
    LLMTimeoutError,
    LLMToolResponse,
    LLMTruncatedError,
    LLMUnavailableError,
)


def is_configured() -> bool:
    return bool(groq_service.get_groq_api_key())


def get_model_name(override: Optional[str] = None) -> str:
    return str(override or groq_service.get_groq_model_name()).strip()


def _translate_error(exc: Exception) -> LLMProviderError:
    if isinstance(exc, LLMProviderError):
        return exc
    if isinstance(exc, groq_service.GroqTruncatedError):
        return LLMTruncatedError(
            exc.message,
            provider="groq",
            usage=exc.usage,
            model_used=exc.model_used,
            finish_reason=exc.finish_reason,
        )
    if isinstance(exc, groq_service.GroqAuthError):
        return LLMAuthError(exc.message, provider="groq")
    if isinstance(exc, groq_service.GroqRateLimitError):
        return LLMRateLimitError(exc.message, provider="groq")
    if isinstance(exc, groq_service.GroqTimeoutError):
        return LLMTimeoutError(exc.message, provider="groq")
    if isinstance(exc, groq_service.GroqUnavailableError):
        return LLMUnavailableError(exc.message, provider="groq")
    if isinstance(exc, groq_service.GroqToolCallingUnsupportedError):
        return LLMProviderError(exc.message, provider="groq", status_code=422, retryable=False)
    if isinstance(exc, groq_service.GroqPayloadTooLargeError):
        return LLMProviderError(exc.message, provider="groq", status_code=413, retryable=True)
    if isinstance(exc, groq_service.GroqServiceError):
        return LLMProviderError(
            exc.message,
            provider="groq",
            status_code=exc.status_code,
            retryable=exc.retryable,
        )
    return LLMProviderError(f"Groq provider error: {exc}", provider="groq", status_code=502, retryable=True)


def _tag_usage_provider(usage: Optional[dict[str, Any]], model_name: str, latency_ms: int) -> dict[str, Any]:
    out = dict(usage or {})
    out["provider"] = "groq"
    out.setdefault("reasoning_tokens", 0)
    out.setdefault("retry_count", 0)
    out.setdefault("fallback_used", False)
    if (int(out.get("total_tokens") or 0) > 0 or int(out.get("prompt_tokens") or 0) > 0) and not int(out.get("calls") or 0):
        out["calls"] = 1
        out["llm_call_count"] = 1
        out["usage_available"] = True
    out["latency_ms"] = latency_ms
    by_provider = dict(out.get("by_provider") or {})
    by_provider["groq"] = {
        "prompt_tokens": int(out.get("prompt_tokens") or 0),
        "completion_tokens": int(out.get("completion_tokens") or 0),
        "reasoning_tokens": int(out.get("reasoning_tokens") or 0),
        "total_tokens": int(out.get("total_tokens") or 0),
        "calls": int(out.get("calls") or 0),
        "usage_available": bool(out.get("usage_available", False)),
    }
    out["by_provider"] = by_provider
    # Annotate breakdown entries
    breakdown = []
    for item in out.get("call_breakdown") or []:
        if isinstance(item, dict):
            entry = dict(item)
            entry.setdefault("provider", "groq")
            entry.setdefault("model", model_name)
            entry.setdefault("latency_ms", latency_ms)
            breakdown.append(entry)
    out["call_breakdown"] = breakdown
    return out


def generate_structured(
    *,
    system_instruction: str,
    user_content: str,
    model_name: Optional[str] = None,
    messages: Optional[list[dict[str, str]]] = None,
    temperature: float = 0.2,
    max_completion_tokens: Optional[int] = None,
    reasoning_effort: Optional[str] = None,
    notify_active_tracker: bool = True,
) -> LLMResponse:
    t0 = time.perf_counter()
    try:
        raw_text, usage, used_model = groq_service.generate_structured_completion_with_usage(
            system_instruction=system_instruction,
            user_content=user_content,
            model_name=model_name or get_model_name(),
            messages=messages,
            temperature=temperature,
            max_completion_tokens=max_completion_tokens,
            reasoning_effort=reasoning_effort,
            notify_active_tracker=notify_active_tracker,
        )
    except Exception as exc:
        err = _translate_error(exc)
        if err.usage:
            err.usage = _tag_usage_provider(err.usage, err.model_used or get_model_name(model_name), int((time.perf_counter() - t0) * 1000))
        raise err from exc

    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    tagged = _tag_usage_provider(usage, used_model, latency_ms)
    return LLMResponse(
        text=raw_text,
        model=used_model,
        provider="groq",
        usage=tagged,
        finish_reason="stop",
        latency_ms=latency_ms,
    )


def generate_tool_completion(
    *,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    tool_choice: str = "auto",
    model_name: Optional[str] = None,
    temperature: float = 0.2,
    max_tokens: Optional[int] = None,
    reasoning_effort: Optional[str] = None,
    payload_reducer: Optional[Callable] = None,
    notify_active_tracker: bool = True,
) -> LLMToolResponse:
    t0 = time.perf_counter()
    try:
        assistant_msg, usage, used_model = groq_service.generate_tool_completion_with_usage(
            messages=messages,
            tools=tools,
            tool_choice=tool_choice,
            model_name=model_name or get_model_name(),
            temperature=temperature,
            max_tokens=max_tokens,
            reasoning_effort=reasoning_effort,
            payload_reducer=payload_reducer,
            notify_active_tracker=notify_active_tracker,
        )
    except Exception as exc:
        err = _translate_error(exc)
        raise err from exc

    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    tagged = _tag_usage_provider(usage, used_model, latency_ms)
    return LLMToolResponse(
        message=assistant_msg,
        model=used_model,
        provider="groq",
        usage=tagged,
        finish_reason="tool_calls" if (assistant_msg or {}).get("tool_calls") else "stop",
        latency_ms=latency_ms,
    )
