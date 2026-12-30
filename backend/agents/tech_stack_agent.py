"""
Technology Stack Recommendation Agent for AETHERIS (Shared Groq + Pydantic Validation).

Evaluates project domain, problem description, student & team skills, academic level,
project duration, budget, available resources, constraints, feasibility report, and
scope report to recommend a complete, structured academic technology stack.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Dict, Optional

from config import Config
from schemas.tech_stack_schema import TechStackRecommendationReport
from services.groq_service import (
    GroqServiceError,
    GroqTruncatedError,
    GroqUnavailableError,
    generate_structured_completion_with_usage as _default_ts_generate_structured,
    get_groq_api_key,
    get_groq_model_name,
)

generate_structured_completion_with_usage = _default_ts_generate_structured
from services.token_usage_service import empty_usage, merge_usage
from services.token_budget_manager import (
    estimate_messages_tokens,
    get_cumulative_tpm_tracker,
    get_effective_reasoning_effort,
    get_groq_tpm_limit,
    get_rate_limit_max_wait_seconds,
)

logger = logging.getLogger("Aetheris.TechStackAgent")


def load_tech_stack_prompt() -> str:
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    prompt_path = os.path.join(base_dir, "prompts", "tech_stack_prompt.txt")
    if os.path.exists(prompt_path):
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()
    return "You are the AETHERIS Technology Stack Recommendation Agent. Return strict JSON."


def _parse_json_object(raw_text: str) -> Dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw_text or "").strip(), flags=re.IGNORECASE)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if not match:
            raise ValueError("Tech Stack Agent response did not contain valid JSON.")
        parsed = json.loads(match.group(0))
    if not isinstance(parsed, dict):
        raise ValueError("Tech Stack Agent response must be a JSON object.")
    return parsed


def _get_tech_stack_max_completion_tokens() -> int:
    ceiling = int(getattr(Config, "TECH_STACK_MAX_COMPLETION_CEILING", 3600))
    raw = os.getenv("TECH_STACK_MAX_COMPLETION_TOKENS") or getattr(Config, "TECH_STACK_MAX_COMPLETION_TOKENS", 2600)
    try:
        return max(1200, min(ceiling, int(raw)))
    except (TypeError, ValueError):
        return min(ceiling, 2600)


def _sanitize_context_json(data: Any) -> str:
    raw = json.dumps(data, separators=(",", ":"), default=str)
    return raw.replace("</PROJECT_CONTEXT>", "[ESCAPED]").replace("</PREFERENCES>", "[ESCAPED]")


class TechStackRecommendationAgent:
    AGENT_NAME = "Tech Stack Recommendation Agent"

    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name
        self.system_prompt = load_tech_stack_prompt()

    @staticmethod
    def is_configured() -> bool:
        key = get_groq_api_key()
        return bool(key) and "your_groq_api_key" not in key.lower() and not getattr(Config, "DEMO_MODE", False)

    def recommend_stack(
        self,
        context: Dict[str, Any],
        *,
        preferences: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Generate Pydantic-validated structured tech stack recommendations via shared Groq."""
        if not self.is_configured():
            raise GroqUnavailableError("GROQ_API_KEY is missing or DEMO_MODE is active.")

        proj = context.get("project") or {}
        compact_ctx = {
            "project_title": proj.get("project_title") or proj.get("title") or "Academic Project",
            "domain": proj.get("domain") or "Software Engineering",
            "problem_statement": str(proj.get("problem_statement") or proj.get("description") or "")[:900],
            "academic_level": proj.get("academic_level") or context.get("academic_level") or "Undergraduate",
            "duration_weeks": proj.get("duration_weeks") or proj.get("total_weeks") or 12,
            "team_size": proj.get("team_size") or len(context.get("team_skills") or []) or 1,
            "student_skills": (context.get("student_skills") or [])[:15],
            "student_skill_profile": context.get("student_skill_profile"),
            "team_skills": (context.get("team_skills") or [])[:18],
            "team_profiles": [
                {"role": m.get("role"), "skills": (m.get("skills") or [])[:6]}
                for m in (context.get("team_profiles") or [])[:6]
            ],
            "budget": (preferences or {}).get("budget") or proj.get("budget") or "Free / Open-source student tier preferred",
            "available_resources": (proj.get("available_resources") or [])[:10],
            "constraints": (proj.get("constraints") or [])[:10],
            "preferred_technologies": (proj.get("preferred_technologies") or proj.get("selected_technologies") or [])[:10],
            "feasibility_verdict": (context.get("feasibility") or {}).get("verdict"),
            "feasibility_concerns": ((context.get("feasibility") or {}).get("concerns") or [])[:4],
            "scope_requirements": ((context.get("scope") or {}).get("functional_requirements") or [])[:6],
            "required_concepts": ((context.get("scope") or {}).get("required_concepts") or [])[:6],
        }

        user_prompt = (
            "<PROJECT_CONTEXT>\n"
            + _sanitize_context_json(compact_ctx)
            + "\n</PROJECT_CONTEXT>\n"
            + (
                f"<PREFERENCES>\n{_sanitize_context_json(preferences)}\n</PREFERENCES>\n"
                if preferences
                else ""
            )
            + "Recommend a tailored, feasible technology stack JSON matching the required schema."
        )

        resolved_model = str(self.model_name or get_groq_model_name()).strip()
        ceiling = int(getattr(Config, "TECH_STACK_MAX_COMPLETION_CEILING", 3600))
        tpm_limit = get_groq_tpm_limit()
        est_prompt = estimate_messages_tokens([
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": user_prompt},
        ])
        max_comp = _get_tech_stack_max_completion_tokens()
        if tpm_limit >= 4000:
            max_comp = min(max_comp, max(1800, tpm_limit - est_prompt - 600))

        tracker = get_cumulative_tpm_tracker()
        est_tokens = est_prompt + max_comp
        wait_sec = tracker.seconds_until_capacity(est_tokens, tpm_limit)
        if wait_sec > 0:
            max_wait = get_rate_limit_max_wait_seconds()
            if wait_sec <= max_wait:
                import time
                time.sleep(wait_sec)
            else:
                raise GroqServiceError(
                    f"Shared Groq TPM capacity constrained; retry in ~{wait_sec:.1f}s.",
                    status_code=429,
                    retryable=True,
                )

        # Bounded retry if response hits finish_reason='length' (accounts for reasoning tokens on gpt-oss models).
        # Note: generate_structured_completion_with_usage already reports each call's usage to any active tracker.
        total_usage = empty_usage()
        raw_text = ""
        model_used = resolved_model
        active_prompt = user_prompt
        active_max_comp = max_comp
        for attempt in range(2):
            try:
                if generate_structured_completion_with_usage is not _default_ts_generate_structured:
                    raw_text, call_usage, model_used = generate_structured_completion_with_usage(
                        self.system_prompt,
                        active_prompt,
                        model_name=resolved_model,
                        temperature=0.2 if attempt > 0 else 0.25,
                        max_completion_tokens=active_max_comp,
                        reasoning_effort=get_effective_reasoning_effort(resolved_model),
                    )
                else:
                    from services.llm_provider_router import call_routed_structured_legacy
                    raw_text, call_usage, model_used = call_routed_structured_legacy(
                        agent="tech_stack_agent",
                        system_instruction=self.system_prompt,
                        user_content=active_prompt,
                        model_name=resolved_model,
                        temperature=0.2 if attempt > 0 else 0.25,
                        max_completion_tokens=active_max_comp,
                        reasoning_effort=get_effective_reasoning_effort(resolved_model),
                        notify_active_tracker=True,
                    )
                norm_call_usage = dict(call_usage or empty_usage())
                if norm_call_usage.get("total_tokens", 0) > 0 and not norm_call_usage.get("calls"):
                    norm_call_usage["calls"] = 1
                total_usage = merge_usage(total_usage, norm_call_usage)
                break
            except GroqTruncatedError as trunc_err:
                total_usage = merge_usage(total_usage, trunc_err.usage or empty_usage())
                if attempt >= 1:
                    raise
                active_max_comp = min(ceiling, max(2400, active_max_comp + 900))
                if tpm_limit >= 4000:
                    active_max_comp = min(active_max_comp, max(2000, tpm_limit - est_prompt - 400))
                active_prompt = (
                    user_prompt
                    + "\nKeep rationales, pros/cons, and alternatives concise (1 short sentence each) "
                    "so the complete JSON fits comfortably within the output limit."
                )
                logger.warning(
                    "Tech Stack response truncated at %s completion tokens; retrying once with max_completion_tokens=%d.",
                    trunc_err.usage.get("completion_tokens", 0),
                    active_max_comp,
                )

        usage = total_usage
        parsed = _parse_json_object(raw_text)
        validated = TechStackRecommendationReport.model_validate(parsed)

        # Derive flat core list if model omitted or returned empty core stack
        report_dict = validated.model_dump()
        if not report_dict.get("recommended_core_stack"):
            flat: list[str] = []
            seen: set[str] = set()
            for cat in report_dict.get("categories") or []:
                for tech in cat.get("technologies") or []:
                    clean = str(tech).strip()
                    if clean and clean.lower() not in seen:
                        seen.add(clean.lower())
                        flat.append(clean)
            report_dict["recommended_core_stack"] = flat[:10]

        return {
            "report": report_dict,
            "model_used": model_used,
            "usage": usage,
        }
