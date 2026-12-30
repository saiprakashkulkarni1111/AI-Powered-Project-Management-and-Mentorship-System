"""
Backwards-compatibility wrapper for legacy `services.gemini_service` imports.

Restores real Google Gemini execution via `services.providers.gemini_provider` and
centralized dual-provider routing via `services.llm_provider_router` while keeping
every legacy symbol name intact for existing callers.
"""

from services.llm_types import (  # noqa: F401
    LLMAuthError as GeminiAuthError,
    LLMRateLimitError as GeminiRateLimitError,
    LLMProviderError as GeminiServiceError,
    LLMTimeoutError as GeminiTimeoutError,
    LLMUnavailableError as GeminiUnavailableError,
)
from services.providers.gemini_provider import (  # noqa: F401
    get_gemini_api_key,
    get_gemini_client,
    get_gemini_model_name,
    is_configured as is_gemini_configured,
)
from services.llm_provider_router import call_routed_structured_legacy  # noqa: F401


def generate_structured_completion_with_usage(
    system_instruction: str,
    user_content: str,
    model_name=None,
    **kwargs,
):
    return call_routed_structured_legacy(
        agent="feasibility_agent",
        system_instruction=system_instruction,
        user_content=user_content,
        model_name=model_name,
        **kwargs,
    )


def generate_structured_completion(
    system_instruction: str,
    user_content: str,
    model_name=None,
    **kwargs,
) -> str:
    text, _usage, _model = generate_structured_completion_with_usage(
        system_instruction=system_instruction,
        user_content=user_content,
        model_name=model_name,
        **kwargs,
    )
    return text
