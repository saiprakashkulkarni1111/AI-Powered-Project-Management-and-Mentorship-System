"""Feasibility analysis schema validation & latency test (Groq-migrated with opt-in live benchmarks)."""

import json
import os
import sys
import time

import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from agents.feasibility_agent import FeasibilityAgent, load_feasibility_prompt  # noqa: E402
from config import Config  # noqa: E402
from schemas.feasibility_schema import FeasibilityAnalysisInput, FeasibilityVerdict, RawAgentFeasibilityOutput  # noqa: E402


SAMPLE_SUBMISSION = {
    "project_id": "proj_speed_bench_01",
    "student_id": "stu_speed_bench_01",
    "project_title": "AI Phishing Detection System",
    "problem_statement": "Detect fraudulent URLs and clone websites using machine learning and lexical feature extraction.",
    "domain": "Cybersecurity",
    "student_skills": ["Python", "Scikit-Learn"],
    "team_size": 3,
    "duration_weeks": 12,
    "hours_per_week": 15,
}


def test_feasibility_prompt_and_groq_pipeline_mocked_speed(monkeypatch):
    """Offline test validating prompt loading, RawAgentFeasibilityOutput parsing, weighting, and fast execution."""
    system_prompt = load_feasibility_prompt()
    assert len(system_prompt) > 100

    mock_payload = json.dumps({
        "verdict": "feasible",
        "refined_problem_statement": "Automated ML phishing URL classifier using lexical features and Random Forest.",
        "strengths": ["Clear defensive utility", "Well-defined feature extraction scope"],
        "concerns": ["Needs deduplicated benign/phishing splits"],
        "suggested_changes": ["Add cross-validation on unseen domains"],
        "clarifying_questions": [],
        "category_scores": {
            "technical_feasibility": 8.5,
            "skill_alignment": 8.0,
            "timeline_feasibility": 8.5,
            "resource_availability": 9.0,
        },
        "category_explanations": {
            "technical_feasibility": "Standard supervised ML URL pipeline is well-established.",
            "skill_alignment": "Team skills match Python and Scikit-Learn.",
            "timeline_feasibility": "12 weeks with 3 students at 15 hrs/wk is ample.",
            "resource_availability": "Open phishing corpora are freely accessible.",
        },
        "skill_gaps": ["Model calibration"],
        "learning_requirements": ["Stratified URL splitting"],
        "critical_blockers": [],
        "missing_information": [],
        "reanalysis_summary": "Initial analysis passed.",
        "recommended_adjustments": [],
    })

    monkeypatch.setattr(
        "agents.feasibility_agent.generate_structured_completion",
        lambda **_kwargs: mock_payload,
    )

    t0 = time.perf_counter()
    agent = FeasibilityAgent()
    raw_input = FeasibilityAnalysisInput(**SAMPLE_SUBMISSION)
    report = agent.analyze(raw_input)
    elapsed = time.perf_counter() - t0

    assert report.verdict == FeasibilityVerdict.FEASIBLE
    assert report.feasibility_score == pytest.approx(round(0.30 * 8.5 + 0.25 * 8.0 + 0.25 * 8.5 + 0.20 * 9.0, 1), rel=1e-3)
    assert elapsed < 2.0


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_GROQ_TESTS") != "1" or not (os.getenv("GROQ_API_KEY") or getattr(Config, "GROQ_API_KEY", None)),
    reason="Opt-in live Groq speed test. Set RUN_LIVE_GROQ_TESTS=1 and GROQ_API_KEY to execute.",
)
def test_live_groq_feasibility_speed():
    """Opt-in live benchmark against configured Groq primary model."""
    t0 = time.perf_counter()
    agent = FeasibilityAgent()
    report = agent.analyze(FeasibilityAnalysisInput(**SAMPLE_SUBMISSION))
    elapsed = time.perf_counter() - t0

    assert report.verdict in set(FeasibilityVerdict)
    assert elapsed < float(getattr(Config, "FEASIBILITY_ANALYSIS_TIMEOUT", 240))


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_GEMINI_TESTS") != "1" or not (os.getenv("GEMINI_API_KEY") or getattr(Config, "GEMINI_API_KEY", None)),
    reason="Opt-in legacy Gemini compatibility benchmark. Set RUN_LIVE_GEMINI_TESTS=1 and GEMINI_API_KEY to execute.",
)
def test_live_gemini_feasibility_speed_optional():
    """Opt-in legacy Gemini latency benchmark kept strictly conditional on Gemini credentials."""
    from google import genai
    from google.genai import types

    api_key = os.getenv("GEMINI_API_KEY") or getattr(Config, "GEMINI_API_KEY", None)
    model_name = os.getenv("GEMINI_MODEL") or getattr(Config, "GEMINI_MODEL", "gemini-2.5-flash")
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=20000))
    system_prompt = load_feasibility_prompt()

    t0 = time.perf_counter()
    res = client.models.generate_content(
        model=model_name,
        contents=json.dumps(SAMPLE_SUBMISSION),
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            temperature=0.2,
        ),
    )
    elapsed = time.perf_counter() - t0
    validated = RawAgentFeasibilityOutput(**json.loads(res.text))
    assert validated.verdict is not None
    assert elapsed < 30.0
