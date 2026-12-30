"""
Risk Assessment and Mitigation Agent for AETHERIS (Ported to Python + Shared Groq).

Preserves the teammate's risk methodology:
- Structured categories (Technical, Security, Schedule, Resource, Architecture, Compliance, Scope, Dependency)
- Likelihood (1..5) and Impact (1..5) inputs with deterministic Python score (L * I) & severity tiers
- Explicit scenario & progress/blocker-driven identification
- Monitoring summary & priority action analysis
- Reassessment with context updates
- Clear labeling of AI-predicted risks vs confirmed MongoDB project blockers
"""

import json
import logging
import os
import re
from typing import Any, Dict, List, Optional

from config import Config
from schemas.risk_schema import normalize_category, validate_likelihood_impact
from services.groq_service import (
    GroqServiceError,
    GroqTruncatedError,
    generate_structured_completion_with_usage as _default_risk_generate_structured,
    get_groq_api_key,
    get_groq_model_name,
)

generate_structured_completion_with_usage = _default_risk_generate_structured
from services.token_usage_service import empty_usage, merge_usage
from services.token_budget_manager import (
    estimate_messages_tokens,
    get_cumulative_tpm_tracker,
    get_effective_reasoning_effort,
    get_groq_tpm_limit,
    get_rate_limit_max_wait_seconds,
)

logger = logging.getLogger("Aetheris.RiskAssessmentAgent")


def load_risk_prompt() -> str:
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    prompt_path = os.path.join(base_dir, "prompts", "risk_assessment_prompt.txt")
    if os.path.exists(prompt_path):
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()
    return "You are the AETHERIS Risk Assessment and Mitigation Agent. Output strictly valid JSON."


def _parse_json_payload(raw_text: str) -> Any:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw_text or "").strip(), flags=re.IGNORECASE)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", cleaned)
        if not match:
            raise ValueError("Risk Agent response did not contain valid JSON.")
        return json.loads(match.group(1))


def _escape_tags(data: Any) -> str:
    raw = json.dumps(data, separators=(",", ":"), default=str)
    for tag in ("</PROJECT_CONTEXT>", "</SCENARIO>", "</EXISTING_RISK>"):
        raw = raw.replace(tag, "[ESCAPED]")
    return raw


def _get_risk_max_completion_tokens() -> int:
    ceiling = int(getattr(Config, "RISK_MAX_COMPLETION_CEILING", 3000))
    raw = os.getenv("RISK_MAX_COMPLETION_TOKENS") or getattr(Config, "RISK_MAX_COMPLETION_TOKENS", 2000)
    try:
        return max(600, min(ceiling, int(raw)))
    except (TypeError, ValueError):
        return min(ceiling, 2000)


class RiskAssessmentAgent:
    AGENT_NAME = "Risk Assessment Agent"

    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name
        self.system_prompt = load_risk_prompt()

    @staticmethod
    def _is_llm_available() -> bool:
        key = get_groq_api_key()
        return bool(key) and "your_groq_api_key" not in key.lower() and not getattr(Config, "DEMO_MODE", False)

    def _call_groq_json(self, user_prompt: str, max_completion_override: Optional[int] = None) -> tuple[Any, str, dict[str, Any]]:
        resolved_model = str(self.model_name or get_groq_model_name()).strip()
        ceiling = int(getattr(Config, "RISK_MAX_COMPLETION_CEILING", 3000))
        max_comp = max_completion_override or _get_risk_max_completion_tokens()

        est_prompt = estimate_messages_tokens([
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": user_prompt},
        ])
        tracker = get_cumulative_tpm_tracker()
        tpm_limit = get_groq_tpm_limit()
        wait_sec = tracker.seconds_until_capacity(est_prompt + max_comp, tpm_limit)
        if wait_sec > 0 and wait_sec <= get_rate_limit_max_wait_seconds():
            import time
            time.sleep(wait_sec)

        # Bounded retry on finish_reason='length' with escalated completion budget
        # (even if RISK_MAX_COMPLETION_TOKENS=1400 is set in backend/.env).
        total_usage = empty_usage()
        active_prompt = user_prompt
        active_max_comp = max_comp
        for attempt in range(2):
            try:
                if generate_structured_completion_with_usage is not _default_risk_generate_structured:
                    raw_text, call_usage, used_model = generate_structured_completion_with_usage(
                        system_instruction=self.system_prompt,
                        user_content=active_prompt,
                        model_name=resolved_model,
                        temperature=0.2,
                        max_completion_tokens=active_max_comp,
                        reasoning_effort=get_effective_reasoning_effort(resolved_model),
                    )
                else:
                    from services.llm_provider_router import call_routed_structured_legacy
                    raw_text, call_usage, used_model = call_routed_structured_legacy(
                        agent="risk_assessment_agent",
                        system_instruction=self.system_prompt,
                        user_content=active_prompt,
                        model_name=resolved_model,
                        temperature=0.2,
                        max_completion_tokens=active_max_comp,
                        reasoning_effort=get_effective_reasoning_effort(resolved_model),
                        notify_active_tracker=True,
                    )
                total_usage = merge_usage(total_usage, call_usage or empty_usage())
                return _parse_json_payload(raw_text), used_model, total_usage
            except GroqTruncatedError as trunc_err:
                total_usage = merge_usage(total_usage, trunc_err.usage or empty_usage())
                if attempt >= 1:
                    raise
                active_max_comp = min(ceiling, max(2200, active_max_comp + 800))
                active_prompt = (
                    user_prompt
                    + "\nKeep descriptions and mitigations concise (1 sentence each) so the complete JSON finishes cleanly."
                )
                logger.warning(
                    "Risk Assessment response truncated at %s completion tokens; retrying once with max_completion_tokens=%d.",
                    trunc_err.usage.get("completion_tokens", 0),
                    active_max_comp,
                )
        raise GroqTruncatedError("Risk Assessment response truncated after retry.", usage=total_usage)

    @staticmethod
    def _compact_context(context: Dict[str, Any]) -> Dict[str, Any]:
        proj = context.get("project") or {}
        blockers = context.get("blockers") or []
        overdue = context.get("overdue_tasks") or []
        existing_risks = context.get("existing_risks") or []
        return {
            "project_id": proj.get("project_id") or proj.get("id"),
            "project_title": proj.get("project_title") or proj.get("title"),
            "domain": proj.get("domain"),
            "academic_level": proj.get("academic_level"),
            "duration_weeks": proj.get("duration_weeks", 12),
            "team_size": proj.get("team_size", 1),
            "problem_statement": str(proj.get("problem_statement") or "")[:500],
            "tech_stack": (
                proj.get("selected_technologies")
                or proj.get("preferred_technologies")
                or []
            )[:12],
            "team_skills": list(
                dict.fromkeys(
                    [str(s).strip() for s in (proj.get("student_skills") or []) if str(s).strip()]
                    + [
                        str(sk).strip()
                        for m in (proj.get("team_profiles") or [])
                        if isinstance(m, dict)
                        for sk in (m.get("skills") or [])
                        if str(sk).strip()
                    ]
                )
            )[:16],
            "student_skill_profile": context.get("student_skill_profile"),
            "feasibility_concerns": (context.get("feasibility_concerns") or [])[:5],
            "confirmed_blockers": [
                {"title": b.get("title"), "severity": b.get("severity")}
                for b in blockers[:5]
            ],
            "delayed_tasks": [
                {"id": t.get("id"), "title": t.get("title"), "due_date": t.get("due_date")}
                for t in overdue[:5]
            ],
            "existing_risk_titles": [r.get("title") for r in existing_risks[:10]],
        }

    def assess_project_risks(
        self,
        context: Dict[str, Any],
        scenario: str = "",
        *,
        allow_heuristic_fallback: Optional[bool] = None,
    ) -> Dict[str, Any]:
        compact_ctx = self._compact_context(context)
        use_fallback = (
            getattr(Config, "DEMO_MODE", False)
            if allow_heuristic_fallback is None
            else allow_heuristic_fallback
        )

        if self._is_llm_available() or not use_fallback:
            prompt_lines = [
                "MODE: ASSESS",
                "<PROJECT_CONTEXT>",
                _escape_tags(compact_ctx),
                "</PROJECT_CONTEXT>",
            ]
            if scenario.strip():
                prompt_lines.extend([
                    "<SCENARIO>",
                    _escape_tags({"scenario": scenario.strip()}),
                    "</SCENARIO>",
                    "Identify 2-3 concrete new risks specific to this scenario across relevant categories. Do not repeat existing_risk_titles.",
                ])
            else:
                prompt_lines.append(
                    "Identify 3 high-signal project risks grounded in project details, tech stack, timeline, delayed tasks, and blockers. Do not repeat existing_risk_titles."
                )

            try:
                parsed, used_model, usage = self._call_groq_json("\n".join(prompt_lines))
                raw_items = parsed.get("risks") if isinstance(parsed, dict) else parsed
                if not isinstance(raw_items, list) or not raw_items:
                    raise ValueError("Risk Agent returned empty risk list.")

                validated_risks = []
                for item in raw_items[:5]:
                    if not isinstance(item, dict) or not item.get("title"):
                        continue
                    l_val, i_val = validate_likelihood_impact(
                        int(item.get("likelihood") or 3),
                        int(item.get("impact") or 3),
                    )
                    validated_risks.append({
                        "title": str(item["title"]).strip(),
                        "category": normalize_category(item.get("category")),
                        "description": str(item.get("description") or item["title"]).strip(),
                        "likelihood": l_val,
                        "impact": i_val,
                        "mitigations": [
                            str(m).strip() for m in (item.get("mitigations") or [])[:4] if str(m).strip()
                        ] or ["Review mitigation plan with advisor"],
                        "relevant_task_ids": [str(x) for x in (item.get("relevant_task_ids") or []) if x],
                        "relevant_milestone_ids": [str(x) for x in (item.get("relevant_milestone_ids") or []) if x],
                    })

                if not validated_risks:
                    raise ValueError("Risk Agent produced zero valid risk items.")

                return {
                    "risks": validated_risks,
                    "engine": used_model,
                    "provider": "groq",
                    "usage": usage,
                }
            except GroqServiceError:
                if not use_fallback:
                    raise

        return {
            "risks": self._heuristic_assess_risks(compact_ctx, scenario=scenario),
            "engine": "deterministic-heuristic",
            "provider": "local",
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0},
        }

    def monitor_project_risks(
        self,
        context: Dict[str, Any],
        risks: List[Dict[str, Any]],
        summary_stats: Dict[str, Any],
    ) -> Dict[str, Any]:
        unresolved = [r for r in risks if r.get("status") != "resolved"]
        if unresolved and self._is_llm_available():
            compact_risks = [
                f"[{r.get('severity')} {r.get('score')}/25 | {r.get('status')}] {r.get('title')}"
                for r in unresolved[:8]
            ]
            prompt = "\n".join([
                "MODE: MONITOR",
                "<PROJECT_CONTEXT>",
                _escape_tags({
                    "project_title": (context.get("project") or {}).get("project_title"),
                    "risk_index": summary_stats.get("risk_index", 0),
                    "unresolved_risks": compact_risks,
                }),
                "</PROJECT_CONTEXT>",
                "Return JSON monitor summary.",
            ])
            try:
                parsed, used_model, usage = self._call_groq_json(prompt, max_completion_override=512)
                if isinstance(parsed, dict) and parsed.get("summary"):
                    return {
                        "status_label": str(parsed.get("status_label") or summary_stats.get("status_label") or "Watch"),
                        "summary": str(parsed["summary"]),
                        "alerts": [str(a) for a in (parsed.get("alerts") or [])[:5]],
                        "priority_action": str(parsed.get("priority_action") or ""),
                        "risk_index": summary_stats.get("risk_index", 0),
                        "unresolved_count": summary_stats.get("unresolved", 0),
                        "critical_count": summary_stats.get("unresolved_critical", 0),
                        "high_count": summary_stats.get("unresolved_high", 0),
                        "engine": used_model,
                        "usage": usage,
                    }
            except (GroqServiceError, ValueError) as exc:
                logger.warning("Risk monitoring LLM fallback to deterministic summary: %s", exc)

        # Deterministic monitor summary fallback
        top_risk = unresolved[0] if unresolved else None
        alerts = []
        crit = summary_stats.get("unresolved_critical", 0)
        if crit > 0:
            alerts.append(f"{crit} Critical risk(s) require immediate mitigation.")
        stale_high = [r for r in unresolved if r.get("status") == "open" and int(r.get("score") or 0) >= 10]
        if stale_high:
            alerts.append(f"{len(stale_high)} High/Critical risk(s) are still open with no mitigation started.")
        if not unresolved:
            alerts.append("All tracked risks are resolved. Monitor again when scope or deadlines shift.")

        proj_name = (context.get("project") or {}).get("project_title") or "Project"
        first_step = ""
        if top_risk and (top_risk.get("mitigations") or []):
            first_step = top_risk["mitigations"][0].get("text", "")

        return {
            "status_label": summary_stats.get("status_label", "Healthy"),
            "summary": (
                f"Monitoring {len(unresolved)} unresolved risk(s) for {proj_name}. "
                f"Highest exposure: \"{top_risk.get('title')}\" (Score {top_risk.get('score')}/25)."
                if top_risk
                else f"All tracked risks for {proj_name} are resolved."
            ),
            "alerts": alerts,
            "priority_action": (
                f"Move \"{top_risk.get('title')}\" to mitigating and complete: {first_step or 'first mitigation step'}."
                if top_risk
                else "Run a risk scan before major milestone reviews."
            ),
            "risk_index": summary_stats.get("risk_index", 0),
            "unresolved_count": summary_stats.get("unresolved", 0),
            "critical_count": crit,
            "high_count": summary_stats.get("unresolved_high", 0),
            "engine": "deterministic-monitor",
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0},
        }

    def reassess_single_risk(
        self,
        context: Dict[str, Any],
        existing_risk: Dict[str, Any],
        reason: str = "",
    ) -> Dict[str, Any]:
        compact_ctx = self._compact_context(context)
        prompt = "\n".join([
            "MODE: REASSESS",
            "<PROJECT_CONTEXT>",
            _escape_tags(compact_ctx),
            "</PROJECT_CONTEXT>",
            "<EXISTING_RISK>",
            _escape_tags({
                "title": existing_risk.get("title"),
                "category": existing_risk.get("category"),
                "likelihood": existing_risk.get("likelihood"),
                "impact": existing_risk.get("impact"),
                "status": existing_risk.get("status"),
                "completed_mitigations": [
                    m.get("text") for m in (existing_risk.get("mitigations") or []) if m.get("done")
                ],
                "reason": reason or "Scheduled progress/mitigation reassessment",
            }),
            "</EXISTING_RISK>",
            "Reassess likelihood (1..5), impact (1..5), description, and any remaining mitigation steps.",
        ])
        parsed, used_model, usage = self._call_groq_json(prompt, max_completion_override=800)
        if not isinstance(parsed, dict):
            raise ValueError("Reassessment response was not valid JSON object.")
        l_val, i_val = validate_likelihood_impact(
            int(parsed.get("likelihood") or existing_risk.get("likelihood") or 3),
            int(parsed.get("impact") or existing_risk.get("impact") or 3),
        )
        return {
            "likelihood": l_val,
            "impact": i_val,
            "description": str(parsed.get("description") or existing_risk.get("description") or "").strip(),
            "mitigations": [str(m).strip() for m in (parsed.get("mitigations") or [])[:4] if str(m).strip()],
            "reassessment_note": str(parsed.get("reassessment_note") or reason or "Reassessed against current project posture."),
            "engine": used_model,
            "usage": usage,
        }

    @staticmethod
    def _heuristic_assess_risks(compact_ctx: Dict[str, Any], scenario: str = "") -> List[Dict[str, Any]]:
        """Deterministic fallback grounded strictly in compact project attributes (used in DEMO_MODE)."""
        proj_name = compact_ctx.get("project_title") or "Project"
        techs = ", ".join(compact_ctx.get("tech_stack") or []) or "Configured stack"
        text = f"{proj_name} {compact_ctx.get('problem_statement', '')} {techs} {scenario}".lower()
        existing = {str(t).strip().lower() for t in (compact_ctx.get("existing_risk_titles") or [])}
        candidates: List[Dict[str, Any]] = []

        if scenario.strip():
            is_sec = bool(re.search(r"auth|jwt|token|secret|xss|sql|inject|payment|webhook|cors|encrypt", text))
            is_perf = bool(re.search(r"scale|latency|slow|cache|index|db|mongo|memory|timeout|queue|load", text))
            is_sched = bool(re.search(r"deadline|delay|week|sprint|scope|launch|deliver", text))
            candidates.append({
                "title": (
                    "Security & Input Validation Exposure"
                    if is_sec
                    else "Database & Throughput Bottleneck"
                    if is_perf
                    else "Delivery Timeline & Scope Compression"
                    if is_sched
                    else f"Scenario Risk: {scenario.strip()[:52]}"
                ),
                "category": "Security" if is_sec else "Technical" if is_perf else "Schedule" if is_sched else "Architecture",
                "description": f'Targeted assessment for "{scenario.strip()}" within {proj_name} ({techs}).',
                "likelihood": 4 if (is_sec or is_sched) else 3,
                "impact": 5 if is_sec else 4,
                "mitigations": [
                    "Define strict acceptance and failure-mode tests for this scenario",
                    "Add structured logging, rate limits, and graceful error recovery",
                    "Review mitigation trade-offs with Conversational Mentor before merging",
                ],
            })
        else:
            if re.search(r"auth|login|user|payment|api|jwt|flask", text):
                candidates.append({
                    "title": "Authentication & API Input Exposure",
                    "category": "Security",
                    "description": f"API endpoints in {proj_name} require strict schema validation, auth guards, and rate limiting.",
                    "likelihood": 4,
                    "impact": 5,
                    "mitigations": [
                        "Enforce Pydantic input validation on all request payloads",
                        "Verify student ownership and session authentication on every route",
                        "Audit API error handlers so secrets or stack traces are never exposed",
                    ],
                })
            if re.search(r"mongo|atlas|database|sql|data|real-time|ml", text):
                candidates.append({
                    "title": "Data Consistency & Query Latency Drift",
                    "category": "Technical",
                    "description": f"Growing collections or heavy model operations in {techs} risk higher response latency.",
                    "likelihood": 4,
                    "impact": 4,
                    "mitigations": [
                        "Maintain compound MongoDB Atlas indexes for common project queries",
                        "Keep payloads compact and paginate large history lists",
                        "Benchmark critical endpoints under realistic test volume",
                    ],
                })
            candidates.append({
                "title": f"Timeline Pressure ({compact_ctx.get('duration_weeks', 12)} Weeks, Team of {compact_ctx.get('team_size', 1)})",
                "category": "Schedule",
                "description": "Integration testing and academic report preparation can compress late in the project window.",
                "likelihood": 3,
                "impact": 4,
                "mitigations": [
                    "Freeze core scope requirements prior to final integration sprint",
                    "Run automated unit & regression tests continuously",
                    "Reserve dedicated milestone buffer for defect triage and documentation",
                ],
            })

        return [c for c in candidates if c["title"].strip().lower() not in existing][:3] or candidates[:2]
