import json
import os
from typing import TypeVar

import httpx
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

from services.agents.usage_tracker import (
    AgentResult,
    AgentTextResult,
    usage_entry_from_response,
)


ModelT = TypeVar("ModelT", bound=BaseModel)
DEFAULT_MODEL = "gemini-3.5-flash-lite"
REQUEST_TIMEOUT_MS = 45_000
FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-3-flash-preview")
TRANSIENT_API_STATUS_CODES = {429, 500, 502, 503, 504}


def _model_candidates(model: str) -> tuple[str, ...]:
    candidates = [model]
    candidates.extend(
        fallback_model
        for fallback_model in FALLBACK_MODELS
        if fallback_model != model
    )
    return tuple(candidates)


def run_structured_agent(
    instruction: str,
    context: dict,
    output_model: type[ModelT],
    model_override: str | None = None,
    agent_name: str = "project_agent",
) -> dict:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Set GEMINI_API_KEY in environment variables.")

    model = (model_override or os.getenv("GEMINI_MODEL", DEFAULT_MODEL)).strip()
    model = model or DEFAULT_MODEL
    candidates = _model_candidates(model)
    schema = json.dumps(output_model.model_json_schema())
    system_instruction = (
        f"{instruction}\n\n"
        "Return only a JSON object matching this schema. Include every required "
        "field with the specified type.\n"
        f"JSON schema:\n{schema}"
    )
    payload_context = json.dumps(context, ensure_ascii=False, default=str)

    response = None
    last_api_error = None
    last_transport_error = None
    for candidate in candidates:
        try:
            with genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    timeout=REQUEST_TIMEOUT_MS,
                    retry_options=types.HttpRetryOptions(
                        attempts=3,
                        initial_delay=0.5,
                        max_delay=4.0,
                        http_status_codes=list(TRANSIENT_API_STATUS_CODES),
                    ),
                ),
            ) as client:
                response = client.models.generate_content(
                    model=candidate,
                    contents=f"Context:\n{payload_context}",
                    config={
                        "system_instruction": system_instruction,
                        "response_mime_type": "application/json",
                        "response_json_schema": output_model.model_json_schema(),
                    },
                )
            break
        except errors.APIError as error:
            last_api_error = error
            if error.code not in TRANSIENT_API_STATUS_CODES:
                break
        except httpx.TimeoutException as error:
            last_transport_error = error
        except httpx.TransportError as error:
            last_transport_error = error

    if response is None:
        if isinstance(last_api_error, errors.APIError):
            if last_api_error.code == 429:
                raise RuntimeError(
                    "Gemini rate limit exceeded (HTTP 429). Please retry shortly."
                ) from last_api_error
            raise RuntimeError(
                f"Gemini API request failed with HTTP {last_api_error.code}."
            ) from last_api_error
        if isinstance(last_transport_error, httpx.TimeoutException):
            raise RuntimeError("Gemini API request timed out.") from last_transport_error
        if isinstance(last_transport_error, httpx.TransportError):
            raise RuntimeError("Could not connect to the Gemini API.") from last_transport_error
        raise RuntimeError("Gemini API request failed.")

    try:
        parsed = getattr(response, "parsed", None)
    except ValueError as error:
        raise RuntimeError("Gemini returned an invalid structured response.") from error

    if isinstance(parsed, BaseModel):
        parsed = parsed.model_dump()
    if parsed is None:
        try:
            text = getattr(response, "text", None)
        except ValueError as error:
            raise RuntimeError(
                "Gemini returned an invalid structured response."
            ) from error
        if not text:
            raise RuntimeError("Gemini returned an empty structured response.")
        try:
            parsed = json.loads(text)
        except (json.JSONDecodeError, TypeError) as error:
            raise RuntimeError("Gemini returned invalid JSON.") from error

    try:
        parsed = output_model.model_validate(parsed).model_dump()
    except (ValidationError, TypeError) as error:
        raise RuntimeError(
            "Gemini response did not match the required schema."
        ) from error
    return AgentResult(
        parsed,
        [
            usage_entry_from_response(
                response,
                candidate,
                agent_name,
            )
        ],
    )


def transcribe_audio(audio_bytes: bytes, mime_type: str) -> str:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Set GEMINI_API_KEY in environment variables.")
    if not audio_bytes:
        raise RuntimeError("No audio was provided for transcription.")

    model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    response = None
    last_api_error = None
    last_transport_error = None
    for candidate in _model_candidates(model):
        try:
            with genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    timeout=REQUEST_TIMEOUT_MS,
                    retry_options=types.HttpRetryOptions(
                        attempts=3,
                        initial_delay=0.5,
                        max_delay=4.0,
                        http_status_codes=list(TRANSIENT_API_STATUS_CODES),
                    ),
                ),
            ) as client:
                response = client.models.generate_content(
                    model=candidate,
                    contents=[
                        "Transcribe the spoken words in this audio accurately. "
                        "Return only the words that were spoken, without commentary, "
                        "formatting, or a summary. Do not guess inaudible words.",
                        types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                    ],
                )
            break
        except errors.APIError as error:
            last_api_error = error
            if error.code not in TRANSIENT_API_STATUS_CODES:
                break
        except httpx.TimeoutException as error:
            last_transport_error = error
        except httpx.TransportError as error:
            last_transport_error = error

    if response is None:
        if isinstance(last_api_error, errors.APIError):
            if last_api_error.code == 429:
                raise RuntimeError(
                    "Gemini rate limit exceeded (HTTP 429). Please retry shortly."
                ) from last_api_error
            raise RuntimeError(
                f"Gemini audio transcription failed with HTTP {last_api_error.code}."
            ) from last_api_error
        if isinstance(last_transport_error, httpx.TimeoutException):
            raise RuntimeError("Gemini audio transcription timed out.") from last_transport_error
        if isinstance(last_transport_error, httpx.TransportError):
            raise RuntimeError("Could not connect to Gemini for audio transcription.") from last_transport_error
        raise RuntimeError("Gemini audio transcription failed.")

    try:
        transcript = response.text
    except ValueError as error:
        raise RuntimeError("Gemini returned an invalid audio transcription.") from error

    if not isinstance(transcript, str) or not transcript.strip():
        raise RuntimeError("Gemini returned an empty audio transcription.")
    return AgentTextResult(
        transcript.strip(),
        usage_entry_from_response(response, candidate, "voice_transcription"),
    )
