"""
Dedicated Google Gemini API Service for the AETHERIS Documentation Generation Agent.

Isolation guarantees:
- Uses ONLY DOCUMENTATION_GEMINI_API_KEY and DOCUMENTATION_GEMINI_MODEL.
- NEVER falls back to the shared GEMINI_API_KEY or GEMINI_MODEL.
- Completely independent from backend/services/gemini_service.py and existing agents.
- Never silently substitutes mock responses in production.
- Extracts exact token usage metadata (prompt, completion, thoughts, total) per API call.
"""

from dataclasses import dataclass
import logging
import os
import time
from typing import Any, Dict, Optional, Tuple

from google import genai
from google.genai import types
from google.genai.errors import APIError

from config import Config

logger = logging.getLogger("Aetheris.DocumentationGemini")

_PLACEHOLDER_KEYS = {
    "",
    "your_documentation_gemini_api_key_here",
    "your_gemini_api_key_here",
}

# Module-level cached client keyed by (api_key, timeout_seconds)
_doc_client_cache: Dict[Tuple[str, int], genai.Client] = {}


class DocumentationGeminiError(Exception):
    """Base exception for Documentation Agent Gemini failures."""

    def __init__(self, message: str, status_code: int = 500, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class DocumentationGeminiConfigError(DocumentationGeminiError):
    """503 configuration error when DOCUMENTATION_GEMINI_API_KEY is missing or invalid."""

    def __init__(
        self,
        message: str = (
            "DOCUMENTATION_GEMINI_API_KEY is not configured. "
            "Set DOCUMENTATION_GEMINI_API_KEY in backend/.env (shared GEMINI_API_KEY is intentionally not used)."
        ),
    ):
        super().__init__(message, status_code=503, retryable=False)


class DocumentationGeminiTimeoutError(DocumentationGeminiError):
    """504 timeout error."""

    def __init__(self, message: str = "Documentation Gemini request timed out."):
        super().__init__(message, status_code=504, retryable=True)


class DocumentationGeminiUnavailableError(DocumentationGeminiError):
    """503 temporary service unavailability error."""

    def __init__(self, message: str = "Documentation Gemini service is temporarily unavailable."):
        super().__init__(message, status_code=503, retryable=True)


class DocumentationGeminiRateLimitError(DocumentationGeminiError):
    """429 quota or rate limit error."""

    def __init__(self, message: str = "Documentation Gemini API rate limit exceeded."):
        super().__init__(message, status_code=429, retryable=True)


class DocumentationGeminiAuthError(DocumentationGeminiError):
    """401/403 authentication failure."""

    def __init__(self, message: str = "Authentication failed with DOCUMENTATION_GEMINI_API_KEY."):
        super().__init__(message, status_code=401, retryable=False)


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


def get_documentation_gemini_api_key() -> str:
    """
    Resolves DOCUMENTATION_GEMINI_API_KEY strictly from its dedicated env/config setting.
    Never falls back to GEMINI_API_KEY.
    """
    if "DOCUMENTATION_GEMINI_API_KEY" in os.environ:
        raw_key = os.environ.get("DOCUMENTATION_GEMINI_API_KEY") or ""
    else:
        raw_key = getattr(Config, "DOCUMENTATION_GEMINI_API_KEY", None) or ""

    cleaned = str(raw_key).strip()
    if not cleaned or cleaned in _PLACEHOLDER_KEYS:
        raise DocumentationGeminiConfigError()
    return cleaned


def get_documentation_gemini_model(override_model: Optional[str] = None) -> str:
    """
    Resolves DOCUMENTATION_GEMINI_MODEL strictly from its dedicated env/config setting.
    Never falls back to shared GEMINI_MODEL.
    """
    if override_model and str(override_model).strip():
        return str(override_model).strip()
    if "DOCUMENTATION_GEMINI_MODEL" in os.environ and os.environ.get("DOCUMENTATION_GEMINI_MODEL", "").strip():
        return os.environ["DOCUMENTATION_GEMINI_MODEL"].strip()
    configured = getattr(Config, "DOCUMENTATION_GEMINI_MODEL", None) or "gemini-3.1-flash-lite"
    return str(configured).strip() or "gemini-3.1-flash-lite"


def get_documentation_timeout_seconds() -> int:
    raw = os.environ.get("DOCUMENTATION_GEMINI_TIMEOUT_SECONDS") or getattr(
        Config, "DOCUMENTATION_GEMINI_TIMEOUT_SECONDS", 180
    )
    try:
        return max(10, int(raw))
    except (TypeError, ValueError):
        return 180


def get_documentation_retry_attempts() -> int:
    raw = os.environ.get("DOCUMENTATION_GEMINI_RETRY_ATTEMPTS") or getattr(
        Config, "DOCUMENTATION_GEMINI_RETRY_ATTEMPTS", 2
    )
    try:
        return max(0, min(5, int(raw)))
    except (TypeError, ValueError):
        return 2


def get_documentation_backoff_base() -> float:
    raw = os.environ.get("DOCUMENTATION_GEMINI_BACKOFF_BASE_SECONDS") or getattr(
        Config, "DOCUMENTATION_GEMINI_BACKOFF_BASE_SECONDS", 1.0
    )
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return 1.0


def get_documentation_gemini_client() -> genai.Client:
    """Returns a cached Google GenAI client dedicated exclusively to the Documentation Agent."""
    api_key = get_documentation_gemini_api_key()
    timeout_seconds = get_documentation_timeout_seconds()
    cache_key = (api_key, timeout_seconds)

    if cache_key not in _doc_client_cache:
        timeout_ms = timeout_seconds * 1000
        logger.info(
            "Initializing dedicated Documentation Gemini client (timeout=%ss / %sms)...",
            timeout_seconds,
            timeout_ms,
        )
        _doc_client_cache[cache_key] = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
    return _doc_client_cache[cache_key]


def extract_usage_metadata(response: Any) -> Dict[str, int]:
    """Safely extracts token counts from a google-genai response object."""
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "thoughts_tokens": 0,
            "total_tokens": 0,
        }

    def _int_attr(attr: str) -> int:
        val = getattr(usage, attr, None)
        if val is None and isinstance(usage, dict):
            val = usage.get(attr)
        try:
            return max(0, int(val or 0))
        except (TypeError, ValueError):
            return 0

    prompt_tokens = _int_attr("prompt_token_count")
    completion_tokens = _int_attr("candidates_token_count")
    thoughts_tokens = _int_attr("thoughts_token_count")
    total_tokens = _int_attr("total_token_count")
    if total_tokens == 0 and (prompt_tokens or completion_tokens or thoughts_tokens):
        total_tokens = prompt_tokens + completion_tokens + thoughts_tokens

    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "thoughts_tokens": thoughts_tokens,
        "total_tokens": total_tokens,
    }


def _classify_api_error(api_err: APIError, target_model: str, elapsed_s: float, timeout_s: int) -> DocumentationGeminiError:
    code = getattr(api_err, "code", None)
    err_msg = str(api_err)

    if code == 504 or "DEADLINE_EXCEEDED" in err_msg:
        return DocumentationGeminiTimeoutError(
            f"Documentation Gemini request timed out after {elapsed_s}s ({target_model}, limit {timeout_s}s)."
        )
    if code == 503 or "503" in err_msg or "UNAVAILABLE" in err_msg:
        return DocumentationGeminiUnavailableError(
            f"Documentation Gemini service unavailable ({target_model}, HTTP {code or 503})."
        )
    if code == 429 or "RESOURCE_EXHAUSTED" in err_msg:
        return DocumentationGeminiRateLimitError(
            f"Documentation Gemini rate limit exceeded ({target_model})."
        )
    if code in (401, 403) or "PERMISSION_DENIED" in err_msg or "API_KEY_INVALID" in err_msg:
        return DocumentationGeminiAuthError(
            f"Authentication failed with DOCUMENTATION_GEMINI_API_KEY (HTTP {code or 401})."
        )
    return DocumentationGeminiError(
        f"Documentation Gemini API error ({code}): {err_msg}",
        status_code=code or 500,
        retryable=False,
    )


def generate_documentation_completion(
    system_instruction: str,
    user_content: str,
    model_name: Optional[str] = None,
    temperature: float = 0.25,
    max_retries: Optional[int] = None,
) -> DocumentationLLMResponse:
    """
    Executes a structured JSON completion via the dedicated Documentation Gemini client.
    Retries transient errors (429/503/504) with exponential backoff and returns both
    response text and exact token usage metadata.
    """
    client = get_documentation_gemini_client()
    target_model = get_documentation_gemini_model(model_name)
    timeout_seconds = get_documentation_timeout_seconds()
    retries = get_documentation_retry_attempts() if max_retries is None else max(0, max_retries)
    backoff_base = get_documentation_backoff_base()

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        response_mime_type="application/json",
        temperature=temperature,
    )

    last_error: Optional[Exception] = None
    for attempt in range(retries + 1):
        t0 = time.time()
        try:
            logger.info(
                "Dispatching Documentation Gemini call (model=%s, attempt=%d/%d)...",
                target_model,
                attempt + 1,
                retries + 1,
            )
            response = client.models.generate_content(
                model=target_model,
                contents=user_content,
                config=config,
            )
            elapsed_ms = max(1, int(round((time.time() - t0) * 1000)))
            text = getattr(response, "text", None)
            if not text or not str(text).strip():
                raise DocumentationGeminiError(
                    f"Documentation Gemini returned an empty response for model '{target_model}'.",
                    status_code=502,
                    retryable=True,
                )

            usage = extract_usage_metadata(response)
            return DocumentationLLMResponse(
                text=str(text),
                model=target_model,
                provider="google_gemini",
                prompt_tokens=usage["prompt_tokens"],
                completion_tokens=usage["completion_tokens"],
                thoughts_tokens=usage["thoughts_tokens"],
                total_tokens=usage["total_tokens"],
                latency_ms=elapsed_ms,
            )
        except APIError as api_err:
            elapsed_s = round(time.time() - t0, 2)
            classified = _classify_api_error(api_err, target_model, elapsed_s, timeout_seconds)
            last_error = classified
            if classified.retryable and attempt < retries:
                time.sleep(backoff_base * (2 ** attempt))
                continue
            raise classified from api_err
        except DocumentationGeminiError as doc_err:
            last_error = doc_err
            if doc_err.retryable and attempt < retries:
                time.sleep(backoff_base * (2 ** attempt))
                continue
            raise
        except Exception as exc:
            elapsed_s = round(time.time() - t0, 2)
            err_msg = str(exc)
            if "timeout" in err_msg.lower() or "deadline" in err_msg.lower():
                classified_exc = DocumentationGeminiTimeoutError(
                    f"Documentation Gemini request timed out after {elapsed_s}s ({target_model})."
                )
            else:
                classified_exc = DocumentationGeminiError(
                    f"Failed to communicate with Documentation Gemini ({target_model}): {err_msg}",
                    status_code=500,
                    retryable=False,
                )
            last_error = classified_exc
            if classified_exc.retryable and attempt < retries:
                time.sleep(backoff_base * (2 ** attempt))
                continue
            raise classified_exc from exc

    raise last_error or DocumentationGeminiError("Documentation Gemini request failed.")
