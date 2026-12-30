"""
Academic Report Generator Service (Synopsis, Methodology, Progress Report).
Generates structured, grounded project documents strictly from actual MongoDB Atlas records
(project details, feasibility report, scope report, tasks, milestones, workflows),
stores them in 'generated_reports', and automatically registers them in 'documents'.
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, Optional

from config import Config
from repositories.project_repository import ProjectRepository
from repositories.feasibility_repository import FeasibilityRepository
from repositories.scope_repository import ScopeRepository
from repositories.milestone_repository import MilestoneRepository
from repositories.task_repository import TaskRepository
from repositories.workflow_repository import WorkflowRepository
from repositories.document_repository import DocumentRepository
from repositories.report_repository import ReportRepository
from repositories.user_repository import UserRepository
from services.groq_service import generate_structured_completion as _default_report_generate_structured, get_groq_model_name

generate_structured_completion = _default_report_generate_structured
from services.mongodb_service import get_mongo_db
from services.token_usage_service import track_agent_tokens

logger = logging.getLogger("Aetheris.ReportGenerator")


class ReportGeneratorService:
    def __init__(self, db=None):
        self._db = db

    @property
    def db(self):
        return self._db if self._db is not None else get_mongo_db()

    def _gather_project_context(self, project_id: str, student_id: str) -> Dict[str, Any]:
        database = self.db
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable.")

        proj = ProjectRepository(db=database).get_project_by_id(project_id, student_id=student_id)
        if not proj:
            raise PermissionError("Project not found or access denied.")

        user = UserRepository(db=database).find_by_id(student_id) or {}
        feas_doc = FeasibilityRepository(db=database).get_latest_by_project(project_id)
        if feas_doc and str(feas_doc.get("student_id")) != str(student_id):
            feas_doc = None
        scope_doc = ScopeRepository(db=database).get_latest_by_project(project_id, student_id=student_id)
        wf_doc = WorkflowRepository(db=database).get_latest_for_project(project_id, student_id=student_id)
        tasks = TaskRepository.get_tasks_by_project(project_id, student_id=student_id, db=database)
        milestones = MilestoneRepository.get_milestones_by_project(project_id, student_id=student_id, db=database)
        activity = TaskRepository.get_activity_by_project(project_id, student_id=student_id, limit=15, db=database)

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

    def generate_report(self, project_id: str, student_id: str, report_type: str) -> Dict[str, Any]:
        r_type = (report_type or "").strip().lower()
        if r_type not in ("synopsis", "methodology", "progress"):
            raise ValueError("Unsupported report_type. Must be 'synopsis', 'methodology', or 'progress'.")

        ctx = self._gather_project_context(project_id, student_id)
        with track_agent_tokens(
            self.db,
            agent="report_generator",
            operation=f"generate_{r_type}",
            user_id=student_id,
            project_id=project_id,
            metadata={"report_type": r_type},
        ) as token_tracker:
            if r_type == "synopsis":
                sections, metrics = self._build_synopsis(ctx)
                title = f"Project Synopsis: {ctx['project'].get('project_title', 'Capstone')}"
                category = "Project Synopsis"
            elif r_type == "methodology":
                sections, metrics = self._build_methodology(ctx)
                title = f"Project Methodology: {ctx['project'].get('project_title', 'Capstone')}"
                category = "Methodology Report"
            else:
                sections, metrics = self._build_progress_report(ctx)
                title = f"Project Progress Report: {ctx['project'].get('project_title', 'Capstone')}"
                category = "Progress Report"

        rep_repo = ReportRepository(db=self.db)
        version = rep_repo.get_next_version(project_id, r_type)
        report_id = f"rep_{r_type[:4]}_{uuid.uuid4().hex[:10]}"
        now_iso = datetime.now(timezone.utc).isoformat()

        feas = ctx.get("feasibility") or {}
        scope = ctx.get("scope") or {}

        stored_doc = rep_repo.insert_report({
            "report_id": report_id,
            "project_id": str(project_id),
            "student_id": str(student_id),
            "student_name": (ctx.get("student") or {}).get("name", "Student Researcher"),
            "project_title": ctx["project"].get("project_title", "Academic Project"),
            "report_type": r_type,
            "title": title,
            "version": version,
            "sections": sections,
            "metrics": metrics,
            "source_references": {
                "feasibility_report_id": feas.get("report_id"),
                "scope_report_id": scope.get("scope_report_id"),
                "workflow_id": (ctx.get("workflow") or {}).get("workflow_id"),
            },
            "ai_model": get_groq_model_name(),
            "gemini_model": get_groq_model_name(),
            "token_usage": token_tracker.usage if token_tracker.usage.get("calls") else None,
            "created_at": now_iso,
        })

        # Automatically register inside MongoDB 'documents' collection for Document Library
        summary_text = (
            sections.get("abstract")
            or sections.get("proposed_system_approach")
            or sections.get("project_overview")
            or f"Generated {category} (v{version})."
        )
        preview_lines = [f"{title} (v{version})", f"Generated: {now_iso}", ""]
        for k, v in sections.items():
            heading = k.replace("_", " ").title()
            if isinstance(v, list):
                preview_lines.append(f"{heading}:\n" + "\n".join(f"  - {item}" for item in v))
            elif isinstance(v, dict):
                preview_lines.append(f"{heading}: " + json.dumps(v, indent=2))
            else:
                preview_lines.append(f"{heading}:\n{v}")
            preview_lines.append("")

        DocumentRepository.create_document({
            "id": f"doc_{report_id}",
            "document_id": f"doc_{report_id}",
            "project_id": str(project_id),
            "student_id": str(student_id),
            "name": f"{r_type.capitalize()}_Report_v{version}.pdf",
            "title": f"{title} (v{version})",
            "category": category,
            "document_source": "generated",
            "report_type": r_type,
            "source_report_id": report_id,
            "size": "PDF (Dynamic)",
            "mime_type": "application/pdf",
            "version": f"v{version}.0",
            "author": "AETHERIS Academic Generator",
            "status": "Generated",
            "summary": str(summary_text)[:280],
            "contentPreview": "\n".join(preview_lines)[:6000],
            "created_at": now_iso,
        }, db=self.db)

        return stored_doc

    def _build_synopsis(self, ctx: Dict[str, Any]) -> tuple[Dict[str, Any], Dict[str, Any]]:
        proj = ctx["project"]
        feas = ctx.get("feasibility") or {}
        feas_rep = feas.get("feasibility_report") or {}
        scope = ctx.get("scope") or {}
        scope_gen = scope.get("generated_scope") or {}

        grounded_context = {
            "project_title": proj.get("project_title"),
            "domain": proj.get("domain"),
            "academic_level": proj.get("academic_level"),
            "problem_statement": proj.get("problem_statement"),
            "approved_problem_statement": feas_rep.get("refined_problem_statement") or proj.get("problem_statement"),
            "duration_weeks": proj.get("duration_weeks", 12),
            "team_size": proj.get("team_size", 1),
            "student_skills": proj.get("student_skills") or ctx["student"].get("skills") or [],
            "preferred_technologies": (
                proj.get("selected_technologies")
                or proj.get("preferred_technologies")
                or proj.get("technology_stack")
                or []
            ),
            "feasibility_verdict": feas.get("verdict"),
            "feasibility_score": feas.get("feasibility_score"),
            "feasibility_risks": feas_rep.get("concerns") or [],
            "scope_overview": scope_gen.get("project_overview"),
            "scope_objectives": scope_gen.get("project_objectives") or [],
            "required_concepts": scope_gen.get("required_concepts") or [],
            "in_scope_features": scope_gen.get("in_scope_features") or [],
            "out_of_scope_features": scope_gen.get("out_of_scope_features") or [],
            "scope_limitations": scope_gen.get("limitations") or [],
            "scope_dependencies": scope_gen.get("dependencies") or [],
        }

        sys_inst = (
            "You are an academic capstone report author for AETHERIS. Write a formal, realistic Project Synopsis "
            "strictly grounded in the provided JSON project, feasibility, and scope records. "
            "Do NOT fabricate completed experiments, fake metrics, or unrelated technologies. "
            "Only list required_technologies from skills, preferred_technologies, or scope dependencies where available (else state 'Technology Stack Recommendation Agent pending integration'). "
            "Return strictly valid JSON with keys: "
            "project_title (str), abstract (str), introduction (str), problem_statement (str), "
            "objectives (list[str]), proposed_solution (str), project_scope (str), proposed_methodology (str), "
            "expected_outcomes (list[str]), required_technologies (list[str]), limitations (list[str]), conclusion (str)."
        )

        user_prompt = (
            "<PROJECT_CONTEXT>\n"
            f"{json.dumps(grounded_context, indent=2)}\n"
            "</PROJECT_CONTEXT>\n\n"
            "Generate the structured Academic Project Synopsis JSON."
        )

        if generate_structured_completion is not _default_report_generate_structured:
            raw = generate_structured_completion(
                system_instruction=sys_inst,
                user_content=user_prompt,
                model_name=get_groq_model_name(),
            )
        else:
            from services.llm_provider_router import call_routed_structured_legacy
            raw, _u, _m = call_routed_structured_legacy(
                agent="report_generator",
                system_instruction=sys_inst,
                user_content=user_prompt,
                model_name=get_groq_model_name(),
                reasoning_effort="low",
                notify_active_tracker=True,
            )
        parsed = json.loads(raw)
        return parsed, {"feasibility_score": feas.get("feasibility_score"), "scope_version": scope.get("scope_version")}

    def _build_methodology(self, ctx: Dict[str, Any]) -> tuple[Dict[str, Any], Dict[str, Any]]:
        proj = ctx["project"]
        feas = ctx.get("feasibility") or {}
        feas_rep = feas.get("feasibility_report") or {}
        scope = ctx.get("scope") or {}
        scope_gen = scope.get("generated_scope") or {}

        grounded_context = {
            "project_title": proj.get("project_title"),
            "domain": proj.get("domain"),
            "academic_level": proj.get("academic_level"),
            "approved_problem_statement": feas_rep.get("refined_problem_statement") or proj.get("problem_statement"),
            "duration_weeks": proj.get("duration_weeks", 12),
            "team_size": proj.get("team_size", 1),
            "constraints": proj.get("constraints") or [],
            "available_resources": proj.get("available_resources") or [],
            "selected_technologies": (
                proj.get("selected_technologies")
                or proj.get("preferred_technologies")
                or proj.get("technology_stack")
                or []
            ),
            "scope_overview": scope_gen.get("project_overview"),
            "core_modules": scope_gen.get("core_modules") or [],
            "functional_requirements": scope_gen.get("functional_requirements") or [],
            "non_functional_requirements": scope_gen.get("non_functional_requirements") or [],
            "required_concepts": scope_gen.get("required_concepts") or [],
            "in_scope_features": scope_gen.get("in_scope_features") or [],
            "out_of_scope_features": scope_gen.get("out_of_scope_features") or [],
            "limitations": scope_gen.get("limitations") or [],
            "success_criteria": scope_gen.get("success_criteria") or [],
        }

        sys_inst = (
            "You are an academic systems engineering mentor for AETHERIS. Author a rigorous Project Methodology report "
            "grounded strictly in the saved project and approved scope definition. "
            "Clearly label all approaches as PROPOSED methodology (not completed implementation unless already completed), "
            "and NEVER invent benchmark numbers or unverified technologies. "
            "Return strictly valid JSON with keys: "
            "proposed_system_approach (str), development_methodology (str), system_architecture_description (str), "
            "implementation_phases (list[str]), required_modules (list[str]), data_collection_and_input_processing (str), "
            "testing_strategy (list[str]), evaluation_methodology (str), expected_results (list[str]), limitations (list[str])."
        )

        user_prompt = (
            "<APPROVED_PROJECT_SCOPE>\n"
            f"{json.dumps(grounded_context, indent=2)}\n"
            "</APPROVED_PROJECT_SCOPE>\n\n"
            "Generate the structured Project Methodology JSON."
        )

        if generate_structured_completion is not _default_report_generate_structured:
            raw = generate_structured_completion(
                system_instruction=sys_inst,
                user_content=user_prompt,
                model_name=get_groq_model_name(),
            )
        else:
            from services.llm_provider_router import call_routed_structured_legacy
            raw, _u, _m = call_routed_structured_legacy(
                agent="report_generator",
                system_instruction=sys_inst,
                user_content=user_prompt,
                model_name=get_groq_model_name(),
                reasoning_effort="low",
                notify_active_tracker=True,
            )
        parsed = json.loads(raw)
        return parsed, {"modules_count": len(scope_gen.get("core_modules") or [])}

    def _build_progress_report(self, ctx: Dict[str, Any]) -> tuple[Dict[str, Any], Dict[str, Any]]:
        proj = ctx["project"]
        tasks = ctx["tasks"]
        milestones = ctx["milestones"]
        wf = ctx.get("workflow") or {}
        feas = ctx.get("feasibility") or {}
        scope = ctx.get("scope") or {}

        completed_tasks = [t for t in tasks if t.get("status") == "completed"]
        in_progress_tasks = [t for t in tasks if t.get("status") in ("in_progress", "in_review")]
        pending_tasks = [t for t in tasks if t.get("status") == "backlog"]

        completed_milestones = [m for m in milestones if m.get("status") == "completed"]
        pending_milestones = [m for m in milestones if m.get("status") != "completed"]

        completed_analyses = []
        if feas:
            completed_analyses.append(f"Feasibility Analysis (v{feas.get('report_version', 1)}, verdict={feas.get('verdict')}, score={feas.get('feasibility_score')}/10)")
        if scope:
            completed_analyses.append(f"Academic Scope Definition (v{scope.get('scope_version', 1)}, status={scope.get('scope_status')})")

        # Exact mathematical progress strictly from MongoDB records
        if milestones:
            actual_progress_pct = round(sum(m.get("progress", 0) for m in milestones) / len(milestones))
        elif tasks:
            actual_progress_pct = round((len(completed_tasks) / len(tasks)) * 100)
        else:
            actual_progress_pct = 0

        verified_facts = {
            "project_title": proj.get("project_title"),
            "project_created_at": proj.get("created_at"),
            "reporting_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "completed_agent_analyses": completed_analyses or ["None executed yet"],
            "workflow_status": wf.get("workflow_status") or "not_started",
            "total_tasks": len(tasks),
            "completed_tasks": [f"{t['id']}: {t['title']}" for t in completed_tasks],
            "in_progress_tasks": [f"{t['id']}: {t['title']} ({t.get('status')})" for t in in_progress_tasks],
            "pending_tasks": [f"{t['id']}: {t['title']}" for t in pending_tasks],
            "total_milestones": len(milestones),
            "completed_milestones": [f"{m['title']}" for m in completed_milestones],
            "pending_milestones": [f"{m['title']} ({m.get('progress', 0)}%)" for m in pending_milestones],
            "actual_progress_percentage": actual_progress_pct,
            "feasibility_concerns": (feas.get("feasibility_report") or {}).get("concerns") or [],
            "recent_activity": [f"{a.get('action')}: {a.get('details')}" for a in (ctx.get("activity") or [])[:6]],
        }

        sys_inst = (
            "You are an objective Academic Project Auditor for AETHERIS. Summarize ONLY the verified database facts below into a Progress Report. "
            "CRITICAL RULE: NEVER fabricate completed tasks, completed milestones, or higher percentages than provided. "
            "If completed_tasks is empty, explicitly state 'No tasks completed yet'. "
            "Return strictly valid JSON with keys: "
            "project_overview (str), reporting_period (str), recorded_issues (list[str]), next_planned_activities (list[str])."
        )

        if generate_structured_completion is not _default_report_generate_structured:
            raw = generate_structured_completion(
                system_instruction=sys_inst,
                user_content=f"<VERIFIED_MONGODB_RECORDS>\n{json.dumps(verified_facts, indent=2)}\n</VERIFIED_MONGODB_RECORDS>",
                model_name=get_groq_model_name(),
            )
        else:
            from services.llm_provider_router import call_routed_structured_legacy
            raw, _u, _m = call_routed_structured_legacy(
                agent="report_generator",
                system_instruction=sys_inst,
                user_content=f"<VERIFIED_MONGODB_RECORDS>\n{json.dumps(verified_facts, indent=2)}\n</VERIFIED_MONGODB_RECORDS>",
                model_name=get_groq_model_name(),
                reasoning_effort="low",
                notify_active_tracker=True,
            )
        narrative = json.loads(raw)

        sections = {
            "project_overview": narrative.get("project_overview", f"Progress audit for {proj.get('project_title')}."),
            "reporting_period": narrative.get("reporting_period", f"{str(proj.get('created_at', ''))[:10]} to {datetime.now(timezone.utc).strftime('%Y-%m-%d')}"),
            "completed_agent_analyses": verified_facts["completed_agent_analyses"],
            "completed_milestones": verified_facts["completed_milestones"],
            "pending_milestones": verified_facts["pending_milestones"],
            "completed_tasks": verified_facts["completed_tasks"],
            "in_progress_tasks": verified_facts["in_progress_tasks"],
            "pending_tasks": verified_facts["pending_tasks"],
            "actual_progress_percentage": actual_progress_pct,
            "recorded_issues": narrative.get("recorded_issues") or verified_facts["feasibility_concerns"] or ["No blockers recorded."],
            "next_planned_activities": narrative.get("next_planned_activities") or ["Continue working through active backlog tasks and milestones."],
        }
        return sections, {
            "actual_progress_percentage": actual_progress_pct,
            "total_tasks": len(tasks),
            "completed_tasks_count": len(completed_tasks),
            "in_progress_tasks_count": len(in_progress_tasks),
            "pending_tasks_count": len(pending_tasks),
            "completed_milestones_count": len(completed_milestones),
            "pending_milestones_count": len(pending_milestones),
        }
