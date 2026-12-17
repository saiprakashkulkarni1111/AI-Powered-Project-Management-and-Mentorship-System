"""
Service Layer for the AETHERIS Documentation Generation Agent.

Coordinates:
- Project ownership enforcement & grounded context gathering from MongoDB
- Authoritative progress metrics & blocker retrieval from ProgressTrackingAgent
- Available risk & mitigation retrieval from RiskRepository
- Execution of the unified DocumentationGenerationAgent (synopsis, methodology, progress)
- Versioned document storage in `documentation_reports` (preserving partial sections if incomplete)
- Shared token telemetry (`ai_token_usage` without double-counting nested agent turns)
  + documentation-specific capability breakdown (`documentation_token_usage`)
- Permanent Document Library & GridFS synchronization
"""

from contextlib import nullcontext
from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional, Tuple
import uuid

from bson import ObjectId

from agents.documentation_agent import (
    DocumentationGenerationAgent,
    compute_verified_progress_metrics,
)
from agents.progress_tracking_agent import ProgressTrackingAgent
from config import Config
from repositories.document_repository import DocumentRepository, _format_bytes
from repositories.documentation_repository import DocumentationRepository
from repositories.feasibility_repository import FeasibilityRepository
from repositories.milestone_repository import MilestoneRepository
from repositories.project_repository import ProjectRepository
from repositories.scope_repository import ScopeRepository
from repositories.task_repository import TaskRepository
from repositories.user_repository import UserRepository
from repositories.workflow_repository import WorkflowRepository
from schemas.documentation_schema import (
    CAPABILITY_OUTPUT_MODELS,
    DocumentCapability,
    DocumentationTokenUsageRecord,
    LOCKED_PROGRESS_FIELDS,
)
from services.documentation_pdf_service import render_documentation_pdf
from services.mongodb_service import get_gridfs, get_mongo_db, serialize_mongo_doc
from services.pdf_font_service import PDF_RENDERER_VERSION
from services.token_usage_service import has_active_token_tracker, token_call_stage, track_agent_tokens

logger = logging.getLogger("Aetheris.DocumentationService")

_CAPABILITY_TITLES = {
    DocumentCapability.SYNOPSIS: "Project Synopsis",
    DocumentCapability.METHODOLOGY: "Project Methodology",
    DocumentCapability.PROGRESS: "Project Progress Report",
}


class DocumentationService:
    def __init__(self, db=None, agent: Optional[DocumentationGenerationAgent] = None):
        self._db = db
        self.agent = agent or DocumentationGenerationAgent()

    @property
    def db(self):
        return self._db if self._db is not None else get_mongo_db()

    def _require_db(self):
        database = self.db
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable.")
        return database

    def _verify_project_ownership(self, project_id: str, student_id: str) -> Dict[str, Any]:
        database = self._require_db()
        proj_repo = ProjectRepository(db=database)
        owned_proj = proj_repo.get_project_by_id(project_id, student_id=student_id)
        if owned_proj:
            return owned_proj

        existing_any = proj_repo.get_project_by_id(project_id, student_id=None)
        if existing_any:
            raise PermissionError("Unauthorized: you do not have access to this project.")
        raise FileNotFoundError(f"Project '{project_id}' not found.")

    def _gather_project_context(self, project_id: str, student_id: str) -> Dict[str, Any]:
        database = self._require_db()
        proj = self._verify_project_ownership(project_id, student_id)
        canonical_pid = str(
            proj.get("project_id") or proj.get("id") or proj.get("_id") or project_id
        )

        user = UserRepository(db=database).find_by_id(student_id) or {}
        feas_doc = FeasibilityRepository(db=database).get_latest_by_project(canonical_pid)
        if feas_doc and str(feas_doc.get("student_id")) != str(student_id):
            feas_doc = None
        scope_doc = ScopeRepository(db=database).get_latest_by_project(canonical_pid, student_id=student_id)
        wf_doc = WorkflowRepository(db=database).get_latest_for_project(canonical_pid, student_id=student_id)

        tasks = TaskRepository.get_tasks_by_project(canonical_pid, student_id=student_id, db=database)
        milestones = MilestoneRepository.get_milestones_by_project(canonical_pid, student_id=student_id, db=database)

        if not tasks or not milestones:
            pid_candidates: List[Any] = [canonical_pid, str(project_id)]
            if proj.get("id") and str(proj["id"]) not in pid_candidates:
                pid_candidates.append(str(proj["id"]))
            raw_proj = database[Config.MONGODB_COLLECTION_PROJECTS].find_one({
                "project_id": canonical_pid,
                "$or": [{"student_id": str(student_id)}, {"owner_id": str(student_id)}],
            })
            if raw_proj and raw_proj.get("_id"):
                pid_candidates.append(raw_proj["_id"])
                pid_candidates.append(str(raw_proj["_id"]))

            owner_scope = {"$or": [{"student_id": str(student_id)}, {"student_id": {"$exists": False}}]}
            if not tasks:
                tasks = [
                    serialize_mongo_doc(t)
                    for t in database[Config.MONGODB_COLLECTION_TASKS].find(
                        {"project_id": {"$in": pid_candidates}, **owner_scope}
                    )
                ]
            if not milestones:
                milestones = [
                    serialize_mongo_doc(m)
                    for m in database[Config.MONGODB_COLLECTION_MILESTONES].find(
                        {"project_id": {"$in": pid_candidates}, **owner_scope}
                    )
                ]

        activity = TaskRepository.get_activity_by_project(canonical_pid, student_id=student_id, limit=15, db=database)

        # Authoritative Progress Tracking Agent evaluation (no orchestration side effects)
        progress_eval = None
        blockers: List[Dict[str, Any]] = []
        try:
            pta = ProgressTrackingAgent(database)
            progress_eval = pta.evaluate_project_progress(proj, trigger_orchestration=False)
            blockers = progress_eval.get("blockers") or []
        except Exception as exc:
            logger.debug("ProgressTrackingAgent evaluation skipped during context gather: %s", exc)

        # Available project risks from Risk Assessment Agent collection
        risks: List[Dict[str, Any]] = []
        try:
            risk_col = database[Config.MONGODB_COLLECTION_PROJECT_RISKS]
            risk_cursor = risk_col.find(
                {"project_id": canonical_pid, "student_id": str(student_id)}
            ).sort("score", -1)
            risks = [serialize_mongo_doc(r) for r in risk_cursor]
        except Exception as exc:
            logger.debug("Risk lookup skipped during context gather: %s", exc)

        return {
            "project": proj,
            "student": user,
            "feasibility": feas_doc,
            "scope": scope_doc,
            "workflow": wf_doc,
            "tasks": tasks,
            "milestones": milestones,
            "activity": activity,
            "progress_evaluation": progress_eval,
            "blockers": blockers,
            "risks": risks,
        }

    def get_project_context_summary(self, project_id: str, student_id: str) -> Dict[str, Any]:
        ctx = self._gather_project_context(project_id, student_id)
        proj = ctx["project"]
        feas = ctx.get("feasibility") or {}
        feas_rep = feas.get("feasibility_report") or {}
        scope = ctx.get("scope") or {}
        scope_gen = scope.get("generated_scope") or {}
        metrics = compute_verified_progress_metrics(
            ctx["tasks"], ctx["milestones"], progress_evaluation=ctx.get("progress_evaluation")
        )

        techs = (
            proj.get("selected_technologies")
            or proj.get("preferred_technologies")
            or proj.get("technology_stack")
            or []
        )

        return {
            "project_id": str(proj.get("project_id") or proj.get("id") or proj.get("_id") or project_id),
            "project_title": proj.get("project_title") or proj.get("title") or "",
            "domain": proj.get("domain") or "",
            "academic_level": proj.get("academic_level") or (ctx.get("student") or {}).get("academic_level") or "",
            "problem_statement": feas_rep.get("refined_problem_statement") or proj.get("problem_statement") or "",
            "objectives": scope_gen.get("project_objectives") or proj.get("objectives") or [],
            "selected_technologies": techs,
            "duration_weeks": proj.get("duration_weeks"),
            "team_size": proj.get("team_size"),
            "readiness": {
                "has_feasibility": bool(feas),
                "has_scope": bool(scope),
                "has_milestones": len(ctx["milestones"]) > 0,
                "has_tasks": len(ctx["tasks"]) > 0,
                "has_risks": len(ctx.get("risks") or []) > 0,
                "risk_count": len(ctx.get("risks") or []),
            },
            "verified_metrics": metrics.model_dump(),
        }

    def generate_document(
        self,
        project_id: str,
        student_id: str,
        capability: str,
        user_inputs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        cap = self.agent.normalize_capability(capability)
        ctx = self._gather_project_context(project_id, student_id)
        canonical_pid = str(ctx["project"].get("project_id") or project_id)

        merged_inputs = dict(user_inputs or {})
        merged_inputs.setdefault("project_id", canonical_pid)

        # Open shared token tracker only when NOT already inside an outer agent turn (avoids double-counting)
        tracker_cm = (
            nullcontext()
            if has_active_token_tracker()
            else track_agent_tokens(
                self._require_db(),
                agent="documentation_agent",
                operation=f"generate_{cap.value}",
                user_id=student_id,
                project_id=canonical_pid,
                metadata={"capability": cap.value},
            )
        )
        with tracker_cm:
            with token_call_stage(f"documentation_{cap.value}", agent="documentation_agent"):
                result = self.agent.generate(cap, ctx, merged_inputs)

        repo = DocumentationRepository(db=self.db)
        previous_doc = repo.get_latest_by_project_and_capability(
            canonical_pid, cap.value, student_id=student_id
        )
        version = repo.get_next_version(canonical_pid, cap.value)
        doc_id = f"docgen_{cap.value[:4]}_{uuid.uuid4().hex[:10]}"
        now_iso = datetime.now(timezone.utc).isoformat()

        proj_title = ctx["project"].get("project_title") or ctx["project"].get("title") or "Academic Project"
        title_prefix = _CAPABILITY_TITLES[cap]
        feas = ctx.get("feasibility") or {}
        scope = ctx.get("scope") or {}
        wf = ctx.get("workflow") or {}

        stored_doc = repo.insert_document({
            "doc_id": doc_id,
            "project_id": canonical_pid,
            "student_id": str(student_id),
            "student_name": (ctx.get("student") or {}).get("name", "Student Researcher"),
            "project_title": proj_title,
            "agent_name": self.agent.AGENT_NAME,
            "capability": cap.value,
            "title": f"{title_prefix}: {proj_title}",
            "version": version,
            "previous_doc_id": previous_doc.get("doc_id") if previous_doc else None,
            "previous_version": previous_doc.get("version") if previous_doc else None,
            "edit_revision": 0,
            "is_edited": False,
            "status": result.status,
            "failed_sections": result.failed_sections,
            "partial_error": result.partial_error,
            "user_inputs": result.validated_inputs,
            "sections": result.sections,
            "verified_metrics": result.verified_metrics,
            "source_references": {
                "feasibility_report_id": feas.get("report_id"),
                "scope_report_id": scope.get("scope_report_id"),
                "workflow_id": wf.get("workflow_id"),
                "risk_count": len(ctx.get("risks") or []),
            },
            "llm_metadata": {
                "provider": result.provider,
                "model": result.model,
                "prompt_tokens": result.prompt_tokens,
                "completion_tokens": result.completion_tokens,
                "thoughts_tokens": result.thoughts_tokens,
                "total_tokens": result.total_tokens,
                "latency_ms": result.latency_ms,
            },
            "created_at": now_iso,
            "last_edited_at": None,
        })

        token_record = DocumentationTokenUsageRecord(
            usage_id=f"tok_{uuid.uuid4().hex[:12]}",
            student_id=str(student_id),
            project_id=canonical_pid,
            doc_id=doc_id,
            agent_name=self.agent.AGENT_NAME,
            capability=cap.value,
            operation="full_generate",
            provider=result.provider,
            model=result.model,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_tokens=result.total_tokens,
            thoughts_tokens=result.thoughts_tokens,
            latency_ms=result.latency_ms,
            status="incomplete" if result.status == "incomplete" else "success",
            recorded_in_shared_ledger=True,
            created_at=now_iso,
        )
        repo.insert_token_usage(token_record.model_dump())

        return self._sync_to_document_library(stored_doc)

    @staticmethod
    def _build_preview_and_summary(doc: Dict[str, Any]) -> Tuple[str, str]:
        cap = str(doc.get("capability") or "synopsis")
        sections = doc.get("sections") or {}
        if cap == "synopsis":
            summary = str(sections.get("abstract") or sections.get("problem_statement") or "")[:240]
        elif cap == "methodology":
            summary = str(sections.get("proposed_system_approach") or sections.get("development_methodology") or "")[:240]
        else:
            vm = doc.get("verified_metrics") or sections.get("verified_metrics_summary") or {}
            pct = vm.get("actual_progress_percentage", 0)
            summary = (
                f"Progress: {pct}% — "
                + str(sections.get("narrative_summary") or sections.get("project_overview") or "")[:200]
            )

        lines = []
        for k, v in list(sections.items())[:5]:
            if k == "verified_metrics_summary":
                continue
            label = str(k).replace("_", " ").title()
            text_val = "; ".join(str(x) for x in v[:4]) if isinstance(v, list) else str(v)
            lines.append(f"{label}: {text_val}")
        preview = "\n\n".join(lines)[:1800]
        return summary.strip(), preview.strip()

    def _sync_to_document_library(self, stored_doc: Dict[str, Any]) -> Dict[str, Any]:
        database = self._require_db()
        doc_id = str(stored_doc["doc_id"])
        student_id = str(stored_doc["student_id"])
        proj_id = str(stored_doc["project_id"])
        cap_val = str(stored_doc["capability"])
        version = int(stored_doc.get("version") or 1)

        pdf_bytes, filename = render_documentation_pdf(stored_doc)
        lib_doc_id = stored_doc.get("library_document_id") or f"doc_{doc_id}"
        existing_lib = database[Config.MONGODB_COLLECTION_DOCUMENTS].find_one(
            {
                "$or": [
                    {"id": lib_doc_id},
                    {"document_id": lib_doc_id},
                    {"documentation_doc_id": doc_id},
                ]
            }
        )
        if existing_lib:
            if existing_lib.get("student_id") and str(existing_lib["student_id"]) != student_id:
                raise PermissionError(
                    "Access denied: document library entry belongs to another student."
                )
            lib_doc_id = str(
                existing_lib.get("document_id") or existing_lib.get("id") or lib_doc_id
            )

        fs = get_gridfs(database)
        gridfs_id_str = stored_doc.get("gridfs_file_id") or (existing_lib or {}).get("gridfs_file_id")
        reuse_gridfs = False
        if (
            gridfs_id_str
            and stored_doc.get("pdf_renderer_version") == PDF_RENDERER_VERSION
        ):
            try:
                oid = ObjectId(gridfs_id_str)
            except Exception:
                oid = gridfs_id_str
            if fs.exists(oid):
                reuse_gridfs = True

        if not reuse_gridfs:
            gridfs_oid = fs.put(
                pdf_bytes,
                filename=filename,
                content_type="application/pdf",
                metadata={
                    "doc_id": lib_doc_id,
                    "documentation_doc_id": doc_id,
                    "project_id": proj_id,
                    "student_id": student_id,
                    "capability": cap_val,
                    "version": version,
                    "document_type": "documentation_agent",
                    "pdf_renderer_version": PDF_RENDERER_VERSION,
                },
            )
            gridfs_id_str = str(gridfs_oid)

        summary_text, preview_text = self._build_preview_and_summary(stored_doc)
        category = _CAPABILITY_TITLES.get(
            self.agent.normalize_capability(cap_val), "Project Documentation"
        )
        status_label = str(stored_doc.get("status") or "generated").replace("_", " ").title()

        DocumentRepository.create_document(
            {
                "id": lib_doc_id,
                "document_id": lib_doc_id,
                "project_id": proj_id,
                "student_id": student_id,
                "name": filename,
                "title": f"{stored_doc.get('title', category)} (v{version})",
                "category": category,
                "document_source": "generated",
                "document_type": "documentation_agent",
                "capability": cap_val,
                "documentation_doc_id": doc_id,
                "report_type": cap_val,
                "source_report_id": None,
                "size": _format_bytes(len(pdf_bytes)),
                "file_size_bytes": len(pdf_bytes),
                "mime_type": "application/pdf",
                "gridfs_file_id": gridfs_id_str,
                "pdf_renderer_version": PDF_RENDERER_VERSION,
                "version": f"v{version}.0",
                "author": self.agent.AGENT_NAME,
                "status": status_label,
                "summary": summary_text,
                "contentPreview": preview_text,
                "created_at": stored_doc.get("created_at"),
            },
            db=database,
        )

        repo = DocumentationRepository(db=database)
        updated = repo.update_document_fields(
            doc_id,
            student_id,
            {
                "library_document_id": lib_doc_id,
                "gridfs_file_id": gridfs_id_str,
                "pdf_filename": filename,
                "pdf_renderer_version": PDF_RENDERER_VERSION,
            },
        )
        return updated or stored_doc

    def update_document(
        self,
        doc_id: str,
        student_id: str,
        sections: Dict[str, Any],
        title: Optional[str] = None,
        status: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not isinstance(sections, dict) or not sections:
            raise ValueError("Non-empty sections object is required when saving edits.")

        source_doc = self.get_document(doc_id, student_id)
        cap = self.agent.normalize_capability(source_doc.get("capability"))
        canonical_pid = str(source_doc["project_id"])

        merged_sections = dict(source_doc.get("sections") or {})
        for key, val in sections.items():
            if cap == DocumentCapability.PROGRESS and key in LOCKED_PROGRESS_FIELDS:
                continue
            merged_sections[key] = val

        output_model = CAPABILITY_OUTPUT_MODELS[cap]
        validated_sections = output_model(**merged_sections).model_dump()

        repo = DocumentationRepository(db=self.db)
        new_version = repo.get_next_version(canonical_pid, cap.value)
        new_doc_id = f"docgen_{cap.value[:4]}_{uuid.uuid4().hex[:10]}"
        now_iso = datetime.now(timezone.utc).isoformat()

        stored_doc = repo.insert_document({
            "doc_id": new_doc_id,
            "project_id": canonical_pid,
            "student_id": str(student_id),
            "student_name": source_doc.get("student_name", "Student Researcher"),
            "project_title": source_doc.get("project_title", "Academic Project"),
            "agent_name": self.agent.AGENT_NAME,
            "capability": cap.value,
            "title": (title.strip() if title and title.strip() else source_doc.get("title")),
            "version": new_version,
            "previous_doc_id": source_doc.get("doc_id"),
            "previous_version": source_doc.get("version"),
            "edit_revision": int(source_doc.get("edit_revision") or 0) + 1,
            "is_edited": True,
            "status": (status.strip() if status and status.strip() else "edited"),
            "failed_sections": [],
            "partial_error": None,
            "user_inputs": source_doc.get("user_inputs") or {},
            "sections": validated_sections,
            "verified_metrics": source_doc.get("verified_metrics"),
            "source_references": source_doc.get("source_references") or {},
            "llm_metadata": source_doc.get("llm_metadata") or {},
            "created_at": now_iso,
            "last_edited_at": now_iso,
        })

        return self._sync_to_document_library(stored_doc)

    def regenerate_section(
        self,
        doc_id: str,
        student_id: str,
        section_key: str,
        instruction: str = "",
    ) -> Dict[str, Any]:
        source_doc = self.get_document(doc_id, student_id)
        cap = self.agent.normalize_capability(source_doc.get("capability"))
        canonical_pid = str(source_doc["project_id"])
        ctx = self._gather_project_context(canonical_pid, student_id)

        source_sections = dict(source_doc.get("sections") or {})
        tracker_cm = (
            nullcontext()
            if has_active_token_tracker()
            else track_agent_tokens(
                self._require_db(),
                agent="documentation_agent",
                operation=f"regenerate_section_{cap.value}",
                user_id=student_id,
                project_id=canonical_pid,
                metadata={"capability": cap.value, "section_key": section_key},
            )
        )
        with tracker_cm:
            with token_call_stage(f"documentation_regen_{cap.value}", agent="documentation_agent"):
                regen_res = self.agent.regenerate_section(
                    capability=cap,
                    current_sections=source_sections,
                    section_key=section_key,
                    instruction=instruction or "",
                    grounded_context=ctx,
                )

        merged_sections = dict(source_sections)
        merged_sections[regen_res.section_key] = regen_res.updated_value
        remaining_failed = [s for s in (source_doc.get("failed_sections") or []) if s != regen_res.section_key]
        if not remaining_failed:
            output_model = CAPABILITY_OUTPUT_MODELS[cap]
            validated_sections = output_model(**merged_sections).model_dump()
        else:
            validated_sections = merged_sections

        repo = DocumentationRepository(db=self.db)
        new_version = repo.get_next_version(canonical_pid, cap.value)
        new_doc_id = f"docgen_{cap.value[:4]}_{uuid.uuid4().hex[:10]}"
        now_iso = datetime.now(timezone.utc).isoformat()

        stored_doc = repo.insert_document({
            "doc_id": new_doc_id,
            "project_id": canonical_pid,
            "student_id": str(student_id),
            "student_name": source_doc.get("student_name", "Student Researcher"),
            "project_title": source_doc.get("project_title", "Academic Project"),
            "agent_name": self.agent.AGENT_NAME,
            "capability": cap.value,
            "title": source_doc.get("title"),
            "version": new_version,
            "previous_doc_id": source_doc.get("doc_id"),
            "previous_version": source_doc.get("version"),
            "edit_revision": int(source_doc.get("edit_revision") or 0),
            "is_edited": bool(source_doc.get("is_edited")),
            "status": "incomplete" if remaining_failed else "regenerated",
            "failed_sections": remaining_failed,
            "regenerated_section": regen_res.section_key,
            "user_inputs": source_doc.get("user_inputs") or {},
            "sections": validated_sections,
            "verified_metrics": source_doc.get("verified_metrics"),
            "source_references": source_doc.get("source_references") or {},
            "llm_metadata": {
                "provider": regen_res.provider,
                "model": regen_res.model,
                "prompt_tokens": regen_res.prompt_tokens,
                "completion_tokens": regen_res.completion_tokens,
                "thoughts_tokens": regen_res.thoughts_tokens,
                "total_tokens": regen_res.total_tokens,
                "latency_ms": regen_res.latency_ms,
                "operation": "regenerate_section",
                "regenerated_section": regen_res.section_key,
            },
            "created_at": now_iso,
            "last_edited_at": source_doc.get("last_edited_at"),
        })

        token_record = DocumentationTokenUsageRecord(
            usage_id=f"tok_{uuid.uuid4().hex[:12]}",
            student_id=str(student_id),
            project_id=canonical_pid,
            doc_id=new_doc_id,
            agent_name=self.agent.AGENT_NAME,
            capability=cap.value,
            operation="regenerate_section",
            provider=regen_res.provider,
            model=regen_res.model,
            prompt_tokens=regen_res.prompt_tokens,
            completion_tokens=regen_res.completion_tokens,
            total_tokens=regen_res.total_tokens,
            thoughts_tokens=regen_res.thoughts_tokens,
            latency_ms=regen_res.latency_ms,
            status="success",
            recorded_in_shared_ledger=True,
            created_at=now_iso,
        )
        repo.insert_token_usage(token_record.model_dump())

        return self._sync_to_document_library(stored_doc)

    def sync_document_to_library(self, doc_id: str, student_id: str) -> Dict[str, Any]:
        """Idempotently sync an already-generated report to the Document Library without invoking Groq."""
        source_doc = self.get_document(doc_id, student_id)
        return self._sync_to_document_library(source_doc)

    def retry_incomplete_sections(self, doc_id: str, student_id: str) -> Dict[str, Any]:
        """
        Retries ONLY failed/missing sections of an incomplete document without regenerating completed ones.
        If all sections already succeeded but Document Library registration failed/missing, syncs library entry without invoking Groq.
        """
        source_doc = self.get_document(doc_id, student_id)
        failed = list(source_doc.get("failed_sections") or [])
        if not failed:
            lib_id = source_doc.get("library_document_id")
            if not lib_id:
                return self._sync_to_document_library(source_doc)
            database = self._require_db()
            exists_in_lib = database[Config.MONGODB_COLLECTION_DOCUMENTS].find_one(
                {"$or": [{"id": lib_id}, {"document_id": lib_id}, {"documentation_doc_id": str(doc_id)}]}
            )
            if not exists_in_lib:
                return self._sync_to_document_library(source_doc)
            return source_doc

        cap = self.agent.normalize_capability(source_doc.get("capability"))
        canonical_pid = str(source_doc["project_id"])
        ctx = self._gather_project_context(canonical_pid, student_id)

        tracker_cm = (
            nullcontext()
            if has_active_token_tracker()
            else track_agent_tokens(
                self._require_db(),
                agent="documentation_agent",
                operation=f"retry_incomplete_{cap.value}",
                user_id=student_id,
                project_id=canonical_pid,
                metadata={"capability": cap.value, "failed_sections": failed},
            )
        )
        with tracker_cm:
            with token_call_stage(f"documentation_retry_{cap.value}", agent="documentation_agent"):
                retry_res = self.agent.retry_failed_sections(
                    capability=cap,
                    current_sections=dict(source_doc.get("sections") or {}),
                    failed_sections=failed,
                    grounded_context=ctx,
                    validated_inputs=source_doc.get("user_inputs") or {},
                )

        repo = DocumentationRepository(db=self.db)
        new_version = repo.get_next_version(canonical_pid, cap.value)
        new_doc_id = f"docgen_{cap.value[:4]}_{uuid.uuid4().hex[:10]}"
        now_iso = datetime.now(timezone.utc).isoformat()

        stored_doc = repo.insert_document({
            "doc_id": new_doc_id,
            "project_id": canonical_pid,
            "student_id": str(student_id),
            "student_name": source_doc.get("student_name", "Student Researcher"),
            "project_title": source_doc.get("project_title", "Academic Project"),
            "agent_name": self.agent.AGENT_NAME,
            "capability": cap.value,
            "title": source_doc.get("title"),
            "version": new_version,
            "previous_doc_id": source_doc.get("doc_id"),
            "previous_version": source_doc.get("version"),
            "edit_revision": int(source_doc.get("edit_revision") or 0),
            "is_edited": bool(source_doc.get("is_edited")),
            "status": retry_res.status,
            "failed_sections": retry_res.failed_sections,
            "partial_error": retry_res.partial_error,
            "user_inputs": source_doc.get("user_inputs") or {},
            "sections": retry_res.sections,
            "verified_metrics": retry_res.verified_metrics or source_doc.get("verified_metrics"),
            "source_references": source_doc.get("source_references") or {},
            "llm_metadata": {
                "provider": retry_res.provider,
                "model": retry_res.model,
                "prompt_tokens": retry_res.prompt_tokens,
                "completion_tokens": retry_res.completion_tokens,
                "thoughts_tokens": retry_res.thoughts_tokens,
                "total_tokens": retry_res.total_tokens,
                "latency_ms": retry_res.latency_ms,
                "operation": "retry_incomplete",
            },
            "created_at": now_iso,
            "last_edited_at": source_doc.get("last_edited_at"),
        })

        token_record = DocumentationTokenUsageRecord(
            usage_id=f"tok_{uuid.uuid4().hex[:12]}",
            student_id=str(student_id),
            project_id=canonical_pid,
            doc_id=new_doc_id,
            agent_name=self.agent.AGENT_NAME,
            capability=cap.value,
            operation="retry_incomplete",
            provider=retry_res.provider,
            model=retry_res.model,
            prompt_tokens=retry_res.prompt_tokens,
            completion_tokens=retry_res.completion_tokens,
            total_tokens=retry_res.total_tokens,
            thoughts_tokens=retry_res.thoughts_tokens,
            latency_ms=retry_res.latency_ms,
            status="incomplete" if retry_res.status == "incomplete" else "success",
            recorded_in_shared_ledger=True,
            created_at=now_iso,
        )
        repo.insert_token_usage(token_record.model_dump())

        return self._sync_to_document_library(stored_doc)

    def export_pdf(self, doc_id: str, student_id: str) -> Tuple[bytes, str]:
        database = self._require_db()
        doc = self.get_document(doc_id, student_id)
        gridfs_id_str = doc.get("gridfs_file_id")
        if gridfs_id_str and doc.get("pdf_renderer_version") == PDF_RENDERER_VERSION:
            try:
                fs = get_gridfs(database)
                try:
                    oid = ObjectId(gridfs_id_str)
                except Exception:
                    oid = gridfs_id_str
                if fs.exists(oid):
                    raw = fs.get(oid).read()
                    filename = doc.get("pdf_filename") or render_documentation_pdf(doc)[1]
                    return raw, filename
            except Exception as exc:
                logger.warning("GridFS read fallback to live ReportLab render for %s: %s", doc_id, exc)

        return render_documentation_pdf(doc)

    def list_project_documents(
        self,
        project_id: str,
        student_id: str,
        capability: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        proj = self._verify_project_ownership(project_id, student_id)
        canonical_pid = str(proj.get("project_id") or project_id)
        cap_val = self.agent.normalize_capability(capability).value if capability else None
        return DocumentationRepository(db=self.db).get_documents_by_project(
            canonical_pid, student_id=student_id, capability=cap_val
        )

    def get_latest_project_documents(
        self,
        project_id: str,
        student_id: str,
        capability: Optional[str] = None,
    ) -> Any:
        proj = self._verify_project_ownership(project_id, student_id)
        canonical_pid = str(proj.get("project_id") or project_id)
        repo = DocumentationRepository(db=self.db)
        if capability:
            cap_val = self.agent.normalize_capability(capability).value
            return repo.get_latest_by_project_and_capability(
                canonical_pid, cap_val, student_id=student_id
            )
        return {
            cap.value: repo.get_latest_by_project_and_capability(
                canonical_pid, cap.value, student_id=student_id
            )
            for cap in self.agent.CAPABILITIES
        }

    def get_document(self, doc_id: str, student_id: str) -> Dict[str, Any]:
        self._require_db()
        doc = DocumentationRepository(db=self.db).get_document_by_id(doc_id)
        if not doc:
            raise FileNotFoundError(f"Documentation record '{doc_id}' not found.")
        if str(doc.get("student_id")) != str(student_id):
            raise PermissionError("Unauthorized: you do not have access to this document.")
        return doc

    def get_token_usage(
        self,
        student_id: str,
        project_id: Optional[str] = None,
        capability: Optional[str] = None,
    ) -> Dict[str, Any]:
        self._require_db()
        canonical_pid = None
        if project_id:
            proj = self._verify_project_ownership(project_id, student_id)
            canonical_pid = str(proj.get("project_id") or project_id)
        cap_val = self.agent.normalize_capability(capability).value if capability else None

        repo = DocumentationRepository(db=self.db)
        records = repo.list_token_usage(
            student_id=student_id, project_id=canonical_pid, capability=cap_val
        )
        summary = repo.summarize_token_usage(student_id=student_id, project_id=canonical_pid)
        return {"records": records, "summary": summary}
