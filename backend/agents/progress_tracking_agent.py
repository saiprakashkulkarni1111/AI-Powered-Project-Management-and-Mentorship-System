"""
Progress Tracking Agent (Milestone 3).

Deterministic, MongoDB-backed execution monitoring, completion calculation,
delay/blocker/dependency detection, explainable health classification,
progress forecasting, dynamic timeline adjustment proposals, audit trail,
and conditional multi-agent orchestration.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import logging
from typing import Any, Callable, Optional
import uuid

from bson import ObjectId

from config import Config
from agents.agent_registry import AgentRegistry
from db.mongo import id_match_candidates, parse_object_id, serialize_doc, serialize_docs
from services.milestone_service import (
    ValidationError,
    NotFoundError,
    ForbiddenError,
    compute_progress_snapshot,
    format_date,
    get_project_context,
    list_milestones,
    parse_date_value,
    today_utc,
    utc_now,
    _canonical_project_str,
    _owner_student_id,
    _project_id_filter,
    _storage_project_id,
)
from services.progress_intelligence import (
    _collect_risk_summary,
    build_dependency_intelligence,
    build_deterministic_recommendations,
    build_visualization_series,
    compute_numeric_health_score,
    compute_team_workload,
    get_progress_snapshots,
    get_unified_activity_feed,
    persist_progress_snapshot_if_changed,
    sanitize_completion_evidence,
    simulate_task_delay_scenario,
    validate_task_dependencies,
)

logger = logging.getLogger("Aetheris.ProgressTrackingAgent")

MAX_ORCHESTRATION_DEPTH = 3


def normalize_task_status(raw_status: Any) -> str:
    """Map heterogeneous Kanban/Milestone task statuses to canonical Progress Tracking statuses."""
    clean = str(raw_status or "Pending").strip().lower()
    if clean in ("completed", "done"):
        return "Completed"
    if clean in ("in_progress", "in progress", "in_review", "in review", "ongoing"):
        return "In Progress"
    if clean == "blocked":
        return "Blocked"
    if clean == "delayed":
        return "Delayed"
    if clean in ("pending", "backlog", "todo", "not started", "not_started"):
        return "Pending"
    return "Pending"


def to_kanban_status(canonical_status: str) -> str:
    clean = str(canonical_status or "Pending").strip().lower()
    if clean == "completed":
        return "completed"
    if clean in ("in progress", "in_progress", "ongoing"):
        return "in_progress"
    if clean == "blocked":
        return "blocked"
    return "backlog"


def normalize_milestone_status(raw_status: Any) -> str:
    clean = str(raw_status or "Not Started").strip().lower()
    if clean in ("completed", "done"):
        return "Completed"
    if clean in ("in_progress", "in progress"):
        return "In Progress"
    if clean == "delayed":
        return "Delayed"
    if clean in ("not started", "not_started", "upcoming", "pending"):
        return "Not Started"
    return "Not Started"


class AgentIntegrationCoordinator:
    """Conditional multi-agent orchestrator with loop prevention, max depth, and honest availability reporting."""

    def __init__(self, db: Any, max_depth: int = MAX_ORCHESTRATION_DEPTH):
        self.db = db
        self.max_depth = max_depth
        self.invoked: set[str] = set()
        self.execution_log: list[dict[str, Any]] = []

    def can_invoke(self, agent_key: str, depth: int) -> tuple[bool, str]:
        if depth >= self.max_depth:
            return False, f"Maximum orchestration depth ({self.max_depth}) reached."
        if agent_key in self.invoked:
            return False, f"Duplicate invocation prevented for '{agent_key}' in current turn."
        return True, ""

    def invoke_risk_assessment(
        self,
        *,
        project_doc: dict[str, Any],
        user_doc: dict[str, Any],
        blockers: list[dict[str, Any]],
        delayed_tasks: list[dict[str, Any]],
        reason: str,
        depth: int = 0,
        turn_id: Optional[str] = None,
    ) -> dict[str, Any]:
        allowed, deny_reason = self.can_invoke("risk_assessment", depth)
        if not allowed:
            return {"triggered": False, "skipped_reason": deny_reason}
        self.invoked.add("risk_assessment")

        pid = _canonical_project_str(project_doc)
        uid = str(user_doc.get("student_id") or user_doc.get("id") or "")
        meta = AgentRegistry.get_metadata("Risk Assessment Agent")
        executor = AgentRegistry.get_executor("Risk Assessment Agent")

        payload = {
            "project_id": pid,
            "student_id": uid,
            "reason": reason,
            "blockers": blockers,
            "delayed_tasks": delayed_tasks,
            "turn_id": turn_id,
        }

        if meta and meta.is_available and callable(executor):
            try:
                result = executor(payload)
                entry = {
                    "agent": "Risk Assessment Agent",
                    "available": True,
                    "status": "completed",
                    "reason": reason,
                    "result": result,
                }
                self.execution_log.append(entry)
                return {"triggered": True, **entry}
            except Exception as exc:
                entry = {
                    "agent": "Risk Assessment Agent",
                    "available": True,
                    "status": "failed",
                    "reason": reason,
                    "error": str(exc),
                }
                self.execution_log.append(entry)
                return {"triggered": True, **entry}

        # Honest unavailable reporting + deterministic risk telemetry from existing MongoDB records
        feas_col = self.db[getattr(Config, "MONGODB_COLLECTION_FEASIBILITY", "feasibility_reports")]
        feas_doc = feas_col.find_one({"project_id": pid}, sort=[("created_at", -1)])
        feas_concerns = ((feas_doc or {}).get("feasibility_report") or {}).get("concerns") or []

        severity = "high" if len(blockers) >= 2 or len(delayed_tasks) >= 3 else "medium"
        entry = {
            "agent": "Risk Assessment Agent",
            "available": False,
            "status": "awaiting_teammate_integration",
            "reason": reason,
            "message": (
                "Standalone Risk Assessment Agent service is not yet integrated in this repository. "
                "Deterministic blocker, delay, and feasibility risk telemetry has been evaluated instead."
            ),
            "deterministic_risk_summary": {
                "severity": severity,
                "active_blockers_count": len(blockers),
                "delayed_tasks_count": len(delayed_tasks),
                "upstream_feasibility_concerns": feas_concerns[:5],
            },
        }
        self.execution_log.append(entry)
        return {"triggered": True, **entry}

    def invoke_timeline_planning(
        self,
        *,
        project_doc: dict[str, Any],
        user_doc: dict[str, Any],
        members: list[dict[str, Any]],
        member_map: dict[str, dict[str, Any]],
        reason: str,
        depth: int = 0,
    ) -> dict[str, Any]:
        allowed, deny_reason = self.can_invoke("timeline_planning", depth)
        if not allowed:
            return {"triggered": False, "skipped_reason": deny_reason}
        self.invoked.add("timeline_planning")

        try:
            from services.planning_agent_service import generate_adaptive_recommendations

            proposal = generate_adaptive_recommendations(
                self.db, project_doc, user_doc, members, member_map, {"reason": reason}
            )
            entry = {
                "agent": "Milestone and Timeline Planning Agent",
                "available": True,
                "status": "completed",
                "reason": reason,
                "proposal_id": proposal.get("id"),
            }
            self.execution_log.append(entry)
            return {"triggered": True, **entry, "proposal": proposal}
        except Exception as exc:
            entry = {
                "agent": "Milestone and Timeline Planning Agent",
                "available": True,
                "status": "failed",
                "reason": reason,
                "error": str(exc),
            }
            self.execution_log.append(entry)
            return {"triggered": True, **entry}

    def invoke_scope_check(
        self,
        *,
        project_id: str,
        student_id: str,
        question: str,
        reason: str,
        depth: int = 0,
    ) -> dict[str, Any]:
        allowed, deny_reason = self.can_invoke("scope_agent", depth)
        if not allowed:
            return {"triggered": False, "skipped_reason": deny_reason}
        self.invoked.add("scope_agent")

        try:
            from services.scope_service import ScopeService

            svc = ScopeService()
            res = svc.check_project_scope(project_id=project_id, question=question, current_user_id=student_id)
            entry = {
                "agent": "Scope Definition Agent",
                "available": True,
                "status": "completed",
                "reason": reason,
                "result": res,
            }
            self.execution_log.append(entry)
            return {"triggered": True, **entry}
        except Exception as exc:
            entry = {
                "agent": "Scope Definition Agent",
                "available": True,
                "status": "failed",
                "reason": reason,
                "error": str(exc),
            }
            self.execution_log.append(entry)
            return {"triggered": True, **entry}

    def check_tech_stack_agent(self, reason: str, depth: int = 0) -> dict[str, Any]:
        allowed, deny_reason = self.can_invoke("tech_stack_agent", depth)
        if not allowed:
            return {"triggered": False, "skipped_reason": deny_reason}
        self.invoked.add("tech_stack_agent")

        meta = AgentRegistry.get_metadata("Tech Stack Recommendation Agent")
        executor = AgentRegistry.get_executor("Tech Stack Recommendation Agent")
        if meta and meta.is_available and callable(executor):
            entry = {
                "agent": "Tech Stack Recommendation Agent",
                "available": True,
                "status": "completed",
                "reason": reason,
            }
            self.execution_log.append(entry)
            return {"triggered": True, **entry}

        entry = {
            "agent": "Tech Stack Recommendation Agent",
            "available": False,
            "status": "awaiting_teammate_integration",
            "reason": reason,
            "message": "Tech Stack Recommendation Agent backend is awaiting teammate integration.",
        }
        self.execution_log.append(entry)
        return {"triggered": True, **entry}


class ProgressTrackingAgent:
    """Core Progress Tracking Agent backed by MongoDB Atlas."""

    def __init__(self, db: Any):
        self.db = db

    def _pid_filter(self, project_doc: dict[str, Any]) -> Any:
        return _project_id_filter(project_doc)

    def _storage_pid(self, project_doc: dict[str, Any]) -> Any:
        return _storage_project_id(project_doc)

    def _canonical_pid(self, project_doc: dict[str, Any]) -> str:
        return _canonical_project_str(project_doc)

    def _record_progress_audit(
        self,
        *,
        project_doc: dict[str, Any],
        student_id: str,
        entity_type: str,
        entity_id: str,
        entity_title: str = "",
        previous_status: Optional[str] = None,
        updated_status: Optional[str] = None,
        previous_deadline: Optional[str] = None,
        updated_deadline: Optional[str] = None,
        reason: str = "",
        source: str = "progress_tracking_agent",
        actor_id: Optional[str] = None,
        turn_id: Optional[str] = None,
        extra: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        col_name = getattr(Config, "MONGODB_COLLECTION_PROGRESS_UPDATES", "progress_updates")
        now_iso = utc_now().isoformat()
        doc = {
            "update_id": f"pu_{uuid.uuid4().hex[:12]}",
            "student_id": str(student_id),
            "project_id": self._canonical_pid(project_doc),
            "entity_type": entity_type,
            "entity_id": str(entity_id),
            "entity_title": entity_title,
            "previous_status": previous_status,
            "updated_status": updated_status,
            "previous_deadline": previous_deadline,
            "updated_deadline": updated_deadline,
            "reason": reason,
            "source": source,
            "actor_id": str(actor_id or student_id),
            "turn_id": turn_id,
            "extra": extra or {},
            "created_at": now_iso,
        }
        try:
            self.db[col_name].insert_one(doc)
        except Exception as exc:
            logger.warning("Failed to insert progress_updates record: %s", exc)
        return serialize_doc(doc) or doc

    def _load_raw_tasks_and_milestones(self, project_doc: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        pid_filter = self._pid_filter(project_doc)
        tasks = list(self.db["tasks"].find({"project_id": pid_filter}).sort([("due_date", 1), ("created_at", 1)]))
        milestones = list(
            self.db["milestones"].find({"project_id": pid_filter}).sort([("start_date", 1), ("deadline", 1), ("created_at", 1)])
        )
        return tasks, milestones

    def _find_task_doc(self, project_doc: dict[str, Any], task_id: str) -> Optional[dict[str, Any]]:
        pid_filter = self._pid_filter(project_doc)
        t_oid = parse_object_id(task_id)
        or_clauses: list[dict[str, Any]] = [{"id": str(task_id)}, {"task_id": str(task_id)}]
        if t_oid is not None:
            or_clauses.append({"_id": t_oid})
        return self.db["tasks"].find_one({"project_id": pid_filter, "$or": or_clauses})

    def _find_milestone_doc(self, project_doc: dict[str, Any], milestone_id: str) -> Optional[dict[str, Any]]:
        pid_filter = self._pid_filter(project_doc)
        m_oid = parse_object_id(milestone_id)
        or_clauses: list[dict[str, Any]] = [{"id": str(milestone_id)}]
        if m_oid is not None:
            or_clauses.append({"_id": m_oid})
        return self.db["milestones"].find_one({"project_id": pid_filter, "$or": or_clauses})

    def _compute_completion_metrics(
        self,
        tasks: list[dict[str, Any]],
        milestones: list[dict[str, Any]],
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        today = today_utc(reference_date)
        total_tasks = len(tasks)

        completed_count = 0
        pending_count = 0
        ongoing_count = 0
        blocked_count = 0
        overdue_count = 0

        has_weights = any(
            isinstance(t.get("weight"), (int, float)) and float(t.get("weight")) > 0
            for t in tasks
        )
        total_weight = 0.0
        completed_weight = 0.0

        enriched_tasks: list[dict[str, Any]] = []
        for t in tasks:
            tid = str(t.get("id") or t.get("task_id") or t.get("_id"))
            norm_status = normalize_task_status(t.get("status"))
            due_str = format_date(t.get("due_date") or t.get("dueDate"))
            start_str = format_date(t.get("start_date") or t.get("created_at"))
            is_overdue = False
            days_overdue = 0

            if norm_status != "Completed" and due_str:
                try:
                    due_d = parse_date_value(due_str, "due_date")
                    if due_d < today:
                        is_overdue = True
                        days_overdue = (today - due_d).days
                except ValidationError:
                    pass
            if norm_status == "Delayed":
                is_overdue = True

            if norm_status == "Completed":
                completed_count += 1
            elif norm_status == "Blocked":
                blocked_count += 1
            elif norm_status == "In Progress":
                ongoing_count += 1
            elif norm_status == "Pending":
                pending_count += 1
            elif norm_status == "Delayed":
                # Delayed is treated as overdue condition; track in ongoing/pending if not blocked
                pending_count += 1

            if is_overdue:
                overdue_count += 1

            w = float(t.get("weight")) if (has_weights and isinstance(t.get("weight"), (int, float)) and float(t.get("weight")) > 0) else 1.0
            total_weight += w
            if norm_status == "Completed":
                completed_weight += w

            enriched_tasks.append({
                "id": tid,
                "title": t.get("title") or "Untitled Task",
                "status": norm_status,
                "raw_status": t.get("status"),
                "kanban_status": to_kanban_status(norm_status),
                "is_overdue": is_overdue,
                "days_overdue": days_overdue,
                "priority": t.get("priority") or "Medium",
                "dependencies": list(t.get("dependencies") or []),
                "milestone_id": str(t.get("milestone_id")) if t.get("milestone_id") else None,
                "milestone": t.get("milestone") or "Unassigned",
                "start_date": start_str,
                "due_date": due_str,
                "completed_at": format_date(t.get("completed_at")) if t.get("completed_at") else None,
                "weight": w,
                "estimated_hours": t.get("estimated_hours"),
                "duration_days": t.get("duration_days"),
                "week_number": t.get("week_number"),
                "assigned_to": t.get("assigned_to"),
                "assignee": t.get("assignee"),
                "completion_evidence": t.get("completion_evidence"),
                "updated_at": str(t.get("updated_at") or ""),
            })

        if total_tasks == 0:
            project_completion_pct = 0.0
            calculation_mode = "zero_tasks"
        elif has_weights and total_weight > 0:
            project_completion_pct = round((completed_weight / total_weight) * 100.0, 1)
            calculation_mode = "weighted"
        else:
            project_completion_pct = round((completed_count / total_tasks) * 100.0, 1)
            calculation_mode = "unweighted_task_ratio"

        # Milestone breakdown
        milestone_progress_list: list[dict[str, Any]] = []
        delayed_milestones_count = 0
        completed_milestones_count = 0
        for m in milestones:
            mid = str(m.get("id") or m.get("_id"))
            m_oid_str = str(m.get("_id") or "")
            m_title = m.get("title") or "Untitled Milestone"
            m_status = normalize_milestone_status(m.get("status"))
            deadline_str = format_date(m.get("deadline") or m.get("target_date") or m.get("dueDate"))
            start_str = format_date(m.get("start_date"))

            linked = [
                et for et in enriched_tasks
                if (et["milestone_id"] and et["milestone_id"] in (mid, m_oid_str))
                or (et["milestone"] and et["milestone"] != "Unassigned" and et["milestone"] == m_title)
            ]
            m_total = len(linked)
            m_completed = sum(1 for et in linked if et["status"] == "Completed")
            m_blocked = sum(1 for et in linked if et["status"] == "Blocked")
            m_overdue = sum(1 for et in linked if et["is_overdue"])

            if m_total > 0:
                if has_weights:
                    mw_tot = sum(et["weight"] for et in linked)
                    mw_done = sum(et["weight"] for et in linked if et["status"] == "Completed")
                    m_pct = round((mw_done / mw_tot) * 100.0, 1) if mw_tot > 0 else 0.0
                else:
                    m_pct = round((m_completed / m_total) * 100.0, 1)
            elif m_status == "Completed":
                m_pct = 100.0
            elif m_status == "In Progress":
                m_pct = 50.0
            else:
                m_pct = 0.0

            m_is_overdue = False
            if m_status != "Completed" and deadline_str:
                try:
                    dl_d = parse_date_value(deadline_str, "deadline")
                    if dl_d < today:
                        m_is_overdue = True
                except ValidationError:
                    pass
            if m_status == "Delayed" or m_is_overdue:
                delayed_milestones_count += 1
            if m_status == "Completed":
                completed_milestones_count += 1

            milestone_progress_list.append({
                "id": mid,
                "title": m_title,
                "status": m_status,
                "priority": m.get("priority") or "Medium",
                "start_date": start_str,
                "deadline": deadline_str,
                "total_tasks": m_total,
                "completed_tasks": m_completed,
                "blocked_tasks": m_blocked,
                "overdue_tasks": m_overdue,
                "incomplete_mandatory_tasks": [
                    {"id": et["id"], "title": et["title"], "status": et["status"]}
                    for et in linked
                    if et["status"] != "Completed"
                ],
                "is_overdue": m_is_overdue,
                "progress_pct": m_pct,
                "manual_override": bool(m.get("manual_override")),
            })

        return {
            "overall_completion_pct": project_completion_pct,
            "calculation_mode": calculation_mode,
            "task_stats": {
                "total": total_tasks,
                "completed": completed_count,
                "pending": pending_count,
                "ongoing": ongoing_count,
                "in_progress": ongoing_count,
                "blocked": blocked_count,
                "overdue": overdue_count,
                "delayed": overdue_count,
                "completion_pct": project_completion_pct,
            },
            "milestone_stats": {
                "total": len(milestones),
                "completed": completed_milestones_count,
                "delayed": delayed_milestones_count,
                "completion_pct": round((completed_milestones_count / len(milestones)) * 100.0, 1) if milestones else 0.0,
            },
            "tasks": enriched_tasks,
            "raw_tasks": tasks,
            "milestones": milestone_progress_list,
        }

    def _detect_dependency_conflicts(self, enriched_tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        by_key: dict[str, dict[str, Any]] = {}
        for t in enriched_tasks:
            by_key[t["id"]] = t
            by_key[t["title"].strip().lower()] = t

        conflicts: list[dict[str, Any]] = []
        for t in enriched_tasks:
            if t["status"] == "Completed":
                continue
            for dep_ref in t.get("dependencies") or []:
                dep = by_key.get(str(dep_ref).strip()) or by_key.get(str(dep_ref).strip().lower())
                if not dep or dep["id"] == t["id"]:
                    continue
                if dep["status"] == "Blocked":
                    conflicts.append({
                        "type": "blocked_dependency",
                        "task_id": t["id"],
                        "task_title": t["title"],
                        "dependency_id": dep["id"],
                        "dependency_title": dep["title"],
                        "message": f"Task '{t['title']}' depends on blocked task '{dep['title']}'.",
                    })
                elif dep["status"] != "Completed" and dep.get("due_date") and t.get("due_date"):
                    if dep["due_date"] > t["due_date"]:
                        conflicts.append({
                            "type": "date_inversion",
                            "task_id": t["id"],
                            "task_title": t["title"],
                            "dependency_id": dep["id"],
                            "dependency_title": dep["title"],
                            "message": f"Task '{t['title']}' (due {t['due_date']}) is scheduled before its incomplete dependency '{dep['title']}' (due {dep['due_date']}).",
                        })
        return conflicts

    def _compute_planned_vs_actual(
        self,
        project_doc: dict[str, Any],
        enriched_tasks: list[dict[str, Any]],
        actual_pct: float,
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        today = today_utc(reference_date)
        start_str = format_date(project_doc.get("start_date") or project_doc.get("created_at"))
        deadline_str = format_date(project_doc.get("deadline"))

        planned_pct = 0.0
        remaining_days: Optional[int] = None
        elapsed_days: int = 0
        total_duration_days: Optional[int] = None

        if start_str and deadline_str:
            try:
                start_d = parse_date_value(start_str, "start_date")
                end_d = parse_date_value(deadline_str, "deadline")
                total_duration_days = max(1, (end_d - start_d).days + 1)
                elapsed_days = max(0, (today - start_d).days)
                remaining_days = (end_d - today).days
                if enriched_tasks:
                    due_by_now = sum(
                        1 for t in enriched_tasks
                        if t.get("due_date") and parse_date_value(t["due_date"], "due_date") <= today
                    )
                    task_schedule_planned = round((due_by_now / len(enriched_tasks)) * 100.0, 1)
                    time_elapsed_planned = round(min(100.0, (elapsed_days / total_duration_days) * 100.0), 1)
                    planned_pct = max(task_schedule_planned, time_elapsed_planned) if due_by_now > 0 else time_elapsed_planned
                else:
                    planned_pct = round(min(100.0, (elapsed_days / total_duration_days) * 100.0), 1)
            except ValidationError:
                pass
        elif enriched_tasks:
            due_by_now = 0
            for t in enriched_tasks:
                if t.get("due_date"):
                    try:
                        if parse_date_value(t["due_date"], "due_date") <= today:
                            due_by_now += 1
                    except ValidationError:
                        pass
            planned_pct = round((due_by_now / len(enriched_tasks)) * 100.0, 1)

        variance_pct = round(actual_pct - planned_pct, 1)
        return {
            "planned_completion_pct": planned_pct,
            "actual_completion_pct": actual_pct,
            "variance_pct": variance_pct,
            "start_date": start_str,
            "deadline": deadline_str,
            "elapsed_days": elapsed_days,
            "remaining_days": remaining_days,
            "total_duration_days": total_duration_days,
        }

    def _classify_health(
        self,
        *,
        task_stats: dict[str, Any],
        milestone_stats: dict[str, Any],
        planned_vs_actual: dict[str, Any],
        unresolved_blockers: list[dict[str, Any]],
        dependency_conflicts: list[dict[str, Any]],
        insufficient_duration: bool,
    ) -> dict[str, Any]:
        at_risk_gap = getattr(Config, "PROGRESS_AT_RISK_GAP_PCT", 15.0)
        delayed_gap = getattr(Config, "PROGRESS_DELAYED_GAP_PCT", 30.0)
        at_risk_overdue = getattr(Config, "PROGRESS_AT_RISK_OVERDUE_COUNT", 1)
        delayed_overdue = getattr(Config, "PROGRESS_DELAYED_OVERDUE_COUNT", 3)
        at_risk_blockers = getattr(Config, "PROGRESS_AT_RISK_BLOCKER_COUNT", 1)
        delayed_blockers = getattr(Config, "PROGRESS_DELAYED_BLOCKER_COUNT", 2)

        total_tasks = task_stats["total"]
        completed_tasks = task_stats["completed"]
        overdue_count = task_stats["overdue"]
        blocked_count = task_stats["blocked"]
        gap = max(0.0, -float(planned_vs_actual["variance_pct"]))
        remaining_days = planned_vs_actual.get("remaining_days")
        active_blockers_count = max(len(unresolved_blockers), blocked_count)
        critical_blockers = sum(1 for b in unresolved_blockers if str(b.get("severity") or "").lower() in ("high", "critical"))

        factors: list[str] = []
        if total_tasks > 0 and completed_tasks == total_tasks and (milestone_stats["total"] == 0 or milestone_stats["completed"] == milestone_stats["total"]):
            status = "Completed"
            factors.append("All project tasks and milestones are completed.")
        else:
            past_final_deadline = remaining_days is not None and remaining_days < 0 and (total_tasks == 0 or completed_tasks < total_tasks)
            if (
                overdue_count >= delayed_overdue
                or gap >= delayed_gap
                or critical_blockers >= delayed_blockers
                or milestone_stats["delayed"] >= 2
                or past_final_deadline
            ):
                status = "Delayed"
            elif (
                overdue_count >= at_risk_overdue
                or gap >= at_risk_gap
                or active_blockers_count >= at_risk_blockers
                or len(dependency_conflicts) > 0
                or milestone_stats["delayed"] >= 1
                or insufficient_duration
            ):
                status = "At Risk"
            else:
                status = "On Track"

            if overdue_count > 0:
                factors.append(f"{overdue_count} task(s) are overdue.")
            if milestone_stats["delayed"] > 0:
                factors.append(f"{milestone_stats['delayed']} milestone(s) are delayed.")
            if active_blockers_count > 0:
                factors.append(f"{active_blockers_count} unresolved blocker(s)/blocked task(s) detected.")
            if gap >= at_risk_gap:
                factors.append(f"Actual progress trails planned progress by {gap:.1f}%.")
            if dependency_conflicts:
                factors.append(f"{len(dependency_conflicts)} dependency conflict(s) found.")
            if insufficient_duration:
                factors.append("Remaining project duration may be insufficient for pending tasks.")
            if not factors:
                factors.append("Execution aligns with planned schedule with no active blockers or overdue items.")

        return {
            "status": status,
            "factors": factors,
            "thresholds": {
                "at_risk_gap_pct": at_risk_gap,
                "delayed_gap_pct": delayed_gap,
                "at_risk_overdue_count": at_risk_overdue,
                "delayed_overdue_count": delayed_overdue,
                "at_risk_blocker_count": at_risk_blockers,
                "delayed_blocker_count": delayed_blockers,
            },
        }

    def _estimate_dependency_chain_days(self, enriched_tasks: list[dict[str, Any]]) -> tuple[int, int]:
        """Return (longest_chain_length, min_effort_days_floor) across incomplete tasks."""
        incomplete = [t for t in enriched_tasks if t.get("status") != "Completed"]
        if not incomplete:
            return 0, 0
        by_key: dict[str, dict[str, Any]] = {}
        for t in incomplete:
            by_key[t["id"]] = t
            title_k = str(t.get("title") or "").strip().lower()
            if title_k:
                by_key[title_k] = t

        def _task_days(task: dict[str, Any]) -> float:
            dur = task.get("duration_days")
            if isinstance(dur, (int, float)) and dur > 0:
                return float(dur)
            hrs = task.get("estimated_hours")
            if isinstance(hrs, (int, float)) and hrs > 0:
                return max(1.0, float(hrs) / 3.0)
            return 0.0

        memo_len: dict[str, int] = {}
        memo_days: dict[str, float] = {}
        visiting: set[str] = set()

        def _dfs(tid: str) -> tuple[int, float]:
            if tid in memo_len:
                return memo_len[tid], memo_days[tid]
            if tid in visiting:
                return 0, 0.0
            visiting.add(tid)
            task = by_key.get(tid)
            best_len = 0
            best_days = 0.0
            if task:
                for dep_ref in task.get("dependencies") or []:
                    dep = by_key.get(str(dep_ref).strip()) or by_key.get(str(dep_ref).strip().lower())
                    if dep and dep["id"] != tid:
                        clen, cdays = _dfs(dep["id"])
                        if clen > best_len:
                            best_len = clen
                        if cdays > best_days:
                            best_days = cdays
                own_days = _task_days(task)
                res_len = best_len + 1
                res_days = best_days + own_days
            else:
                res_len, res_days = 0, 0.0
            visiting.remove(tid)
            memo_len[tid] = res_len
            memo_days[tid] = res_days
            return res_len, res_days

        max_len = 0
        max_days = 0.0
        for t in incomplete:
            clen, cdays = _dfs(t["id"])
            if clen > max_len:
                max_len = clen
            if cdays > max_days:
                max_days = cdays
        return max_len, int(round(max_days)) if max_days > 0 else 0

    def _forecast_completion(
        self,
        *,
        project_doc: dict[str, Any],
        task_stats: dict[str, Any],
        planned_vs_actual: dict[str, Any],
        enriched_milestones: Optional[list[dict[str, Any]]] = None,
        enriched_tasks: Optional[list[dict[str, Any]]] = None,
        snapshot_count: int = 0,
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        today = today_utc(reference_date)
        confirmed_deadline = planned_vs_actual.get("deadline")
        total = int(task_stats["total"])
        completed = int(task_stats["completed"])
        remaining = max(0, total - completed)
        total_duration_days = planned_vs_actual.get("total_duration_days")
        if total_duration_days is None:
            dur_w = project_doc.get("duration_weeks") or project_doc.get("total_weeks")
            if isinstance(dur_w, (int, float)) and dur_w > 0:
                total_duration_days = int(dur_w) * 7

        milestones_list = enriched_milestones or []
        remaining_milestones = sum(1 for m in milestones_list if m.get("status") != "Completed")
        unmodeled_milestones = sum(
            1
            for m in milestones_list
            if m.get("status") != "Completed"
            and (m.get("total_tasks", 0) == 0 or m.get("total_tasks", 0) == m.get("completed_tasks", 0))
        )

        at_risk_ms_early = [
            {"id": m["id"], "title": m["title"], "deadline": m.get("deadline"), "reason": "Overdue or blocked tasks"}
            for m in milestones_list
            if m.get("status") != "Completed"
            and (m.get("is_overdue") or (m.get("overdue_tasks") or 0) > 0 or (m.get("blocked_tasks") or 0) > 0)
        ]

        if total == 0:
            return {
                "available": False,
                "is_forecast": True,
                "is_preliminary": True,
                "insufficient_data": True,
                "confidence": "insufficient",
                "confidence_reason": "No tasks exist yet to establish a completion baseline.",
                "estimated_completion_date": None,
                "confirmed_deadline": confirmed_deadline,
                "weekly_velocity_tasks": None,
                "estimated_delay_days": None,
                "schedule_variance_days": None,
                "remaining_tasks": 0,
                "remaining_milestones": remaining_milestones,
                "total_duration_days": total_duration_days,
                "milestones_at_risk": [],
                "calculation_explanation": "No tasks exist yet to compute task completion velocity.",
                "reason": "No tasks exist yet to generate a completion forecast.",
            }

        if completed == total:
            return {
                "available": True,
                "is_forecast": True,
                "is_preliminary": False,
                "insufficient_data": False,
                "confidence": "high",
                "confidence_reason": f"All {total} task(s) are completed.",
                "estimated_completion_date": today.isoformat(),
                "confirmed_deadline": confirmed_deadline,
                "velocity_tasks_per_day": None,
                "weekly_velocity_tasks": None,
                "estimated_remaining_days": 0,
                "estimated_delay_days": 0,
                "schedule_variance_days": 0,
                "days_variance_from_deadline": 0,
                "remaining_tasks": 0,
                "remaining_milestones": remaining_milestones,
                "total_duration_days": total_duration_days,
                "milestones_at_risk": [],
                "calculation_explanation": (
                    f"All {total} task(s) are completed."
                    + (f" Note: {remaining_milestones} milestone(s) are still marked incomplete." if remaining_milestones > 0 else "")
                ),
                "note": "Project tasks are 100% completed.",
            }

        raw_elapsed = int(planned_vs_actual.get("elapsed_days") or 0)
        elapsed = max(1, raw_elapsed)

        # Require a sensible minimum observation period before projecting completion dates.
        if total_duration_days is not None and total_duration_days >= 21:
            min_observation_days = 7
        elif total_duration_days is not None and total_duration_days >= 7:
            min_observation_days = 3
        else:
            min_observation_days = 1

        if completed == 0 or raw_elapsed <= 0 or raw_elapsed < min_observation_days:
            duration_label = (
                f"{total_duration_days}-day ({round(total_duration_days / 7)}‑week)"
                if total_duration_days and total_duration_days >= 14
                else (f"{total_duration_days}-day" if total_duration_days else "scheduled")
            )
            if completed == 0:
                reason = "Insufficient historical completion data (0 completed tasks) to generate a reliable forecast yet."
                explanation = "0 completed tasks recorded yet; complete at least 1 task over multiple days to calculate observed velocity."
            else:
                reason = (
                    f"Insufficient observation window: only {max(1, raw_elapsed)} elapsed day(s) recorded "
                    f"for a {duration_label} project. At least {min_observation_days} elapsed days are required "
                    f"before projecting a reliable completion date."
                )
                explanation = (
                    f"{completed} of {total} task(s) completed during the first {max(1, raw_elapsed)} day(s) "
                    f"({remaining} task(s) and {remaining_milestones} milestone(s) remain). "
                    f"Early-project bursts over <{min_observation_days} days skew completion velocity, so the confirmed deadline is shown instead."
                )
            return {
                "available": False,
                "is_forecast": True,
                "is_preliminary": True,
                "insufficient_data": True,
                "confidence": "insufficient",
                "confidence_reason": reason,
                "estimated_completion_date": None,
                "confirmed_deadline": confirmed_deadline,
                "weekly_velocity_tasks": None,
                "observed_weekly_velocity_tasks": round((completed / float(elapsed)) * 7.0, 2) if completed > 0 else 0.0,
                "observed_elapsed_days": raw_elapsed,
                "min_observation_days": min_observation_days,
                "total_duration_days": total_duration_days,
                "remaining_tasks": remaining,
                "remaining_milestones": remaining_milestones,
                "estimated_remaining_days": None,
                "estimated_delay_days": None,
                "schedule_variance_days": None,
                "milestones_at_risk": at_risk_ms_early,
                "calculation_explanation": explanation,
                "reason": reason,
                "note": (
                    "Forecast withheld until enough execution history accumulates to avoid "
                    "misleading early-project estimates. Not a guaranteed deadline."
                ),
            }

        # Effort-weighted velocity when tasks carry explicit weights or estimated_hours
        tasks_list = enriched_tasks or []
        effort_basis = "task_count"
        distinct_completion_days = len({t.get("completed_at") for t in tasks_list if t.get("completed_at")})
        chain_len, dep_days_floor = self._estimate_dependency_chain_days(tasks_list) if tasks_list else (0, 0)

        has_explicit_weights = any(float(t.get("weight") or 1.0) != 1.0 for t in tasks_list)
        has_hours = any(isinstance(t.get("estimated_hours"), (int, float)) and float(t["estimated_hours"]) > 0 for t in tasks_list)

        velocity = completed / float(elapsed)
        raw_est_days = remaining / velocity if velocity > 0 else 0.0

        if tasks_list and has_explicit_weights:
            done_w = sum(float(t.get("weight") or 1.0) for t in tasks_list if t.get("status") == "Completed")
            rem_w = sum(float(t.get("weight") or 1.0) for t in tasks_list if t.get("status") != "Completed")
            if done_w > 0:
                effort_basis = "weighted"
                raw_est_days = rem_w / (done_w / float(elapsed))
        elif tasks_list and has_hours:
            done_h = sum(float(t.get("estimated_hours") or 0.0) for t in tasks_list if t.get("status") == "Completed")
            rem_h = sum(float(t.get("estimated_hours") or 0.0) for t in tasks_list if t.get("status") != "Completed")
            if done_h > 0 and rem_h > 0:
                effort_basis = "estimated_hours"
                raw_est_days = rem_h / (done_h / float(elapsed))

        if velocity <= 0:
            return {
                "available": False,
                "is_forecast": True,
                "is_preliminary": True,
                "insufficient_data": True,
                "confidence": "insufficient",
                "confidence_reason": "Observed velocity is zero tasks/day.",
                "estimated_completion_date": None,
                "confirmed_deadline": confirmed_deadline,
                "weekly_velocity_tasks": 0.0,
                "estimated_delay_days": None,
                "schedule_variance_days": None,
                "remaining_tasks": remaining,
                "remaining_milestones": remaining_milestones,
                "total_duration_days": total_duration_days,
                "milestones_at_risk": at_risk_ms_early,
                "calculation_explanation": "Observed velocity is 0 tasks/day.",
                "reason": "Current task completion velocity is zero.",
            }

        est_days_needed = max(1, round(raw_est_days))
        applied_dep_floor = False
        if dep_days_floor > est_days_needed:
            est_days_needed = dep_days_floor
            applied_dep_floor = True

        est_date = today + timedelta(days=est_days_needed)
        days_var = None
        if confirmed_deadline:
            try:
                dl_d = parse_date_value(confirmed_deadline, "deadline")
                days_var = (est_date - dl_d).days
            except ValidationError:
                pass

        at_risk_ms = []
        for m in milestones_list:
            if m.get("status") == "Completed":
                continue
            reasons = []
            if m.get("is_overdue") or m.get("status") == "Delayed":
                reasons.append("Milestone past target deadline")
            if (m.get("overdue_tasks") or 0) > 0:
                reasons.append(f"{m['overdue_tasks']} overdue task(s)")
            if (m.get("blocked_tasks") or 0) > 0:
                reasons.append(f"{m['blocked_tasks']} blocked task(s)")
            if m.get("deadline") and m["deadline"] < est_date.isoformat() and (m.get("completed_tasks", 0) < m.get("total_tasks", 0)):
                reasons.append("Pace lags target deadline")
            if reasons:
                at_risk_ms.append({
                    "id": m["id"],
                    "title": m["title"],
                    "deadline": m.get("deadline"),
                    "progress_pct": m.get("progress_pct", 0),
                    "reason": "; ".join(reasons),
                })

        # Determine forecast confidence honestly
        confidence_notes: list[str] = []
        early_burst = bool(
            total_duration_days
            and total_duration_days >= 28
            and elapsed < 14
            and est_days_needed < total_duration_days * 0.25
            and remaining_milestones >= 2
        )
        if completed < 3:
            confidence_notes.append(f"only {completed} completed task(s)")
        if total_duration_days and total_duration_days >= 28 and elapsed < 14:
            confidence_notes.append(f"only {elapsed} elapsed day(s) of {total_duration_days}")
        if snapshot_count < 2 and distinct_completion_days < 2:
            confidence_notes.append("limited multi-day history")
        if unmodeled_milestones > 0:
            confidence_notes.append(f"{unmodeled_milestones} remaining milestone(s) lack open tasks")
        if early_burst:
            confidence_notes.append("early execution pace may overstate long-term velocity")

        if completed < 3 or (total_duration_days and total_duration_days >= 28 and elapsed < 14) or early_burst or (snapshot_count < 2 and distinct_completion_days < 2):
            confidence = "low"
        elif elapsed >= 28 and completed >= 5 and (snapshot_count >= 4 or distinct_completion_days >= 3) and unmodeled_milestones == 0:
            confidence = "high"
        else:
            confidence = "medium"

        is_preliminary = confidence == "low"
        weekly_vel = round(velocity * 7.0, 2)
        confidence_reason = (
            f"Low confidence: {', '.join(confidence_notes)}."
            if confidence == "low" and confidence_notes
            else (
                "Medium confidence based on multi-week execution history."
                if confidence == "medium"
                else "High confidence based on sustained multi-week history and task tracking."
            )
        )

        basis_label = (
            "effort-weighted tasks"
            if effort_basis == "weighted"
            else ("estimated hours" if effort_basis == "estimated_hours" else "task count")
        )
        explanation_parts = [
            f"{completed} completed task(s) across {elapsed} elapsed day(s) = {velocity:.2f} tasks/day ({weekly_vel:.1f}/week, basis: {basis_label}).",
            f"{remaining} remaining task(s) estimate ~{est_days_needed} day(s).",
        ]
        if applied_dep_floor:
            explanation_parts.append(f"Dependency chain ({chain_len} sequential task(s)) sets a {dep_days_floor}-day minimum floor.")
        if remaining_milestones > 0:
            explanation_parts.append(f"{remaining_milestones} milestone(s) remain incomplete.")
        if is_preliminary:
            explanation_parts.append("Preliminary estimate until more multi-day history accumulates.")

        return {
            "available": True,
            "is_forecast": True,
            "is_preliminary": is_preliminary,
            "insufficient_data": False,
            "confidence": confidence,
            "confidence_reason": confidence_reason,
            "effort_basis": effort_basis,
            "dependency_chain_length": chain_len,
            "dependency_floor_applied": applied_dep_floor,
            "observed_elapsed_days": elapsed,
            "min_observation_days": min_observation_days,
            "total_duration_days": total_duration_days,
            "remaining_tasks": remaining,
            "remaining_milestones": remaining_milestones,
            "unmodeled_milestones_remaining": unmodeled_milestones,
            "estimated_completion_date": est_date.isoformat(),
            "confirmed_deadline": confirmed_deadline,
            "velocity_tasks_per_day": round(velocity, 3),
            "weekly_velocity_tasks": weekly_vel,
            "estimated_remaining_days": est_days_needed,
            "estimated_delay_days": max(0, days_var) if days_var is not None else None,
            "schedule_variance_days": days_var,
            "days_variance_from_deadline": days_var,
            "milestones_at_risk": at_risk_ms,
            "calculation_explanation": " ".join(explanation_parts),
            "note": (
                "Forecast estimate based on historical task completion velocity; "
                "this is an estimate and not a guaranteed deadline."
            ),
        }

    def get_unresolved_blockers(self, project_doc: dict[str, Any]) -> list[dict[str, Any]]:
        col_name = getattr(Config, "MONGODB_COLLECTION_PROJECT_BLOCKERS", "project_blockers")
        pid = self._canonical_pid(project_doc)
        docs = list(
            self.db[col_name]
            .find({"project_id": pid, "status": {"$ne": "resolved"}})
            .sort("created_at", -1)
        )
        return serialize_docs(docs)

    def get_progress_history(self, project_doc: dict[str, Any], limit: int = 30) -> list[dict[str, Any]]:
        col_name = getattr(Config, "MONGODB_COLLECTION_PROGRESS_UPDATES", "progress_updates")
        pid = self._canonical_pid(project_doc)
        docs = list(self.db[col_name].find({"project_id": pid}).sort("created_at", -1).limit(limit))
        return serialize_docs(docs)

    def evaluate_project_progress(
        self,
        project_doc: dict[str, Any],
        *,
        user_doc: Optional[dict[str, Any]] = None,
        reference_date: Optional[date] = None,
        trigger_orchestration: bool = False,
        persist_snapshot: bool = False,
        snapshot_source: str = "evaluate",
        turn_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Compute complete, deterministic progress evaluation from MongoDB records."""
        today = today_utc(reference_date)
        pid = self._canonical_pid(project_doc)
        raw_tasks, raw_milestones = self._load_raw_tasks_and_milestones(project_doc)
        metrics = self._compute_completion_metrics(raw_tasks, raw_milestones, reference_date=today)
        enriched_tasks = metrics["tasks"]
        enriched_milestones = metrics["milestones"]

        overdue_tasks = [t for t in enriched_tasks if t["is_overdue"]]
        delayed_milestones = [m for m in enriched_milestones if m["is_overdue"] or m["status"] == "Delayed"]
        unresolved_blockers = self.get_unresolved_blockers(project_doc)
        dependency_conflicts = self._detect_dependency_conflicts(enriched_tasks)
        dependency_intel = build_dependency_intelligence(enriched_tasks)
        risk_summary = _collect_risk_summary(self.db, pid)
        snapshots = get_progress_snapshots(self.db, pid, limit=30)

        planned_vs_actual = self._compute_planned_vs_actual(
            project_doc, enriched_tasks, metrics["overall_completion_pct"], reference_date=today
        )

        # Estimate remaining work days for incomplete tasks
        remaining_tasks = [t for t in enriched_tasks if t["status"] != "Completed"]
        rem_days = planned_vs_actual.get("remaining_days")
        insufficient_duration = False
        if rem_days is not None and remaining_tasks:
            est_needed_days = max(len(remaining_tasks) * 1.5, 1.0)
            if rem_days < 0 or (len(remaining_tasks) >= 3 and rem_days < 3) or (rem_days < est_needed_days * 0.5 and len(remaining_tasks) >= 4):
                insufficient_duration = True

        health = self._classify_health(
            task_stats=metrics["task_stats"],
            milestone_stats=metrics["milestone_stats"],
            planned_vs_actual=planned_vs_actual,
            unresolved_blockers=unresolved_blockers,
            dependency_conflicts=dependency_conflicts,
            insufficient_duration=insufficient_duration,
        )
        numeric_health = compute_numeric_health_score(
            task_stats=metrics["task_stats"],
            milestone_stats=metrics["milestone_stats"],
            planned_vs_actual=planned_vs_actual,
            unresolved_blockers=unresolved_blockers,
            dependency_conflicts=dependency_conflicts,
            risk_summary=risk_summary,
            previous_snapshot=snapshots[0] if snapshots else None,
            snapshot_history=snapshots,
        )
        health.update(numeric_health)

        forecast = self._forecast_completion(
            project_doc=project_doc,
            task_stats=metrics["task_stats"],
            planned_vs_actual=planned_vs_actual,
            enriched_milestones=enriched_milestones,
            enriched_tasks=enriched_tasks,
            snapshot_count=len(snapshots),
            reference_date=today,
        )
        team_workload = compute_team_workload(self.db, project_doc, raw_tasks, enriched_tasks)
        visualizations = build_visualization_series(
            project_doc=project_doc,
            enriched_tasks=enriched_tasks,
            enriched_milestones=enriched_milestones,
            planned_vs_actual=planned_vs_actual,
            task_stats=metrics["task_stats"],
            snapshots=snapshots,
            reference_date=today,
        )
        recommendations = build_deterministic_recommendations(
            enriched_tasks=enriched_tasks,
            enriched_milestones=enriched_milestones,
            blockers=unresolved_blockers,
            dependency_intel=dependency_intel,
            risk_summary=risk_summary,
            team_workload=team_workload,
            planned_vs_actual=planned_vs_actual,
        )

        # Sync project.progress field cleanly (only when changed)
        rounded_pct = round(metrics["overall_completion_pct"])
        if project_doc.get("progress") != rounded_pct:
            try:
                self.db["projects"].update_one(
                    {"_id": project_doc["_id"]},
                    {"$set": {"progress": rounded_pct, "updated_at": utc_now().isoformat()}},
                )
            except Exception:
                pass

        # Timeline adjustments & history & activity feed
        ta_col = getattr(Config, "MONGODB_COLLECTION_TIMELINE_ADJUSTMENTS", "timeline_adjustments")
        adjustments = serialize_docs(
            list(self.db[ta_col].find({"project_id": pid}).sort("created_at", -1).limit(10))
        )
        history = self.get_progress_history(project_doc, limit=25)
        student_id_val = str(
            (user_doc or {}).get("student_id")
            or (user_doc or {}).get("id")
            or project_doc.get("student_id")
            or ""
        )
        activity_feed = get_unified_activity_feed(self.db, project_doc, student_id_val, limit=25)

        orchestration_events: list[dict[str, Any]] = []
        if trigger_orchestration and user_doc is not None:
            coord = AgentIntegrationCoordinator(self.db)
            if len(overdue_tasks) >= 2 or any(str(b.get("severity") or "").lower() in ("high", "critical") for b in unresolved_blockers):
                coord.invoke_risk_assessment(
                    project_doc=project_doc,
                    user_doc=user_doc,
                    blockers=unresolved_blockers,
                    delayed_tasks=overdue_tasks,
                    reason="Repeated task delays or significant blocker detected by Progress Tracking Agent.",
                    turn_id=turn_id,
                )
            orchestration_events = coord.execution_log

        timestamps = [
            str(project_doc.get("updated_at") or ""),
            *(str(t.get("updated_at") or "") for t in enriched_tasks),
            *(str(m.get("deadline") or "") for m in enriched_milestones),
            *(str(b.get("updated_at") or "") for b in unresolved_blockers),
            *(str(s.get("created_at") or "") for s in snapshots[:1]),
        ]
        real_last_updated = max((ts for ts in timestamps if "T" in ts), default=utc_now().isoformat())

        from services.skill_assessment_service import build_student_skill_context
        student_skill_ctx = build_student_skill_context(self.db, student_id_val)

        evaluation = {
            "project_id": pid,
            "project_title": project_doc.get("project_title") or project_doc.get("title") or "Untitled Project",
            "student_skill_profile": student_skill_ctx,
            "evaluated_at": utc_now().isoformat(),
            "last_updated_at": real_last_updated,
            "overall_completion_pct": metrics["overall_completion_pct"],
            "calculation_mode": metrics["calculation_mode"],
            "task_stats": metrics["task_stats"],
            "milestone_stats": metrics["milestone_stats"],
            "planned_vs_actual": planned_vs_actual,
            "health": health,
            "forecast": forecast,
            "risk_summary": risk_summary,
            "delays": {
                "overdue_tasks": overdue_tasks,
                "delayed_milestones": delayed_milestones,
                "dependency_conflicts": dependency_conflicts,
                "insufficient_remaining_duration": insufficient_duration,
                "significant_progress_deviation": max(0.0, -planned_vs_actual["variance_pct"]) >= getattr(Config, "PROGRESS_AT_RISK_GAP_PCT", 15.0),
            },
            "dependency_intelligence": dependency_intel,
            "team_workload": team_workload,
            "visualizations": visualizations,
            "recommendations": recommendations,
            "activity_feed": activity_feed,
            "blockers": unresolved_blockers,
            "milestones": enriched_milestones,
            "tasks": enriched_tasks,
            "timeline_adjustments": adjustments,
            "progress_history": history,
            "snapshots": snapshots,
            "selected_technologies": list(project_doc.get("selected_technologies") or []),
            "orchestration_events": orchestration_events,
        }

        if persist_snapshot:
            saved_snap = persist_progress_snapshot_if_changed(
                self.db,
                project_doc=project_doc,
                student_id=student_id_val,
                evaluation=evaluation,
                source=snapshot_source,
            )
            if saved_snap:
                snapshots = [saved_snap] + snapshots
                evaluation["snapshots"] = snapshots[:30]
                evaluation["visualizations"] = build_visualization_series(
                    project_doc=project_doc,
                    enriched_tasks=enriched_tasks,
                    enriched_milestones=enriched_milestones,
                    planned_vs_actual=planned_vs_actual,
                    task_stats=metrics["task_stats"],
                    snapshots=snapshots,
                    reference_date=today,
                )

        return evaluation

    def update_task_status(
        self,
        *,
        project_doc: dict[str, Any],
        user_doc: dict[str, Any],
        task_id: str,
        new_status: str,
        reason: str = "Status updated via Progress Tracking Agent",
        source: str = "progress_tracking_agent",
        turn_id: Optional[str] = None,
        expected_updated_at: Optional[str] = None,
        reference_date: Optional[date] = None,
        completion_evidence: Any = None,
    ) -> dict[str, Any]:
        """Atomically update task status, synchronize milestone/project progress, and log audit trail."""
        existing = self._find_task_doc(project_doc, task_id)
        if not existing:
            raise NotFoundError(f"Task '{task_id}' not found in this project.")

        if expected_updated_at and str(existing.get("updated_at") or "") != str(expected_updated_at):
            raise ValidationError("Concurrent modification detected on task; please refresh and retry.")

        canonical_new = normalize_task_status(new_status)
        if str(new_status).strip().lower() not in (
            "pending", "backlog", "todo", "not started", "not_started",
            "in_progress", "in progress", "in_review", "in review", "ongoing",
            "completed", "done", "blocked", "delayed"
        ):
            raise ValidationError(f"Unsupported task status '{new_status}'.")

        prev_status = normalize_task_status(existing.get("status"))
        now_iso = utc_now().isoformat()

        # Store Kanban-compatible or Milestone-compatible status consistently:
        # Tasks created by Kanban store lowercase ('backlog', 'in_progress', 'completed', 'blocked'),
        # while Milestone Agent tasks store Title Case ('Pending', 'In Progress', 'Completed', 'Blocked').
        # Both _ms_task_status and TaskRepository._normalize_status normalize all variants cleanly!
        stored_status = canonical_new
        if str(existing.get("status") or "").islower() and "_" in str(existing.get("status") or "") or existing.get("status") in ("backlog", "in_progress", "in_review", "completed", "blocked"):
            stored_status = to_kanban_status(canonical_new)

        updates: dict[str, Any] = {
            "status": stored_status,
            "updated_at": now_iso,
            "completed_at": now_iso if canonical_new == "Completed" else None,
        }
        if completion_evidence is not None:
            clean_evidence = sanitize_completion_evidence(completion_evidence)
            if clean_evidence is not None:
                updates["completion_evidence"] = clean_evidence
        filter_q: dict[str, Any] = {"_id": existing["_id"]}
        if expected_updated_at:
            filter_q["updated_at"] = expected_updated_at

        res = self.db["tasks"].update_one(filter_q, {"$set": updates})
        if res.matched_count == 0:
            raise ValidationError("Concurrent update conflict: task changed while saving.")

        uid = str(user_doc.get("student_id") or user_doc.get("id") or "")
        pid = self._canonical_pid(project_doc)

        # Log to task_activity_logs for Kanban/Dashboard activity feed
        try:
            self.db[Config.MONGODB_COLLECTION_TASK_ACTIVITY].insert_one({
                "log_id": f"tlog_{uuid.uuid4().hex[:10]}",
                "task_id": str(existing.get("id") or existing["_id"]),
                "task_title": existing.get("title") or "",
                "project_id": pid,
                "student_id": uid,
                "action": "TASK_STATUS_UPDATED",
                "details": f"{prev_status} -> {canonical_new} ({reason})",
                "timestamp": now_iso,
            })
        except Exception:
            pass

        # Recalculate linked milestone(s) status & progress cleanly
        self._sync_milestones_from_tasks(project_doc, reference_date=reference_date)

        # Record progress_updates audit trail
        audit = self._record_progress_audit(
            project_doc=project_doc,
            student_id=uid,
            entity_type="task",
            entity_id=str(existing.get("id") or existing["_id"]),
            entity_title=existing.get("title") or "",
            previous_status=prev_status,
            updated_status=canonical_new,
            reason=reason,
            source=source,
            actor_id=uid,
            turn_id=turn_id,
        )

        snapshot = self.evaluate_project_progress(
            project_doc,
            user_doc=user_doc,
            reference_date=reference_date,
            trigger_orchestration=(canonical_new == "Blocked"),
            persist_snapshot=True,
            snapshot_source=f"task_status:{source}",
            turn_id=turn_id,
        )
        updated_task = next(
            (t for t in snapshot["tasks"] if t["id"] == str(existing.get("id") or existing["_id"])),
            None,
        )
        return {
            "task": updated_task,
            "previous_status": prev_status,
            "updated_status": canonical_new,
            "audit_record": audit,
            "progress": snapshot,
        }

    def _sync_milestones_from_tasks(self, project_doc: dict[str, Any], reference_date: Optional[date] = None) -> None:
        raw_tasks, raw_milestones = self._load_raw_tasks_and_milestones(project_doc)
        metrics = self._compute_completion_metrics(raw_tasks, raw_milestones, reference_date=reference_date)
        now_iso = utc_now().isoformat()
        for ms_info in metrics["milestones"]:
            if ms_info["total_tasks"] == 0:
                continue
            pct = ms_info["progress_pct"]
            curr_status = ms_info["status"]
            new_status = curr_status
            if ms_info["completed_tasks"] == ms_info["total_tasks"]:
                new_status = "Completed"
            elif ms_info["completed_tasks"] > 0 or any(
                t["status"] == "In Progress"
                for t in metrics["tasks"]
                if (t["milestone_id"] and t["milestone_id"] == ms_info["id"]) or t["milestone"] == ms_info["title"]
            ):
                if curr_status in ("Not Started", "Completed"):
                    new_status = "In Progress"
            elif curr_status == "Completed" and ms_info["completed_tasks"] < ms_info["total_tasks"]:
                new_status = "In Progress"

            m_doc = self._find_milestone_doc(project_doc, ms_info["id"])
            if m_doc:
                self.db["milestones"].update_one(
                    {"_id": m_doc["_id"]},
                    {
                        "$set": {
                            "progress": round(pct),
                            "completion_percentage": round(pct),
                            "status": new_status,
                            "updated_at": now_iso,
                        }
                    },
                )

    def update_milestone_status(
        self,
        *,
        project_doc: dict[str, Any],
        user_doc: dict[str, Any],
        milestone_id: str,
        new_status: Optional[str] = None,
        new_deadline: Optional[str] = None,
        override: bool = False,
        override_reason: str = "",
        source: str = "progress_tracking_agent",
        turn_id: Optional[str] = None,
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        """Update milestone status/deadline while enforcing task completion rules unless explicitly overridden & audited."""
        m_doc = self._find_milestone_doc(project_doc, milestone_id)
        if not m_doc:
            raise NotFoundError(f"Milestone '{milestone_id}' not found in this project.")

        prev_status = normalize_milestone_status(m_doc.get("status"))
        prev_deadline = format_date(m_doc.get("deadline") or m_doc.get("target_date") or m_doc.get("dueDate"))
        uid = str(user_doc.get("student_id") or user_doc.get("id") or "")

        raw_tasks, raw_milestones = self._load_raw_tasks_and_milestones(project_doc)
        metrics = self._compute_completion_metrics(raw_tasks, raw_milestones, reference_date=reference_date)
        ms_info = next((m for m in metrics["milestones"] if m["id"] == str(m_doc.get("id") or m_doc["_id"])), None)
        incomplete_tasks = (ms_info or {}).get("incomplete_mandatory_tasks") or []

        updates: dict[str, Any] = {"updated_at": utc_now().isoformat()}
        target_status = prev_status

        if new_status is not None:
            target_status = normalize_milestone_status(new_status)
            if target_status == "Completed" and incomplete_tasks:
                if not override:
                    raise ValidationError(
                        f"Cannot mark milestone '{m_doc.get('title')}' as Completed because "
                        f"{len(incomplete_tasks)} linked task(s) remain incomplete: "
                        + ", ".join(t["title"] for t in incomplete_tasks[:5])
                    )
                if not override_reason or len(override_reason.strip()) < 5:
                    raise ValidationError(
                        "An explicit override reason (at least 5 characters) is required to force-complete a milestone with incomplete tasks."
                    )
                updates["manual_override"] = True
                updates["override_reason"] = override_reason.strip()
                updates["override_actor"] = uid
            updates["status"] = target_status
            if target_status == "Completed":
                updates["progress"] = 100
                updates["completion_percentage"] = 100

        target_deadline = prev_deadline
        if new_deadline:
            dl_d = parse_date_value(new_deadline, "deadline")
            start_str = format_date(m_doc.get("start_date"))
            if start_str:
                start_d = parse_date_value(start_str, "start_date")
                if dl_d < start_d:
                    raise ValidationError("Milestone deadline cannot be earlier than start date.")
            target_deadline = dl_d.isoformat()
            updates["deadline"] = target_deadline
            updates["target_date"] = target_deadline
            updates["dueDate"] = target_deadline

        self.db["milestones"].update_one({"_id": m_doc["_id"]}, {"$set": updates})

        audit = self._record_progress_audit(
            project_doc=project_doc,
            student_id=uid,
            entity_type="milestone",
            entity_id=str(m_doc.get("id") or m_doc["_id"]),
            entity_title=m_doc.get("title") or "",
            previous_status=prev_status,
            updated_status=target_status,
            previous_deadline=prev_deadline,
            updated_deadline=target_deadline,
            reason=override_reason.strip() if override else f"Milestone updated via {source}",
            source=source,
            actor_id=uid,
            turn_id=turn_id,
            extra={"manual_override": bool(override and target_status == "Completed" and incomplete_tasks)},
        )

        snapshot = self.evaluate_project_progress(
            project_doc,
            user_doc=user_doc,
            reference_date=reference_date,
            persist_snapshot=True,
            snapshot_source=f"milestone:{source}",
        )
        updated_ms = next((m for m in snapshot["milestones"] if m["id"] == str(m_doc.get("id") or m_doc["_id"])), None)
        return {
            "milestone": updated_ms,
            "audit_record": audit,
            "progress": snapshot,
        }

    def report_blocker(
        self,
        *,
        project_doc: dict[str, Any],
        user_doc: dict[str, Any],
        title: str,
        description: str = "",
        severity: str = "medium",
        affected_task_id: Optional[str] = None,
        affected_milestone_id: Optional[str] = None,
        mitigation_steps: Optional[list[str]] = None,
        source: str = "conversational_mentor",
        turn_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Record a persistent project blocker, optionally block affected task, and trigger Risk Assessment conditionally."""
        clean_title = (title or "").strip()
        if not clean_title:
            raise ValidationError("Blocker title is required.")

        sev = str(severity or "medium").strip().lower()
        if sev not in ("low", "medium", "high", "critical"):
            sev = "medium"

        uid = str(user_doc.get("student_id") or user_doc.get("id") or "")
        pid = self._canonical_pid(project_doc)
        now_iso = utc_now().isoformat()

        task_title = None
        if affected_task_id:
            t_doc = self._find_task_doc(project_doc, affected_task_id)
            if t_doc:
                task_title = t_doc.get("title")
                affected_task_id = str(t_doc.get("id") or t_doc["_id"])

        ms_title = None
        if affected_milestone_id:
            m_doc = self._find_milestone_doc(project_doc, affected_milestone_id)
            if m_doc:
                ms_title = m_doc.get("title")
                affected_milestone_id = str(m_doc.get("id") or m_doc["_id"])

        blocker_id = f"blk_{uuid.uuid4().hex[:12]}"
        blocker_doc = {
            "blocker_id": blocker_id,
            "project_id": pid,
            "student_id": uid,
            "title": clean_title,
            "description": (description or "").strip(),
            "severity": sev,
            "status": "open",
            "affected_task_id": affected_task_id,
            "affected_task_title": task_title,
            "affected_milestone_id": affected_milestone_id,
            "affected_milestone_title": ms_title,
            "mitigation_steps": list(mitigation_steps or []),
            "source": source,
            "turn_id": turn_id,
            "created_at": now_iso,
            "updated_at": now_iso,
            "resolved_at": None,
        }
        col_name = getattr(Config, "MONGODB_COLLECTION_PROJECT_BLOCKERS", "project_blockers")
        self.db[col_name].insert_one(blocker_doc)

        if affected_task_id:
            try:
                self.update_task_status(
                    project_doc=project_doc,
                    user_doc=user_doc,
                    task_id=affected_task_id,
                    new_status="Blocked",
                    reason=f"Blocked by: {clean_title}",
                    source=source,
                    turn_id=turn_id,
                )
            except Exception as exc:
                logger.warning("Could not auto-mark task %s as Blocked: %s", affected_task_id, exc)

        self._record_progress_audit(
            project_doc=project_doc,
            student_id=uid,
            entity_type="blocker",
            entity_id=blocker_id,
            entity_title=clean_title,
            previous_status=None,
            updated_status="open",
            reason=description or clean_title,
            source=source,
            actor_id=uid,
            turn_id=turn_id,
        )

        # Conditional Risk Assessment trigger when blocker is high/critical or multiple unresolved blockers exist
        coord = AgentIntegrationCoordinator(self.db)
        unresolved = self.get_unresolved_blockers(project_doc)
        risk_result = None
        if sev in ("high", "critical") or len(unresolved) >= 2:
            raw_tasks, raw_milestones = self._load_raw_tasks_and_milestones(project_doc)
            metrics = self._compute_completion_metrics(raw_tasks, raw_milestones)
            overdue_tasks = [t for t in metrics["tasks"] if t["is_overdue"]]
            risk_result = coord.invoke_risk_assessment(
                project_doc=project_doc,
                user_doc=user_doc,
                blockers=unresolved,
                delayed_tasks=overdue_tasks,
                reason=f"Significant blocker reported ({sev}): {clean_title}",
                turn_id=turn_id,
            )

        snapshot = self.evaluate_project_progress(
            project_doc,
            user_doc=user_doc,
            persist_snapshot=True,
            snapshot_source="blocker_reported",
        )
        return {
            "blocker": serialize_doc(blocker_doc),
            "risk_assessment": risk_result,
            "progress": snapshot,
        }

    def resolve_blocker(
        self,
        *,
        project_doc: dict[str, Any],
        user_doc: dict[str, Any],
        blocker_id: str,
        resolution_notes: str = "",
        turn_id: Optional[str] = None,
    ) -> dict[str, Any]:
        col_name = getattr(Config, "MONGODB_COLLECTION_PROJECT_BLOCKERS", "project_blockers")
        pid = self._canonical_pid(project_doc)
        uid = str(user_doc.get("student_id") or user_doc.get("id") or "")
        existing = self.db[col_name].find_one({"blocker_id": str(blocker_id), "project_id": pid})
        if not existing:
            raise NotFoundError(f"Blocker '{blocker_id}' not found in this project.")

        now_iso = utc_now().isoformat()
        self.db[col_name].update_one(
            {"_id": existing["_id"]},
            {
                "$set": {
                    "status": "resolved",
                    "resolution_notes": (resolution_notes or "").strip(),
                    "resolved_at": now_iso,
                    "updated_at": now_iso,
                }
            },
        )
        self._record_progress_audit(
            project_doc=project_doc,
            student_id=uid,
            entity_type="blocker",
            entity_id=str(blocker_id),
            entity_title=existing.get("title") or "",
            previous_status=existing.get("status"),
            updated_status="resolved",
            reason=resolution_notes or "Blocker resolved",
            source="progress_tracking_agent",
            actor_id=uid,
            turn_id=turn_id,
        )
        updated = serialize_doc(self.db[col_name].find_one({"_id": existing["_id"]}))
        snapshot = self.evaluate_project_progress(
            project_doc,
            user_doc=user_doc,
            persist_snapshot=True,
            snapshot_source="blocker_resolved",
        )
        return {"blocker": updated, "progress": snapshot}

    def propose_timeline_adjustment(
        self,
        *,
        project_doc: dict[str, Any],
        user_doc: dict[str, Any],
        reason: str = "Overdue tasks or unresolved blockers detected",
        requested_extension_days: Optional[int] = None,
        reference_date: Optional[date] = None,
        turn_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Deterministically analyze delays, dependencies, and available slack to stage a timeline adjustment proposal."""
        today = today_utc(reference_date)
        uid = str(user_doc.get("student_id") or user_doc.get("id") or "")
        pid = self._canonical_pid(project_doc)

        snapshot = self.evaluate_project_progress(project_doc, user_doc=user_doc, reference_date=today)
        tasks = snapshot["tasks"]
        milestones = snapshot["milestones"]
        proj_deadline_str = snapshot["planned_vs_actual"].get("deadline")
        proj_start_str = snapshot["planned_vs_actual"].get("start_date") or today.isoformat()

        proj_deadline_d = None
        if proj_deadline_str:
            try:
                proj_deadline_d = parse_date_value(proj_deadline_str, "deadline")
            except ValidationError:
                proj_deadline_d = None

        incomplete_tasks = [t for t in tasks if t["status"] != "Completed"]
        affected_tasks = [
            t for t in incomplete_tasks
            if t["is_overdue"] or t["status"] == "Blocked"
        ]
        # Include tasks that have dependency conflicts
        conflict_ids = {c["task_id"] for c in snapshot["delays"]["dependency_conflicts"]}
        for t in incomplete_tasks:
            if t["id"] in conflict_ids and t not in affected_tasks:
                affected_tasks.append(t)

        # Identify tasks without unresolved dependencies that can run in parallel
        completed_ids = {t["id"] for t in tasks if t["status"] == "Completed"}
        completed_titles = {t["title"].strip().lower() for t in tasks if t["status"] == "Completed"}
        parallelizable: list[dict[str, Any]] = []
        for t in incomplete_tasks:
            deps = t.get("dependencies") or []
            unmet = [
                d for d in deps
                if str(d).strip() not in completed_ids and str(d).strip().lower() not in completed_titles
            ]
            if not unmet and t["status"] != "Blocked":
                parallelizable.append({"task_id": t["id"], "title": t["title"], "priority": t["priority"]})

        # Compute deterministic revised dates
        shift_cursor = today + timedelta(days=1)
        proposed_items: list[dict[str, Any]] = []
        original_items: list[dict[str, Any]] = []
        max_proposed_date = proj_deadline_d or (today + timedelta(days=14))
        requires_deadline_extension = False

        # Sort affected tasks: Blocked/Dependencies first, then High/Critical priority
        prio_rank = {"Critical": 0, "P0": 0, "High": 1, "P1": 1, "Medium": 2, "P2": 2, "Low": 3}
        affected_sorted = sorted(
            affected_tasks,
            key=lambda t: (prio_rank.get(str(t.get("priority") or "Medium"), 2), t.get("due_date") or "9999-12-31"),
        )

        for idx, t in enumerate(affected_sorted):
            orig_start = t.get("start_date") or today.isoformat()
            orig_due = t.get("due_date") or today.isoformat()
            # Keep duration bounded (default 3 days)
            try:
                orig_dur = max(2, min(7, (parse_date_value(orig_due, "d") - parse_date_value(orig_start, "s")).days + 1))
            except Exception:
                orig_dur = 3

            # Tasks that can run in parallel share start slots in pairs
            slot_offset = (idx // 2) * 2
            new_start = shift_cursor + timedelta(days=slot_offset)
            new_due = new_start + timedelta(days=orig_dur - 1)

            if proj_deadline_d and new_due > proj_deadline_d:
                if requested_extension_days and requested_extension_days > 0:
                    requires_deadline_extension = True
                else:
                    # Try compressing inside existing project deadline first
                    if proj_deadline_d >= today + timedelta(days=1):
                        new_due = proj_deadline_d
                        new_start = min(new_start, new_due)
                    else:
                        requires_deadline_extension = True

            if new_due > max_proposed_date:
                max_proposed_date = new_due

            item_reason = (
                "Task is currently blocked; rescheduled after parallel prep."
                if t["status"] == "Blocked"
                else f"Task overdue by {t['days_overdue']} day(s); re-sequenced to recover schedule."
                if t["is_overdue"]
                else "Re-ordered to resolve dependency conflict."
            )
            original_items.append({
                "entity_type": "task",
                "entity_id": t["id"],
                "title": t["title"],
                "start_date": orig_start,
                "due_date": orig_due,
                "status": t["status"],
            })
            proposed_items.append({
                "entity_type": "task",
                "entity_id": t["id"],
                "title": t["title"],
                "original_start_date": orig_start,
                "original_due_date": orig_due,
                "proposed_start_date": new_start.isoformat(),
                "proposed_due_date": new_due.isoformat(),
                "can_run_in_parallel": any(p["task_id"] == t["id"] for p in parallelizable),
                "reason": item_reason,
            })

        # Check delayed milestones
        for m in milestones:
            if m["status"] == "Completed":
                continue
            orig_dl = m.get("deadline")
            if m["is_overdue"] or m["status"] == "Delayed":
                linked_proposed = [
                    p["proposed_due_date"]
                    for p in proposed_items
                    if p["entity_type"] == "task"
                ]
                cand_dl = max(linked_proposed) if linked_proposed else (today + timedelta(days=5)).isoformat()
                cand_d = parse_date_value(cand_dl, "cand_dl")
                if proj_deadline_d and cand_d > proj_deadline_d and not requested_extension_days:
                    if proj_deadline_d >= today:
                        cand_d = proj_deadline_d
                    else:
                        requires_deadline_extension = True
                original_items.append({
                    "entity_type": "milestone",
                    "entity_id": m["id"],
                    "title": m["title"],
                    "start_date": m.get("start_date"),
                    "deadline": orig_dl,
                    "status": m["status"],
                })
                proposed_items.append({
                    "entity_type": "milestone",
                    "entity_id": m["id"],
                    "title": m["title"],
                    "original_deadline": orig_dl,
                    "proposed_deadline": cand_d.isoformat(),
                    "reason": "Milestone deadline updated to align with rescheduled dependent tasks.",
                })

        proposed_project_deadline = proj_deadline_str
        if requested_extension_days and requested_extension_days > 0 and proj_deadline_d:
            proposed_project_deadline = (proj_deadline_d + timedelta(days=int(requested_extension_days))).isoformat()
            requires_deadline_extension = True
        elif requires_deadline_extension and max_proposed_date:
            proposed_project_deadline = max_proposed_date.isoformat()

        adjustment_id = f"adj_{uuid.uuid4().hex[:12]}"
        now_iso = utc_now().isoformat()
        adj_doc = {
            "adjustment_id": adjustment_id,
            "project_id": pid,
            "student_id": uid,
            "status": "pending_approval",
            "reason": reason,
            "original_timeline": {
                "project_start_date": proj_start_str,
                "project_deadline": proj_deadline_str,
                "items": original_items,
            },
            "proposed_timeline": {
                "project_start_date": proj_start_str,
                "project_deadline": proposed_project_deadline,
                "items": proposed_items,
            },
            "parallelizable_tasks": parallelizable,
            "requires_final_deadline_extension": bool(
                requires_deadline_extension and proposed_project_deadline != proj_deadline_str
            ),
            "turn_id": turn_id,
            "created_at": now_iso,
            "updated_at": now_iso,
            "approved_at": None,
            "approved_by": None,
        }
        col_name = getattr(Config, "MONGODB_COLLECTION_TIMELINE_ADJUSTMENTS", "timeline_adjustments")
        self.db[col_name].insert_one(adj_doc)
        return serialize_doc(adj_doc)

    def approve_timeline_adjustment(
        self,
        *,
        project_doc: dict[str, Any],
        user_doc: dict[str, Any],
        adjustment_id: str,
        authorize_final_deadline_extension: bool = False,
        actor_role: str = "student",
        turn_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Apply an approved timeline adjustment deterministically and record full audit history."""
        col_name = getattr(Config, "MONGODB_COLLECTION_TIMELINE_ADJUSTMENTS", "timeline_adjustments")
        pid = self._canonical_pid(project_doc)
        uid = str(user_doc.get("student_id") or user_doc.get("id") or "")
        adj = self.db[col_name].find_one({"adjustment_id": str(adjustment_id), "project_id": pid})
        if not adj:
            raise NotFoundError(f"Timeline adjustment proposal '{adjustment_id}' not found.")

        if adj.get("status") == "approved":
            # Idempotent return if already applied
            return {
                "adjustment": serialize_doc(adj),
                "already_applied": True,
                "progress": self.evaluate_project_progress(project_doc, user_doc=user_doc),
            }
        if adj.get("status") != "pending_approval":
            raise ValidationError(f"Timeline adjustment cannot be approved (current status: {adj.get('status')}).")

        if adj.get("requires_final_deadline_extension"):
            if not authorize_final_deadline_extension:
                raise ValidationError(
                    "This adjustment extends the final academic submission deadline and requires explicit authorization "
                    "(authorize_final_deadline_extension=true)."
                )

        now_iso = utc_now().isoformat()
        applied_items: list[dict[str, Any]] = []
        proposed = adj.get("proposed_timeline") or {}

        for item in proposed.get("items") or []:
            etype = item.get("entity_type")
            eid = item.get("entity_id")
            if etype == "task" and eid:
                t_doc = self._find_task_doc(project_doc, eid)
                if not t_doc or normalize_task_status(t_doc.get("status")) == "Completed":
                    continue
                new_start = item.get("proposed_start_date")
                new_due = item.get("proposed_due_date")
                if not new_due:
                    continue
                start_d = parse_date_value(new_start or new_due, "proposed_start_date")
                due_d = parse_date_value(new_due, "proposed_due_date")
                if start_d > due_d:
                    raise ValidationError(f"Invalid proposed schedule for task '{item.get('title')}': start > due.")
                task_updates: dict[str, Any] = {
                    "start_date": start_d.isoformat(),
                    "due_date": due_d.isoformat(),
                    "dueDate": due_d.isoformat(),
                    "updated_at": now_iso,
                }
                if normalize_task_status(t_doc.get("status")) == "Delayed" and due_d >= today_utc():
                    task_updates["status"] = "In Progress"
                self.db["tasks"].update_one({"_id": t_doc["_id"]}, {"$set": task_updates})
                self._record_progress_audit(
                    project_doc=project_doc,
                    student_id=uid,
                    entity_type="task_timeline",
                    entity_id=str(eid),
                    entity_title=t_doc.get("title") or "",
                    previous_deadline=item.get("original_due_date"),
                    updated_deadline=due_d.isoformat(),
                    reason=item.get("reason") or "Approved timeline adjustment",
                    source="timeline_adjustment",
                    actor_id=uid,
                    turn_id=turn_id,
                    extra={"adjustment_id": adjustment_id},
                )
                applied_items.append(item)

            elif etype == "milestone" and eid:
                m_doc = self._find_milestone_doc(project_doc, eid)
                if not m_doc or normalize_milestone_status(m_doc.get("status")) == "Completed":
                    continue
                new_dl = item.get("proposed_deadline")
                if not new_dl:
                    continue
                dl_d = parse_date_value(new_dl, "proposed_deadline")
                ms_updates: dict[str, Any] = {
                    "deadline": dl_d.isoformat(),
                    "target_date": dl_d.isoformat(),
                    "dueDate": dl_d.isoformat(),
                    "updated_at": now_iso,
                }
                if normalize_milestone_status(m_doc.get("status")) == "Delayed" and dl_d >= today_utc():
                    ms_updates["status"] = "In Progress"
                self.db["milestones"].update_one({"_id": m_doc["_id"]}, {"$set": ms_updates})
                self._record_progress_audit(
                    project_doc=project_doc,
                    student_id=uid,
                    entity_type="milestone_timeline",
                    entity_id=str(eid),
                    entity_title=m_doc.get("title") or "",
                    previous_deadline=item.get("original_deadline"),
                    updated_deadline=dl_d.isoformat(),
                    reason=item.get("reason") or "Approved timeline adjustment",
                    source="timeline_adjustment",
                    actor_id=uid,
                    turn_id=turn_id,
                    extra={"adjustment_id": adjustment_id},
                )
                applied_items.append(item)

        if adj.get("requires_final_deadline_extension") and authorize_final_deadline_extension:
            new_proj_dl = proposed.get("project_deadline")
            if new_proj_dl:
                orig_proj_dl = (adj.get("original_timeline") or {}).get("project_deadline")
                self.db["projects"].update_one(
                    {"_id": project_doc["_id"]},
                    {"$set": {"deadline": new_proj_dl, "updated_at": now_iso}},
                )
                self._record_progress_audit(
                    project_doc=project_doc,
                    student_id=uid,
                    entity_type="project_deadline",
                    entity_id=pid,
                    entity_title=project_doc.get("project_title") or project_doc.get("title") or "",
                    previous_deadline=orig_proj_dl,
                    updated_deadline=new_proj_dl,
                    reason=f"Authorized deadline extension ({actor_role})",
                    source="timeline_adjustment",
                    actor_id=uid,
                    turn_id=turn_id,
                    extra={"adjustment_id": adjustment_id},
                )

        # Atomic status transition from pending_approval -> approved
        upd_res = self.db[col_name].update_one(
            {"_id": adj["_id"], "status": "pending_approval"},
            {
                "$set": {
                    "status": "approved",
                    "approved_at": now_iso,
                    "approved_by": uid,
                    "applied_count": len(applied_items),
                    "updated_at": now_iso,
                }
            },
        )
        if upd_res.matched_count == 0:
            raise ValidationError("Timeline adjustment was already processed concurrently.")

        updated_adj = serialize_doc(self.db[col_name].find_one({"_id": adj["_id"]}))
        refreshed_proj = self.db["projects"].find_one({"_id": project_doc["_id"]}) or project_doc
        snapshot = self.evaluate_project_progress(
            refreshed_proj,
            user_doc=user_doc,
            persist_snapshot=True,
            snapshot_source="timeline_adjustment_approved",
        )
        return {
            "adjustment": updated_adj,
            "already_applied": False,
            "applied_count": len(applied_items),
            "progress": snapshot,
        }

    def reject_timeline_adjustment(
        self,
        *,
        project_doc: dict[str, Any],
        user_doc: dict[str, Any],
        adjustment_id: str,
        reason: str = "Rejected by student",
    ) -> dict[str, Any]:
        col_name = getattr(Config, "MONGODB_COLLECTION_TIMELINE_ADJUSTMENTS", "timeline_adjustments")
        pid = self._canonical_pid(project_doc)
        uid = str(user_doc.get("student_id") or user_doc.get("id") or "")
        adj = self.db[col_name].find_one({"adjustment_id": str(adjustment_id), "project_id": pid})
        if not adj:
            raise NotFoundError(f"Timeline adjustment proposal '{adjustment_id}' not found.")
        if adj.get("status") != "pending_approval":
            raise ValidationError(f"Timeline adjustment is already {adj.get('status')}.")

        now_iso = utc_now().isoformat()
        self.db[col_name].update_one(
            {"_id": adj["_id"]},
            {
                "$set": {
                    "status": "rejected",
                    "rejected_by": uid,
                    "rejection_reason": reason,
                    "updated_at": now_iso,
                }
            },
        )
        return serialize_doc(self.db[col_name].find_one({"_id": adj["_id"]}))

    def recommend_next_tasks(self, project_doc: dict[str, Any], limit: int = 5) -> list[dict[str, Any]]:
        """Recommend next actionable tasks based on dependencies, overdue status, and priority."""
        snapshot = self.evaluate_project_progress(project_doc)
        tasks = snapshot["tasks"]
        completed_ids = {t["id"] for t in tasks if t["status"] == "Completed"}
        completed_titles = {t["title"].strip().lower() for t in tasks if t["status"] == "Completed"}

        candidates = []
        prio_score = {"Critical": 0, "P0": 0, "High": 1, "P1": 1, "Medium": 2, "P2": 2, "Low": 3}
        for t in tasks:
            if t["status"] in ("Completed", "Blocked"):
                continue
            deps = t.get("dependencies") or []
            unmet = [
                d for d in deps
                if str(d).strip() not in completed_ids and str(d).strip().lower() not in completed_titles
            ]
            if unmet:
                continue
            candidates.append({
                "id": t["id"],
                "title": t["title"],
                "status": t["status"],
                "priority": t["priority"],
                "due_date": t["due_date"],
                "is_overdue": t["is_overdue"],
                "milestone": t["milestone"],
                "rationale": (
                    f"Overdue by {t['days_overdue']} day(s) — highest recovery priority."
                    if t["is_overdue"]
                    else "In progress — continue to completion."
                    if t["status"] == "In Progress"
                    else f"Ready to start (priority {t['priority']}, no unmet dependencies)."
                ),
                "_sort": (
                    0 if t["is_overdue"] else 1 if t["status"] == "In Progress" else 2,
                    prio_score.get(str(t["priority"]), 2),
                    t.get("due_date") or "9999-12-31",
                ),
            })

        candidates.sort(key=lambda x: x["_sort"])
        for c in candidates:
            c.pop("_sort", None)
        return candidates[:limit]

    def simulate_delay(
        self,
        *,
        project_doc: dict[str, Any],
        task_id: str,
        delay_days: int,
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        """Read-only What-If delay scenario simulator (never modifies MongoDB)."""
        today = today_utc(reference_date)
        raw_tasks, raw_milestones = self._load_raw_tasks_and_milestones(project_doc)
        metrics = self._compute_completion_metrics(raw_tasks, raw_milestones, reference_date=today)
        planned_vs_actual = self._compute_planned_vs_actual(
            project_doc, metrics["tasks"], metrics["overall_completion_pct"], reference_date=today
        )
        snapshots = get_progress_snapshots(self.db, self._canonical_pid(project_doc), limit=10)
        forecast = self._forecast_completion(
            project_doc=project_doc,
            task_stats=metrics["task_stats"],
            planned_vs_actual=planned_vs_actual,
            enriched_milestones=metrics["milestones"],
            snapshot_count=len(snapshots),
            reference_date=today,
        )
        return simulate_task_delay_scenario(
            project_doc=project_doc,
            enriched_tasks=metrics["tasks"],
            enriched_milestones=metrics["milestones"],
            forecast=forecast,
            task_id=task_id,
            delay_days=int(delay_days),
            reference_date=today,
        )

    def update_task_dependencies(
        self,
        *,
        project_doc: dict[str, Any],
        user_doc: dict[str, Any],
        task_id: str,
        dependencies: list[str],
    ) -> dict[str, Any]:
        """Validate and persist acyclic intra-project task dependencies."""
        existing = self._find_task_doc(project_doc, task_id)
        if not existing:
            raise NotFoundError(f"Task '{task_id}' not found in this project.")
        pid = self._canonical_pid(project_doc)
        canonical_tid = str(existing.get("id") or existing.get("task_id") or existing["_id"])
        clean_deps = validate_task_dependencies(
            self.db,
            pid,
            canonical_tid,
            dependencies,
            pid_filter=self._pid_filter(project_doc),
        )
        now_iso = utc_now().isoformat()
        self.db["tasks"].update_one(
            {"_id": existing["_id"]},
            {"$set": {"dependencies": clean_deps, "updated_at": now_iso}},
        )
        uid = str(user_doc.get("student_id") or user_doc.get("id") or "")
        self._record_progress_audit(
            project_doc=project_doc,
            student_id=uid,
            entity_type="dependency",
            entity_id=canonical_tid,
            entity_title=existing.get("title") or "",
            reason=f"Updated prerequisites ({len(clean_deps)} task(s))",
            source="progress_tracking_agent",
            actor_id=uid,
        )
        return self.evaluate_project_progress(project_doc, user_doc=user_doc)

    def get_activity_feed(self, project_doc: dict[str, Any], student_id: str, limit: int = 30) -> list[dict[str, Any]]:
        """Retrieve unified chronological activity feed across real MongoDB project collections."""
        return get_unified_activity_feed(self.db, project_doc, student_id, limit=limit)

    def generate_ai_insights(
        self,
        *,
        project_doc: dict[str, Any],
        user_doc: dict[str, Any],
    ) -> dict[str, Any]:
        """Explicit user-triggered personalized Groq insights grounded strictly in deterministic progress metrics."""
        from contextlib import nullcontext
        import json
        from services.groq_service import generate_structured_completion_with_usage
        from services.token_usage_service import (
            has_active_token_tracker,
            token_call_stage,
            track_agent_tokens,
        )

        snapshot = self.evaluate_project_progress(project_doc, user_doc=user_doc)
        pid = self._canonical_pid(project_doc)
        uid = str(user_doc.get("student_id") or user_doc.get("id") or "")

        compact_payload = {
            "project_title": snapshot["project_title"],
            "completion_pct": snapshot["overall_completion_pct"],
            "health": {
                "score": snapshot["health"].get("score"),
                "band": snapshot["health"].get("band"),
                "status": snapshot["health"].get("status"),
                "factors": snapshot["health"].get("factors"),
            },
            "task_stats": snapshot["task_stats"],
            "planned_vs_actual": {
                "planned_pct": snapshot["planned_vs_actual"].get("planned_completion_pct"),
                "variance_pct": snapshot["planned_vs_actual"].get("variance_pct"),
                "remaining_days": snapshot["planned_vs_actual"].get("remaining_days"),
            },
            "forecast": {
                "estimated_completion_date": snapshot["forecast"].get("estimated_completion_date"),
                "confirmed_deadline": snapshot["forecast"].get("confirmed_deadline"),
                "days_variance_from_deadline": snapshot["forecast"].get("days_variance_from_deadline"),
            },
            "overdue_titles": [t["title"] for t in snapshot["delays"]["overdue_tasks"][:5]],
            "blockers": [b["title"] for b in snapshot["blockers"][:5]],
            "top_risks": snapshot.get("risk_summary", {}).get("top_risks", [])[:3],
            "team_summary": [
                {"name": m["name"], "role": m["role"], "assigned": m["assigned_tasks"], "completed": m["completed_tasks"], "overdue": m["overdue_tasks"]}
                for m in (snapshot.get("team_workload", {}).get("members") or [])[:6]
            ],
        }

        sys_prompt = (
            "You are the AETHERIS Progress Intelligence Advisor. Explain the verified project health score, "
            "highlight top bottlenecks or schedule risks, and give 3 concrete, practical next actions. "
            "Never invent tasks, risks, or percentages outside the provided JSON. Return strict JSON with keys: "
            "executive_summary (string), health_explanation (string), priority_actions (array of 3 concise strings), "
            "team_or_risk_note (string)."
        )

        tracker_cm = (
            nullcontext()
            if has_active_token_tracker()
            else track_agent_tokens(
                self.db,
                agent="progress_tracking_agent",
                operation="progress_ai_insights",
                user_id=uid,
                project_id=pid,
            )
        )
        with tracker_cm as tok:
            with token_call_stage("progress_ai_insights", agent="progress_tracking_agent"):
                from services.llm_provider_router import call_routed_structured_legacy
                raw_text, usage, model_used = call_routed_structured_legacy(
                    agent="progress_tracking_agent",
                    system_instruction=sys_prompt,
                    user_content=json.dumps(compact_payload),
                    max_completion_tokens=480,
                    reasoning_effort="low",
                    notify_active_tracker=True,
                )
            if tok is not None and tok.usage.get("calls", 0) == 0 and usage:
                u_copy = dict(usage)
                if not u_copy.get("calls"):
                    u_copy["calls"] = 1
                    u_copy["llm_call_count"] = 1
                if not u_copy.get("usage_available") and (u_copy.get("total_tokens") or u_copy.get("prompt_tokens")):
                    u_copy["usage_available"] = True
                tok.add_call(u_copy, model_name=model_used)

        try:
            parsed = json.loads(raw_text)
        except Exception:
            parsed = {
                "executive_summary": raw_text.strip(),
                "health_explanation": snapshot["health"].get("delta_explanation") or "",
                "priority_actions": [r["title"] for r in snapshot.get("recommendations", [])[:3]],
                "team_or_risk_note": "",
            }

        return {
            "insights": parsed,
            "model_used": model_used,
            "token_usage": usage,
            "generated_at": utc_now().isoformat(),
        }
