import os
import time
from google.genai.errors import APIError

def generate_with_fallback(client, contents, config=None):
    primary = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    fallbacks = [
        m.strip()
        for m in os.getenv(
            "GEMINI_FALLBACK_MODELS",
            "gemini-2.5-flash,gemini-2.5-flash-lite,gemini-3.5-flash-lite",
        ).split(",")
        if m.strip()
    ]
    models_to_try = list(dict.fromkeys([primary, *fallbacks]))
    last_error = None

    for model_name in models_to_try:
        for attempt in range(2):
            try:
                return client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
            except APIError as err:
                last_error = err
                if getattr(err, "code", None) in (429, 500, 502, 503, 504):
                    time.sleep(1.2 * (attempt + 1))
                    continue
                raise

    raise last_error
