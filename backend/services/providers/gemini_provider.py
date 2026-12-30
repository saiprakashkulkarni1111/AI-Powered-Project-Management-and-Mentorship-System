"""
Google Gemini Provider Adapter (Official `google-genai` SDK).
Supports native structured JSON mode, native function/tool calling, reasoning (`thoughts_token_count`)
accounting, finish-reason truncation detection, bounded retries, and cached client pooling.
Never logs or exposes GEMINI_API_KEY.
"""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from typing import Any, Optional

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
)
from services.token_usage_service import (
    empty_usage,
    extract_usage_metadata,
    report_llm_call_to_active_tracker,
)

logger = logging.getLogger("Aetheris.GeminiProvider")

DEFAULT_GEMINI_MODEL = "gemini-3.1-flash-lite"
_client_cache: dict[str, Any] = {}


def get_gemini_api_key() -> str:
    val = os.getenv("GEMINI_API_KEY") or getattr(Config, "GEMINI_API_KEY", None) or ""
    cleaned = str(val).strip()
    if cleaned.lower().startswith("your_gemini"):
        return ""
    return cleaned


def get_gemini_model_name(override: Optional[str] = None) -> str:
    val = override or os.getenv("GEMINI_MODEL") or getattr(Config, "GEMINI_MODEL", None) or DEFAULT_GEMINI_MODEL
    return str(val).strip() or DEFAULT_GEMINI_MODEL


def is_configured() -> bool:
    return bool(get_gemini_api_key())


def get_gemini_client():
    api_key = get_gemini_api_key()
    if not api_key:
        raise LLMUnavailableError(
            "GEMINI_API_KEY is not configured in backend/.env. Set GEMINI_API_KEY to enable Gemini.",
            provider="gemini",
        )
    cached = _client_cache.get(api_key)
    if cached is not None:
        return cached
    try:
        from google import genai
    except ImportError as exc:
        raise LLMUnavailableError(
            "google-genai SDK is not installed. Run: pip install google-genai",
            provider="gemini",
        ) from exc
    client = genai.Client(api_key=api_key)
    _client_cache[api_key] = client
    return client


def _translate_gemini_error(exc: Exception, model_name: str) -> LLMProviderError:
    if isinstance(exc, LLMProviderError):
        return exc
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    msg = str(exc)
    lower = msg.lower()

    if status_code in (401, 403) or "api_key_invalid" in lower or "permission_denied" in lower or "unauthenticated" in lower:
        return LLMAuthError(
            f"Gemini authentication failed (HTTP {status_code or 401}). Verify GEMINI_API_KEY in backend/.env.",
            provider="gemini",
        )
    if status_code == 429 or "resource_exhausted" in lower or "rate limit" in lower or "quota" in lower:
        return LLMRateLimitError(
            f"Gemini API rate limit/quota exceeded for '{model_name}'. Falling back if enabled.",
            provider="gemini",
        )
    if isinstance(exc, TimeoutError) or status_code in (408, 504) or "deadline" in lower or "timed out" in lower:
        return LLMTimeoutError(
            f"Gemini request timed out for model '{model_name}'.",
            provider="gemini",
        )
    if status_code == 404 or "not_found" in lower or "model not found" in lower:
        return LLMProviderError(
            f"Gemini model '{model_name}' not found. Verify GEMINI_MODEL in backend/.env.",
            provider="gemini",
            status_code=502,
            retryable=True,
        )
    if status_code in (500, 502, 503) or "unavailable" in lower or "overloaded" in lower:
        return LLMUnavailableError(
            f"Gemini service temporarily unavailable ({model_name}).",
            provider="gemini",
        )
    return LLMProviderError(
        f"Gemini API error ({model_name}): {msg[:240]}",
        provider="gemini",
        status_code=502,
        retryable=True,
    )


def _extract_finish_reason(response: Any) -> Optional[str]:
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return None
    fr = getattr(candidates[0], "finish_reason", None)
    if fr is None:
        return None
    raw = str(getattr(fr, "name", fr)).strip().lower()
    if "." in raw:
        raw = raw.split(".")[-1]
    return raw


def _tag_usage_gemini(usage: Optional[dict[str, Any]], model_name: str, latency_ms: int) -> dict[str, Any]:
    out = dict(usage or empty_usage())
    out["provider"] = "gemini"
    out.setdefault("reasoning_tokens", 0)
    out.setdefault("retry_count", 0)
    out.setdefault("fallback_used", False)
    out["latency_ms"] = latency_ms
    by_provider = dict(out.get("by_provider") or {})
    by_provider["gemini"] = {
        "prompt_tokens": int(out.get("prompt_tokens") or 0),
        "completion_tokens": int(out.get("completion_tokens") or 0),
        "reasoning_tokens": int(out.get("reasoning_tokens") or 0),
        "total_tokens": int(out.get("total_tokens") or 0),
        "calls": int(out.get("calls") or 0),
        "usage_available": bool(out.get("usage_available", False)),
    }
    out["by_provider"] = by_provider
    breakdown = []
    for item in out.get("call_breakdown") or []:
        if isinstance(item, dict):
            entry = dict(item)
            entry.setdefault("provider", "gemini")
            entry.setdefault("model", model_name)
            entry.setdefault("latency_ms", latency_ms)
            breakdown.append(entry)
    out["call_breakdown"] = breakdown
    return out


def _convert_messages_to_gemini(
    system_instruction: Optional[str],
    user_content: Optional[str],
    messages: Optional[list[dict[str, Any]]],
) -> tuple[Optional[str], Any]:
    from google.genai import types

    sys_parts: list[str] = []
    if system_instruction and system_instruction.strip():
        sys_parts.append(system_instruction.strip())

    if not messages:
        return ("\n\n".join(sys_parts) or None), (user_content or "")

    contents: list[Any] = []
    for msg in messages:
        role = str(msg.get("role") or "user").strip().lower()
        content_text = str(msg.get("content") or "")
        if role == "system":
            if content_text.strip():
                sys_parts.append(content_text.strip())
            continue
        if role == "assistant":
            parts = []
            if content_text:
                parts.append(types.Part.from_text(text=content_text))
            for tc in msg.get("tool_calls") or []:
                fn = tc.get("function") or {}
                fn_name = str(fn.get("name") or "")
                raw_args = fn.get("arguments") or "{}"
                try:
                    args_dict = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except Exception:
                    args_dict = {}
                if fn_name:
                    parts.append(types.Part.from_function_call(name=fn_name, args=args_dict))
            if parts:
                contents.append(types.Content(role="model", parts=parts))
            continue
        if role == "tool":
            fn_name = str(msg.get("name") or "tool_result")
            try:
                parsed = json.loads(content_text) if isinstance(content_text, str) else content_text
                resp_obj = parsed if isinstance(parsed, dict) else {"result": parsed}
            except Exception:
                resp_obj = {"result": content_text}
            contents.append(
                types.Content(
                    role="user",
                    parts=[types.Part.from_function_response(name=fn_name, response=resp_obj)],
                )
            )
            continue
        if content_text:
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text=content_text)]))

    if not contents and user_content:
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=str(user_content))]))
    return ("\n\n".join(sys_parts) or None), contents


def _convert_tools_to_gemini(tools: list[dict[str, Any]]) -> list[Any]:
    from google.genai import types

    decls = []
    for tool in tools or []:
        if not isinstance(tool, dict):
            continue
        fn = tool.get("function") or tool
        name = str(fn.get("name") or "").strip()
        if not name:
            continue
        desc = str(fn.get("description") or "").strip()
        params = fn.get("parameters") or {"type": "object", "properties": {}}
        decls.append(
            types.FunctionDeclaration(
                name=name,
                description=desc,
                parameters_json_schema=params,
            )
        )
    return [types.Tool(function_declarations=decls)] if decls else []


def generate_structured(
    *,
    system_instruction: str,
    user_content: str,
    model_name: Optional[str] = None,
    messages: Optional[list[dict[str, str]]] = None,
    temperature: float = 0.2,
    max_completion_tokens: Optional[int] = None,
    response_json_schema: Optional[dict[str, Any]] = None,
    notify_active_tracker: bool = True,
) -> LLMResponse:
    from google.genai import types

    resolved_model = get_gemini_model_name(model_name)
    client = get_gemini_client()
    default_max = int(getattr(Config, "GEMINI_DEFAULT_MAX_OUTPUT_TOKENS", 4096))
    max_out = max(256, int(max_completion_tokens)) if max_completion_tokens else default_max
    # Gemini models handle much larger outputs natively than Groq's 8k TPM cap; ensure JSON headroom
    if max_completion_tokens and max_completion_tokens < default_max:
        max_out = min(default_max, max(max_completion_tokens, 2048))

    sys_text, contents = _convert_messages_to_gemini(system_instruction, user_content, messages)
    cfg_kwargs: dict[str, Any] = {
        "response_mime_type": "application/json",
        "temperature": temperature,
        "max_output_tokens": max_out,
    }
    if sys_text:
        cfg_kwargs["system_instruction"] = sys_text
    if response_json_schema:
        cfg_kwargs["response_json_schema"] = response_json_schema

    max_retries = max(0, int(getattr(Config, "GEMINI_RETRY_ATTEMPTS", 2)))
    t0 = time.perf_counter()
    response = None
    last_exc: Optional[Exception] = None

    for attempt in range(max_retries + 1):
        try:
            response = client.models.generate_content(
                model=resolved_model,
                contents=contents,
                config=types.GenerateContentConfig(**cfg_kwargs),
            )
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            # Drop optional response_json_schema if rejected by model/schema dialect
            if "response_json_schema" in cfg_kwargs and "schema" in str(exc).lower():
                cfg_kwargs.pop("response_json_schema", None)
                continue
            translated = _translate_gemini_error(exc, resolved_model)
            if not translated.retryable or isinstance(translated, (LLMAuthError, LLMRateLimitError)):
                raise translated from exc
            if attempt < max_retries:
                time.sleep(min(2.0, 0.5 * (2 ** attempt)))
                continue
            raise translated from exc

    if response is None:
        raise _translate_gemini_error(last_exc or RuntimeError("Gemini returned no response."), resolved_model)

    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    if notify_active_tracker:
        raw_usage = report_llm_call_to_active_tracker(response, model_name=resolved_model, provider="gemini")
    else:
        raw_usage = extract_usage_metadata(response, model_name=resolved_model, provider="gemini")
    tagged_usage = _tag_usage_gemini(raw_usage, resolved_model, latency_ms)

    finish_reason = _extract_finish_reason(response)
    text = getattr(response, "text", None) or ""
    if not text and getattr(response, "candidates", None):
        cand = response.candidates[0]
        parts = getattr(getattr(cand, "content", None), "parts", None) or []
        text = "".join(str(getattr(p, "text", "") or "") for p in parts)

    logger.info(
        "Gemini response received in %dms from '%s' (finish_reason=%s, prompt=%s, completion=%s, total=%s).",
        latency_ms,
        resolved_model,
        finish_reason or "unknown",
        tagged_usage.get("prompt_tokens", 0),
        tagged_usage.get("completion_tokens", 0),
        tagged_usage.get("total_tokens", 0),
    )

    if finish_reason in ("max_tokens", "length"):
        raise LLMTruncatedError(
            f"Gemini response was truncated before completing JSON output "
            f"(model='{resolved_model}', completion_tokens={tagged_usage.get('completion_tokens', 0)}, "
            f"finish_reason='{finish_reason}').",
            provider="gemini",
            usage=tagged_usage,
            model_used=resolved_model,
            finish_reason=finish_reason,
        )

    if not text.strip():
        raise LLMProviderError(
            f"Gemini returned an empty response (model='{resolved_model}').",
            provider="gemini",
            status_code=502,
            retryable=True,
            usage=tagged_usage,
            model_used=resolved_model,
        )

    return LLMResponse(
        text=text,
        model=resolved_model,
        provider="gemini",
        usage=tagged_usage,
        finish_reason=finish_reason or "stop",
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
    notify_active_tracker: bool = True,
) -> LLMToolResponse:
    from google.genai import types

    resolved_model = get_gemini_model_name(model_name)
    client = get_gemini_client()
    sys_text, contents = _convert_messages_to_gemini(None, None, messages)
    gemini_tools = _convert_tools_to_gemini(tools) if tool_choice != "none" else []

    cfg_kwargs: dict[str, Any] = {
        "temperature": temperature,
        "max_output_tokens": max(256, int(max_tokens or 1536)),
    }
    if sys_text:
        cfg_kwargs["system_instruction"] = sys_text
    if gemini_tools:
        cfg_kwargs["tools"] = gemini_tools

    t0 = time.perf_counter()
    try:
        response = client.models.generate_content(
            model=resolved_model,
            contents=contents,
            config=types.GenerateContentConfig(**cfg_kwargs),
        )
    except Exception as exc:
        raise _translate_gemini_error(exc, resolved_model) from exc

    latency_ms = int(round((time.perf_counter() - t0) * 1000))
    if notify_active_tracker:
        raw_usage = report_llm_call_to_active_tracker(response, model_name=resolved_model, provider="gemini")
    else:
        raw_usage = extract_usage_metadata(response, model_name=resolved_model, provider="gemini")
    tagged_usage = _tag_usage_gemini(raw_usage, resolved_model, latency_ms)

    text_parts: list[str] = []
    tool_calls: list[dict[str, Any]] = []
    cands = getattr(response, "candidates", None) or []
    if cands and getattr(cands[0], "content", None):
        for p in getattr(cands[0].content, "parts", None) or []:
            pt = getattr(p, "text", None)
            if pt:
                text_parts.append(str(pt))
            fc = getattr(p, "function_call", None)
            if fc and getattr(fc, "name", None):
                args_dict = dict(getattr(fc, "args", None) or {})
                tool_calls.append({
                    "id": f"gem_call_{uuid.uuid4().hex[:8]}",
                    "type": "function",
                    "function": {
                        "name": str(fc.name),
                        "arguments": json.dumps(args_dict),
                    },
                })

    msg = {
        "role": "assistant",
        "content": "\n".join(text_parts).strip(),
        "tool_calls": tool_calls,
    }
    return LLMToolResponse(
        message=msg,
        model=resolved_model,
        provider="gemini",
        usage=tagged_usage,
        finish_reason=_extract_finish_reason(response) or ("tool_calls" if tool_calls else "stop"),
        latency_ms=latency_ms,
    )
