"""
Feasibility Service Layer.
Coordinates request validation, duplicate prevention, AI agent execution,
MongoDB persistence, and authorization filtering.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List

from config import Config
from schemas.feasibility_schema import (
    FeasibilityAnalysisInput,
    StoredFeasibilityDocument,
    DownstreamScopeContext,
    FeasibilityVerdict,
)
from agents.feasibility_agent import FeasibilityAgent
from repositories.feasibility_repository import FeasibilityRepository, compute_input_hash
from services.skill_assessment_service import build_student_skill_context
from services.token_usage_service import track_agent_tokens

logger = logging.getLogger(__name__)


class FeasibilityService:
    def __init__(self, repository: Optional[FeasibilityRepository] = None, agent: Optional[FeasibilityAgent] = None):
        self.repository = repository or FeasibilityRepository()
        self.agent = agent or FeasibilityAgent()

    def analyze_and_store(
        self, raw_input_dict: Dict[str, Any], current_user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Validates input, checks duplicate submissions, runs agent (with prior context if re-analysis),
        stores versioned document in MongoDB, and returns the finalized report and downstream scope context.
        """
        # Validate input schema
        input_data = FeasibilityAnalysisInput(**raw_input_dict)

        # Auto-enrich with student's persisted skill profile from MongoDB (zero LLM tokens)
        # Note: PyMongo Database objects do not implement __bool__; always compare with None explicitly.
        if not input_data.student_skill_assessment:
            skill_db = getattr(self.repository, "_db", None)
            if skill_db is None:
                skill_db = getattr(self.repository, "db", None)
            skill_ctx = build_student_skill_context(
                skill_db,
                current_user_id or input_data.student_id,
            )
            if skill_ctx:
                input_data.student_skill_assessment = skill_ctx

        # Compute hash for duplicate prevention
        input_hash = compute_input_hash(
            input_data.project_id,
            input_data.problem_statement,
            input_data.student_skills,
            input_data.duration_weeks,
            student_id=input_data.student_id,
            clarification_answers=input_data.clarification_answers,
            previous_report_id=input_data.previous_report_id,
        )

        # Check duplicate submission within 60 seconds
        try:
            recent_duplicate = self.repository.find_recent_duplicate(
                input_data.project_id,
                input_hash,
                max_age_seconds=60,
                student_id=input_data.student_id,
            )
            if recent_duplicate:
                logger.info(
                    f"Duplicate request detected for student {input_data.student_id}, project {input_data.project_id}. "
                    f"Returning cached report {recent_duplicate.get('report_id')}."
                )
                return {
                    "report_id": recent_duplicate["report_id"],
                    "cached": True,
                    "report": recent_duplicate["feasibility_report"],
                    "downstream_scope_context": recent_duplicate.get("downstream_scope_context", {}),
                    "metadata": {
                        "execution_mode": recent_duplicate.get("execution_mode", "live"),
                        "gemini_model": recent_duplicate.get("gemini_model_name"),
                        "created_at": recent_duplicate.get("created_at"),
                        "report_version": recent_duplicate.get("report_version", 1),
                        "is_reanalysis": bool(recent_duplicate.get("previous_report_id")),
                    },
                }
        except Exception as db_err:
            logger.warning(f"Duplicate check skipped due to DB error: {db_err}")

        # Resolve predecessor context for re-analysis
        predecessor_report = None
        if input_data.is_reanalysis or input_data.previous_report_id:
            if input_data.previous_report_id:
                predecessor_report = self.repository.get_report_by_id(input_data.previous_report_id)
            if not predecessor_report:
                predecessor_report = self.repository.get_latest_by_project(input_data.project_id)
            if predecessor_report and not input_data.previous_report_id:
                input_data.previous_report_id = predecessor_report.get("report_id")
            input_data.is_reanalysis = True

        next_version = self.repository.get_next_report_version(input_data.project_id)

        # Run AI Feasibility Agent with context, version, and token tracking across retries
        actor_uid = current_user_id or input_data.student_id
        with track_agent_tokens(
            getattr(self.repository, "_db", None),
            agent="feasibility_agent",
            operation="reanalyze_feasibility" if input_data.is_reanalysis else "analyze_feasibility",
            user_id=actor_uid,
            project_id=input_data.project_id,
            metadata={"report_version": next_version},
        ) as token_tracker:
            report = self.agent.analyze(
                input_data,
                previous_report_context=predecessor_report,
                report_version=next_version,
            )

        # Generate unique report ID
        report_id = f"feas_{uuid.uuid4().hex[:12]}"

        # Execution mode
        execution_mode = "demo" if Config.DEMO_MODE else "live"
        execution_status = (
            "clarification_needed"
            if report.verdict == FeasibilityVerdict.TOO_VAGUE
            else "completed"
        )

        now_iso = datetime.now(timezone.utc).isoformat()

        # Build MongoDB storage record
        storage_record = StoredFeasibilityDocument(
            report_id=report_id,
            student_id=input_data.student_id,
            project_id=input_data.project_id,
            project_title=input_data.project_title,
            original_input=input_data.model_dump(),
            student_skill_info={
                "skills": input_data.student_skills,
                "assessment": input_data.student_skill_assessment,
            },
            team_size=input_data.team_size,
            project_duration=input_data.duration_weeks,
            feasibility_report=report.model_dump(),
            feasibility_score=report.feasibility_score,
            verdict=report.verdict.value,
            execution_status=execution_status,
            execution_mode=execution_mode,
            gemini_model_name=self.agent.model_name or "unknown",
            report_version=next_version,
            previous_report_id=input_data.previous_report_id,
            revised_problem_statement=input_data.problem_statement if input_data.is_reanalysis else None,
            clarification_answers=input_data.clarification_answers,
            resolved_concerns=report.resolved_concerns,
            remaining_concerns=report.remaining_concerns,
            new_concerns=report.new_concerns,
            schema_version="1.0",
            created_at=now_iso,
            updated_at=now_iso,
        )

        record_dict = storage_record.model_dump()
        record_dict["input_hash"] = input_hash

        # Store in MongoDB
        try:
            self.repository.insert_report(record_dict)
            db_saved = True
        except Exception as db_error:
            logger.error(f"Failed to persist feasibility report to MongoDB: {db_error}")
            # If MongoDB fails in live mode, we must not silently swallow it as successful persistence!
            raise RuntimeError(
                f"Failed to persist report to MongoDB. Please ensure MongoDB is running at {Config.MONGODB_URI}. Error: {db_error}"
            )

        # Prepare downstream scope contract
        can_proceed = report.verdict in [
            FeasibilityVerdict.FEASIBLE,
            FeasibilityVerdict.FEASIBLE_WITH_CHANGES,
        ]
        policy_action = (
            "allow"
            if report.verdict == FeasibilityVerdict.FEASIBLE
            else "require_confirmation"
            if report.verdict == FeasibilityVerdict.FEASIBLE_WITH_CHANGES
            else "pause_for_revision"
            if report.verdict == FeasibilityVerdict.NOT_FEASIBLE
            else "pause_for_clarification"
        )

        downstream = DownstreamScopeContext(
            project_id=input_data.project_id,
            project_title=input_data.project_title,
            refined_problem_statement=report.refined_problem_statement,
            feasibility_score=report.feasibility_score,
            verdict=report.verdict.value,
            strengths=report.strengths,
            concerns=report.concerns,
            suggested_changes=report.suggested_changes,
            student_skills=input_data.student_skills,
            project_duration=input_data.duration_weeks,
            team_size=input_data.team_size,
            can_proceed_to_scope=can_proceed,
            policy_action=policy_action,
            resolved_concerns=report.resolved_concerns,
            remaining_concerns=report.remaining_concerns,
            report_version=next_version,
        )

        return {
            "report_id": report_id,
            "cached": False,
            "report": report.model_dump(),
            "downstream_scope_context": downstream.model_dump(),
            "metadata": {
                "execution_mode": execution_mode,
                "execution_status": execution_status,
                "ai_model": self.agent.model_name,
                "provider": "groq",
                "gemini_model": self.agent.model_name,
                "created_at": now_iso,
                "db_persisted": db_saved,
                "report_version": next_version,
                "previous_report_id": input_data.previous_report_id,
                "is_reanalysis": input_data.is_reanalysis,
                "token_usage": token_tracker.usage if token_tracker.usage.get("calls") else None,
            },
        }

    def get_latest_student_report(
        self, student_id: str
    ) -> Optional[Dict[str, Any]]:
        """Retrieves the most recent feasibility report for a student across all their projects."""
        return self.repository.get_latest_by_student(student_id)

    def get_student_history(
        self, student_id: str, limit: int = 15
    ) -> List[Dict[str, Any]]:
        """Retrieves chronological history of feasibility reports for an authenticated student."""
        return self.repository.get_reports_by_student(student_id, limit=limit)

    def get_report_by_id(
        self, report_id: str, request_user_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Retrieves a specific feasibility report by its unique report_id."""
        doc = self.repository.get_report_by_id(report_id)
        if not doc:
            return None

        # Verify authorization if user_id is provided
        if request_user_id and doc.get("student_id") != request_user_id:
            # Note: Documented mock auth limitation
            logger.info(
                f"User {request_user_id} accessing report {report_id} owned by {doc.get('student_id')}"
            )

        return doc

    def get_latest_project_report(
        self, project_id: str, request_user_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Retrieves the latest feasibility report for a given project ID."""
        return self.repository.get_latest_by_project(project_id)

    def get_project_history(
        self, project_id: str, request_user_id: Optional[str] = None, limit: int = 15
    ) -> List[Dict[str, Any]]:
        """Retrieves the chronological history of feasibility reports for a given project."""
        return self.repository.get_history_by_project(project_id, limit=limit)
