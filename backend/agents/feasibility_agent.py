"""
Feasibility Analysis Agent.
Orchestrates Gemini API calls, prompt loading, untrusted input containment,
Pydantic output validation with 3-attempt corrective retries, weighted
feasibility scoring in Python, and downstream context preparation for Milestone 2.
"""

import json
import logging
import os
import time
from typing import Dict, Any, Optional

from pydantic import ValidationError

from config import Config
from schemas.feasibility_schema import (
    FeasibilityAnalysisInput,
    RawAgentFeasibilityOutput,
    FeasibilityReport,
    FeasibilityVerdict,
    DownstreamScopeContext,
)
from services.groq_service import (
    generate_structured_completion as _default_feasibility_generate_structured,
    get_groq_api_key,
    get_groq_model_name,
    GroqServiceError,
    GroqUnavailableError,
    GroqRateLimitError,
    GroqAuthError,
)

generate_structured_completion = _default_feasibility_generate_structured

logger = logging.getLogger(__name__)


def load_feasibility_prompt() -> str:
    """Loads the system prompt from prompts/feasibility_prompt.txt."""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    prompt_path = os.path.join(base_dir, "prompts", "feasibility_prompt.txt")
    if os.path.exists(prompt_path):
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()

    # Fallback prompt in case file is relocated
    return (
        "You are an academic project mentor. Evaluate project feasibility on a 0-10 scale "
        "across technical, skill, timeline, and resource feasibility. Output structured JSON."
    )


class FeasibilityAgent:
    """
    Core Feasibility Analysis Agent.
    Reusable by both REST endpoints and future Multi-Agent Orchestrator.
    """

    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name or get_groq_model_name()
        self.system_prompt = load_feasibility_prompt()

    def format_student_submission(
        self,
        validated_input: FeasibilityAnalysisInput,
        previous_report_context: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Safely isolates untrusted student inputs within explicit XML tags,
        presenting structured data to Gemini without risk of prompt injection.
        If previous_report_context is provided, formats revision context and clarification answers.
        """
        payload = {
            "project_title": validated_input.project_title,
            "problem_statement": validated_input.problem_statement,
            "domain": validated_input.domain or "General Computer Science",
            "academic_level": validated_input.academic_level or "Undergraduate",
            "student_skills": validated_input.student_skills,
            "student_skill_assessment": validated_input.student_skill_assessment,
            "team_size": validated_input.team_size,
            "team_member_skills": validated_input.team_member_skills or [],
            "duration_weeks": validated_input.duration_weeks,
            "available_hours_per_week": validated_input.available_hours_per_week,
            "budget": validated_input.budget or "Not decided",
            "preferred_technologies": validated_input.preferred_technologies or [],
            "available_resources": validated_input.available_resources or [],
            "constraints": validated_input.constraints or [],
        }

        # Neutralize any XML tag attempts inside user inputs
        clean_json_str = json.dumps(payload, indent=2).replace("</STUDENT_SUBMISSION>", "[ESCAPED_TAG]")

        submission_text = (
            "Please perform a feasibility analysis on the following student project submission:\n\n"
            "<STUDENT_SUBMISSION>\n"
            f"{clean_json_str}\n"
            "</STUDENT_SUBMISSION>\n\n"
        )

        if previous_report_context:
            prev_feas = previous_report_context.get("feasibility_report", previous_report_context)
            prev_summary = {
                "previous_report_id": previous_report_context.get("report_id"),
                "previous_verdict": previous_report_context.get("verdict") or prev_feas.get("verdict"),
                "previous_feasibility_score": previous_report_context.get("feasibility_score") or prev_feas.get("feasibility_score"),
                "previous_concerns": prev_feas.get("concerns", []),
                "previous_suggested_changes": prev_feas.get("suggested_changes", []),
                "previous_clarifying_questions": prev_feas.get("clarifying_questions", []),
                "previous_critical_blockers": prev_feas.get("critical_blockers", []),
            }
            clean_prev_str = json.dumps(prev_summary, indent=2).replace("</PREVIOUS_REPORT_CONTEXT>", "[ESCAPED_TAG]")
            submission_text += (
                "CONTEXT: This is a REVISED PROPOSAL (Re-analysis). Compare this revision against the previous evaluation findings:\n"
                "<PREVIOUS_REPORT_CONTEXT>\n"
                f"{clean_prev_str}\n"
                "</PREVIOUS_REPORT_CONTEXT>\n\n"
            )

        if validated_input.clarification_answers:
            clean_answers_str = json.dumps(validated_input.clarification_answers, indent=2).replace("</CLARIFICATION_ANSWERS>", "[ESCAPED_TAG]")
            submission_text += (
                "The student has provided concrete answers to previously raised clarifying questions:\n"
                "<CLARIFICATION_ANSWERS>\n"
                f"{clean_answers_str}\n"
                "</CLARIFICATION_ANSWERS>\n\n"
                "Incorporate these answers as established facts. Do not repeat answered clarifying questions.\n\n"
            )

        submission_text += "Evaluate strictly based on the provided inputs and return the required JSON response."
        return submission_text

    def calculate_feasibility_score(
        self, raw_output: RawAgentFeasibilityOutput
    ) -> Optional[float]:
        """
        Calculates the weighted overall feasibility score (0.0 to 10.0) in Python.
        Weights:
          - Technical: Config.FEASIBILITY_WEIGHT_TECHNICAL (30%)
          - Skill:     Config.FEASIBILITY_WEIGHT_SKILL (25%)
          - Timeline:  Config.FEASIBILITY_WEIGHT_TIMELINE (25%)
          - Resource:  Config.FEASIBILITY_WEIGHT_RESOURCE (20%)
        """
        # If the project is too vague or critical categories are unassessed, score remains null
        scores = raw_output.category_scores
        if (
            raw_output.verdict == FeasibilityVerdict.TOO_VAGUE
            or scores.technical_feasibility is None
            or scores.skill_alignment is None
            or scores.timeline_feasibility is None
            or scores.resource_availability is None
        ):
            return None

        weighted = (
            Config.FEASIBILITY_WEIGHT_TECHNICAL * float(scores.technical_feasibility)
            + Config.FEASIBILITY_WEIGHT_SKILL * float(scores.skill_alignment)
            + Config.FEASIBILITY_WEIGHT_TIMELINE * float(scores.timeline_feasibility)
            + Config.FEASIBILITY_WEIGHT_RESOURCE * float(scores.resource_availability)
        )

        # Clamp between 0.0 and 10.0 and round to 1 decimal place
        clamped = max(0.0, min(10.0, weighted))
        return round(clamped, 1)

    def generate_demo_analysis(
        self,
        validated_input: FeasibilityAnalysisInput,
        previous_report_context: Optional[Dict[str, Any]] = None,
        report_version: int = 1
    ) -> FeasibilityReport:
        """
        Generates a deterministic, explicitly labeled mock analysis for local testing
        when DEMO_MODE=true or API credentials are not yet configured.
        Supports both initial analysis and context-aware re-analysis.
        """
        idea = validated_input.problem_statement.lower()
        skills = [s.lower() for s in validated_input.student_skills]

        resolved_concerns = []
        remaining_concerns = []
        new_concerns = []

        if validated_input.is_reanalysis and previous_report_context:
            prev_report = previous_report_context.get("feasibility_report", previous_report_context)
            old_concerns = prev_report.get("concerns", [])
            # If student clarified or improved, resolve first concern
            if old_concerns:
                resolved_concerns = [f"Resolved: {old_concerns[0]} via revised proposal."]
                remaining_concerns = old_concerns[1:]
            else:
                resolved_concerns = ["Addressed previous scope boundaries."]

        # Heuristic rules for realistic demonstration of all 4 verdicts
        if len(idea.strip()) < 20 or "something with ai" in idea or "app for students" in idea:
            verdict = FeasibilityVerdict.TOO_VAGUE
            tech_score, skill_score, time_score, res_score = None, None, None, None
            score = None
            refined = "AI-Driven Academic Support Platform for University Students"
            clarifying = [
                "What specific pain point will your platform solve for students (e.g. course planning, study groups, note summarization)?",
                "Which specific AI capability or model architecture will be implemented?",
                "What dataset or campus integration will provide the ground truth data?",
            ]
            strengths = ["Target audience is accessible for user feedback."]
            concerns = ["Idea currently lacks technical specificity and defined scope."]
            suggested_changes = ["Narrow down to one specific measurable student workflow before proceeding."]
            crit_blockers = []
            skill_gaps = ["To be determined once specific architecture is selected."]
            learn_reqs = ["Problem definition and API integration."]
        elif "llm from scratch" in idea or "quantum computer" in idea or "cure cancer" in idea:
            verdict = FeasibilityVerdict.NOT_FEASIBLE
            tech_score, skill_score, time_score, res_score = 1.0, 2.0, 1.0, 1.0
            score = 1.2
            refined = "Instruction-Fine-Tuned Domain Adapter for Biomedical Text Classification"
            clarifying = []
            strengths = ["Ambitious vision with high potential impact if scaled down."]
            concerns = [
                "Pre-training a foundation LLM requires millions of dollars in compute (e.g. 1000s of H100 GPU hours) and petabytes of curated data.",
                "Impractical for an undergraduate capstone semester.",
            ]
            suggested_changes = [
                "Pivot from pre-training from scratch to fine-tuning an open-weight small language model (e.g. Llama 3 8B or Mistral) using LoRA or QLoRA.",
                "Focus on a bounded biomedical question such as PubMed clinical entity extraction.",
            ]
            crit_blockers = [
                "Infeasible computational hardware requirements (requires multi-node GPU cluster).",
                "Timeline completely insufficient for foundation model pre-training and alignment.",
            ]
            skill_gaps = ["Distributed training with Megatron-LM", "Deepspeed clustering", "CUDA kernel profiling"]
            learn_reqs = ["Parameter-Efficient Fine-Tuning (PEFT)", "Hugging Face Transformers"]
        elif any(s in ["python", "machine learning", "pytorch", "react", "fastapi", "flask"] for s in skills):
            verdict = FeasibilityVerdict.FEASIBLE
            tech_score, skill_score, time_score, res_score = 8.5, 8.0, 7.5, 8.0
            score = 8.0
            refined = f"Secure Intelligent System for {validated_input.project_title}: Architectural MVP"
            clarifying = []
            strengths = [
                "Student possesses foundational skills matching the core technical stack.",
                "Scope is achievable within standard academic semester duration.",
                "Clear measurable evaluation criteria can be established.",
            ]
            concerns = [
                "Potential model inference latency under real-time constraints.",
                "Dataset labeling and cleaning may consume 30% of project time.",
            ]
            suggested_changes = [
                "Establish a baseline prototype in Weeks 1-3 before adding complex optimizations.",
                "Prepare synthetic or benchmark validation datasets early.",
            ]
            crit_blockers = []
            skill_gaps = ["Production model deployment", "Automated integration testing"]
            learn_reqs = ["REST API optimization", "Evaluation metrics benchmarking (F1, p99 latency)"]
        else:
            verdict = FeasibilityVerdict.FEASIBLE_WITH_CHANGES
            tech_score, skill_score, time_score, res_score = 6.5, 5.0, 6.0, 7.0
            score = 6.1
            refined = f"Modular Prototype for {validated_input.project_title}"
            clarifying = []
            strengths = ["Clear practical application with tangible deliverable."]
            concerns = [
                "Student profile indicates unfamiliarity with key backend or ML frameworks.",
                "Timeline may be tight if significant prerequisite ramp-up is required.",
            ]
            suggested_changes = [
                "Use high-level frameworks (e.g. pre-trained models or existing cloud APIs) rather than custom implementations.",
                "Extend sprint milestones to include a 2-week technical spike.",
            ]
            crit_blockers = []
            skill_gaps = ["Backend API framework", "Data pipeline orchestration"]
            learn_reqs = ["Web API development", "Component integration"]

        category_scores_dict = {
            "technical_feasibility": tech_score,
            "skill_alignment": skill_score,
            "timeline_feasibility": time_score,
            "resource_availability": res_score,
        }

        category_explanations_dict = {
            "technical_feasibility": f"Technical feasibility assessed as {tech_score}/10 based on system complexity.",
            "skill_alignment": f"Skill alignment assessed as {skill_score}/10 comparing {validated_input.student_skills} to required stack.",
            "timeline_feasibility": f"Timeline feasibility assessed as {time_score}/10 for a {validated_input.duration_weeks}-week duration.",
            "resource_availability": f"Resource availability assessed as {res_score}/10 based on standard academic lab resources.",
        }

        return FeasibilityReport(
            verdict=verdict,
            feasibility_score=score,
            refined_problem_statement=refined,
            strengths=strengths,
            concerns=concerns,
            suggested_changes=suggested_changes,
            clarifying_questions=clarifying,
            category_scores=category_scores_dict,
            category_explanations=category_explanations_dict,
            skill_gaps=skill_gaps,
            learning_requirements=learn_reqs,
            critical_blockers=crit_blockers,
            missing_information=["Specific dataset source URL"] if verdict == FeasibilityVerdict.TOO_VAGUE else [],
            assumptions=["Evaluation assumes standard academic lab environment with internet access."],
            resolved_concerns=resolved_concerns,
            remaining_concerns=remaining_concerns,
            new_concerns=new_concerns,
            report_version=report_version,
            previous_report_id=validated_input.previous_report_id,
            is_reanalysis=validated_input.is_reanalysis,
            clarification_answers=validated_input.clarification_answers or {},
            schema_version="1.0",
        )

    def analyze(
        self,
        validated_input: FeasibilityAnalysisInput,
        previous_report_context: Optional[Dict[str, Any]] = None,
        report_version: int = 1
    ) -> FeasibilityReport:
        """
        Executes full feasibility analysis pipeline:
        1. Checks for DEMO_MODE.
        2. Formats untrusted student inputs (including revision context if re-analysis).
        3. Calls Gemini API with structured JSON output and bounded HTTP timeout.
        4. Validates output using Pydantic, executing at most 1 corrective retry ONLY for schema/JSON errors.
        5. Computes Python-weighted feasibility score.
        6. Emits sanitized execution telemetry and returns validated FeasibilityReport.
        """
        total_t0 = time.time()

        if Config.DEMO_MODE:
            logger.info("DEMO_MODE=True: Returning deterministic mock feasibility analysis.")
            return self.generate_demo_analysis(validated_input, previous_report_context, report_version)

        if not get_groq_api_key():
            raise ValueError(
                "GROQ_API_KEY is not configured in backend/.env. Live mode requires a Groq API key. "
                "To run locally without an API key, set DEMO_MODE=true in backend/.env."
            )

        current_prompt = self.format_student_submission(validated_input, previous_report_context)
        system_instruction = self.system_prompt
        last_validation_error = None
        raw_response_text = ""

        # Schema validation loop: At most 2 attempts (1 initial + 1 corrective retry for schema issues)
        for attempt in range(1, 3):
            logger.info(
                f"Executing Feasibility Agent (Attempt {attempt}/2, "
                f"Mode: {'Re-analysis (v' + str(report_version) + ')' if validated_input.is_reanalysis else 'Initial'})..."
            )

            # Call Groq API with transient backoff for 503/timeout
            raw_response_text = None
            api_attempts = 2  # At most 1 quick backoff retry for transient 503
            for api_try in range(1, api_attempts + 1):
                try:
                    if generate_structured_completion is not _default_feasibility_generate_structured:
                        raw_response_text = generate_structured_completion(
                            system_instruction=system_instruction,
                            user_content=current_prompt,
                            model_name=self.model_name,
                        )
                    else:
                        from services.llm_provider_router import call_routed_structured_legacy
                        raw_response_text, _u, used_m = call_routed_structured_legacy(
                            agent="feasibility_agent",
                            system_instruction=system_instruction,
                            user_content=current_prompt,
                            model_name=self.model_name,
                            reasoning_effort="low",
                            notify_active_tracker=True,
                        )
                        if used_m:
                            self.model_name = used_m
                    break
                except GroqUnavailableError as unavail_err:
                    if api_try < api_attempts:
                        logger.warning(
                            f"Groq AI unavailable on attempt {api_try}. Applying 1.5s backoff before single retry..."
                        )
                        time.sleep(1.5)
                    else:
                        logger.error(f"Groq AI service unavailable after backoff: {unavail_err}")
                        raise
                except (GroqRateLimitError, GroqAuthError, GroqServiceError):
                    # Non-retryable API service errors fail fast
                    raise

            # Process returned text
            cleaned_text = (raw_response_text or "").strip()
            if cleaned_text.startswith("```json"):
                cleaned_text = cleaned_text[7:]
            elif cleaned_text.startswith("```"):
                cleaned_text = cleaned_text[3:]
            if cleaned_text.endswith("```"):
                cleaned_text = cleaned_text[:-3]
            cleaned_text = cleaned_text.strip()

            try:
                parsed_json = json.loads(cleaned_text)

                # Validate with Pydantic
                raw_output = RawAgentFeasibilityOutput(**parsed_json)

                # Calculate weighted score in Python
                computed_score = self.calculate_feasibility_score(raw_output)

                elapsed_total = round(time.time() - total_t0, 2)
                logger.info(
                    f"Feasibility Agent successfully validated report in {elapsed_total}s "
                    f"(Verdict: {raw_output.verdict}, Score: {computed_score}, Version: {report_version})."
                )

                # Construct final report
                return FeasibilityReport(
                    verdict=raw_output.verdict,
                    feasibility_score=computed_score,
                    refined_problem_statement=raw_output.refined_problem_statement,
                    strengths=raw_output.strengths,
                    concerns=raw_output.concerns,
                    suggested_changes=raw_output.suggested_changes,
                    clarifying_questions=raw_output.clarifying_questions,
                    category_scores=raw_output.category_scores.model_dump(),
                    category_explanations=raw_output.category_explanations.model_dump(),
                    skill_gaps=raw_output.skill_gaps,
                    learning_requirements=raw_output.learning_requirements,
                    critical_blockers=raw_output.critical_blockers,
                    missing_information=raw_output.missing_information,
                    assumptions=raw_output.assumptions,
                    resolved_concerns=raw_output.resolved_concerns,
                    remaining_concerns=raw_output.remaining_concerns,
                    new_concerns=raw_output.new_concerns,
                    report_version=report_version,
                    previous_report_id=validated_input.previous_report_id,
                    is_reanalysis=validated_input.is_reanalysis,
                    clarification_answers=validated_input.clarification_answers or {},
                    schema_version=raw_output.schema_version,
                )

            except (json.JSONDecodeError, ValidationError) as schema_exc:
                last_validation_error = schema_exc
                logger.warning(
                    f"Feasibility Agent Attempt {attempt}/2 failed schema validation: {schema_exc}"
                )
                if attempt < 2:
                    # Construct single corrective retry prompt strictly for schema issues
                    current_prompt = (
                        f"{self.format_student_submission(validated_input, previous_report_context)}\n\n"
                        f"CORRECTIVE INSTRUCTION: Your previous response was invalid JSON or failed the schema for this reason:\n"
                        f"{str(schema_exc)}\n\n"
                        f"Ensure your output strictly adheres to the requested JSON schema with valid enum values."
                    )

        raise ValueError(
            f"Feasibility Agent output validation failed after corrective retry: {last_validation_error}"
        )


def analyze_feasibility(project_context: Dict[str, Any]) -> Dict[str, Any]:
    """
    Public functional interface for the future Orchestrator Agent.
    Accepts project context dictionary, runs feasibility evaluation,
    and returns a structured report dictionary along with downstream Scope context.
    """
    validated_input = FeasibilityAnalysisInput(**project_context)
    agent = FeasibilityAgent()
    report = agent.analyze(validated_input)

    # Prepare downstream contract payload
    can_proceed = report.verdict in [
        FeasibilityVerdict.FEASIBLE,
        FeasibilityVerdict.FEASIBLE_WITH_CHANGES,
    ]
    if report.verdict == FeasibilityVerdict.FEASIBLE:
        policy_action = "allow"
    elif report.verdict == FeasibilityVerdict.FEASIBLE_WITH_CHANGES:
        policy_action = "require_confirmation"
    elif report.verdict == FeasibilityVerdict.NOT_FEASIBLE:
        policy_action = "pause_for_revision"
    else:
        policy_action = "pause_for_clarification"

    downstream = DownstreamScopeContext(
        project_id=validated_input.project_id,
        project_title=validated_input.project_title,
        refined_problem_statement=report.refined_problem_statement,
        feasibility_score=report.feasibility_score,
        verdict=report.verdict.value,
        strengths=report.strengths,
        concerns=report.concerns,
        suggested_changes=report.suggested_changes,
        student_skills=validated_input.student_skills,
        project_duration=validated_input.duration_weeks,
        team_size=validated_input.team_size,
        can_proceed_to_scope=can_proceed,
        policy_action=policy_action,
        resolved_concerns=report.resolved_concerns,
        remaining_concerns=report.remaining_concerns,
        report_version=report.report_version,
    )

    return {
        "report": report.model_dump(),
        "downstream_scope_context": downstream.model_dump(),
    }
