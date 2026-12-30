"""
Centralized Dual-LLM Provider Router (Google Gemini + Groq).

Supports:
- `LLM_PROVIDER=hybrid` (default): agent-wise routing policy with automatic fallback.
- `LLM_PROVIDER=groq`: strict Groq-only execution.
- `LLM_PROVIDER=gemini`: strict Gemini-only execution.
- `LLM_FALLBACK_ENABLED=true|false`: bounded automatic failover between providers.
- Per-agent override via env: `LLM_AGENT_PROVIDER_<AGENT_KEY>=gemini|groq`.
- Thread-safe circuit breaker per provider.
- Never calls both providers on a successful request.
- Never repeats already-executed tools or duplicates database writes during fallback.
- Tracks exact token usage across retries and fallback calls with zero double counting.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any, Callable, Optional

from config import Config
from services.llm_types import (
    LLMAuthError,
    LLMProviderError,
    LLMRateLimitError,
    LLMResponse,
    LLMTimeoutError,
    LLMToolResponse,
    LLMTruncatedError,
    LLMUnavailableError,
    ProviderCircuitBreaker,
)
from services.providers import gemini_provider, groq_provider
from services.token_usage_service import empty_usage, merge_usage

logger = logging.getLogger("Aetheris.LLMRouter")

# Configurable initial agent-wise routing policy:
# (primary_provider, fallback_provider)
AGENT_ROUTING_POLICY: dict[str, tuple[str, str]] = {
    # Gemini primary, Groq fallback
    "skill_assessment": ("gemini", "groq"),
    "feasibility_agent": ("gemini", "groq"),
    "scope_agent": ("gemini", "groq"),
    "tech_stack_agent": ("gemini", "groq"),
    "milestone_planning_agent": ("gemini", "groq"),
    "risk_assessment_agent": ("gemini", "groq"),
    "documentation_agent": ("gemini", "groq"),
    "report_generator": ("gemini", "groq"),
    "automated_mentor_summaries": ("gemini", "groq"),
    # Groq primary, Gemini fallback
    "conversational_mentor": ("groq", "gemini"),
    "progress_tracking_agent": ("groq", "gemini"),
    "orchestrator_agent": ("groq", "gemini"),
    "scope_guardrail": ("groq", "gemini"),
}

_PROVIDER_MODULES = {
    "groq": groq_provider,
    "gemini": gemini_provider,
}

_circuit_breaker = ProviderCircuitBreaker(
    failure_threshold=int(getattr(Config, "LLM_CIRCUIT_BREAKER_THRESHOLD", 3)),
    cooldown_seconds=float(getattr(Config, "LLM_CIRCUIT_BREAKER_COOLDOWN_SECONDS", 60.0)),
)


def get_circuit_breaker() -> ProviderCircuitBreaker:
    return _circuit_breaker


def get_llm_mode() -> str:
    raw = os.getenv("LLM_PROVIDER")
    if raw is None or not str(raw).strip():
        raw = getattr(Config, "LLM_PROVIDER", "hybrid")
    mode = str(raw or "hybrid").strip().lower()
    return mode if mode in ("hybrid", "groq", "gemini") else "hybrid"


def is_fallback_enabled() -> bool:
    raw = os.getenv("LLM_FALLBACK_ENABLED")
    if raw is None or not str(raw).strip():
        return bool(getattr(Config, "LLM_FALLBACK_ENABLED", True))
    return str(raw).strip().lower() in ("true", "1", "yes")


def get_agent_provider_chain(agent_name: str, *, include_unconfigured: bool = False) -> list[str]:
    """Resolve ordered provider execution chain for `agent_name`."""
    mode = get_llm_mode()
    if mode == "groq":
        chain = ["groq"]
    elif mode == "gemini":
        chain = ["gemini"]
    else:
        key = str(agent_name or "").strip().lower()
        primary, secondary = AGENT_ROUTING_POLICY.get(key, ("groq", "gemini"))
        override = os.getenv(f"LLM_AGENT_PROVIDER_{key.upper()}", "").strip().lower()
        if override in ("groq", "gemini"):
            primary = override
            secondary = "gemini" if primary == "groq" else "groq"
        chain = [primary]
        if is_fallback_enabled() and secondary != primary:
            chain.append(secondary)

    if include_unconfigured:
        return chain

    configured = [p for p in chain if _PROVIDER_MODULES[p].is_configured()]
    if not configured:
        # Return original chain so the first call raises a clear missing-API-key message
        return chain

    # Prefer healthy circuits first, keeping open-circuit provider as last-resort backup
    healthy = [p for p in configured if not _circuit_breaker.is_open(p)]
    opened = [p for p in configured if _circuit_breaker.is_open(p)]
    return healthy + opened


def route_structured_completion(
    *,
    agent: str,
    system_instruction: str,
    user_content: str,
    messages: Optional[list[dict[str, str]]] = None,
    model_name: Optional[str] = None,
    temperature: float = 0.2,
    max_completion_tokens: Optional[int] = None,
    reasoning_effort: Optional[str] = None,
    response_json_schema: Optional[dict[str, Any]] = None,
    validator: Optional[Callable[[str], Any]] = None,
    notify_active_tracker: bool = True,
) -> LLMResponse:
    """Execute structured JSON generation through the agent's primary provider with automatic fallback.

    If `validator(raw_text)` is supplied, malformed JSON / schema validation failures also trigger
    bounded fallback to the secondary provider (when enabled) while accumulating exact token usage.
    """
    chain = get_agent_provider_chain(agent)
    if not chain:
        raise LLMUnavailableError("No LLM providers are configured.", provider="none")

    total_usage = empty_usage()
    errors: list[LLMProviderError] = []
    primary_provider = chain[0]
    retries_used = 0
    t_overall = time.perf_counter()

    for idx, prov_name in enumerate(chain):
        prov_mod = _PROVIDER_MODULES[prov_name]
        if not prov_mod.is_configured():
            msg = (
                f"Provider '{prov_name}' is not configured (missing {prov_name.upper()}_API_KEY in backend/.env)."
            )
            logger.warning("[%s] %s", agent, msg)
            errors.append(LLMUnavailableError(msg, provider=prov_name))
            continue

        # Only pass model override if it actually belongs to the target provider
        prov_model = None
        if model_name:
            m_low = str(model_name).lower()
            if prov_name == "gemini" and "gemini" in m_low:
                prov_model = model_name
            elif prov_name == "groq" and "gemini" not in m_low:
                prov_model = model_name

        if idx > 0:
            retries_used += 1
            logger.warning(
                "[%s] Falling back from '%s' to '%s' after recoverable failure.",
                agent,
                primary_provider,
                prov_name,
            )

        try:
            if prov_name == "groq":
                resp = prov_mod.generate_structured(
                    system_instruction=system_instruction,
                    user_content=user_content,
                    model_name=prov_model,
                    messages=messages,
                    temperature=temperature,
                    max_completion_tokens=max_completion_tokens,
                    reasoning_effort=reasoning_effort,
                    notify_active_tracker=notify_active_tracker,
                )
            else:
                resp = prov_mod.generate_structured(
                    system_instruction=system_instruction,
                    user_content=user_content,
                    model_name=prov_model,
                    messages=messages,
                    temperature=temperature,
                    max_completion_tokens=max_completion_tokens,
                    response_json_schema=response_json_schema,
                    notify_active_tracker=notify_active_tracker,
                )

            total_usage = merge_usage(total_usage, resp.usage)

            # Optional schema/JSON validation before accepting provider response
            if validator is not None:
                try:
                    validator(resp.text)
                except Exception as val_err:
                    _circuit_breaker.record_failure(prov_name)
                    err = LLMProviderError(
                        f"{prov_name.capitalize()} output failed validation: {val_err}",
                        provider=prov_name,
                        status_code=502,
                        retryable=True,
                        usage=resp.usage,
                        model_used=resp.model,
                    )
                    errors.append(err)
                    logger.warning("[%s] %s", agent, err.message)
                    continue

            _circuit_breaker.record_success(prov_name)
            total_usage["retry_count"] = retries_used
            total_usage["fallback_used"] = idx > 0
            if idx > 0:
                total_usage["fallback_from"] = primary_provider
            total_usage["provider"] = prov_name
            total_usage["latency_ms"] = int(round((time.perf_counter() - t_overall) * 1000))

            return LLMResponse(
                text=resp.text,
                model=resp.model,
                provider=prov_name,
                usage=total_usage,
                finish_reason=resp.finish_reason,
                latency_ms=total_usage["latency_ms"],
                fallback_used=idx > 0,
                fallback_from=primary_provider if idx > 0 else None,
                retry_count=retries_used,
            )

        except LLMProviderError as err:
            total_usage = merge_usage(total_usage, err.usage)
            if not isinstance(err, LLMAuthError):
                _circuit_breaker.record_failure(prov_name)
            errors.append(err)
            logger.warning(
                "[%s] Provider '%s' failed (%s): %s",
                agent,
                prov_name,
                type(err).__name__,
                err.message,
            )
            continue

    # All providers exhausted
    summary = " | ".join(f"{e.provider}: {e.message}" for e in errors) or "No LLM providers available."
    status = errors[-1].status_code if errors else 503
    if errors and all(isinstance(e, LLMTruncatedError) for e in errors):
        raise LLMTruncatedError(
            f"All configured LLM providers truncated output: {summary}",
            provider="hybrid" if len(errors) > 1 else errors[0].provider,
            usage=total_usage,
        )
    if errors and all(isinstance(e, LLMAuthError) for e in errors):
        raise LLMAuthError(summary, provider=errors[-1].provider, usage=total_usage)
    if errors and all(isinstance(e, LLMRateLimitError) for e in errors):
        raise LLMRateLimitError(summary, provider=errors[-1].provider, usage=total_usage)
    if errors and all(isinstance(e, LLMTimeoutError) for e in errors):
        raise LLMTimeoutError(summary, provider=errors[-1].provider, usage=total_usage)
    raise LLMUnavailableError(
        f"Both LLM providers failed to complete the request: {summary}",
        provider="hybrid" if len(errors) > 1 else (errors[0].provider if errors else "none"),
        status_code=status if status in (401, 429, 502, 503, 504) else 503,
        usage=total_usage,
    )


def route_tool_completion(
    *,
    agent: str = "conversational_mentor",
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
    """Execute one LLM tool-calling decision step with safe provider fallback.

    Tools are NOT executed inside the router; only the LLM response generation falls back,
    preventing repeated tool executions or duplicate database writes across providers.
    """
    chain = get_agent_provider_chain(agent)
    total_usage = empty_usage()
    errors: list[LLMProviderError] = []
    primary_provider = chain[0] if chain else "groq"
    retries_used = 0
    t_overall = time.perf_counter()

    for idx, prov_name in enumerate(chain):
        prov_mod = _PROVIDER_MODULES[prov_name]
        if not prov_mod.is_configured():
            errors.append(LLMUnavailableError(f"Missing {prov_name.upper()}_API_KEY.", provider=prov_name))
            continue

        prov_model = None
        if model_name:
            m_low = str(model_name).lower()
            if prov_name == "gemini" and "gemini" in m_low:
                prov_model = model_name
            elif prov_name == "groq" and "gemini" not in m_low:
                prov_model = model_name

        if idx > 0:
            retries_used += 1
            logger.warning("[%s] Tool completion falling back from '%s' to '%s'.", agent, primary_provider, prov_name)

        try:
            if prov_name == "groq":
                resp = prov_mod.generate_tool_completion(
                    messages=messages,
                    tools=tools,
                    tool_choice=tool_choice,
                    model_name=prov_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    reasoning_effort=reasoning_effort,
                    payload_reducer=payload_reducer,
                    notify_active_tracker=notify_active_tracker,
                )
            else:
                resp = prov_mod.generate_tool_completion(
                    messages=messages,
                    tools=tools,
                    tool_choice=tool_choice,
                    model_name=prov_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    notify_active_tracker=notify_active_tracker,
                )
            _circuit_breaker.record_success(prov_name)
            total_usage = merge_usage(total_usage, resp.usage)
            total_usage["retry_count"] = retries_used
            total_usage["fallback_used"] = idx > 0
            if idx > 0:
                total_usage["fallback_from"] = primary_provider
            total_usage["provider"] = prov_name
            total_usage["latency_ms"] = int(round((time.perf_counter() - t_overall) * 1000))
            return LLMToolResponse(
                message=resp.message,
                model=resp.model,
                provider=prov_name,
                usage=total_usage,
                finish_reason=resp.finish_reason,
                latency_ms=total_usage["latency_ms"],
                fallback_used=idx > 0,
                fallback_from=primary_provider if idx > 0 else None,
                retry_count=retries_used,
            )
        except LLMProviderError as err:
            total_usage = merge_usage(total_usage, err.usage)
            if not isinstance(err, LLMAuthError):
                _circuit_breaker.record_failure(prov_name)
            errors.append(err)
            logger.warning("[%s] Tool provider '%s' failed: %s", agent, prov_name, err.message)
            continue

    if len(errors) == 1:
        sole = errors[0]
        sole.usage = total_usage
        raise sole
    summary = " | ".join(f"{e.provider}: {e.message}" for e in errors) or "No LLM providers available."
    raise LLMUnavailableError(summary, provider="hybrid" if len(errors) > 1 else (errors[0].provider if errors else "none"), usage=total_usage)


def _to_legacy_service_error(err: LLMProviderError):
    """Map normalized LLMProviderError to existing GroqServiceError hierarchy so Flask routes keep identical HTTP codes."""
    from services.groq_service import (
        GroqAuthError,
        GroqRateLimitError,
        GroqServiceError,
        GroqTimeoutError,
        GroqToolCallingUnsupportedError,
        GroqTruncatedError,
        GroqUnavailableError,
    )
    if isinstance(err, LLMTruncatedError):
        return GroqTruncatedError(
            err.message,
            usage=err.usage,
            model_used=err.model_used,
            finish_reason=err.finish_reason or "length",
        )
    if isinstance(err, LLMAuthError):
        return GroqAuthError(err.message)
    if isinstance(err, LLMRateLimitError):
        return GroqRateLimitError(err.message)
    if isinstance(err, LLMTimeoutError):
        return GroqTimeoutError(err.message)
    if isinstance(err, LLMUnavailableError):
        return GroqUnavailableError(err.message)
    if err.status_code == 422 and "tool" in err.message.lower():
        return GroqToolCallingUnsupportedError(err.message)
    return GroqServiceError(err.message, status_code=err.status_code, retryable=err.retryable)


def call_routed_structured_legacy(
    *,
    agent: str,
    system_instruction: str,
    user_content: str,
    messages: Optional[list[dict[str, str]]] = None,
    model_name: Optional[str] = None,
    temperature: float = 0.2,
    max_completion_tokens: Optional[int] = None,
    reasoning_effort: Optional[str] = None,
    response_json_schema: Optional[dict[str, Any]] = None,
    validator: Optional[Callable[[str], Any]] = None,
    notify_active_tracker: bool = True,
) -> tuple[str, dict[str, Any], str]:
    """Drop-in `(raw_text, usage, model_used)` adapter backed by the Dual-LLM router."""
    try:
        resp = route_structured_completion(
            agent=agent,
            system_instruction=system_instruction,
            user_content=user_content,
            messages=messages,
            model_name=model_name,
            temperature=temperature,
            max_completion_tokens=max_completion_tokens,
            reasoning_effort=reasoning_effort,
            response_json_schema=response_json_schema,
            validator=validator,
            notify_active_tracker=notify_active_tracker,
        )
        return resp.text, resp.usage, resp.model
    except LLMProviderError as err:
        raise _to_legacy_service_error(err) from err


def call_routed_tool_legacy(
    *,
    agent: str = "conversational_mentor",
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    tool_choice: str = "auto",
    model_name: Optional[str] = None,
    temperature: float = 0.2,
    max_tokens: Optional[int] = None,
    reasoning_effort: Optional[str] = None,
    payload_reducer: Optional[Callable] = None,
    notify_active_tracker: bool = True,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Drop-in `(assistant_msg, usage, model_used)` adapter backed by the Dual-LLM router."""
    try:
        resp = route_tool_completion(
            agent=agent,
            messages=messages,
            tools=tools,
            tool_choice=tool_choice,
            model_name=model_name,
            temperature=temperature,
            max_tokens=max_tokens,
            reasoning_effort=reasoning_effort,
            payload_reducer=payload_reducer,
            notify_active_tracker=notify_active_tracker,
        )
        return resp.message, resp.usage, resp.model
    except LLMProviderError as err:
        raise _to_legacy_service_error(err) from err


def get_routing_summary() -> dict[str, Any]:
    """Return non-secret routing diagnostics for status checks and tests."""
    return {
        "mode": get_llm_mode(),
        "fallback_enabled": is_fallback_enabled(),
        "providers": {
            "gemini": {
                "configured": gemini_provider.is_configured(),
                "model": gemini_provider.get_gemini_model_name(),
                "circuit_open": _circuit_breaker.is_open("gemini"),
            },
            "groq": {
                "configured": groq_provider.is_configured(),
                "model": groq_provider.get_model_name(),
                "circuit_open": _circuit_breaker.is_open("groq"),
            },
        },
        "agents": {
            agent: get_agent_provider_chain(agent, include_unconfigured=True)
            for agent in AGENT_ROUTING_POLICY
        },
    }
