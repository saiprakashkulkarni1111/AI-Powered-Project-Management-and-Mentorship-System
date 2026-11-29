import sys
import os
import time
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Config
from google import genai
from google.genai import types
from schemas.feasibility_schema import RawAgentFeasibilityOutput
from agents.feasibility_agent import load_feasibility_prompt

client = genai.Client(
    api_key=Config.GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=20000)
)

system_prompt = load_feasibility_prompt()
sample_submission = """
<STUDENT_SUBMISSION>
{
  "project_title": "AI Phishing Detection System",
  "problem_statement": "Detect fraudulent URLs and clone websites using machine learning and lexical feature extraction.",
  "domain": "Cybersecurity",
  "student_skills": ["Python", "Scikit-Learn"],
  "team_size": 3,
  "duration_weeks": 12,
  "available_hours_per_week": 15
}
</STUDENT_SUBMISSION>
"""

print("Testing full feasibility analysis on gemini-3.1-flash-lite...", flush=True)
t0 = time.time()
try:
    config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        response_mime_type="application/json",
        temperature=0.2,
    )
    res = client.models.generate_content(
        model="gemini-3.1-flash-lite",
        contents=sample_submission,
        config=config
    )
    dur = time.time() - t0
    print(f"Call completed in {dur:.2f}s!")
    parsed = json.loads(res.text)
    validated = RawAgentFeasibilityOutput(**parsed)
    print(f"Validation SUCCESS! Verdict: {validated.verdict}, Scores: {validated.category_scores}")
except Exception as e:
    print(f"FAILED in {time.time()-t0:.2f}s: {type(e).__name__}: {e}")
