"""
Shared Groq LLM Adapter for the AETHERIS Documentation Generation Agent.

Migrated from the standalone Gemini service onto AETHERIS's centralized Groq
provider (`services/groq_service.py`) and shared TPM budgeting
(`services/token_budget_manager.py`):
- Uses GROQ_API_KEY and configured Groq primary/fallback models
- Does NOT require any Gemini API key
- Applies documentation-appropriate completion budgets (not capped at mentor's 1024)
- Respects cumulative 60-second TPM limits across all Milestone 3 agents
- Preserves clean domain exception hierarchy for Flask routes and partial-section recovery
"""

from dataclasses import dataclass
import os
import time
from typing import Optional

from config import Config
from services.groq_service import (
    GroqAuthError,
    GroqPayloadTooLargeError,
    GroqRateLimitError,
    GroqServiceError,
    GroqTimeoutError,
    GroqUnavailableError,
    generate_structured_completion_with_usage as _default_doc_generate_structured,
    get_groq_api_key,
    get_groq_model_name,
)

generate_structured_completion_with_usage = _default_doc_generate_structured
from services.token_budget_manager import (
    estimate_messages_tokens,
    get_cumulative_tpm_tracker,
    get_effective_reasoning_effort,
    get_groq_tpm_limit,
    get_rate_limit_max_wait_seconds,
)


class DocumentationLLMError(Exception):
    """Base error for Documentation Agent Groq interactions."""

    def __init__(self, message: str, status_code: int = 500, code: str = "DOCUMENTATION_LLM_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class DocumentationLLMConfigError(DocumentationLLMError):
    def __init__(self, message: str):
        super().__init__(message, status_code=503, code="DOCUMENTATION_LLM_NOT_CONFIGURED")


class DocumentationLLMAuthError(DocumentationLLMError):
    def __init__(self, message: str):
        super().__init__(message, status_code=401, code="DOCUMENTATION_LLM_AUTH_ERROR")


class DocumentationLLMRateLimitError(DocumentationLLMError):
    def __init__(self, message: str):
        super().__init__(message, status_code=429, code="DOCUMENTATION_LLM_RATE_LIMIT")


class DocumentationLLMTimeoutError(DocumentationLLMError):
    def __init__(self, message: str):
        super().__init__(message, status_code=504, code="DOCUMENTATION_LLM_TIMEOUT")


class DocumentationLLMUnavailableError(DocumentationLLMError):
    def __init__(self, message: str):
        super().__init__(message, status_code=503, code="DOCUMENTATION_LLM_UNAVAILABLE")


class DocumentationLLMPayloadError(DocumentationLLMError):
    def __init__(self, message: str):
        super().__init__(message, status_code=413, code="DOCUMENTATION_LLM_PAYLOAD_TOO_LARGE")


@dataclass
class DocumentationLLMResponse:
    text: str
    model: str
    provider: str
    prompt_tokens: int
    completion_tokens: int
    thoughts_tokens: int
    total_tokens: int
    latency_ms: int


def get_documentation_llm_api_key() -> str:
    key = get_groq_api_key()
    if not key or "your_groq_api_key" in key.lower():
        raise DocumentationLLMConfigError(
            "GROQ_API_KEY is not configured in backend/.env for Documentation Generation Agent."
        )
    return key


def get_documentation_llm_model() -> str:
    return get_groq_model_name()


def get_documentation_request_token_budget() -> int:
    """Configured per-request target budget for academic documentation calls."""
    raw = os.getenv("DOCUMENTATION_REQUEST_TOKEN_BUDGET") or getattr(
        Config, "DOCUMENTATION_REQUEST_TOKEN_BUDGET", 6500
    )
    try:
        configured = max(2000, int(raw))
    except (TypeError, ValueError):
        configured = 6500
    tpm_cap = int(get_groq_tpm_limit() * 0.90)
    return max(2000, min(configured, tpm_cap))


def get_documentation_max_completion_tokens() -> int:
    """Completion token allowance sized for academic documentation rather than chat."""
    raw = os.getenv("DOCUMENTATION_MAX_COMPLETION_TOKENS") or getattr(
        Config, "DOCUMENTATION_MAX_COMPLETION_TOKENS", 2200
    )
    try:
        configured = max(512, int(raw))
    except (TypeError, ValueError):
        configured = 2200
    return min(configured, max(600, get_documentation_request_token_budget() // 2))


def compute_documentation_completion_budget(
    system_instruction: str,
    user_content: str,
    preferred_max: Optional[int] = None,
    min_tokens: int = 384,
) -> tuple[int, int]:
    """Return `(estimated_prompt_tokens, adaptive_max_completion_tokens)`."""
    est_prompt = estimate_messages_tokens([
        {"role": "system", "content": system_instruction},
        {"role": "user", "content": user_content},
    ])
    req_budget = get_documentation_request_token_budget()
    cap = preferred_max or get_documentation_max_completion_tokens()
    remaining = max(0, req_budget - est_prompt)
    if remaining < min_tokens:
        return est_prompt, min_tokens
    return est_prompt, max(min_tokens, min(int(cap), remaining))


def generate_documentation_completion(
    system_instruction: str,
    user_content: str,
    model_name: Optional[str] = None,
    temperature: float = 0.2,
    preferred_max_completion: Optional[int] = None,
) -> DocumentationLLMResponse:
    """Executes one structured JSON completion via provider router (Gemini primary, Groq fallback).

    Groq-specific cumulative TPM budgeting is enforced strictly when Groq is actually selected
    for the call — Gemini requests are never blocked by Groq TPM capacity.
    """
    use_legacy_hook = generate_structured_completion_with_usage is not _default_doc_generate_structured
    from services.llm_provider_router import get_agent_provider_chain, route_structured_completion
    from services.llm_types import (
        LLMAuthError as RouterAuthError,
        LLMProviderError as RouterProviderError,
        LLMRateLimitError as RouterRateLimitError,
        LLMTimeoutError as RouterTimeoutError,
        LLMUnavailableError as RouterUnavailableError,
    )

    chain = ["groq"] if use_legacy_hook else get_agent_provider_chain("documentation_agent")
    selected_primary = chain[0] if chain else "groq"
    resolved_model = str(model_name or (get_documentation_llm_model() if selected_primary == "groq" else Config.GEMINI_MODEL)).strip()

    if selected_primary == "groq":
        est_prompt, max_comp = compute_documentation_completion_budget(
            system_instruction=system_instruction,
            user_content=user_content,
            preferred_max=preferred_max_completion,
        )
        tpm_limit = get_groq_tpm_limit()
        est_total = est_prompt + max_comp
        tracker = get_cumulative_tpm_tracker()
        wait_sec = tracker.seconds_until_capacity(est_total, tpm_limit)
        max_wait = get_rate_limit_max_wait_seconds()
        if wait_sec > 0:
            if wait_sec <= max_wait:
                time.sleep(wait_sec)
            else:
                raise DocumentationLLMRateLimitError(
                    f"Shared Groq TPM capacity near limit ({tpm_limit} TPM); wait ~{wait_sec:.1f}s or retry incomplete sections."
                )
    else:
        # Gemini-primary request: do NOT apply Groq 8000 TPM cap!
        configured_max = get_documentation_max_completion_tokens()
        max_comp = (
            min(int(preferred_max_completion), max(configured_max, int(getattr(Config, "GEMINI_DEFAULT_MAX_OUTPUT_TOKENS", 4096))))
            if preferred_max_completion is not None
            else configured_max
        )

    actual_provider = selected_primary
    thoughts_tokens = 0
    t0 = time.perf_counter()
    try:
        if use_legacy_hook:
            raw_text, usage, used_model = generate_structured_completion_with_usage(
                system_instruction=system_instruction,
                user_content=user_content,
                model_name=resolved_model,
                temperature=temperature,
                max_completion_tokens=max_comp,
                reasoning_effort=get_effective_reasoning_effort(resolved_model),
            )
        else:
            llm_resp = route_structured_completion(
                agent="documentation_agent",
                system_instruction=system_instruction,
                user_content=user_content,
                model_name=model_name,
                temperature=temperature,
                max_completion_tokens=max_comp,
                reasoning_effort=get_effective_reasoning_effort(resolved_model) if selected_primary == "groq" else None,
                notify_active_tracker=True,
            )
            raw_text = llm_resp.text
            usage = llm_resp.usage
            used_model = llm_resp.model
            actual_provider = llm_resp.provider
            thoughts_tokens = int(usage.get("reasoning_tokens") or 0)
    except RouterAuthError as exc:
        raise DocumentationLLMAuthError(str(exc)) from exc
    except RouterRateLimitError as exc:
        raise DocumentationLLMRateLimitError(str(exc)) from exc
    except RouterTimeoutError as exc:
        raise DocumentationLLMTimeoutError(str(exc)) from exc
    except RouterUnavailableError as exc:
        raise DocumentationLLMUnavailableError(str(exc)) from exc
    except RouterProviderError as exc:
        raise DocumentationLLMError(str(exc), status_code=int(getattr(exc, "status_code", 502) or 502)) from exc
    except GroqAuthError as exc:
        raise DocumentationLLMAuthError(str(exc)) from exc
    except GroqPayloadTooLargeError as exc:
        raise DocumentationLLMPayloadError(str(exc)) from exc
    except GroqRateLimitError as exc:
        raise DocumentationLLMRateLimitError(str(exc)) from exc
    except GroqTimeoutError as exc:
        raise DocumentationLLMTimeoutError(str(exc)) from exc
    except GroqUnavailableError as exc:
        raise DocumentationLLMUnavailableError(str(exc)) from exc
    except GroqServiceError as exc:
        raise DocumentationLLMError(str(exc), status_code=exc.status_code) from exc

    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    total_tokens = int(usage.get("total_tokens") or (prompt_tokens + completion_tokens))

    return DocumentationLLMResponse(
        text=raw_text,
        model=used_model or resolved_model,
        provider=actual_provider,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        thoughts_tokens=thoughts_tokens,
        total_tokens=total_tokens,
        latency_ms=latency_ms,
    )
