"""Backwards-compatibility shim delegating legacy service imports to centralized `services.groq_service`."""

from services.groq_service import (  # noqa: F401
    GroqAuthError as GeminiAuthError,
    GroqRateLimitError as GeminiRateLimitError,
    GroqServiceError as GeminiServiceError,
    GroqTimeoutError as GeminiTimeoutError,
    GroqUnavailableError as GeminiUnavailableError,
    generate_skill_questions,
    generate_skill_questions_with_usage,
    generate_structured_completion,
    generate_structured_completion_with_usage,
    get_groq_client as get_gemini_client,
)
