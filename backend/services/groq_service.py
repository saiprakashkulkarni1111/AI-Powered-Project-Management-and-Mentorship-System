"""Centralized Groq AI Service for all AETHERIS Agents.

Handles client pooling, retry/backoff, fallback model discovery, strict JSON parsing,
Pydantic validation, domain exception mapping, and single-count token usage tracking.
"""

import json
import logging
import os
import re
import time
from typing import Any, Optional

import groq
from groq import Groq
from pydantic import BaseModel, ValidationError as PydanticValidationError

from config import Config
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


class GroqAuthError(GroqServiceError):
    """401/403 authentication error."""

    def __init__(self, message: str = "Invalid or unauthorized Groq API key."):
        super().__init__(message, status_code=401, retryable=False)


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

    if isinstance(exc, groq.RateLimitError) or status_code == 429 or "rate limit" in lower:
        return GroqRateLimitError(
            f"Groq API rate limit exceeded ({model_name}). Please wait a moment and retry."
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


def _is_retryable_unavailable(exc: Exception) -> bool:
    if isinstance(exc, GroqServiceError):
        return exc.status_code == 503
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status_code == 503 or isinstance(exc, groq.InternalServerError):
        return True
    lower = str(exc).lower()
    if status_code in (401, 403, 404, 429):
        return False
    return "503" in lower or "service unavailable" in lower or "temporarily unavailable" in lower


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


def _parse_json_object(raw_text: str) -> dict[str, Any]:
    if not raw_text or not str(raw_text).strip():
        raise GroqServiceError("Groq AI returned an empty response.", status_code=502)
    cleaned = str(raw_text).strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        # Attempt brace slice recovery if prose surrounded JSON object
        brace_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if brace_match:
            try:
                parsed = json.loads(brace_match.group(0))
            except json.JSONDecodeError as inner_exc:
                raise GroqServiceError("Groq AI returned malformed JSON output. Please retry.", status_code=502) from inner_exc
        else:
            raise GroqServiceError("Groq AI returned malformed JSON output. Please retry.", status_code=502) from exc
    if not isinstance(parsed, dict):
        raise GroqServiceError("Groq AI output must be a JSON object.", status_code=502)
    return parsed


def _execute_chat_completion(
    client: Any,
    model_name: str,
    chat_messages: list[dict[str, str]],
    timeout_seconds: float,
    temperature: float = 0.2,
    use_json_mode: bool = True,
) -> Any:
    kwargs: dict[str, Any] = {
        "model": model_name,
        "messages": chat_messages,
        "temperature": temperature,
        "timeout": timeout_seconds,
    }
    if use_json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    try:
        return client.chat.completions.create(**kwargs)
    except groq.BadRequestError as bad_req:
        if use_json_mode and "json" in str(bad_req).lower():
            kwargs.pop("response_format", None)
            return client.chat.completions.create(**kwargs)
        raise


def generate_structured_completion_with_usage(
    system_instruction: str,
    user_content: str,
    model_name: Optional[str] = None,
    *,
    messages: Optional[list[dict[str, str]]] = None,
    temperature: float = 0.2,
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

    for attempt in range(max_retries + 1):
        try:
            response = _execute_chat_completion(
                client,
                primary_model,
                chat_messages,
                timeout_seconds=timeout_seconds,
                temperature=temperature,
            )
            used_model = primary_model
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            if _is_retryable_unavailable(exc) and attempt < max_retries:
                delay = backoff_base * (2 ** attempt)
                logger.warning("Groq primary model '%s' unavailable on attempt %d; retrying in %.1fs...", primary_model, attempt + 1, delay)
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
                    chat_messages,
                    timeout_seconds=timeout_seconds,
                    temperature=temperature,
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

    raw_text = _extract_response_content(response)
    logger.info(
        "Groq response received in %.2fs from '%s' (prompt=%s, completion=%s, total=%s).",
        elapsed,
        used_model,
        usage.get("prompt_tokens", 0),
        usage.get("completion_tokens", 0),
        usage.get("total_tokens", 0),
    )

    if not raw_text or not raw_text.strip():
        raise GroqServiceError(f"Groq API returned an empty response for model '{used_model}'.", status_code=502)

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
