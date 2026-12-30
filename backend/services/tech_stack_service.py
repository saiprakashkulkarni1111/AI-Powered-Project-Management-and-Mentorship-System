"""
Service Layer for AETHERIS Technology Stack Recommendation Agent.

Connects project context (Feasibility, Scope, Team Profiles, Constraints),
persists recommendation reports in `tech_stack_reports`, persists selected
technologies on `projects`, tracks Groq tokens centrally, and coordinates
bounded Technology Stack -> Risk Assessment triggers without recursion.
"""

from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional

from agents.tech_stack_agent import TechStackRecommendationAgent
from config import Config
from repositories.feasibility_repository import FeasibilityRepository
from repositories.project_repository import ProjectRepository
from repositories.scope_repository import ScopeRepository
from repositories.tech_stack_repository import TechStackRepository
from services.milestone_service import _resolve_project_members
from services.mongodb_service import get_mongo_db
from services.skill_assessment_service import build_student_skill_context
from services.token_usage_service import has_active_token_tracker, track_agent_tokens

logger = logging.getLogger("Aetheris.TechStackService")


class TechStackService:
    def __init__(self, db: Any = None):
        self._db = db
        self.agent = TechStackRecommendationAgent()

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
        owned = proj_repo.get_project_by_id(project_id, student_id=student_id)
        if owned:
            return owned
        existing_any = proj_repo.get_project_by_id(project_id, student_id=None)
        if existing_any:
            raise PermissionError("Unauthorized: you do not have access to this project.")
        raise FileNotFoundError(f"Project '{project_id}' not found.")

    def _gather_context(self, project_id: str, student_id: str) -> Dict[str, Any]:
        database = self._require_db()
        proj = self._verify_project_ownership(project_id, student_id)
        canonical_pid = str(proj.get("project_id") or proj.get("id") or project_id)

        user_doc = database[Config.MONGODB_COLLECTION_USERS].find_one(
            {"$or": [{"student_id": str(student_id)}, {"id": str(student_id)}]}
        ) or {}
        student_skills = list(
            dict.fromkeys(
                [str(s).strip() for s in (proj.get("student_skills") or []) if str(s).strip()]
                + [str(s).strip() for s in (user_doc.get("skills") or []) if str(s).strip()]
            )
        )

        members = _resolve_project_members(database, proj)
        team_skills = list(
            dict.fromkeys(
                student_skills
                + [
                    str(sk).strip()
                    for m in members
                    for sk in (m.get("skills") or [])
                    if str(sk).strip()
                ]
            )
        )

        feas_doc = FeasibilityRepository(db=database).get_latest_by_project(canonical_pid)
        feas_rep = (feas_doc or {}).get("feasibility_report") if feas_doc and str(feas_doc.get("student_id")) == str(student_id) else None

        scope_doc = ScopeRepository(db=database).get_latest_by_project(canonical_pid)
        scope_rep = None
        scope_meta = None
        if scope_doc and str(scope_doc.get("student_id")) == str(student_id):
            scope_rep = scope_doc.get("generated_scope") or scope_doc.get("scope_report")
            if isinstance(scope_rep, dict):
                scope_meta = {
                    "scope_report_id": scope_doc.get("scope_report_id"),
                    "scope_version": scope_doc.get("scope_version") or 1,
                    "overview": str(scope_rep.get("project_overview") or "")[:400],
                    "objectives": (scope_rep.get("project_objectives") or [])[:5],
                    "core_modules": [
                        m.get("module_name") if isinstance(m, dict) else str(m)
                        for m in (scope_rep.get("core_modules") or [])[:8]
                    ],
                    "in_scope_count": len(scope_rep.get("in_scope_features") or []),
                }

        return {
            "project": proj,
            "canonical_project_id": canonical_pid,
            "academic_level": proj.get("academic_level") or user_doc.get("academic_level") or "Undergraduate",
            "student_skills": student_skills,
            "student_skill_profile": build_student_skill_context(database, student_id),
            "team_skills": team_skills,
            "team_profiles": members,
            "feasibility": feas_rep,
            "scope": scope_rep,
            "scope_meta": scope_meta,
        }

    def get_project_tech_stack_state(self, project_id: str, student_id: str) -> Dict[str, Any]:
        """Return saved selected technologies and recommendation history (zero LLM tokens)."""
        database = self._require_db()
        ctx = self._gather_context(project_id, student_id)
        canonical_pid = ctx["canonical_project_id"]
        proj = ctx["project"]

        repo = TechStackRepository(db=database)
        latest = repo.get_latest_by_project(canonical_pid, student_id)
        history = repo.list_by_project(canonical_pid, student_id, limit=5)

        return {
            "project_id": canonical_pid,
            "selected_technologies": list(proj.get("selected_technologies") or proj.get("preferred_technologies") or []),
            "latest_report": latest,
            "history": history,
            "saved_scope": ctx.get("scope_meta"),
            "context_readiness": {
                "has_feasibility": bool(ctx["feasibility"]),
                "has_scope": bool(ctx["scope"]),
                "scope_report_id": (ctx.get("scope_meta") or {}).get("scope_report_id"),
                "scope_version": (ctx.get("scope_meta") or {}).get("scope_version"),
                "student_skills_count": len(ctx["student_skills"]),
                "team_skills_count": len(ctx["team_skills"]),
            },
        }

    def recommend_for_project(
        self,
        project_id: str,
        student_id: str,
        *,
        preferences: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Invoke Technology Stack Recommendation Agent using shared Groq and persist report."""
        database = self._require_db()
        ctx = self._gather_context(project_id, student_id)
        canonical_pid = ctx["canonical_project_id"]

        tracker_cm = (
            nullcontext()
            if has_active_token_tracker()
            else track_agent_tokens(
                database,
                agent="tech_stack_agent",
                operation="recommend_tech_stack",
                user_id=student_id,
                project_id=canonical_pid,
            )
        )
        with tracker_cm as tok:
            agent_res = self.agent.recommend_stack(ctx, preferences=preferences)
            if tok is not None and tok.usage.get("calls", 0) == 0 and agent_res.get("usage"):
                u_copy = dict(agent_res["usage"])
                u_copy.setdefault("calls", 1)
                u_copy.setdefault("usage_available", True)
                tok.add_call(u_copy, model_name=agent_res.get("model_used"))

        saved = TechStackRepository(db=database).save_report(
            project_id=canonical_pid,
            student_id=student_id,
            report=agent_res["report"],
            model_used=agent_res["model_used"],
            usage=agent_res.get("usage"),
            preferences=preferences,
        )
        return {
            "project_id": canonical_pid,
            "report": saved,
            "selected_technologies": list(ctx["project"].get("selected_technologies") or []),
            "usage": agent_res.get("usage"),
            "model_used": agent_res.get("model_used"),
        }

    def save_selected_technologies(
        self,
        project_id: str,
        student_id: str,
        technologies: List[str],
        *,
        assess_tech_risks: bool = False,
    ) -> Dict[str, Any]:
        """Persist student-selected technologies on project document and optionally evaluate tech risks."""
        database = self._require_db()
        proj = self._verify_project_ownership(project_id, student_id)
        canonical_pid = str(proj.get("project_id") or proj.get("id") or project_id)

        clean_list: List[str] = []
        seen = set()
        for item in technologies or []:
            val = str(item or "").strip()
            if val and val.lower() not in seen:
                seen.add(val.lower())
                clean_list.append(val[:120])

        now_iso = datetime.now(timezone.utc).isoformat()
        ProjectRepository(db=database).update_project_fields(
            canonical_pid,
            {
                "selected_technologies": clean_list,
                "technology_stack": clean_list,
                "preferred_technologies": clean_list,
                "updated_at": now_iso,
            },
            student_id=student_id,
        )

        risk_eval = None
        if assess_tech_risks and clean_list:
            # Bounded Technology Stack -> Risk Assessment trigger (only when explicitly requested)
            try:
                from services.risk_assessment_service import RiskAssessmentService

                ctx = self._gather_context(canonical_pid, student_id)
                team_skills_lower = {s.lower() for s in ctx["team_skills"]}
                unfamiliar = [t for t in clean_list if t.lower() not in team_skills_lower]
                scenario = (
                    f"Adopted technology stack: {', '.join(clean_list)}. "
                    + (
                        f"Technologies unfamiliar relative to recorded team skills: {', '.join(unfamiliar[:6])}."
                        if unfamiliar
                        else "Evaluate integration, version compatibility, and deployment risks for this stack."
                    )
                )
                risk_eval = RiskAssessmentService(db=database).assess_project_risks(
                    canonical_pid,
                    student_id,
                    scenario=scenario,
                    include_progress_context=True,
                    assessment_source="tech_stack_integration",
                )
            except Exception as exc:
                logger.warning("Bounded Tech Stack -> Risk Assessment skipped: %s", exc)
                risk_eval = {"error": str(exc)}

        return {
            "project_id": canonical_pid,
            "selected_technologies": clean_list,
            "risk_assessment": risk_eval,
        }


def tech_stack_registry_executor(**kwargs) -> Dict[str, Any]:
    """Callable entrypoint registered on AgentRegistry for Tech Stack Recommendation Agent."""
    project_id = kwargs.get("project_id")
    student_id = kwargs.get("student_id")
    if not project_id or not student_id:
        raise ValueError("project_id and student_id are required to run Tech Stack Recommendation Agent.")
    return TechStackService(db=kwargs.get("db")).recommend_for_project(
        str(project_id),
        str(student_id),
        preferences=kwargs.get("preferences"),
    )
