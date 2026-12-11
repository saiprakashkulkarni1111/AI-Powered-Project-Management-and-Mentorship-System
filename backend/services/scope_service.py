"""
Scope Service Layer.
Coordinates request validation, Academic Scope Agent execution (via ReusableScopeAdapter),
interactive teammate scope check & chat workflows, MongoDB Atlas persistence, version tracking,
and authorization filtering.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List

from config import Config
from schemas.scope_schema import AcademicScopeInput, AcademicScopeReport, StoredScopeDocument
from agents.academic_scope_agent import AcademicScopeAgent
from agents.reusable_scope_adapter import ReusableScopeAdapter
from repositories.scope_repository import ScopeRepository
from repositories.project_repository import ProjectRepository
from services.token_usage_service import track_agent_tokens

logger = logging.getLogger(__name__)


class ScopeService:
    def __init__(
        self,
        repository: Optional[ScopeRepository] = None,
        agent: Optional[AcademicScopeAgent] = None,
        project_repo: Optional[ProjectRepository] = None,
        adapter: Optional[ReusableScopeAdapter] = None,
    ):
        self.repository = repository or ScopeRepository()
        self.project_repo = project_repo or ProjectRepository(db=self.repository._db)
        self.agent = agent or AcademicScopeAgent(db=self.repository._db)
        self.adapter = adapter or ReusableScopeAdapter(db=self.repository._db)

    def generate_and_store(
        self, raw_input_dict: Dict[str, Any], current_user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Validates input, executes Academic Scope Agent (backed by teammate's
        Reusable AI Scope Agent), stores versioned document in MongoDB Atlas,
        and returns the finalized report.
        """
        input_data = AcademicScopeInput(**raw_input_dict)
        if current_user_id:
            input_data.student_id = str(current_user_id)

        next_version = self.repository.get_next_scope_version(input_data.project_id)

        try:
            with track_agent_tokens(
                getattr(self.repository, "_db", None),
                agent="scope_agent",
                operation="generate_scope",
                user_id=current_user_id or input_data.student_id,
                project_id=input_data.project_id,
                metadata={"scope_version": next_version},
            ) as token_tracker:
                report: AcademicScopeReport = self.agent.generate(input_data)
        except Exception as gen_err:
            logger.error(
                f"Scope generation error for project {input_data.project_id}: {gen_err}. "
                f"Preserving existing successful reports."
            )
            raise

        scope_report_id = f"scope_{uuid.uuid4().hex[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()

        doc = StoredScopeDocument(
            scope_report_id=scope_report_id,
            student_id=input_data.student_id,
            project_id=input_data.project_id,
            feasibility_report_id=input_data.feasibility_report_id,
            workflow_id=input_data.workflow_id,
            scope_version=next_version,
            scope_status="completed",
            generated_scope=report.model_dump(),
            input_snapshot=input_data.model_dump(),
            model_metadata={
                "provider": "groq",
                "ai_model": self.agent.model_name,
                "gemini_model": self.agent.model_name,
                "execution_mode": "live" if not Config.DEMO_MODE else "demo",
                "teammate_scope_agent": "Reusable_AI_Scope_Agent",
                "agent_scope_id": report.agent_scope_id,
                "langgraph_routing_path": report.langgraph_routing_path,
                "token_usage": token_tracker.usage if token_tracker.usage.get("calls") else None,
            },
            created_at=now_iso,
            updated_at=now_iso,
        )

        self.repository.insert_report(doc.model_dump())

        return {
            "scope_report_id": scope_report_id,
            "scope_version": next_version,
            "report": report.model_dump(),
            "metadata": {
                "created_at": now_iso,
                "workflow_id": input_data.workflow_id,
                "feasibility_report_id": input_data.feasibility_report_id,
                "provider": "groq",
                "ai_model": self.agent.model_name,
                "gemini_model": self.agent.model_name,
                "agent_scope_id": report.agent_scope_id,
                "scope_classification_status": report.scope_classification_status,
                "token_usage": token_tracker.usage if token_tracker.usage.get("calls") else None,
            },
        }

    def check_project_scope(
        self, project_id: str, question: str, current_user_id: str
    ) -> Dict[str, Any]:
        """Runs teammate's ScopeClassificationEngine + LangGraph check for a student's project question."""
        project_doc = self.project_repo.get_project_by_id(project_id, student_id=current_user_id)
        if not project_doc:
            raise PermissionError("Project not found or you are not authorized to access it.")
        scope_doc = self.repository.get_latest_by_project(project_id, student_id=current_user_id)

        return self.adapter.check_concept_in_scope(
            project_id=project_id,
            student_id=current_user_id,
            question=question,
            project_doc=project_doc,
            scope_doc=scope_doc,
        )

    def chat_with_project_scope(
        self,
        project_id: str,
        question: str,
        current_user_id: str,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Runs teammate's full ScopeDefinitionAgent.process_query() workflow for a project."""
        project_doc = self.project_repo.get_project_by_id(project_id, student_id=current_user_id)
        if not project_doc:
            raise PermissionError("Project not found or you are not authorized to access it.")
        scope_doc = self.repository.get_latest_by_project(project_id, student_id=current_user_id)

        return self.adapter.process_project_question(
            project_id=project_id,
            student_id=current_user_id,
            question=question,
            session_id=session_id,
            project_doc=project_doc,
            scope_doc=scope_doc,
        )

    def get_project_interactions(
        self, project_id: str, current_user_id: str, limit: int = 50
    ) -> Dict[str, Any]:
        project_doc = self.project_repo.get_project_by_id(project_id, student_id=current_user_id)
        if not project_doc:
            raise PermissionError("Project not found or you are not authorized to access it.")
        return self.adapter.get_project_interactions(
            project_id=project_id, student_id=current_user_id, limit=limit
        )

    def get_report_by_id(
        self, scope_report_id: str, current_user_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Retrieves a single scope report, enforcing student ownership."""
        report = self.repository.get_report_by_id(scope_report_id)
        if not report:
            return None
        if current_user_id and str(report.get("student_id")) != str(current_user_id):
            logger.warning(
                f"Access denied: user {current_user_id} attempted to access report {scope_report_id} owned by {report.get('student_id')}"
            )
            return None
        return report

    def get_latest_by_project(
        self, project_id: str, current_user_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Retrieves the latest scope report for a project."""
        return self.repository.get_latest_by_project(
            project_id=project_id, student_id=current_user_id
        )

    def get_history_by_project(
        self, project_id: str, current_user_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Retrieves historical scope reports for a project."""
        return self.repository.get_history_by_project(
            project_id=project_id, student_id=current_user_id
        )
