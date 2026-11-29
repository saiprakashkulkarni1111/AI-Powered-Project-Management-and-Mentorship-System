import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Config
from google import genai
from google.genai import types

client = genai.Client(
    api_key=Config.GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=10000)
)

for m in ["gemini-3.5-flash", "gemini-3.1-flash-lite"]:
    t0 = time.time()
    try:
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.1
        )
        res = client.models.generate_content(
            model=m,
            contents='Return JSON: {"test": "ok", "model": "' + m + '"}',
            config=config
        )
        dur = time.time() - t0
        print(f"[{m}] SUCCESS ({dur:.2f}s): {res.text.strip()}")
    except Exception as e:
        dur = time.time() - t0
        print(f"[{m}] FAILED ({dur:.2f}s): {type(e).__name__}: {str(e)[:150]}")
