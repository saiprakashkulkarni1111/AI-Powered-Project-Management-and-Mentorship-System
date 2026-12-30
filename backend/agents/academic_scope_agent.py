"""
Academic Scope Definition Agent.
Integrates the teammate's Reusable AI Scope Agent (ScopeDefinitionAgent,
ScopeClassificationEngine, SafetyCheckEngine, LangGraphWorkflow,
DomainKnowledgeManager, ResponseValidator) with Gemini structured curriculum synthesis
to generate grounded, strictly bounded Academic Scope Definition Reports.
"""

import json
import logging
import os
import re
from typing import Dict, Any, Optional, List

from pydantic import ValidationError

from config import Config
from schemas.scope_schema import AcademicScopeInput, AcademicScopeReport
from agents.reusable_scope_adapter import ReusableScopeAdapter
from services.groq_service import (
    generate_structured_completion as _default_scope_generate_structured,
    get_groq_model_name,
    GroqServiceError,
    GroqUnavailableError,
    GroqRateLimitError,
)

generate_structured_completion = _default_scope_generate_structured

logger = logging.getLogger(__name__)


def load_scope_prompt() -> str:
    """Loads the system prompt from prompts/scope_prompt.txt."""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    prompt_path = os.path.join(base_dir, "prompts", "scope_prompt.txt")
    if os.path.exists(prompt_path):
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()

    return (
        "You are an academic project mentor. Formulate an academic scope definition report. "
        "Strictly focus on required concepts without introducing unrelated domain topics. Output structured JSON."
    )


UNRELATED_DOMAIN_TAXONOMY = {
    "blockchain": ["blockchain", "smart contract", "ethereum", "solidity", "web3", "cryptocurrency", "tokenomics", "nft"],
    "robotics": ["robotics", "ros", "lidar", "servo motor", "kinematics", "quadcopter", "drone flight"],
    "quantum": ["quantum computing", "qubit", "qiskit", "quantum circuit"],
    "mobile_malware": ["android apk reverse engineering", "smali", "baseband exploit", "sim card cloning"]
}


class AcademicScopeAgent:
    """
    Academic Scope Definition Agent.
    Combines teammate's ReusableScopeAdapter pipeline with Gemini structured JSON generation.
    """

    def __init__(self, model_name: Optional[str] = None, db=None):
        self.model_name = model_name or get_groq_model_name()
        self.system_prompt = load_scope_prompt()
        self._db = db
        self._adapter: Optional[ReusableScopeAdapter] = None

    @property
    def adapter(self) -> ReusableScopeAdapter:
        if self._adapter is None:
            self._adapter = ReusableScopeAdapter(db=self._db)
        return self._adapter

    def format_feasibility_context(
        self, validated_input: AcademicScopeInput, teammate_eval: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Safely isolates upstream Feasibility Analysis results and teammate ScopeConfig
        boundaries within explicit XML tags.
        """
        payload: Dict[str, Any] = {
            "project_title": validated_input.project_title,
            "original_problem_statement": validated_input.original_problem_statement,
            "approved_problem_statement": validated_input.approved_problem_statement,
            "academic_level": validated_input.academic_level,
            "project_domain": validated_input.project_domain,
            "student_skills": validated_input.student_skills,
            "feasibility_score": validated_input.feasibility_score,
            "feasibility_verdict": validated_input.feasibility_verdict,
            "feasibility_recommendations": validated_input.feasibility_recommendations,
            "identified_risks": validated_input.identified_risks,
            "duration_weeks": validated_input.duration_weeks,
            "team_size": validated_input.team_size,
            "available_resources": validated_input.available_resources,
            "constraints": validated_input.constraints,
            "clarification_answers": validated_input.clarification_answers or {},
        }

        if teammate_eval:
            payload["scope_guardrails"] = {
                "domain_classification": teammate_eval.get("domain_classification"),
                "scope_classification_status": teammate_eval.get("scope_classification_status"),
                "restricted_topics": teammate_eval.get("restricted_topics", []),
                "safety_rules": teammate_eval.get("safety_rules_applied", []),
                "knowledge_sources": teammate_eval.get("knowledge_sources_used", []),
            }

        try:
            from services.skill_assessment_service import build_student_skill_context
            from services.mongodb_service import get_mongo_db
            # Note: PyMongo Database objects do not implement __bool__; always compare with None explicitly.
            skill_db = self._db if self._db is not None else get_mongo_db()
            skill_ctx = build_student_skill_context(skill_db, validated_input.student_id)
            if skill_ctx:
                payload["student_skill_profile"] = skill_ctx
        except Exception:
            pass

        clean_json_str = json.dumps(payload, indent=2).replace("</FEASIBILITY_CONTEXT>", "[ESCAPED_TAG]")

        return (
            "Please formulate an academic scope definition report based strictly on the following "
            "validated feasibility report, teammate scope guardrails, and student project context:\n\n"
            "<FEASIBILITY_CONTEXT>\n"
            f"{clean_json_str}\n"
            "</FEASIBILITY_CONTEXT>\n\n"
            "Ground all objectives, required concepts, core modules, and boundaries in this context. "
            "Include ONLY concepts essential for this approved project. Strictly avoid restricted_topics."
        )

    def enforce_concept_boundaries(
        self, report: AcademicScopeReport, validated_input: AcademicScopeInput
    ) -> AcademicScopeReport:
        """
        Post-generation concept restriction enforcement combining deterministic taxonomy checks
        and teammate's ScopeClassificationEngine.
        """
        domain_text = (
            f"{validated_input.project_domain} {validated_input.project_title} "
            f"{validated_input.approved_problem_statement}"
        ).lower()

        filtered_concepts: List[str] = []
        excluded_topics = list(report.unrelated_topics_excluded)

        for concept in report.required_concepts:
            concept_lower = concept.lower()
            is_unrelated = False
            matched_tax = None

            for domain_key, keywords in UNRELATED_DOMAIN_TAXONOMY.items():
                if any(re.search(rf"\b{re.escape(kw)}\b", concept_lower) for kw in keywords):
                    if not any(re.search(rf"\b{re.escape(kw)}\b", domain_text) for kw in keywords):
                        is_unrelated = True
                        matched_tax = domain_key
                        break

            if is_unrelated:
                logger.warning(
                    f"Scope Boundary Enforcement: Screened out unrelated concept '{concept}' "
                    f"(category: {matched_tax}) for project '{validated_input.project_title}'"
                )
                if concept not in excluded_topics:
                    excluded_topics.append(concept)
            else:
                filtered_concepts.append(concept)

        if not filtered_concepts:
            filtered_concepts = [f"Core {validated_input.project_domain} Architecture and Implementation"]

        report.required_concepts = filtered_concepts
        report.unrelated_topics_excluded = excluded_topics
        return report

    def generate(self, validated_input: AcademicScopeInput) -> AcademicScopeReport:
        """
        Executes teammate ReusableScopeAdapter + Gemini structured scope generation
        + per-concept teammate classification verification.
        """
        # Step 1: Invoke teammate's Scope Agent pre-generation safety/classification/routing check
        pre_eval = self.adapter.evaluate_proposal_and_concepts(
            student_id=validated_input.student_id,
            project_id=validated_input.project_id,
            project_title=validated_input.project_title,
            project_domain=validated_input.project_domain or "Computer Science",
            approved_statement=validated_input.approved_problem_statement,
            candidate_concepts=validated_input.student_skills or [validated_input.project_title],
            constraints=validated_input.constraints,
            recommendations=validated_input.feasibility_recommendations,
        )

        # Step 2: Generate structured academic scope breakdown with Gemini (grounded in feasibility + teammate guardrails)
        user_prompt = self.format_feasibility_context(validated_input, pre_eval)
        last_error = None
        report: Optional[AcademicScopeReport] = None

        for attempt in range(1, 3):
            try:
                if generate_structured_completion is not _default_scope_generate_structured:
                    raw_json = generate_structured_completion(
                        system_instruction=self.system_prompt,
                        user_content=user_prompt,
                        model_name=self.model_name,
                    )
                else:
                    from services.llm_provider_router import call_routed_structured_legacy
                    raw_json, _u, used_m = call_routed_structured_legacy(
                        agent="scope_agent",
                        system_instruction=self.system_prompt,
                        user_content=user_prompt,
                        model_name=self.model_name,
                        reasoning_effort="low",
                        notify_active_tracker=True,
                    )
                    if used_m:
                        self.model_name = used_m

                parsed_dict = json.loads(raw_json)
                report = AcademicScopeReport(**parsed_dict)
                break

            except (json.JSONDecodeError, ValidationError) as parse_exc:
                last_error = parse_exc
                logger.warning(
                    f"Scope Agent Attempt {attempt}/2 failed schema validation: {parse_exc}"
                )
                if attempt < 2:
                    user_prompt += (
                        f"\n\nCORRECTIVE INSTRUCTION: Your previous response failed schema validation:\n"
                        f"{str(parse_exc)}\n"
                        f"Ensure your output strictly adheres to the requested JSON schema with valid non-empty lists."
                    )
            except (GroqUnavailableError, GroqRateLimitError, GroqServiceError):
                raise
            except Exception as exc:
                last_error = exc
                logger.error(f"Scope Agent unexpected error during attempt {attempt}: {exc}")
                if attempt == 2:
                    break

        if report is None:
            raise ValueError(f"Scope Agent generation failed after retry: {last_error}")

        # Step 3: Post-generation boundary enforcement
        report = self.enforce_concept_boundaries(report, validated_input)

        # Step 4: Invoke teammate's ReusableScopeAdapter to classify generated concepts,
        # update project's dynamic ScopeConfig in Atlas 'agent_scopes', and log audit entries.
        post_eval = self.adapter.evaluate_proposal_and_concepts(
            student_id=validated_input.student_id,
            project_id=validated_input.project_id,
            project_title=validated_input.project_title,
            project_domain=validated_input.project_domain or "Computer Science",
            approved_statement=validated_input.approved_problem_statement,
            candidate_concepts=list(
                dict.fromkeys(
                    report.required_concepts
                    + [m.module_name for m in report.core_modules]
                    + report.in_scope_features[:6]
                )
            ),
            out_of_scope_features=report.out_of_scope_features + report.unrelated_topics_excluded,
            constraints=validated_input.constraints,
            recommendations=validated_input.feasibility_recommendations,
        )

        # Remove any concept flagged OUT_OF_SCOPE or SAFETY_RESTRICTION by teammate's classifier
        if post_eval.get("excluded_concepts"):
            excluded_set = set(post_eval["excluded_concepts"])
            report.required_concepts = [c for c in report.required_concepts if c not in excluded_set] or report.required_concepts
            for exc_item in post_eval["excluded_concepts"]:
                if exc_item not in report.unrelated_topics_excluded:
                    report.unrelated_topics_excluded.append(exc_item)

        # Populate authentic teammate outputs onto the AcademicScopeReport
        report.agent_scope_id = post_eval.get("agent_scope_id")
        report.domain_classification = post_eval.get("domain_classification")
        report.scope_classification_status = post_eval.get("scope_classification_status")
        report.classification_confidence = post_eval.get("classification_confidence")
        report.classification_reasoning = post_eval.get("classification_reasoning")
        report.allowed_topics = post_eval.get("allowed_topics", [])
        report.restricted_topics = post_eval.get("restricted_topics", [])
        report.safety_rules_applied = post_eval.get("safety_rules_applied", [])
        report.safety_check_passed = post_eval.get("safety_check_passed", True)
        report.response_validation_passed = post_eval.get("response_validation_passed", True)
        report.langgraph_routing_path = post_eval.get("langgraph_routing_path")
        report.knowledge_sources_used = post_eval.get("knowledge_sources_used", [])
        report.concept_check_results = post_eval.get("concept_check_results", [])
        report.execution_status = "completed"
        report.execution_time_ms = post_eval.get("execution_time_ms")

        logger.info(
            f"Academic Scope Agent (via ReusableScopeAdapter) completed scope for project "
            f"'{validated_input.project_id}' ({len(report.core_modules)} modules, "
            f"{len(report.required_concepts)} concepts, status={report.scope_classification_status})"
        )
        return report


def generate_academic_scope(context: Dict[str, Any]) -> Dict[str, Any]:
    """Public functional interface for Orchestrator."""
    validated_input = AcademicScopeInput(**context)
    agent = AcademicScopeAgent()
    report = agent.generate(validated_input)
    return report.model_dump()
