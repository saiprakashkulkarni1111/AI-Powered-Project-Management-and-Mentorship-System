"""
Service Layer for the AETHERIS Risk Assessment and Mitigation Agent.

Coordinates:
- Strict authentication & project/student ownership isolation
- Deterministic risk scoring (Score = Likelihood * Impact) & severity classification
- Groq-backed risk identification, scenario assessment, monitoring, and reassessment
- Non-destructive duplicate risk merging & mitigation checklist progress preservation
- Approved mitigation -> Kanban task creation with confirmation enforcement
- ProgressTrackingAgent -> RiskAssessmentAgent coordinator executor with deduplication
"""

from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Dict, List, Optional
import uuid

from agents.risk_assessment_agent import RiskAssessmentAgent
from config import Config
from repositories.feasibility_repository import FeasibilityRepository
from repositories.milestone_repository import MilestoneRepository
from repositories.project_repository import ProjectRepository
from repositories.risk_repository import RiskRepository, normalize_risk_title
from repositories.task_repository import TaskRepository
from schemas.risk_schema import (
    compute_risk_score_and_severity,
    normalize_category,
    validate_likelihood_impact,
)
from services.groq_service import (
    GroqAuthError,
    GroqPayloadTooLargeError,
    GroqRateLimitError,
    GroqServiceError,
    GroqTimeoutError,
    GroqUnavailableError,
    get_groq_api_key,
    get_groq_model_name,
)
from services.mongodb_service import get_mongo_db, serialize_mongo_doc
from services.token_usage_service import has_active_token_tracker, token_call_stage, track_agent_tokens

logger = logging.getLogger("Aetheris.RiskAssessmentService")


class RiskAssessmentService:
    def __init__(self, db=None, agent: Optional[RiskAssessmentAgent] = None):
        self._db = db
        self.agent = agent or RiskAssessmentAgent()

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

    def _verify_risk_ownership(self, risk_id: str, student_id: str) -> Dict[str, Any]:
        database = self._require_db()
        risk = RiskRepository(db=database).get_risk_by_id(risk_id)
        if not risk:
            raise FileNotFoundError(f"Risk '{risk_id}' not found.")
        if str(risk.get("student_id")) != str(student_id):
            raise PermissionError("Unauthorized: you do not have access to this risk.")
        return risk

    def _gather_risk_context(
        self,
        project_id: str,
        student_id: str,
        *,
        include_progress_context: bool = True,
    ) -> Dict[str, Any]:
        database = self._require_db()
        proj = self._verify_project_ownership(project_id, student_id)
        canonical_pid = str(proj.get("project_id") or proj.get("id") or project_id)

        feas = FeasibilityRepository(db=database).get_latest_by_project(canonical_pid)
        feas_concerns = []
        if feas and str(feas.get("student_id")) == str(student_id):
            feas_concerns = (feas.get("feasibility_report") or {}).get("concerns") or []

        blockers: List[Dict[str, Any]] = []
        overdue_tasks: List[Dict[str, Any]] = []
        if include_progress_context:
            blk_col = getattr(Config, "MONGODB_COLLECTION_PROJECT_BLOCKERS", "project_blockers")
            blockers = [
                serialize_mongo_doc(b)
                for b in database[blk_col].find({
                    "project_id": canonical_pid,
                    "status": {"$ne": "resolved"},
                    "$or": [{"student_id": str(student_id)}, {"student_id": {"$exists": False}}],
                }).limit(10)
            ]
            tasks = TaskRepository.get_tasks_by_project(canonical_pid, student_id=student_id, db=database)
            today_str = datetime.now(timezone.utc).date().isoformat()
            for t in tasks:
                status = str(t.get("status") or "").lower()
                due = str(t.get("due_date") or t.get("dueDate") or "")
                if status != "completed" and (bool(t.get("is_delayed")) or (due and due < today_str)):
                    overdue_tasks.append({
                        "id": t.get("id"),
                        "title": t.get("title"),
                        "due_date": due,
                        "status": status,
                    })

        existing_risks = RiskRepository(db=database).list_project_risks(
            canonical_pid, student_id=student_id
        )

        from services.skill_assessment_service import build_student_skill_context

        return {
            "project": proj,
            "canonical_project_id": canonical_pid,
            "student_skill_profile": build_student_skill_context(database, student_id),
            "feasibility_concerns": feas_concerns,
            "blockers": blockers,
            "overdue_tasks": overdue_tasks,
            "existing_risks": existing_risks,
        }

    def list_risks(
        self,
        project_id: str,
        student_id: str,
        *,
        category: Optional[str] = None,
        severity: Optional[str] = None,
        status: Optional[str] = None,
    ) -> Dict[str, Any]:
        proj = self._verify_project_ownership(project_id, student_id)
        canonical_pid = str(proj.get("project_id") or project_id)
        repo = RiskRepository(db=self._require_db())
        all_risks = repo.list_project_risks(canonical_pid, student_id=student_id)
        filtered = repo.list_project_risks(
            canonical_pid,
            student_id=student_id,
            category=category,
            severity=severity,
            status=status,
        )
        return {
            "project_id": canonical_pid,
            "risks": filtered,
            "summary": repo.compute_summary(all_risks),
        }

    def get_risk(self, risk_id: str, student_id: str) -> Dict[str, Any]:
        return self._verify_risk_ownership(risk_id, student_id)

    def create_manual_risk(
        self, project_id: str, student_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        proj = self._verify_project_ownership(project_id, student_id)
        canonical_pid = str(proj.get("project_id") or project_id)
        validate_likelihood_impact(payload.get("likelihood"), payload.get("impact"))

        repo = RiskRepository(db=self._require_db())
        added, updated = repo.upsert_risks_bulk(
            canonical_pid,
            student_id,
            [payload],
            assessment_source="student_manual",
        )
        return {
            "risk": (added or updated)[0],
            "added": added,
            "updated": updated,
            "duplicate_merged": len(added) == 0 and len(updated) > 0,
        }

    def assess_project_risks(
        self,
        project_id: str,
        student_id: str,
        *,
        scenario: str = "",
        include_progress_context: bool = True,
        assessment_source: str = "ai_predicted",
    ) -> Dict[str, Any]:
        ctx = self._gather_risk_context(
            project_id, student_id, include_progress_context=include_progress_context
        )
        canonical_pid = ctx["canonical_project_id"]

        tracker_cm = (
            nullcontext()
            if has_active_token_tracker()
            else track_agent_tokens(
                self._require_db(),
                agent="risk_assessment_agent",
                operation="assess_project_risks",
                user_id=student_id,
                project_id=canonical_pid,
                metadata={"has_scenario": bool(scenario.strip()), "source": assessment_source},
            )
        )
        with tracker_cm:
            with token_call_stage("risk_assessment", agent="risk_assessment_agent"):
                agent_res = self.agent.assess_project_risks(ctx, scenario=scenario)

        repo = RiskRepository(db=self._require_db())
        added, updated_dups = repo.upsert_risks_bulk(
            canonical_pid,
            student_id,
            agent_res["risks"],
            assessment_source=assessment_source,
        )
        all_risks = repo.list_project_risks(canonical_pid, student_id=student_id)
        return {
            "project_id": canonical_pid,
            "added": added,
            "updated_duplicates": updated_dups,
            "risks": all_risks,
            "summary": repo.compute_summary(all_risks),
            "engine": agent_res.get("engine"),
            "usage": agent_res.get("usage"),
        }

    def monitor_project_risks(self, project_id: str, student_id: str) -> Dict[str, Any]:
        ctx = self._gather_risk_context(project_id, student_id, include_progress_context=True)
        canonical_pid = ctx["canonical_project_id"]
        repo = RiskRepository(db=self._require_db())
        risks = repo.list_project_risks(canonical_pid, student_id=student_id)
        summary_stats = repo.compute_summary(risks)

        tracker_cm = (
            nullcontext()
            if has_active_token_tracker()
            else track_agent_tokens(
                self._require_db(),
                agent="risk_assessment_agent",
                operation="monitor_project_risks",
                user_id=student_id,
                project_id=canonical_pid,
            )
        )
        with tracker_cm:
            with token_call_stage("risk_monitoring", agent="risk_assessment_agent"):
                report = self.agent.monitor_project_risks(ctx, risks, summary_stats)

        now_iso = datetime.now(timezone.utc).isoformat()
        for r in risks:
            if r.get("status") != "resolved":
                updates: Dict[str, Any] = {"last_monitored_at": now_iso}
                if int(r.get("score") or 0) >= 16:
                    updates["monitor_note"] = r.get("monitor_note") or "Critical exposure flagged during risk monitoring"
                repo.update_risk(r["risk_id"], student_id, updates)

        refreshed = repo.list_project_risks(canonical_pid, student_id=student_id)
        return {
            "project_id": canonical_pid,
            "report": report,
            "risks": refreshed,
            "summary": repo.compute_summary(refreshed),
        }

    def update_risk(self, risk_id: str, student_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        existing = self._verify_risk_ownership(risk_id, student_id)
        repo = RiskRepository(db=self._require_db())

        next_l = existing["likelihood"] if updates.get("likelihood") is None else updates["likelihood"]
        next_i = existing["impact"] if updates.get("impact") is None else updates["impact"]
        l_val, i_val = validate_likelihood_impact(next_l, next_i)
        score, severity = compute_risk_score_and_severity(l_val, i_val)

        now_iso = datetime.now(timezone.utc).isoformat()
        patch: Dict[str, Any] = {
            "likelihood": l_val,
            "impact": i_val,
            "score": score,
            "severity": severity,
        }
        if updates.get("status") is not None:
            patch["status"] = str(updates["status"].value if hasattr(updates["status"], "value") else updates["status"]).lower()
        if updates.get("category") is not None:
            patch["category"] = normalize_category(updates["category"])
        if updates.get("description") is not None:
            patch["description"] = str(updates["description"]).strip()
        if updates.get("monitor_note") is not None:
            patch["monitor_note"] = str(updates["monitor_note"]).strip()
            patch["last_monitored_at"] = now_iso
        if updates.get("mitigations") is not None:
            patch["mitigations"] = [
                m.model_dump() if hasattr(m, "model_dump") else dict(m)
                for m in updates["mitigations"]
            ]

        history = list(existing.get("history") or [])
        history.append({
            "event": "updated",
            "timestamp": now_iso,
            "likelihood": l_val,
            "impact": i_val,
            "score": score,
            "severity": severity,
            "status": patch.get("status", existing.get("status")),
        })
        patch["history"] = history[-25:]

        updated = repo.update_risk(risk_id, student_id, patch)
        all_risks = repo.list_project_risks(existing["project_id"], student_id=student_id)
        return {"risk": updated, "summary": repo.compute_summary(all_risks)}

    def update_mitigation_checklist(
        self, risk_id: str, student_id: str, step_index: int, done: bool
    ) -> Dict[str, Any]:
        existing = self._verify_risk_ownership(risk_id, student_id)
        mits = [dict(m) for m in (existing.get("mitigations") or [])]
        if step_index < 0 or step_index >= len(mits):
            raise ValueError(f"Invalid mitigation step_index {step_index}.")

        mits[step_index]["done"] = bool(done)
        all_done = len(mits) > 0 and all(bool(m.get("done")) for m in mits)
        curr_status = existing.get("status", "open")
        if all_done:
            next_status = "resolved"
        elif curr_status == "resolved" and not done:
            next_status = "mitigating"
        elif curr_status == "open" and done:
            next_status = "mitigating"
        else:
            next_status = curr_status

        now_iso = datetime.now(timezone.utc).isoformat()
        history = list(existing.get("history") or [])
        history.append({
            "event": "mitigation_checklist_updated",
            "timestamp": now_iso,
            "step_index": step_index,
            "done": bool(done),
            "status": next_status,
        })

        repo = RiskRepository(db=self._require_db())
        updated = repo.update_risk(
            risk_id,
            student_id,
            {"mitigations": mits, "status": next_status, "history": history[-25:]},
        )
        all_risks = repo.list_project_risks(existing["project_id"], student_id=student_id)
        return {"risk": updated, "summary": repo.compute_summary(all_risks)}

    def reassess_risk(
        self,
        risk_id: str,
        student_id: str,
        *,
        reason: str = "",
        likelihood: Optional[int] = None,
        impact: Optional[int] = None,
    ) -> Dict[str, Any]:
        existing = self._verify_risk_ownership(risk_id, student_id)
        repo = RiskRepository(db=self._require_db())
        now_iso = datetime.now(timezone.utc).isoformat()

        existing_mits = [dict(m) for m in (existing.get("mitigations") or [])]
        existing_texts = {normalize_risk_title(m.get("text", "")) for m in existing_mits}

        engine_used = "deterministic-reassessment"
        new_note = reason or "Reassessed risk parameters."
        new_desc = existing.get("description") or ""

        if likelihood is not None or impact is not None:
            l_val = likelihood if likelihood is not None else existing["likelihood"]
            i_val = impact if impact is not None else existing["impact"]
            l_val, i_val = validate_likelihood_impact(l_val, i_val)
        else:
            ctx = self._gather_risk_context(
                existing["project_id"], student_id, include_progress_context=True
            )
            tracker_cm = (
                nullcontext()
                if has_active_token_tracker()
                else track_agent_tokens(
                    self._require_db(),
                    agent="risk_assessment_agent",
                    operation="reassess_risk",
                    user_id=student_id,
                    project_id=existing["project_id"],
                    metadata={"risk_id": risk_id},
                )
            )
            with tracker_cm:
                with token_call_stage("risk_reassessment", agent="risk_assessment_agent"):
                    re_res = self.agent.reassess_single_risk(ctx, existing, reason=reason)
            l_val = re_res["likelihood"]
            i_val = re_res["impact"]
            new_desc = re_res.get("description") or new_desc
            new_note = re_res.get("reassessment_note") or new_note
            engine_used = re_res.get("engine") or "groq"

            # Preserve all completed mitigation checklist items; append any genuinely new steps
            for step_txt in re_res.get("mitigations") or []:
                norm = normalize_risk_title(step_txt)
                if norm and norm not in existing_texts:
                    existing_texts.add(norm)
                    existing_mits.append({
                        "step_id": f"mit_{len(existing_mits) + 1}_{uuid.uuid4().hex[:6]}",
                        "text": step_txt,
                        "done": False,
                        "linked_task_id": None,
                    })

        score, severity = compute_risk_score_and_severity(l_val, i_val)
        history = list(existing.get("history") or [])
        history.append({
            "event": "reassessed",
            "timestamp": now_iso,
            "previous_score": existing.get("score"),
            "previous_severity": existing.get("severity"),
            "likelihood": l_val,
            "impact": i_val,
            "score": score,
            "severity": severity,
            "reason": new_note,
            "engine": engine_used,
        })

        updated = repo.update_risk(
            risk_id,
            student_id,
            {
                "likelihood": l_val,
                "impact": i_val,
                "score": score,
                "severity": severity,
                "description": new_desc,
                "mitigations": existing_mits,
                "monitor_note": new_note,
                "last_monitored_at": now_iso,
                "history": history[-25:],
            },
        )
        all_risks = repo.list_project_risks(existing["project_id"], student_id=student_id)
        return {"risk": updated, "summary": repo.compute_summary(all_risks), "engine": engine_used}

    def delete_risk(self, risk_id: str, student_id: str) -> Dict[str, Any]:
        existing = self._verify_risk_ownership(risk_id, student_id)
        repo = RiskRepository(db=self._require_db())
        deleted = repo.delete_risk(risk_id, student_id)
        all_risks = repo.list_project_risks(existing["project_id"], student_id=student_id)
        return {"deleted": deleted, "summary": repo.compute_summary(all_risks)}

    def create_task_from_mitigation(
        self,
        risk_id: str,
        student_id: str,
        step_index: int,
        *,
        confirmed: bool = False,
        priority: str = "P1",
        due_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Converts an approved risk mitigation step into a project Kanban task after explicit confirmation."""
        existing = self._verify_risk_ownership(risk_id, student_id)
        mits = [dict(m) for m in (existing.get("mitigations") or [])]
        if step_index < 0 or step_index >= len(mits):
            raise ValueError(f"Invalid mitigation step_index {step_index}.")

        step = mits[step_index]
        if not confirmed:
            return {
                "requires_confirmation": True,
                "risk_id": risk_id,
                "step_index": step_index,
                "proposed_task": {
                    "project_id": existing["project_id"],
                    "title": f"[Risk Mitigation] {step['text'][:90]}",
                    "description": f"Mitigation for {existing.get('severity')} risk '{existing.get('title')}': {step['text']}",
                    "priority": priority or "P1",
                },
            }

        if step.get("linked_task_id"):
            return {
                "already_created": True,
                "task_id": step["linked_task_id"],
                "risk": existing,
            }

        database = self._require_db()
        ms_list = MilestoneRepository.get_milestones_by_project(
            existing["project_id"], student_id=student_id, db=database
        )
        default_ms = ms_list[0] if ms_list else None
        task_title = step["text"][:100]
        created_task = TaskRepository.create_task(
            {
                "project_id": existing["project_id"],
                "student_id": student_id,
                "title": task_title,
                "description": f"Created from Risk '{existing.get('title')}' ({existing.get('severity')}, Score {existing.get('score')}/25).",
                "status": "backlog",
                "priority": priority if priority in ("P0", "P1", "P2") else "P1",
                "milestone": default_ms.get("title") if default_ms else "Risk Mitigation",
                "milestone_id": default_ms.get("id") if default_ms else None,
                "dueDate": due_date or (default_ms.get("deadline") if default_ms else ""),
                "tags": ["risk-mitigation", str(existing.get("category") or "Technical").lower()],
            },
            db=database,
        )
        mits[step_index]["linked_task_id"] = created_task.get("id")
        now_iso = datetime.now(timezone.utc).isoformat()
        history = list(existing.get("history") or [])
        history.append({
            "event": "mitigation_task_created",
            "timestamp": now_iso,
            "step_index": step_index,
            "task_id": created_task.get("id"),
        })
        next_status = "mitigating" if existing.get("status") == "open" else existing.get("status")
        updated_risk = RiskRepository(db=database).update_risk(
            risk_id,
            student_id,
            {"mitigations": mits, "status": next_status, "history": history[-25:]},
        )
        return {
            "requires_confirmation": False,
            "already_created": False,
            "task": created_task,
            "risk": updated_risk,
        }

    def execute_from_progress_coordinator(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Executor invoked by ProgressTrackingAgent -> AgentIntegrationCoordinator.
        Deduplicates repeated triggers so minor or back-to-back evaluations do not spam Groq.
        """
        project_id = str(payload.get("project_id") or "")
        student_id = str(payload.get("student_id") or "")
        reason = str(payload.get("reason") or "Triggered by Progress Tracking Agent")
        blockers = payload.get("blockers") or []
        delayed_tasks = payload.get("delayed_tasks") or []

        repo = RiskRepository(db=self._require_db())
        existing = repo.list_project_risks(project_id, student_id=student_id)
        summary = repo.compute_summary(existing)

        # Deduplication guard: skip LLM call if a progress-triggered assessment ran within last 10 minutes
        cutoff_iso = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
        recent_progress_scan = any(
            r.get("assessment_source") == "progress_triggered"
            and str(r.get("created_at") or "") >= cutoff_iso
            for r in existing
        )
        if recent_progress_scan:
            return {
                "deduplicated": True,
                "reason": "Recent progress-triggered risk assessment already recorded.",
                "summary": summary,
                "risk_count": len(existing),
                "top_risk": existing[0] if existing else None,
            }

        scenario_bits = [reason]
        if blockers:
            scenario_bits.append(
                "Active blockers: " + "; ".join(str(b.get("title") or "") for b in blockers[:3])
            )
        if delayed_tasks:
            scenario_bits.append(
                "Delayed tasks: " + "; ".join(str(t.get("title") or "") for t in delayed_tasks[:3])
            )
        scenario_text = " | ".join(part for part in scenario_bits if part)

        result = self.assess_project_risks(
            project_id,
            student_id,
            scenario=scenario_text,
            include_progress_context=True,
            assessment_source="progress_triggered",
        )
        return {
            "deduplicated": False,
            "added_count": len(result.get("added") or []),
            "summary": result.get("summary"),
            "engine": result.get("engine"),
        }


def risk_assessment_coordinator_executor(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Registered AgentRegistry executor adapter for Progress Tracking -> Risk Assessment."""
    return RiskAssessmentService().execute_from_progress_coordinator(payload)


def get_risk_health_status() -> Dict[str, Any]:
    key = get_groq_api_key()
    groq_ok = bool(key) and "your_groq_api_key" not in key.lower()
    db_ok = get_mongo_db() is not None
    return {
        "success": db_ok,
        "agent": "Risk Assessment Agent",
        "provider": "groq",
        "model": get_groq_model_name(),
        "groq_configured": groq_ok,
        "mongodb_available": db_ok,
    }
