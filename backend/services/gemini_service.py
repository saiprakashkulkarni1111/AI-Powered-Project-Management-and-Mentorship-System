
import json
import logging
import time
from typing import Optional
from google import genai
from google.genai import types
from google.genai.errors import APIError, ServerError, ClientError

from config import Config

logger = logging.getLogger(__name__)

# Module-level cached client singleton
_gemini_client: Optional[genai.Client] = None


class GeminiServiceError(Exception):
    """Base exception for Gemini service failures."""
    def __init__(self, message: str, status_code: int = 500, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class GeminiTimeoutError(GeminiServiceError):
    """504 request timeout error when model takes longer than configured deadline."""
    def __init__(self, message: str = "Gemini API request timed out before the model could complete the analysis."):
        super().__init__(message, status_code=504, retryable=True)


class GeminiUnavailableError(GeminiServiceError):
    """503 high demand / service unavailable error."""
    def __init__(self, message: str = "Gemini AI service is currently unavailable or experiencing high traffic. Please retry shortly."):
        super().__init__(message, status_code=503, retryable=True)


class GeminiRateLimitError(GeminiServiceError):
    """429 quota / rate limit exceeded."""
    def __init__(self, message: str = "Gemini API rate limit exceeded. Please wait a moment before retrying."):
        super().__init__(message, status_code=429, retryable=True)


class GeminiAuthError(GeminiServiceError):
    """401 or 403 authentication error."""
    def __init__(self, message: str = "Invalid or unauthorized Gemini API key."):
        super().__init__(message, status_code=401, retryable=False)


def get_gemini_client() -> genai.Client:
    """
    Returns a cached Gemini client configured with configurable HTTP timeouts.
    Avoids client re-creation overhead on every agent execution.
    """
    global _gemini_client
    if not Config.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY is not configured in .env.")

    if _gemini_client is None:
        timeout_seconds = getattr(Config, "GEMINI_HTTP_TIMEOUT", 180)
        timeout_ms = timeout_seconds * 1000
        logger.info(f"Initializing persistent Google GenAI client (timeout={timeout_seconds}s / {timeout_ms}ms)...")
        _gemini_client = genai.Client(
            api_key=Config.GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=timeout_ms)
        )

    return _gemini_client


def generate_structured_completion(
    system_instruction: str,
    user_content: str,
    model_name: Optional[str] = None
) -> str:
    """
    Executes a structured completion using the Google GenAI SDK.
    Enforces JSON response mode and injects system instructions.
    - Exactly ONE API call per attempt (no blind duplicate fallback calls).
    - Measures duration and emits sanitized backend telemetry logs.
    - Accurately classifies 504 timeouts, 503 unavailable, 429 rate limits, and auth errors.
    """
    client = get_gemini_client()
    target_model = model_name or Config.GEMINI_MODEL or "gemini-3.1-flash-lite"
    timeout_seconds = getattr(Config, "GEMINI_HTTP_TIMEOUT", 180)

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        response_mime_type="application/json",
        temperature=0.2,
    )

    t0 = time.time()
    logger.info(f"Dispatching single Gemini API call (Model: '{target_model}', Configured Timeout: {timeout_seconds}s)...")

    try:
        response = client.models.generate_content(
            model=target_model,
            contents=user_content,
            config=config
        )
    except APIError as api_err:
        elapsed = round(time.time() - t0, 2)
        code = getattr(api_err, "code", None)
        err_msg = str(api_err)
        logger.error(f"Gemini APIError ({code}) after {elapsed}s: {err_msg}")

        if code == 504 or "DEADLINE_EXCEEDED" in err_msg:
            raise GeminiTimeoutError(
                f"Gemini API request timed out after {elapsed}s ({target_model}, limit {timeout_seconds}s). The model took too long to generate structured output."
            ) from api_err
        elif code == 503 or "503" in err_msg or "UNAVAILABLE" in err_msg:
            raise GeminiUnavailableError(
                f"Gemini AI service is temporarily unavailable ({target_model}, HTTP {code or 503}). Please retry in a few moments."
            ) from api_err
        elif code == 429 or "RESOURCE_EXHAUSTED" in err_msg:
            raise GeminiRateLimitError(
                f"Gemini API rate limit exceeded ({target_model}). Please retry in a few seconds."
            ) from api_err
        elif code in (401, 403) or "PERMISSION_DENIED" in err_msg:
            raise GeminiAuthError(
                f"Authentication failed with Gemini API key (HTTP {code or 401}). Please check GEMINI_API_KEY in backend/.env."
            ) from api_err
        else:
            raise GeminiServiceError(
                f"Gemini API returned error ({code}): {err_msg}",
                status_code=code or 500,
                retryable=False
            ) from api_err

    except Exception as exc:
        elapsed = round(time.time() - t0, 2)
        err_msg = str(exc)
        logger.error(f"Gemini network or client failure after {elapsed}s: {err_msg}")

        if "timeout" in err_msg.lower() or "deadline" in err_msg.lower():
            raise GeminiTimeoutError(
                f"Gemini request timed out after {elapsed}s ({target_model}, limit {timeout_seconds}s). Please retry."
            ) from exc

        raise GeminiServiceError(
            f"Failed to communicate with Gemini API ({target_model}): {err_msg}",
            status_code=500,
            retryable=False
        ) from exc

    elapsed = round(time.time() - t0, 2)
    logger.info(f"Gemini structured response successfully received in {elapsed}s from '{target_model}'.")

    if not response or not hasattr(response, "text") or not response.text:
        raise ValueError(f"Gemini API returned an empty response for model '{target_model}'.")

    return response.text


def generate_skill_questions(skill, count=10):

    if not skill or not skill.strip():
        raise ValueError("Skill name is required.")

    client = get_gemini_client()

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

    Return questions using this structure:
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

    response_schema = {
        "type": "object",
        "properties": {
            "questions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "q": {"type": "string"},
                        "o": {
                            "type": "array",
                            "items": {"type": "string"}
                        },
                        "a": {"type": "integer"},
                        "d": {"type": "string"},
                        "explanation": {"type": "string"}
                    },
                    "required": ["q", "o", "a", "d", "explanation"]
                }
            }
        },
        "required": ["questions"]
    }

    try:
        target_model = Config.GEMINI_MODEL or "gemini-3.1-flash-lite"
        raw_text = generate_structured_completion(
            system_instruction="You are an academic technical examiner. Output strictly valid JSON matching the requested schema.",
            user_content=prompt,
            model_name=target_model,
        )

        data = json.loads(raw_text)
        questions = data.get("questions", [])

        if len(questions) != count:
            raise ValueError("Unexpected number of generated questions.")

        for question in questions:
            if (
                not isinstance(question["q"], str)
                or not question["q"].strip()
                or not isinstance(question["o"], list)
                or len(question["o"]) != 4
                or not all(isinstance(option, str) and option.strip()
                           for option in question["o"])
                or type(question["a"]) is not int
                or question["a"] not in range(4)
            ):
                raise ValueError("Gemini generated an invalid question.")

            if question["d"] not in [
                "Beginner", "Intermediate", "Advanced"
            ]:
                question["d"] = "Intermediate"

        return questions

    except Exception as error:
        print("Gemini question generation error:", error)
        raise
