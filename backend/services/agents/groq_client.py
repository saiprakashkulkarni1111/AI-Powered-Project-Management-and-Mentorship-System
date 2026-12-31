import json
import os
from typing import TypeVar

from google import genai
from pydantic import BaseModel, ValidationError


ModelT = TypeVar("ModelT", bound=BaseModel)
DEFAULT_MODEL = "gemini-3.5-flash-lite"


def run_structured_agent(
    instruction: str,
    context: dict,
    output_model: type[ModelT],
    model_override: str | None = None,
) -> dict:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is required to run project agents.")

    model = model_override or os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=(
            f"{instruction}\n\n"
            "Return only data matching the requested JSON schema.\n"
            f"Context:\n{json.dumps(context, ensure_ascii=False, default=str)}"
        ),
        config={
            "response_mime_type": "application/json",
            "response_json_schema": output_model.model_json_schema(),
        },
    )

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, output_model):
        return parsed.model_dump()
    if isinstance(parsed, BaseModel):
        parsed = parsed.model_dump()
    if parsed is None:
        text = getattr(response, "text", None)
        if not text:
            raise RuntimeError("Gemini returned an empty structured response.")
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as error:
            raise RuntimeError("Gemini returned invalid JSON.") from error

    try:
        return output_model.model_validate(parsed).model_dump()
    except (ValidationError, TypeError) as error:
        raise RuntimeError("Gemini response did not match the required schema.") from error