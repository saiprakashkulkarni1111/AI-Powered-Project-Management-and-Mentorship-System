import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Config
from services.gemini_service import get_gemini_client

print(f"Model configured: {Config.GEMINI_MODEL}")
print(f"API Key present: {bool(Config.GEMINI_API_KEY)}")
if Config.GEMINI_API_KEY:
    masked = Config.GEMINI_API_KEY[:4] + "..." + Config.GEMINI_API_KEY[-4:]
    print(f"Key pattern: {masked}")

client = get_gemini_client()
target_model = "gemini-3.8-flash"
print(f"Testing model: {target_model}")
try:
    response = client.models.generate_content(
        model=target_model,
        contents="Say hello and respond in JSON: {\"status\": \"ok\"}"
    )
    print("SUCCESS: Live Gemini response received:")
    print(response.text)
except Exception as e:
    print(f"ERROR: {type(e).__name__}: {e}")
