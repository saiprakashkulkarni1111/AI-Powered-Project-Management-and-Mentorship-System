"""Centralized Groq AI Service for all AETHERIS Agents.

Handles client pooling, retry/backoff, fallback model discovery, strict JSON parsing,
Pydantic validation, domain exception mapping, and single-count token usage tracking.
"""

import json
import logging
import os
import re
import time
from typing import Any, Callable, Optional

import groq
from groq import Groq
from pydantic import BaseModel, ValidationError as PydanticValidationError

from config import Config
from services.token_budget_manager import (
    estimate_messages_tokens,
    estimate_tools_tokens,
    get_cumulative_tpm_tracker,
    get_effective_reasoning_effort,
    get_groq_tpm_limit,
    get_mentor_max_completion_tokens,
    get_rate_limit_max_wait_seconds,
)
from services.token_usage_service import (
    empty_usage,
    extract_usage_metadata,
    merge_usage,
    report_llm_call_to_active_tracker,
)

logger = logging.getLogger("Aetheris.GroqService")

DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
DEFAULT_GROQ_FALLBACK_MODEL = "llama-3.1-8b-instant"

# Cached singleton client keyed by (api_key, timeout_seconds) to avoid duplicate client allocation
_groq_client_cache: dict[tuple[str, float], Groq] = {}


class GroqServiceError(Exception):
    """Base exception for Groq AI service failures."""

    def __init__(self, message: str, status_code: int = 500, retryable: bool = False):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.retryable = retryable


class GroqTimeoutError(GroqServiceError):
    """504 request timeout error when Groq model exceeds deadline."""

    def __init__(self, message: str = "Groq AI request timed out before completing analysis."):
        super().__init__(message, status_code=504, retryable=True)


class GroqUnavailableError(GroqServiceError):
    """503 service unavailable / unconfigured or high traffic error."""

    def __init__(self, message: str = "Groq AI service is currently unavailable. Please retry shortly."):
        super().__init__(message, status_code=503, retryable=True)


class GroqRateLimitError(GroqServiceError):
    """429 rate limit exceeded error."""

    def __init__(self, message: str = "Groq API rate limit exceeded. Please wait a moment before retrying."):
        super().__init__(message, status_code=429, retryable=True)


class GroqPayloadTooLargeError(GroqServiceError):
    """413 payload / TPM request-size exceeded error."""

    def __init__(self, message: str = "Groq AI request exceeded the provider token-per-minute limit (HTTP 413)."):
        super().__init__(message, status_code=413, retryable=True)


class GroqAuthError(GroqServiceError):
    """401/403 authentication error."""

    def __init__(self, message: str = "Invalid or unauthorized Groq API key."):
        super().__init__(message, status_code=401, retryable=False)


class GroqToolCallingUnsupportedError(GroqServiceError):
    """422/400 error raised explicitly when a configured Groq model does not support native tool calling."""

    def __init__(self, message: str = "Configured Groq model does not support native function/tool calling."):
        super().__init__(message, status_code=422, retryable=False)


class GroqTruncatedError(GroqServiceError):
    """502 error raised when a Groq model stops with finish_reason='length' before completing output."""

    def __init__(
        self,
        message: str = "Groq AI response was truncated before completing JSON output.",
        *,
        usage: Optional[dict[str, Any]] = None,
        model_used: Optional[str] = None,
        max_completion_tokens: Optional[int] = None,
        finish_reason: str = "length",
    ):
        super().__init__(message, status_code=502, retryable=True)
        self.usage = usage or empty_usage()
        self.model_used = model_used
        self.max_completion_tokens = max_completion_tokens
        self.finish_reason = finish_reason


def get_groq_api_key() -> str:
    val = os.getenv("GROQ_API_KEY") or getattr(Config, "GROQ_API_KEY", None) or ""
    return str(val).strip()


def get_groq_model_name() -> str:
    val = os.getenv("GROQ_MODEL") or getattr(Config, "GROQ_MODEL", None) or DEFAULT_GROQ_MODEL
    return str(val).strip() or DEFAULT_GROQ_MODEL


def get_groq_fallback_models() -> list[str]:
    raw = os.getenv("GROQ_FALLBACK_MODELS")
    if raw is None:
        raw = getattr(Config, "GROQ_FALLBACK_MODELS", DEFAULT_GROQ_FALLBACK_MODEL)
    primary = get_groq_model_name().lower()
    seen: set[str] = {primary}
    models: list[str] = []
    for item in str(raw or "").split(","):
        cleaned = item.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            models.append(cleaned)
    return models


def get_groq_retry_attempts() -> int:
    raw = os.getenv("GROQ_RETRY_ATTEMPTS")
    if raw is None or not str(raw).strip():
        raw = getattr(Config, "GROQ_RETRY_ATTEMPTS", 2)
    try:
        return max(0, min(5, int(raw)))
    except (TypeError, ValueError):
        return 2


def get_groq_backoff_base() -> float:
    raw = os.getenv("GROQ_BACKOFF_BASE_SECONDS")
    if raw is None or not str(raw).strip():
        raw = getattr(Config, "GROQ_BACKOFF_BASE_SECONDS", 1.0)
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return 1.0


def get_groq_timeout_seconds() -> float:
    raw = os.getenv("GROQ_HTTP_TIMEOUT") or os.getenv("GROQ_TIMEOUT_SECONDS")
    if raw is None or not str(raw).strip():
        raw = getattr(Config, "GROQ_HTTP_TIMEOUT", None) or getattr(Config, "GROQ_TIMEOUT_SECONDS", 90)
    try:
        return max(1.0, float(raw))
    except (TypeError, ValueError):
        return 90.0


def get_groq_client() -> Groq:
    """Return a cached Groq client using `GROQ_API_KEY` from environment/Config."""
    api_key = get_groq_api_key()
    if not api_key:
        raise GroqUnavailableError(
            "GROQ_API_KEY is not configured in backend/.env. Set GROQ_API_KEY to use the AI engine."
        )
    timeout = get_groq_timeout_seconds()
    cache_key = (api_key, timeout)
    cached = _groq_client_cache.get(cache_key)
    if cached is not None:
        return cached
    logger.info("Initializing cached Groq client (timeout=%.1fs)...", timeout)
    client = Groq(api_key=api_key, timeout=timeout)
    _groq_client_cache[cache_key] = client
    return client


def _translate_groq_exception(exc: Exception, model_name: str, timeout_seconds: float) -> GroqServiceError:
    if isinstance(exc, GroqServiceError):
        return exc

    status_code = getattr(exc, "status_code", None)
    msg = str(exc)
    lower = msg.lower()

    if isinstance(exc, (groq.APITimeoutError, TimeoutError)) or status_code in (408, 504) or "timed out" in lower:
        return GroqTimeoutError(
            f"Groq AI request timed out for model '{model_name}' (timeout {timeout_seconds:.0f}s)."
        )

    if status_code == 413 or "request too large" in lower or "payload too large" in lower or "tokens_limit_exceeded" in lower:
        return GroqPayloadTooLargeError(
            f"Groq request exceeded token limit for '{model_name}' (HTTP 413). Reduce context/history or increase provider TPM quota."
        )

    if isinstance(exc, groq.RateLimitError) or status_code == 429 or "rate limit" in lower:
        tpm_cap = get_groq_tpm_limit()
        return GroqRateLimitError(
            f"Groq API rate limit exceeded for '{model_name}' (configured organization cap ~{tpm_cap} TPM). "
            "Please wait a few seconds before retrying."
        )

    if isinstance(exc, (groq.AuthenticationError, groq.PermissionDeniedError)) or status_code in (401, 403):
        return GroqAuthError(
            "Authentication failed with Groq API key (HTTP 401/403). Verify GROQ_API_KEY in backend/.env."
        )

    if isinstance(exc, groq.NotFoundError) or status_code == 404 or "model_not_found" in lower:
        return GroqServiceError(
            f"Groq model '{model_name}' is unavailable (404 NOT_FOUND). Configure GROQ_MODEL in backend/.env.",
            status_code=502,
            retryable=False,
        )

    if status_code == 503 or "service unavailable" in lower or "overloaded" in lower or isinstance(exc, groq.InternalServerError):
        return GroqUnavailableError(
            f"Groq AI service is temporarily unavailable ({model_name}, HTTP {status_code or 503}). Please retry shortly."
        )

    if isinstance(exc, groq.APIConnectionError) or "connection" in lower or "network" in lower:
        return GroqServiceError(
            f"Network failure connecting to Groq AI API ({model_name}): {msg}",
            status_code=502,
            retryable=True,
        )

    return GroqServiceError(
        f"Groq API error ({model_name}): {msg}",
        status_code=int(status_code) if isinstance(status_code, int) and 400 <= status_code <= 599 else 502,
        retryable=False,
    )


def _is_payload_too_large_error(exc: Exception) -> bool:
    if isinstance(exc, GroqPayloadTooLargeError):
        return True
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status_code == 413:
        return True
    lower = str(exc).lower()
    return "413" in lower and ("too large" in lower or "limit" in lower or "tpm" in lower) or "request too large" in lower or "tokens_limit_exceeded" in lower


def _is_rate_limit_error(exc: Exception) -> bool:
    if isinstance(exc, GroqRateLimitError) or isinstance(exc, groq.RateLimitError):
        return True
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status_code == 429:
        return True
    return "rate limit" in str(exc).lower()


def _extract_retry_after_seconds(exc: Exception, default_delay: float) -> float:
    max_wait = get_rate_limit_max_wait_seconds()
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", None) if resp is not None else None
    parsed: Optional[float] = None
    if headers:
        for key in ("retry-after", "Retry-After", "x-ratelimit-reset-tokens"):
            raw = headers.get(key)
            if not raw:
                continue
            s = str(raw).strip().lower()
            try:
                if s.endswith("ms"):
                    parsed = float(s[:-2]) / 1000.0
                elif s.endswith("s"):
                    parsed = float(s[:-1])
                else:
                    parsed = float(s)
                break
            except ValueError:
                continue
    delay = parsed if parsed is not None else default_delay
    return max(0.0, min(max_wait, delay))


def _is_retryable_unavailable(exc: Exception) -> bool:
    if _is_payload_too_large_error(exc) or _is_rate_limit_error(exc):
        return False
    if isinstance(exc, GroqServiceError):
        return exc.status_code == 503
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status_code == 503 or isinstance(exc, groq.InternalServerError):
        return True
    lower = str(exc).lower()
    if status_code in (401, 403, 404, 413, 429):
        return False
    return "503" in lower or "service unavailable" in lower or "temporarily unavailable" in lower


def _apply_optional_model_params(
    kwargs: dict[str, Any],
    model_name: str,
    *,
    max_completion_tokens: Optional[int] = None,
    reasoning_effort: Optional[str] = None,
) -> None:
    if max_completion_tokens is not None and int(max_completion_tokens) > 0:
        kwargs["max_completion_tokens"] = int(max_completion_tokens)
    effort = get_effective_reasoning_effort(model_name, reasoning_effort)
    if effort:
        kwargs["reasoning_effort"] = effort


def _discover_available_fallbacks(client: Any, primary_model: str) -> list[str]:
    configured = get_groq_fallback_models()
    models_iface = getattr(client, "models", None)
    if models_iface is None or not hasattr(models_iface, "list"):
        return configured

    try:
        listed = models_iface.list()
        data = getattr(listed, "data", listed) or []
        available_ids = {str(getattr(item, "id", "")).strip().lower(): str(getattr(item, "id", "")).strip() for item in data if getattr(item, "id", None)}
    except Exception:
        return configured

    if not available_ids:
        return configured

    verified = [available_ids[m.lower()] for m in configured if m.lower() in available_ids and m.lower() != primary_model.lower()]
    return verified or configured


def _prepare_messages(
    *,
    system_instruction: Optional[str] = None,
    user_content: Optional[str] = None,
    messages: Optional[list[dict[str, str]]] = None,
) -> list[dict[str, str]]:
    prepared: list[dict[str, str]] = []
    sys_text = (system_instruction or "").strip()
    if sys_text:
        if "json" not in sys_text.lower():
            sys_text = f"{sys_text}\nAlways output valid JSON only."
        prepared.append({"role": "system", "content": sys_text})

    if messages:
        for msg in messages:
            role = str(msg.get("role") or "user").strip()
            content = str(msg.get("content") or "")
            if content:
                prepared.append({"role": role, "content": content})
    elif user_content is not None:
        prepared.append({"role": "user", "content": str(user_content)})

    if prepared and not any("json" in str(m.get("content", "")).lower() for m in prepared):
        prepared.insert(0, {"role": "system", "content": "Output strictly valid JSON."})
    return prepared


def _extract_response_content(response: Any) -> str:
    choices = getattr(response, "choices", None)
    if isinstance(choices, list) and choices:
        first = choices[0]
        msg = getattr(first, "message", None)
        content = getattr(msg, "content", None) if msg is not None else (first.get("message", {}).get("content") if isinstance(first, dict) else None)
        if content:
            return str(content)
    # Fallback support for lightweight test stubs returning .text or .output_text
    for attr in ("output_text", "text"):
        val = getattr(response, attr, None)
        if val:
            return str(val)
    return ""


def _extract_finish_reason(response: Any) -> Optional[str]:
    choices = getattr(response, "choices", None)
    if isinstance(choices, list) and choices:
        first = choices[0]
        fr = getattr(first, "finish_reason", None) if not isinstance(first, dict) else first.get("finish_reason")
        if fr:
            return str(fr).strip().lower()
    return None


def _looks_truncated_json(text: str) -> bool:
    stripped = (text or "").strip()
    if not stripped:
        return False
    if stripped.startswith("{") and not stripped.endswith("}"):
        return True
    if stripped.count("{") > stripped.count("}"):
        return True
    if stripped.count("[") > stripped.count("]"):
        return True
    return False


def _parse_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object safely without corrupting valid JSON that embeds markdown code fences inside strings."""
    if not raw_text or not str(raw_text).strip():
        raise GroqServiceError("Groq AI returned an empty response.", status_code=502, retryable=True)

    cleaned = str(raw_text).strip()
    parsed: Any = None
    first_err: Optional[json.JSONDecodeError] = None

    # 1. Always attempt direct JSON parsing FIRST (preserves ```code``` inside JSON string values!).
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        first_err = exc

    # 2. If direct parsing failed, check ONLY for an outer Markdown code fence wrapping the entire payload.
    if parsed is None:
        outer_fence = re.match(r"^\s*```(?:json)?\s*\r?\n?(.*?)\r?\n?```\s*$", cleaned, re.DOTALL | re.IGNORECASE)
        if outer_fence:
            inner = outer_fence.group(1).strip()
            try:
                parsed = json.loads(inner)
                cleaned = inner
            except json.JSONDecodeError as inner_exc:
                first_err = inner_exc

    # 3. If still failing, attempt outermost brace slice recovery when prose surrounds a JSON object.
    if parsed is None:
        first_brace = cleaned.find("{")
        last_brace = cleaned.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            candidate = cleaned[first_brace : last_brace + 1]
            try:
                parsed = json.loads(candidate)
            except json.JSONDecodeError as slice_exc:
                first_err = slice_exc

    if parsed is None:
        if _looks_truncated_json(cleaned):
            raise GroqServiceError(
                "Groq AI returned a truncated/incomplete JSON response before finishing output. Please retry.",
                status_code=502,
                retryable=True,
            ) from first_err
        detail = f" ({first_err.msg} at line {first_err.lineno}, col {first_err.colno})" if first_err else ""
        raise GroqServiceError(
            f"Groq AI returned malformed JSON output{detail}. Please retry.",
            status_code=502,
            retryable=True,
        ) from first_err

    if not isinstance(parsed, dict):
        raise GroqServiceError(
            "Groq AI output must be a JSON object matching the required schema.",
            status_code=502,
            retryable=True,
        )
    return parsed


def _execute_chat_completion(
    client: Any,
    model_name: str,
    chat_messages: list[dict[str, str]],
    timeout_seconds: float,
    temperature: float = 0.2,
    use_json_mode: bool = True,
    max_completion_tokens: Optional[int] = None,
    reasoning_effort: Optional[str] = None,
) -> Any:
    kwargs: dict[str, Any] = {
        "model": model_name,
        "messages": chat_messages,
        "temperature": temperature,
        "timeout": timeout_seconds,
    }
    if use_json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    _apply_optional_model_params(
        kwargs,
        model_name,
        max_completion_tokens=max_completion_tokens,
        reasoning_effort=reasoning_effort,
    )
    try:
        return client.chat.completions.create(**kwargs)
    except groq.BadRequestError as bad_req:
        lower = str(bad_req).lower()
        retried = False
        if use_json_mode and "json" in lower and "response_format" in kwargs:
            kwargs.pop("response_format", None)
            retried = True
        if "reasoning_effort" in kwargs and "reasoning" in lower:
            kwargs.pop("reasoning_effort", None)
            retried = True
        if retried:
            return client.chat.completions.create(**kwargs)
        raise


def _shrink_chat_messages_for_413(chat_messages: list[dict[str, str]], stage: int) -> list[dict[str, str]]:
    """Deterministic fallback reduction for structured completions on HTTP 413."""
    if not chat_messages:
        return chat_messages
    sys_msgs = [m for m in chat_messages if m.get("role") == "system"]
    other_msgs = [m for m in chat_messages if m.get("role") != "system"]
    char_limit = 2400 if stage == 1 else 1200
    trimmed_other = other_msgs[-2:] if stage == 1 else other_msgs[-1:]
    out: list[dict[str, str]] = []
    for m in sys_msgs[:1]:
        out.append({"role": "system", "content": str(m.get("content") or "")[:char_limit]})
    for m in trimmed_other:
        out.append({"role": m.get("role", "user"), "content": str(m.get("content") or "")[:char_limit]})
    return out


def generate_structured_completion_with_usage(
    system_instruction: str,
    user_content: str,
    model_name: Optional[str] = None,
    *,
    messages: Optional[list[dict[str, str]]] = None,
    temperature: float = 0.2,
    max_completion_tokens: Optional[int] = None,
    reasoning_effort: Optional[str] = None,
    notify_active_tracker: bool = True,
) -> tuple[str, dict[str, Any], str]:
    """Execute a structured JSON chat completion via Groq and return `(raw_text, usage_dict, model_used)`.

    Captures actual token counts from Groq `response.usage` without estimating.
    """
    client = get_groq_client()
    primary_model = str(model_name or get_groq_model_name()).strip() or DEFAULT_GROQ_MODEL
    timeout_seconds = get_groq_timeout_seconds()
    max_retries = get_groq_retry_attempts()
    backoff_base = get_groq_backoff_base()
    chat_messages = _prepare_messages(
        system_instruction=system_instruction,
        user_content=user_content,
        messages=messages,
    )

    t0 = time.time()
    logger.info("Dispatching Groq chat completion (model='%s', timeout=%.1fs)...", primary_model, timeout_seconds)

    response = None
    used_model = primary_model
    last_exc: Optional[Exception] = None
    active_messages = list(chat_messages)
    active_max_tokens = max_completion_tokens
    reduction_stage = 0
    rate_limit_attempt = 0
    unavailable_attempt = 0

    while True:
        try:
            response = _execute_chat_completion(
                client,
                primary_model,
                active_messages,
                timeout_seconds=timeout_seconds,
                temperature=temperature,
                max_completion_tokens=active_max_tokens,
                reasoning_effort=reasoning_effort,
            )
            used_model = primary_model
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            if _is_payload_too_large_error(exc) and reduction_stage < 2:
                reduction_stage += 1
                active_messages = _shrink_chat_messages_for_413(active_messages, reduction_stage)
                if active_max_tokens is not None:
                    active_max_tokens = max(128, active_max_tokens // 2)
                logger.warning(
                    "Groq HTTP 413 on structured completion (%s); reducing payload (stage %d) and retrying...",
                    primary_model,
                    reduction_stage,
                )
                continue
            if _is_rate_limit_error(exc) and rate_limit_attempt < max_retries:
                delay = _extract_retry_after_seconds(exc, backoff_base * (2 ** rate_limit_attempt))
                rate_limit_attempt += 1
                logger.warning(
                    "Groq HTTP 429 on '%s' (attempt %d/%d); retrying in %.2fs...",
                    primary_model,
                    rate_limit_attempt,
                    max_retries,
                    delay,
                )
                if delay > 0:
                    time.sleep(delay)
                continue
            if _is_retryable_unavailable(exc) and unavailable_attempt < max_retries:
                delay = backoff_base * (2 ** unavailable_attempt)
                unavailable_attempt += 1
                logger.warning(
                    "Groq primary model '%s' unavailable on attempt %d; retrying in %.1fs...",
                    primary_model,
                    unavailable_attempt,
                    delay,
                )
                if delay > 0:
                    time.sleep(delay)
                continue
            if not _is_retryable_unavailable(exc):
                raise _translate_groq_exception(exc, primary_model, timeout_seconds) from exc
            break

    if response is None:
        fallbacks = _discover_available_fallbacks(client, primary_model)
        for fb_model in fallbacks:
            try:
                logger.warning("Trying Groq fallback model '%s' after '%s' unavailable...", fb_model, primary_model)
                response = _execute_chat_completion(
                    client,
                    fb_model,
                    active_messages,
                    timeout_seconds=timeout_seconds,
                    temperature=temperature,
                    max_completion_tokens=active_max_tokens,
                    reasoning_effort=reasoning_effort,
                )
                used_model = fb_model
                last_exc = None
                break
            except Exception as fb_exc:
                last_exc = fb_exc
                continue

    if response is None:
        raise _translate_groq_exception(
            last_exc or GroqUnavailableError(f"Groq model '{primary_model}' unavailable."),
            primary_model,
            timeout_seconds,
        )

    elapsed = round(time.time() - t0, 2)
    if notify_active_tracker:
        usage = report_llm_call_to_active_tracker(response, model_name=used_model)
    else:
        usage = extract_usage_metadata(response, model_name=used_model)
    get_cumulative_tpm_tracker().record(usage.get("total_tokens", 0))

    raw_text = _extract_response_content(response)
    finish_reason = _extract_finish_reason(response)
    logger.info(
        "Groq response received in %.2fs from '%s' (finish_reason=%s, prompt=%s, completion=%s, total=%s).",
        elapsed,
        used_model,
        finish_reason or "unknown",
        usage.get("prompt_tokens", 0),
        usage.get("completion_tokens", 0),
        usage.get("total_tokens", 0),
    )

    if not raw_text or not raw_text.strip():
        raise GroqServiceError(f"Groq API returned an empty response for model '{used_model}'.", status_code=502, retryable=True)

    if finish_reason == "length":
        raise GroqTruncatedError(
            f"Groq AI response was truncated before completing JSON output "
            f"(model='{used_model}', completion_tokens={usage.get('completion_tokens', 0)}, "
            f"finish_reason='length'). Increase completion token budget or simplify output size.",
            usage=usage,
            model_used=used_model,
            max_completion_tokens=active_max_tokens,
            finish_reason="length",
        )

    return raw_text, usage, used_model


def generate_structured_completion(
    system_instruction: str,
    user_content: str,
    model_name: Optional[str] = None,
) -> str:
    """Structured JSON completion returning raw text and feeding any active token tracker."""
    raw_text, _usage, _model = generate_structured_completion_with_usage(
        system_instruction=system_instruction,
        user_content=user_content,
        model_name=model_name,
        notify_active_tracker=True,
    )
    return raw_text


def invoke_groq_structured(
    prompt: Optional[str] = None,
    schema_cls: type[BaseModel] = BaseModel,
    *,
    messages: Optional[list[dict[str, str]]] = None,
    system_instruction: Optional[str] = None,
    model_name: Optional[str] = None,
    temperature: float = 0.2,
    max_completion_tokens: Optional[int] = None,
    reasoning_effort: Optional[str] = None,
    notify_active_tracker: bool = False,
) -> tuple[BaseModel, str, str, dict[str, Any]]:
    """Invoke Groq structured JSON output, validate with Pydantic, and return `(model_obj, raw_text, model_used, usage)`."""
    sys_msg = system_instruction or "You are a precise academic engineering assistant. Output strictly valid JSON."
    raw_text, usage, used_model = generate_structured_completion_with_usage(
        system_instruction=sys_msg,
        user_content=prompt or "",
        model_name=model_name,
        messages=messages,
        temperature=temperature,
        max_completion_tokens=max_completion_tokens,
        reasoning_effort=reasoning_effort,
        notify_active_tracker=notify_active_tracker,
    )
    parsed = _parse_json_object(raw_text)
    try:
        validated = schema_cls.model_validate(parsed)
        return validated, raw_text, used_model, usage
    except PydanticValidationError as exc:
        raise GroqServiceError(
            f"AI output failed validation checks: {exc.errors()[0].get('msg', 'invalid schema')}",
            status_code=422,
        ) from exc


def generate_skill_questions_with_usage(skill: str, count: int = 10) -> tuple[list[dict[str, Any]], dict[str, Any], str]:
    """Generate MCQ skill assessment questions via Groq and return `(questions, usage_dict, model_used)`."""
    if not skill or not str(skill).strip():
        raise ValueError("Skill name is required.")

    prompt = f"""
    Generate exactly {count} multiple-choice questions
    to assess a student's knowledge of {skill}.

    Requirements:
    - Include Beginner, Intermediate and Advanced questions.
    - Each question must have exactly four options.
    - Only one option must be correct.
    - Avoid duplicate questions.
    - Include a short explanation.
    - Answer index must be 0, 1, 2 or 3.

    Return questions using this JSON structure:
    {{
        "questions": [
            {{
                "q": "Question text",
                "o": ["Option 1", "Option 2", "Option 3", "Option 4"],
                "a": 0,
                "d": "Beginner",
                "explanation": "Explanation"
            }}
        ]
    }}
    """

    raw_text, usage, model_used = generate_structured_completion_with_usage(
        system_instruction="You are an academic technical examiner. Output strictly valid JSON matching the requested schema.",
        user_content=prompt,
        model_name=get_groq_model_name(),
        notify_active_tracker=False,
    )

    data = _parse_json_object(raw_text)
    questions = data.get("questions", [])
    if not isinstance(questions, list) or len(questions) != count:
        raise GroqServiceError("Groq returned an unexpected number of generated questions.", status_code=502)

    normalized: list[dict[str, Any]] = []
    for question in questions:
        if (
            not isinstance(question, dict)
            or not isinstance(question.get("q"), str)
            or not question["q"].strip()
            or not isinstance(question.get("o"), list)
            or len(question["o"]) != 4
            or not all(isinstance(option, str) and option.strip() for option in question["o"])
            or type(question.get("a")) is not int
            or question["a"] not in range(4)
        ):
            raise GroqServiceError("Groq generated an invalid question payload.", status_code=502)

        diff = question.get("d", "Intermediate")
        if diff not in ("Beginner", "Intermediate", "Advanced"):
            diff = "Intermediate"
        normalized.append(
            {
                "q": question["q"].strip(),
                "o": [opt.strip() for opt in question["o"]],
                "a": question["a"],
                "d": diff,
                "explanation": str(question.get("explanation") or "Concept verification.").strip(),
            }
        )

    return normalized, usage or empty_usage(), model_used


def generate_skill_questions(skill: str, count: int = 10) -> list[dict[str, Any]]:
    """Backwards-compatible helper returning generated skill assessment questions."""
    questions, _usage, _model = generate_skill_questions_with_usage(skill, count=count)
    return questions


def _is_tool_calling_unsupported_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    lower = str(exc).lower()
    if isinstance(exc, groq.BadRequestError) or status_code == 400:
        indicators = (
            "tool calling is not supported",
            "tools is not supported",
            "does not support tools",
            "does not support function",
            "tool_choice",
            "function calling is not supported",
            "tool_use_failed",
        )
        return any(ind in lower for ind in indicators)
    return False


def _extract_message_and_tool_calls(response: Any) -> dict[str, Any]:
    choices = getattr(response, "choices", None)
    if not isinstance(choices, list) or not choices:
        return {"role": "assistant", "content": _extract_response_content(response), "tool_calls": []}

    first = choices[0]
    msg = getattr(first, "message", None)
    if msg is None and isinstance(first, dict):
        msg = first.get("message")

    content = ""
    raw_tool_calls = []
    if msg is not None:
        raw_content = getattr(msg, "content", None) if not isinstance(msg, dict) else msg.get("content")
        content = str(raw_content) if raw_content is not None else ""
        raw_tool_calls = (
            getattr(msg, "tool_calls", None) if not isinstance(msg, dict) else msg.get("tool_calls")
        ) or []

    normalized_calls: list[dict[str, Any]] = []
    for idx, tc in enumerate(raw_tool_calls):
        if isinstance(tc, dict):
            tc_id = str(tc.get("id") or f"call_{idx + 1}")
            tc_type = str(tc.get("type") or "function")
            fn_obj = tc.get("function") or {}
            fn_name = str(fn_obj.get("name") or "")
            fn_args = fn_obj.get("arguments")
        else:
            tc_id = str(getattr(tc, "id", None) or f"call_{idx + 1}")
            tc_type = str(getattr(tc, "type", None) or "function")
            fn_obj = getattr(tc, "function", None)
            fn_name = str(getattr(fn_obj, "name", "") or "")
            fn_args = getattr(fn_obj, "arguments", "{}")

        if isinstance(fn_args, dict):
            fn_args_str = json.dumps(fn_args)
        elif fn_args is None:
            fn_args_str = "{}"
        else:
            fn_args_str = str(fn_args)

        if fn_name:
            normalized_calls.append(
                {
                    "id": tc_id,
                    "type": tc_type,
                    "function": {"name": fn_name, "arguments": fn_args_str},
                }
            )

    return {
        "role": "assistant",
        "content": content,
        "tool_calls": normalized_calls,
    }


def _default_shrink_tool_payload(
    stage: int,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    max_comp_tokens: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    """Generic fallback payload reduction for tool completions when HTTP 413 occurs."""
    sys_msgs = [m for m in messages if m.get("role") == "system"]
    other_msgs = [m for m in messages if m.get("role") != "system"]
    keep_tail = 4 if stage == 1 else 2
    char_cap = 1600 if stage == 1 else 800
    reduced_msgs: list[dict[str, Any]] = []
    for sm in sys_msgs[:1]:
        reduced_msgs.append({"role": "system", "content": str(sm.get("content") or "")[:char_cap]})
    for om in other_msgs[-keep_tail:]:
        copy_m = dict(om)
        if copy_m.get("content"):
            copy_m["content"] = str(copy_m["content"])[:char_cap]
        reduced_msgs.append(copy_m)
    reduced_tools = tools[:6] if (stage == 1 and len(tools) > 6) else (tools[:3] if stage >= 2 else tools)
    reduced_max = max(256, int(max_comp_tokens * (0.65 if stage == 1 else 0.45)))
    return reduced_msgs, reduced_tools, reduced_max


def generate_tool_completion_with_usage(
    *,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    tool_choice: str | dict[str, Any] = "auto",
    model_name: Optional[str] = None,
    temperature: float = 0.2,
    max_tokens: Optional[int] = None,
    reasoning_effort: Optional[str] = None,
    payload_reducer: Optional[
        Callable[
            [int, list[dict[str, Any]], list[dict[str, Any]], int],
            tuple[list[dict[str, Any]], list[dict[str, Any]], int],
        ]
    ] = None,
    notify_active_tracker: bool = True,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Execute a native Groq tool-calling chat completion.

    Supports model-aware completion budgeting, supported reasoning-effort params,
    automatic HTTP 413 payload reduction retries, bounded HTTP 429 retries, and
    cumulative 60s TPM tracking.

    Returns `(assistant_message_dict, usage_dict, model_used)`.
    Explicitly raises `GroqToolCallingUnsupportedError` if configured models do not support tools.
    """
    client = get_groq_client()
    primary_model = str(model_name or get_groq_model_name()).strip() or DEFAULT_GROQ_MODEL
    timeout_seconds = get_groq_timeout_seconds()
    max_retries = get_groq_retry_attempts()
    backoff_base = get_groq_backoff_base()
    tpm_tracker = get_cumulative_tpm_tracker()

    active_messages = list(messages)
    active_tools = list(tools)
    active_max_tokens = int(max_tokens) if max_tokens is not None else get_mentor_max_completion_tokens()
    active_tool_choice = tool_choice

    # Cumulative 60s window pacing (bounded, only waits if retries are enabled)
    if max_retries > 0:
        est_needed = estimate_messages_tokens(active_messages) + estimate_tools_tokens(active_tools) + active_max_tokens
        wait_needed = tpm_tracker.seconds_until_capacity(est_needed)
        if wait_needed > 0:
            bounded_wait = min(wait_needed, get_rate_limit_max_wait_seconds())
            if bounded_wait > 0:
                logger.info("Pacing Groq tool request by %.2fs to respect cumulative TPM window.", bounded_wait)
                time.sleep(bounded_wait)

    def _call_model(target_model: str) -> Any:
        kwargs: dict[str, Any] = {
            "model": target_model,
            "messages": active_messages,
            "temperature": temperature,
            "timeout": timeout_seconds,
        }
        if active_tools and active_tool_choice != "none":
            kwargs["tools"] = active_tools
            kwargs["tool_choice"] = active_tool_choice
        elif active_tools:
            kwargs["tools"] = active_tools
            kwargs["tool_choice"] = active_tool_choice
        _apply_optional_model_params(
            kwargs,
            target_model,
            max_completion_tokens=active_max_tokens,
            reasoning_effort=reasoning_effort,
        )
        try:
            return client.chat.completions.create(**kwargs)
        except groq.BadRequestError as bad_req:
            if "reasoning_effort" in kwargs and "reasoning" in str(bad_req).lower():
                kwargs.pop("reasoning_effort", None)
                return client.chat.completions.create(**kwargs)
            raise

    t0 = time.time()
    response = None
    used_model = primary_model
    last_exc: Optional[Exception] = None
    unsupported_primary = False
    reduction_stage = 0
    rate_limit_attempt = 0
    unavailable_attempt = 0

    while True:
        try:
            response = _call_model(primary_model)
            used_model = primary_model
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            if _is_tool_calling_unsupported_error(exc):
                unsupported_primary = True
                logger.warning("Groq model '%s' rejected native tool calling: %s", primary_model, exc)
                break
            if _is_payload_too_large_error(exc) and reduction_stage < 2:
                reduction_stage += 1
                reducer = payload_reducer or _default_shrink_tool_payload
                active_messages, active_tools, active_max_tokens = reducer(
                    reduction_stage, active_messages, active_tools, active_max_tokens
                )
                logger.warning(
                    "Groq HTTP 413 on tool completion (%s); reduced payload (stage %d) and retrying...",
                    primary_model,
                    reduction_stage,
                )
                continue
            if _is_rate_limit_error(exc) and rate_limit_attempt < max_retries:
                delay = _extract_retry_after_seconds(exc, backoff_base * (2 ** rate_limit_attempt))
                rate_limit_attempt += 1
                if payload_reducer and reduction_stage < 1:
                    reduction_stage += 1
                    active_messages, active_tools, active_max_tokens = payload_reducer(
                        reduction_stage, active_messages, active_tools, active_max_tokens
                    )
                logger.warning(
                    "Groq HTTP 429 on tool completion '%s' (attempt %d/%d); retrying in %.2fs...",
                    primary_model,
                    rate_limit_attempt,
                    max_retries,
                    delay,
                )
                if delay > 0:
                    time.sleep(delay)
                continue
            if _is_retryable_unavailable(exc) and unavailable_attempt < max_retries:
                delay = backoff_base * (2 ** unavailable_attempt)
                unavailable_attempt += 1
                if delay > 0:
                    time.sleep(delay)
                continue
            if not _is_retryable_unavailable(exc):
                raise _translate_groq_exception(exc, primary_model, timeout_seconds) from exc
            break

    if response is None:
        fallbacks = _discover_available_fallbacks(client, primary_model)
        for fb_model in fallbacks:
            try:
                logger.warning("Trying Groq fallback model '%s' for native tool calling...", fb_model)
                response = _call_model(fb_model)
                used_model = fb_model
                last_exc = None
                break
            except Exception as fb_exc:
                last_exc = fb_exc
                if _is_tool_calling_unsupported_error(fb_exc):
                    unsupported_primary = True
                continue

    if response is None:
        if unsupported_primary and last_exc is not None and _is_tool_calling_unsupported_error(last_exc):
            raise GroqToolCallingUnsupportedError(
                f"Groq model '{primary_model}' (and fallbacks) do not support native tool calling: {last_exc}"
            ) from last_exc
        if unsupported_primary:
            raise GroqToolCallingUnsupportedError(
                f"Groq model '{primary_model}' does not support native tool calling."
            )
        raise _translate_groq_exception(
            last_exc or GroqUnavailableError(f"Groq model '{primary_model}' unavailable."),
            primary_model,
            timeout_seconds,
        )

    elapsed = round(time.time() - t0, 2)
    if notify_active_tracker:
        usage = report_llm_call_to_active_tracker(response, model_name=used_model)
    else:
        usage = extract_usage_metadata(response, model_name=used_model)
    tpm_tracker.record(usage.get("total_tokens", 0))

    parsed_msg = _extract_message_and_tool_calls(response)
    logger.info(
        "Groq tool completion in %.2fs from '%s' (tool_calls=%d, total_tokens=%s).",
        elapsed,
        used_model,
        len(parsed_msg.get("tool_calls") or []),
        usage.get("total_tokens", 0),
    )
    if not parsed_msg.get("content") and not parsed_msg.get("tool_calls"):
        raise GroqServiceError(f"Groq API returned an empty tool response for model '{used_model}'.", status_code=502)
    return parsed_msg, usage, used_model


# ============================================================
# Groq Whisper Speech-to-Text Transcription (Reuses GROQ_API_KEY)
# Never counts transcription calls as LLM chat-completion tokens.
# Never persists raw audio to disk, MongoDB, or GridFS.
# ============================================================

DEFAULT_GROQ_WHISPER_MODEL = "whisper-large-v3-turbo"
DEFAULT_GROQ_WHISPER_ENDPOINT = "https://api.groq.com/openai/v1/audio/transcriptions"
DEFAULT_GROQ_WHISPER_MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB

SUPPORTED_WHISPER_EXTENSIONS = {
    ".webm",
    ".ogg",
    ".oga",
    ".mp4",
    ".m4a",
    ".wav",
    ".mp3",
    ".mpeg",
    ".mpga",
    ".flac",
}

SUPPORTED_WHISPER_MIME_TYPES = {
    "audio/webm",
    "audio/ogg",
    "audio/mp4",
    "audio/x-m4a",
    "audio/m4a",
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/mpeg",
    "audio/mp3",
    "audio/mpga",
    "audio/flac",
    "audio/x-flac",
}

_MIME_TO_EXT = {
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/mp4": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/m4a": ".m4a",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/wave": ".wav",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/mpga": ".mpga",
    "audio/flac": ".flac",
    "audio/x-flac": ".flac",
}

_EXT_TO_MIME = {
    ".webm": "audio/webm",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".mp4": "audio/mp4",
    ".m4a": "audio/mp4",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".mpeg": "audio/mpeg",
    ".mpga": "audio/mpeg",
    ".flac": "audio/flac",
}


class AudioValidationError(GroqServiceError):
    """400/415 validation error for unsupported, empty, or malformed audio uploads."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message, status_code=status_code, retryable=False)


def get_groq_whisper_model_name() -> str:
    val = (
        os.getenv("GROQ_WHISPER_MODEL")
        or getattr(Config, "GROQ_WHISPER_MODEL", None)
        or DEFAULT_GROQ_WHISPER_MODEL
    )
    return str(val).strip() or DEFAULT_GROQ_WHISPER_MODEL


def get_groq_whisper_endpoint() -> str:
    val = (
        os.getenv("GROQ_WHISPER_ENDPOINT")
        or getattr(Config, "GROQ_WHISPER_ENDPOINT", None)
        or DEFAULT_GROQ_WHISPER_ENDPOINT
    )
    return str(val).strip() or DEFAULT_GROQ_WHISPER_ENDPOINT


def get_groq_whisper_timeout_seconds() -> float:
    raw = os.getenv("GROQ_WHISPER_TIMEOUT_SECONDS")
    if raw is None or not str(raw).strip():
        raw = getattr(Config, "GROQ_WHISPER_TIMEOUT_SECONDS", 45.0)
    try:
        return max(5.0, min(180.0, float(raw)))
    except (TypeError, ValueError):
        return 45.0


def get_groq_whisper_max_audio_bytes() -> int:
    raw = os.getenv("GROQ_WHISPER_MAX_AUDIO_BYTES")
    if raw is None or not str(raw).strip():
        raw = getattr(Config, "GROQ_WHISPER_MAX_AUDIO_BYTES", DEFAULT_GROQ_WHISPER_MAX_AUDIO_BYTES)
    try:
        return max(1024, int(raw))
    except (TypeError, ValueError):
        return DEFAULT_GROQ_WHISPER_MAX_AUDIO_BYTES


def _redact_api_key(text: str, api_key: str) -> str:
    safe = str(text or "")
    if api_key and len(api_key) >= 4:
        safe = safe.replace(api_key, "[REDACTED]")
    return safe


def _normalize_whisper_language(raw_lang: Optional[str]) -> Optional[str]:
    if not raw_lang:
        return None
    cleaned = str(raw_lang).strip().lower()
    if not cleaned:
        return None
    base = re.split(r"[-_]", cleaned)[0]
    if re.fullmatch(r"[a-z]{2}", base):
        return base
    return None


def validate_audio_upload(
    *,
    filename: Optional[str],
    content_type: Optional[str],
    audio_bytes: bytes,
    max_bytes: Optional[int] = None,
) -> tuple[str, str]:
    """Validate audio payload size, extension, and MIME type. Returns (safe_filename, normalized_mime)."""
    limit = max_bytes if max_bytes is not None else get_groq_whisper_max_audio_bytes()

    if not audio_bytes:
        raise AudioValidationError("Audio recording is empty. Please record your message before stopping.", status_code=400)

    if len(audio_bytes) > limit:
        limit_mb = round(limit / (1024 * 1024), 1)
        raise GroqPayloadTooLargeError(
            f"Audio recording exceeds the maximum allowed size of {limit_mb} MB."
        )

    raw_name = os.path.basename(str(filename or "").strip())
    ext = os.path.splitext(raw_name)[1].lower() if raw_name else ""
    base_mime = str(content_type or "").split(";")[0].strip().lower()

    if ext and ext not in SUPPORTED_WHISPER_EXTENSIONS:
        raise AudioValidationError(
            f"Unsupported audio file extension '{ext}'. Supported formats: WebM, OGG, MP4/M4A, WAV, MP3, FLAC.",
            status_code=415,
        )

    if base_mime and base_mime != "application/octet-stream" and base_mime not in SUPPORTED_WHISPER_MIME_TYPES:
        raise AudioValidationError(
            f"Unsupported audio MIME type '{base_mime}'. Supported formats: WebM, OGG, MP4/M4A, WAV, MP3, FLAC.",
            status_code=415,
        )

    if not ext and (not base_mime or base_mime == "application/octet-stream"):
        raise AudioValidationError(
            "Unable to determine audio format. Please provide a valid WebM, OGG, MP4/M4A, WAV, MP3, or FLAC recording.",
            status_code=415,
        )

    resolved_ext = ext or _MIME_TO_EXT.get(base_mime, ".webm")
    resolved_mime = (
        base_mime
        if base_mime in SUPPORTED_WHISPER_MIME_TYPES
        else _EXT_TO_MIME.get(resolved_ext, "audio/webm")
    )
    safe_filename = f"recording{resolved_ext}"
    return safe_filename, resolved_mime


def transcribe_audio_with_groq(
    *,
    audio_bytes: bytes,
    filename: Optional[str] = "recording.webm",
    content_type: Optional[str] = "audio/webm",
    language: Optional[str] = None,
) -> dict[str, Any]:
    """Transcribe audio in memory using Groq Whisper without storing raw audio or counting LLM tokens."""
    import requests

    api_key = get_groq_api_key()
    if not api_key:
        raise GroqUnavailableError(
            "GROQ_API_KEY is not configured in the backend environment. Speech transcription is currently unavailable."
        )

    safe_filename, resolved_mime = validate_audio_upload(
        filename=filename,
        content_type=content_type,
        audio_bytes=audio_bytes,
    )

    model_name = get_groq_whisper_model_name()
    endpoint = get_groq_whisper_endpoint()
    timeout_seconds = get_groq_whisper_timeout_seconds()
    iso_lang = _normalize_whisper_language(language)

    form_data: dict[str, str] = {
        "model": model_name,
        "response_format": "verbose_json",
    }
    if iso_lang:
        form_data["language"] = iso_lang

    headers = {"Authorization": f"Bearer {api_key}"}
    files = {"file": (safe_filename, audio_bytes, resolved_mime)}

    t0 = time.time()
    try:
        resp = requests.post(
            endpoint,
            headers=headers,
            files=files,
            data=form_data,
            timeout=timeout_seconds,
        )
    except requests.Timeout as exc:
        logger.warning("Groq Whisper transcription timed out after %.1fs (model=%s).", timeout_seconds, model_name)
        raise GroqTimeoutError(
            f"Voice transcription timed out after {timeout_seconds:.0f}s. Please try a shorter recording or type your message."
        ) from exc
    except requests.RequestException as exc:
        logger.warning("Groq Whisper network failure: %s", _redact_api_key(str(exc), api_key))
        raise GroqServiceError(
            "Unable to reach the transcription service right now. Please retry or type your message.",
            status_code=502,
            retryable=True,
        ) from exc

    status_code = int(getattr(resp, "status_code", 502))
    if status_code >= 400:
        err_detail = ""
        try:
            err_json = resp.json()
            if isinstance(err_json, dict):
                err_obj = err_json.get("error")
                if isinstance(err_obj, dict):
                    err_detail = str(err_obj.get("message") or "")
                elif err_obj:
                    err_detail = str(err_obj)
        except Exception:
            err_detail = ""
        err_detail = _redact_api_key(err_detail, api_key)[:200]
        logger.warning("Groq Whisper returned HTTP %s (model=%s): %s", status_code, model_name, err_detail or "error")

        if status_code in (401, 403):
            raise GroqAuthError("Transcription service authentication failed. Please contact the administrator.")
        if status_code == 413:
            raise GroqPayloadTooLargeError("Audio recording is too large for transcription. Please record a shorter clip.")
        if status_code == 429:
            raise GroqRateLimitError(
                "Voice transcription rate limit reached. Please wait a few seconds before trying again or type your message."
            )
        if status_code in (408, 504):
            raise GroqTimeoutError("Voice transcription timed out. Please try a shorter recording or type your message.")
        if status_code == 400:
            raise AudioValidationError(
                "Audio could not be processed. Please try recording again in a supported format.",
                status_code=400,
            )
        if status_code >= 500:
            raise GroqUnavailableError("Voice transcription service is temporarily unavailable. Please retry or type your message.")
        raise GroqServiceError("Voice transcription failed. Please retry or type your message.", status_code=502)

    try:
        payload = resp.json() if hasattr(resp, "json") else {}
    except Exception as exc:
        raise GroqServiceError("Transcription service returned an invalid response.", status_code=502) from exc

    if not isinstance(payload, dict):
        raise GroqServiceError("Transcription service returned an unexpected response format.", status_code=502)

    text = str(payload.get("text") or "").strip()
    detected_lang = payload.get("language") or iso_lang or None
    raw_duration = payload.get("duration")
    duration_seconds = None
    if isinstance(raw_duration, (int, float)) and raw_duration >= 0:
        duration_seconds = round(float(raw_duration), 2)

    elapsed = round(time.time() - t0, 2)
    logger.info(
        "Groq Whisper transcription succeeded in %.2fs (model=%s, bytes=%d, chars=%d).",
        elapsed,
        model_name,
        len(audio_bytes),
        len(text),
    )

    return {
        "text": text,
        "transcription": text,
        "model": model_name,
        "language": detected_lang,
        "duration_seconds": duration_seconds,
        "provider": "groq_whisper",
        "counted_as_llm_tokens": False,
        "audio_persisted": False,
    }
