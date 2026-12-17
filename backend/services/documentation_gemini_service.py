"""
Compatibility Adapter for Documentation Agent LLM Imports.

Redirects legacy documentation Gemini wrapper symbols cleanly to the shared Groq
service (`services/documentation_llm_service.py`) without requiring any Gemini API key.
"""

from services.documentation_llm_service import (
    DocumentationLLMAuthError as DocumentationGeminiAuthError,
    DocumentationLLMConfigError as DocumentationGeminiConfigError,
    DocumentationLLMError as DocumentationGeminiError,
    DocumentationLLMPayloadError as DocumentationGeminiPayloadError,
    DocumentationLLMRateLimitError as DocumentationGeminiRateLimitError,
    DocumentationLLMResponse,
    DocumentationLLMTimeoutError as DocumentationGeminiTimeoutError,
    DocumentationLLMUnavailableError as DocumentationGeminiUnavailableError,
    generate_documentation_completion,
    get_documentation_llm_api_key as get_documentation_gemini_api_key,
    get_documentation_llm_model as get_documentation_gemini_model,
)

__all__ = [
    "DocumentationGeminiAuthError",
    "DocumentationGeminiConfigError",
    "DocumentationGeminiError",
    "DocumentationGeminiPayloadError",
    "DocumentationGeminiRateLimitError",
    "DocumentationGeminiTimeoutError",
    "DocumentationGeminiUnavailableError",
    "DocumentationLLMResponse",
    "generate_documentation_completion",
    "get_documentation_gemini_api_key",
    "get_documentation_gemini_model",
]
