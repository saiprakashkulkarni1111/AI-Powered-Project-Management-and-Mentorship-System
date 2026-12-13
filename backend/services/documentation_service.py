"""
Service Layer for the AETHERIS Documentation Generation Agent.

Coordinates:
- Project ownership enforcement & grounded context gathering from MongoDB
- Execution of the single unified DocumentationGenerationAgent (synopsis, methodology, progress)
- Deterministic Python progress calculation (zero AI fabrication)
- Versioned document storage in `documentation_reports`
- Isolated Gemini token telemetry persistence in `documentation_token_usage`
"""

from datetime import datetime, timezone
import json
import logging
from typing import Any, Dict, List, Optional, Tuple
import uuid

from bson import ObjectId

from agents.documentation_agent import (
    DocumentationGenerationAgent,
    compute_verified_progress_metrics,
)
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

        # Distinguish non-existent project (404) from unauthorized access (403)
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

        # Retrieve tasks & milestones (supporting both canonical project_id and legacy _id links)
        tasks = TaskRepository.get_tasks_by_project(canonical_pid, student_id=student_id, db=database)
        milestones = MilestoneRepository.get_milestones_by_project(canonical_pid, student_id=student_id, db=database)

        if not tasks or not milestones:
            pid_candidates: List[Any] = [canonical_pid, str(project_id)]
            if proj.get("id") and str(proj["id"]) not in pid_candidates:
                pid_candidates.append(str(proj["id"]))
            raw_proj = database[Config.MONGODB_COLLECTION_PROJECTS].find_one({"project_id": canonical_pid})
            if raw_proj and raw_proj.get("_id"):
                pid_candidates.append(raw_proj["_id"])
                pid_candidates.append(str(raw_proj["_id"]))

            if not tasks:
                tasks = [
                    serialize_mongo_doc(t)
                    for t in database[Config.MONGODB_COLLECTION_TASKS].find(
                        {"project_id": {"$in": pid_candidates}}
                    )
                ]
            if not milestones:
                milestones = [
                    serialize_mongo_doc(m)
                    for m in database[Config.MONGODB_COLLECTION_MILESTONES].find(
                        {"project_id": {"$in": pid_candidates}}
                    )
                ]

        activity = TaskRepository.get_activity_by_project(canonical_pid, student_id=student_id, limit=15, db=database)

        return {
            "project": proj,
            "student": user,
            "feasibility": feas_doc,
            "scope": scope_doc,
            "workflow": wf_doc,
            "tasks": tasks,
            "milestones": milestones,
            "activity": activity,
        }

    def get_project_context_summary(self, project_id: str, student_id: str) -> Dict[str, Any]:
        ctx = self._gather_project_context(project_id, student_id)
        proj = ctx["project"]
        feas = ctx.get("feasibility") or {}
        feas_rep = feas.get("feasibility_report") or {}
        scope = ctx.get("scope") or {}
        scope_gen = scope.get("generated_scope") or {}
        metrics = compute_verified_progress_metrics(ctx["tasks"], ctx["milestones"])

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
            "status": "generated",
            "user_inputs": result.validated_inputs,
            "sections": result.sections,
            "verified_metrics": result.verified_metrics,
            "source_references": {
                "feasibility_report_id": feas.get("report_id"),
                "scope_report_id": scope.get("scope_report_id"),
                "workflow_id": wf.get("workflow_id"),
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

        # Persist token telemetry in isolated documentation_token_usage collection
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
            status="success",
            created_at=now_iso,
        )
        repo.insert_token_usage(token_record.model_dump())

        stored_doc = self._sync_to_document_library(stored_doc)
        return stored_doc

    def _build_preview_and_summary(self, stored_doc: Dict[str, Any]) -> Tuple[str, str]:
        sections = stored_doc.get("sections") or {}
        cap = str(stored_doc.get("capability") or "synopsis")
        title = stored_doc.get("title") or "Documentation Report"
        version = stored_doc.get("version") or 1
        created_at = stored_doc.get("created_at") or ""

        summary = (
            sections.get("abstract")
            or sections.get("proposed_system_approach")
            or sections.get("narrative_summary")
            or sections.get("project_overview")
            or f"Generated {_CAPABILITY_TITLES.get(DocumentCapability(cap), 'Documentation')} (v{version})."
        )

        lines = [f"{title} (v{version})", f"Generated: {created_at}", ""]
        for k, v in sections.items():
            heading = str(k).replace("_", " ").title()
            if isinstance(v, list):
                lines.append(f"{heading}:\n" + "\n".join(f"  - {item}" for item in v))
            elif isinstance(v, dict):
                lines.append(f"{heading}: " + json.dumps(v, indent=2, default=str))
            else:
                lines.append(f"{heading}:\n{v}")
            lines.append("")
        return str(summary)[:280], "\n".join(lines)[:6000]

    def _sync_to_document_library(self, stored_doc: Dict[str, Any]) -> Dict[str, Any]:
        """
        Renders the ReportLab PDF once for this immutable version, persists the binary
        to GridFS, and upserts metadata in `documents` without creating duplicates.
        """
        database = self._require_db()
        doc_id = str(stored_doc["doc_id"])
        lib_doc_id = f"doc_{doc_id}"
        cap_val = str(stored_doc.get("capability") or "synopsis")
        version = stored_doc.get("version") or 1
        proj_id = str(stored_doc["project_id"])
        student_id = str(stored_doc["student_id"])

        pdf_bytes, filename = render_documentation_pdf(stored_doc)
        fs = get_gridfs(database)

        # Avoid duplicate GridFS storage if this exact version is already synced
        existing_lib = DocumentRepository.get_document_by_id(lib_doc_id, db=database)
        gridfs_id_str = (existing_lib or {}).get("gridfs_file_id") or stored_doc.get("gridfs_file_id")
        reuse_gridfs = False
        if gridfs_id_str:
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
        """
        Saves user edits as a NEW version in `documentation_reports` so all
        previous versions remain preserved, and syncs the new PDF to GridFS / Document Library.
        """
        if not isinstance(sections, dict) or not sections:
            raise ValueError("Non-empty sections object is required when saving edits.")

        source_doc = self.get_document(doc_id, student_id)
        cap = self.agent.normalize_capability(source_doc.get("capability"))
        canonical_pid = str(source_doc["project_id"])

        merged_sections = dict(source_doc.get("sections") or {})
        for key, val in sections.items():
            if cap == DocumentCapability.PROGRESS and key in LOCKED_PROGRESS_FIELDS:
                # Preserve verified MongoDB metrics/task snapshots against accidental tampering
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
        """
        Regenerates only the selected section using the dedicated Documentation Gemini service,
        preserves all other sections, saves the result as a NEW version, logs separate token
        usage (`operation='regenerate_section'`), and syncs the new PDF to Document Library.
        """
        source_doc = self.get_document(doc_id, student_id)
        cap = self.agent.normalize_capability(source_doc.get("capability"))
        canonical_pid = str(source_doc["project_id"])
        ctx = self._gather_project_context(canonical_pid, student_id)

        source_sections = dict(source_doc.get("sections") or {})
        regen_res = self.agent.regenerate_section(
            capability=cap,
            current_sections=source_sections,
            section_key=section_key,
            instruction=instruction or "",
            grounded_context=ctx,
        )

        merged_sections = dict(source_sections)
        merged_sections[regen_res.section_key] = regen_res.updated_value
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
            "title": source_doc.get("title"),
            "version": new_version,
            "previous_doc_id": source_doc.get("doc_id"),
            "previous_version": source_doc.get("version"),
            "edit_revision": int(source_doc.get("edit_revision") or 0),
            "is_edited": bool(source_doc.get("is_edited")),
            "status": "regenerated",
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
            created_at=now_iso,
        )
        repo.insert_token_usage(token_record.model_dump())

        return self._sync_to_document_library(stored_doc)

    def export_pdf(self, doc_id: str, student_id: str) -> Tuple[bytes, str]:
        """
        Exports a formatted ReportLab PDF for the given `doc_id`, enforcing ownership.
        Streams the stored GridFS PDF if available, otherwise renders directly from MongoDB.
        Never calls Gemini during PDF export.
        """
        database = self._require_db()
        doc = self.get_document(doc_id, student_id)
        gridfs_id_str = doc.get("gridfs_file_id")
        if gridfs_id_str:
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
