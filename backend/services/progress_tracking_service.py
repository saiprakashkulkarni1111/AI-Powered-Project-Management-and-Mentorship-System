"""
Progress Tracking Service Layer.
Coordinates authentication, project ownership checks, ProgressTrackingAgent operations,
weekly/progress report generation, and notification triggers.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
import logging
from typing import Any, Optional
import uuid

from config import Config
from agents.progress_tracking_agent import (
    AgentIntegrationCoordinator,
    ProgressTrackingAgent,
)
from db.mongo import serialize_doc, serialize_docs
from services.milestone_service import (
    ValidationError,
    get_authenticated_user,
    get_project_context,
    generate_weekly_report,
    list_weekly_reports,
    today_utc,
    utc_now,
    _canonical_project_str,
)
from services.mongodb_service import get_mongo_db

logger = logging.getLogger("Aetheris.ProgressTrackingService")


class ProgressTrackingService:
    def __init__(self, db: Any = None):
        self._db = db

    @property
    def db(self):
        database = self._db if self._db is not None else get_mongo_db()
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable.")
        return database

    def _resolve_context(self, project_id: str, student_id: str, role: str = "student"):
        database = self.db
        user_doc = get_authenticated_user(database, student_id)
        project_doc, members, member_map = get_project_context(database, project_id, user_doc)
        return database, user_doc, project_doc, members, member_map

    def get_project_progress_overview(
        self,
        project_id: str,
        student_id: str,
        *,
        reference_date: Optional[date] = None,
        trigger_orchestration: bool = False,
        persist_snapshot: bool = False,
    ) -> dict[str, Any]:
        database, user_doc, project_doc, _members, _member_map = self._resolve_context(project_id, student_id)
        agent = ProgressTrackingAgent(database)
        snapshot = agent.evaluate_project_progress(
            project_doc,
            user_doc=user_doc,
            reference_date=reference_date,
            trigger_orchestration=trigger_orchestration,
            persist_snapshot=persist_snapshot,
            snapshot_source="manual_evaluate" if persist_snapshot else "get_overview",
        )
        # Include structured progress reports + weekly reports
        pr_col = getattr(Config, "MONGODB_COLLECTION_PROGRESS_REPORTS", "progress_reports")
        pid = _canonical_project_str(project_doc)
        progress_reports = serialize_docs(
            list(database[pr_col].find({"project_id": pid}).sort("created_at", -1).limit(10))
        )
        weekly_reports = list_weekly_reports(database, project_doc)
        snapshot["progress_reports"] = progress_reports
        snapshot["weekly_reports"] = weekly_reports
        return snapshot

    def update_task_status(
        self,
        project_id: str,
        student_id: str,
        task_id: str,
        new_status: str,
        *,
        reason: str = "Status updated via Progress Tracking",
        source: str = "progress_tracking_api",
        turn_id: Optional[str] = None,
        expected_updated_at: Optional[str] = None,
        reference_date: Optional[date] = None,
        completion_evidence: Any = None,
    ) -> dict[str, Any]:
        database, user_doc, project_doc, _members, _member_map = self._resolve_context(project_id, student_id)
        agent = ProgressTrackingAgent(database)
        return agent.update_task_status(
            project_doc=project_doc,
            user_doc=user_doc,
            task_id=task_id,
            new_status=new_status,
            reason=reason,
            source=source,
            turn_id=turn_id,
            expected_updated_at=expected_updated_at,
            reference_date=reference_date,
            completion_evidence=completion_evidence,
        )

    def update_milestone_status(
        self,
        project_id: str,
        student_id: str,
        milestone_id: str,
        *,
        new_status: Optional[str] = None,
        new_deadline: Optional[str] = None,
        override: bool = False,
        override_reason: str = "",
        source: str = "progress_tracking_api",
        turn_id: Optional[str] = None,
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        database, user_doc, project_doc, _members, _member_map = self._resolve_context(project_id, student_id)
        agent = ProgressTrackingAgent(database)
        return agent.update_milestone_status(
            project_doc=project_doc,
            user_doc=user_doc,
            milestone_id=milestone_id,
            new_status=new_status,
            new_deadline=new_deadline,
            override=override,
            override_reason=override_reason,
            source=source,
            turn_id=turn_id,
            reference_date=reference_date,
        )

    def list_blockers(self, project_id: str, student_id: str, include_resolved: bool = False) -> list[dict[str, Any]]:
        database, _user_doc, project_doc, _members, _member_map = self._resolve_context(project_id, student_id)
        col_name = getattr(Config, "MONGODB_COLLECTION_PROJECT_BLOCKERS", "project_blockers")
        pid = _canonical_project_str(project_doc)
        query: dict[str, Any] = {"project_id": pid}
        if not include_resolved:
            query["status"] = {"$ne": "resolved"}
        return serialize_docs(list(database[col_name].find(query).sort("created_at", -1)))

    def report_blocker(
        self,
        project_id: str,
        student_id: str,
        *,
        title: str,
        description: str = "",
        severity: str = "medium",
        affected_task_id: Optional[str] = None,
        affected_milestone_id: Optional[str] = None,
        mitigation_steps: Optional[list[str]] = None,
        source: str = "progress_tracking_api",
        turn_id: Optional[str] = None,
    ) -> dict[str, Any]:
        database, user_doc, project_doc, _members, _member_map = self._resolve_context(project_id, student_id)
        agent = ProgressTrackingAgent(database)
        return agent.report_blocker(
            project_doc=project_doc,
            user_doc=user_doc,
            title=title,
            description=description,
            severity=severity,
            affected_task_id=affected_task_id,
            affected_milestone_id=affected_milestone_id,
            mitigation_steps=mitigation_steps,
            source=source,
            turn_id=turn_id,
        )

    def resolve_blocker(
        self,
        project_id: str,
        student_id: str,
        blocker_id: str,
        resolution_notes: str = "",
        turn_id: Optional[str] = None,
    ) -> dict[str, Any]:
        database, user_doc, project_doc, _members, _member_map = self._resolve_context(project_id, student_id)
        agent = ProgressTrackingAgent(database)
        return agent.resolve_blocker(
            project_doc=project_doc,
            user_doc=user_doc,
            blocker_id=blocker_id,
            resolution_notes=resolution_notes,
            turn_id=turn_id,
        )

    def propose_timeline_adjustment(
        self,
        project_id: str,
        student_id: str,
        *,
        reason: str = "Schedule recovery & blocker mitigation",
        requested_extension_days: Optional[int] = None,
        reference_date: Optional[date] = None,
        turn_id: Optional[str] = None,
    ) -> dict[str, Any]:
        database, user_doc, project_doc, _members, _member_map = self._resolve_context(project_id, student_id)
        agent = ProgressTrackingAgent(database)
        return agent.propose_timeline_adjustment(
            project_doc=project_doc,
            user_doc=user_doc,
            reason=reason,
            requested_extension_days=requested_extension_days,
            reference_date=reference_date,
            turn_id=turn_id,
        )

    def approve_timeline_adjustment(
        self,
        project_id: str,
        student_id: str,
        adjustment_id: str,
        *,
        authorize_final_deadline_extension: bool = False,
        turn_id: Optional[str] = None,
    ) -> dict[str, Any]:
        database, user_doc, project_doc, _members, _member_map = self._resolve_context(project_id, student_id)
        agent = ProgressTrackingAgent(database)
        return agent.approve_timeline_adjustment(
            project_doc=project_doc,
            user_doc=user_doc,
            adjustment_id=adjustment_id,
            authorize_final_deadline_extension=authorize_final_deadline_extension,
            actor_role=user_doc.get("role", "student"),
            turn_id=turn_id,
        )

    def reject_timeline_adjustment(
        self,
        project_id: str,
        student_id: str,
        adjustment_id: str,
        reason: str = "Rejected by student",
    ) -> dict[str, Any]:
        database, user_doc, project_doc, _members, _member_map = self._resolve_context(project_id, student_id)
        agent = ProgressTrackingAgent(database)
        return agent.reject_timeline_adjustment(
            project_doc=project_doc,
            user_doc=user_doc,
            adjustment_id=adjustment_id,
            reason=reason,
        )

    def get_progress_history(self, project_id: str, student_id: str, limit: int = 30) -> list[dict[str, Any]]:
        database, _user_doc, project_doc, _members, _member_map = self._resolve_context(project_id, student_id)
        agent = ProgressTrackingAgent(database)
        return agent.get_progress_history(project_doc, limit=limit)

    def generate_progress_report(
        self,
        project_id: str,
        student_id: str,
        *,
        report_type: str = "weekly",
        week_number: Optional[int] = None,
        accomplishments: Optional[list[str]] = None,
        challenges: Optional[list[str]] = None,
        next_week_goals: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        database, user_doc, project_doc, members, member_map = self._resolve_context(project_id, student_id)
        agent = ProgressTrackingAgent(database)
        snapshot = agent.evaluate_project_progress(project_doc, user_doc=user_doc)

        weekly_doc = None
        try:
            weekly_doc = generate_weekly_report(
                database, project_doc, user_doc, members, member_map, week_number=week_number
            )
        except Exception as exc:
            logger.debug("Weekly milestone report skipped or partial: %s", exc)

        completed_titles = [t["title"] for t in snapshot["tasks"] if t["status"] == "Completed"]
        pending_items = [t["title"] for t in snapshot["tasks"] if t["status"] in ("Pending", "In Progress")]
        overdue_items = [t["title"] for t in snapshot["delays"]["overdue_tasks"]]
        blocker_items = [f"{b['title']} ({b['severity']})" for b in snapshot["blockers"]]
        upcoming_deadlines = [
            {"title": t["title"], "due_date": t["due_date"], "priority": t["priority"]}
            for t in snapshot["tasks"]
            if t["status"] != "Completed" and t.get("due_date")
        ][:5]
        next_steps = [
            f"{rec['title']} — {rec['rationale']}"
            for rec in agent.recommend_next_tasks(project_doc, limit=4)
        ]

        achievements = list(accomplishments or []) or completed_titles[:6]
        if not achievements:
            achievements = ["Project setup and planning initialized."]

        recommendations: list[str] = []
        if snapshot["delays"]["overdue_tasks"]:
            recommendations.append(
                f"Prioritize resolving {len(snapshot['delays']['overdue_tasks'])} overdue task(s) or request a timeline adjustment."
            )
        if snapshot["blockers"]:
            recommendations.append(
                f"Address {len(snapshot['blockers'])} active blocker(s) before starting dependent tasks."
            )
        if not recommendations:
            recommendations.append("Maintain current execution pace and complete scheduled milestone deliverables.")

        report_id = f"prep_{uuid.uuid4().hex[:12]}"
        now_iso = utc_now().isoformat()
        pid = _canonical_project_str(project_doc)
        uid = str(user_doc.get("student_id") or user_doc.get("id") or "")

        report_doc = {
            "report_id": report_id,
            "project_id": pid,
            "student_id": uid,
            "report_type": report_type,
            "overall_completion_pct": snapshot["overall_completion_pct"],
            "project_health": snapshot["health"]["status"],
            "health_factors": snapshot["health"]["factors"],
            "achievements": achievements,
            "pending_work": pending_items[:10],
            "delayed_tasks": overdue_items,
            "identified_blockers": blocker_items,
            "technical_challenges": list(challenges or []),
            "mentor_recommendations": recommendations,
            "upcoming_deadlines": upcoming_deadlines,
            "recommended_next_steps": list(next_week_goals or []) or next_steps,
            "planned_vs_actual": snapshot["planned_vs_actual"],
            "task_stats": snapshot["task_stats"],
            "milestone_stats": snapshot["milestone_stats"],
            "weekly_report_id": (weekly_doc or {}).get("id"),
            "created_at": now_iso,
        }
        pr_col = getattr(Config, "MONGODB_COLLECTION_PROGRESS_REPORTS", "progress_reports")
        database[pr_col].insert_one(report_doc)
        return serialize_doc(report_doc)

    def simulate_delay(
        self,
        project_id: str,
        student_id: str,
        *,
        task_id: str,
        delay_days: int,
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        database, _user_doc, project_doc, _members, _member_map = self._resolve_context(project_id, student_id)
        agent = ProgressTrackingAgent(database)
        return agent.simulate_delay(
            project_doc=project_doc,
            task_id=task_id,
            delay_days=delay_days,
            reference_date=reference_date,
        )

    def update_task_dependencies(
        self,
        project_id: str,
        student_id: str,
        task_id: str,
        dependencies: list[str],
    ) -> dict[str, Any]:
        database, user_doc, project_doc, _members, _member_map = self._resolve_context(project_id, student_id)
        agent = ProgressTrackingAgent(database)
        return agent.update_task_dependencies(
            project_doc=project_doc,
            user_doc=user_doc,
            task_id=task_id,
            dependencies=dependencies,
        )

    def get_activity_feed(self, project_id: str, student_id: str, limit: int = 30) -> list[dict[str, Any]]:
        database, user_doc, project_doc, _members, _member_map = self._resolve_context(project_id, student_id)
        agent = ProgressTrackingAgent(database)
        uid = str(user_doc.get("student_id") or user_doc.get("id") or "")
        return agent.get_activity_feed(project_doc, uid, limit=limit)

    def generate_ai_insights(self, project_id: str, student_id: str) -> dict[str, Any]:
        database, user_doc, project_doc, _members, _member_map = self._resolve_context(project_id, student_id)
        agent = ProgressTrackingAgent(database)
        return agent.generate_ai_insights(project_doc=project_doc, user_doc=user_doc)
