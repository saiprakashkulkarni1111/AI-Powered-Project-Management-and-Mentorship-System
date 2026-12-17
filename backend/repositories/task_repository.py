"""
Task Repository for MongoDB Atlas Persistence.
Manages Kanban tasks, checklist progress, persistent task activity logs,
and triggers automatic milestone completion recalculation.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any

from config import Config
from services.mongodb_service import get_mongo_db, serialize_mongo_doc
from repositories.milestone_repository import MilestoneRepository

logger = logging.getLogger("Aetheris.TaskRepository")

VALID_KANBAN_STATUSES = {"backlog", "in_progress", "in_review", "completed", "blocked"}


def _normalize_status(status: str) -> str:
    clean = (status or "backlog").strip().lower()
    if clean in ("todo", "pending", "not started", "not_started"):
        return "backlog"
    if clean in ("in progress", "in_progress", "ongoing"):
        return "in_progress"
    if clean == "delayed":
        return "in_progress"
    if clean == "blocked":
        return "blocked"
    if clean in ("completed", "done"):
        return "completed"
    if clean in VALID_KANBAN_STATUSES:
        return clean
    return "backlog"


def _compute_checklist_percentage(subtasks: List[Dict[str, Any]]) -> int:
    if not subtasks:
        return 0
    done = sum(1 for st in subtasks if st.get("done"))
    return round((done / len(subtasks)) * 100)


class TaskRepository:
    """Handles persistent Kanban tasks and task activity logs in MongoDB Atlas."""

    @staticmethod
    def _collection(db=None):
        database = db if db is not None else get_mongo_db()
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable for tasks collection.")
        return database[Config.MONGODB_COLLECTION_TASKS]

    @staticmethod
    def _activity_collection(db=None):
        database = db if db is not None else get_mongo_db()
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable for task_activity_logs collection.")
        return database[Config.MONGODB_COLLECTION_TASK_ACTIVITY]

    @classmethod
    def log_activity(
        cls,
        task_id: str,
        project_id: str,
        student_id: str,
        action: str,
        details: str,
        task_title: str = "",
        db=None,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        doc = {
            "log_id": f"tlog_{uuid.uuid4().hex[:10]}",
            "task_id": str(task_id),
            "task_title": task_title,
            "project_id": str(project_id),
            "student_id": str(student_id),
            "action": action,
            "details": details,
            "timestamp": now,
        }
        try:
            cls._activity_collection(db).insert_one(doc)
        except Exception as exc:
            logger.warning(f"Failed to record task activity log: {exc}")
        return serialize_mongo_doc(doc)

    @classmethod
    def get_activity_by_project(
        cls, project_id: str, student_id: str, limit: int = 30, db=None
    ) -> List[Dict[str, Any]]:
        col = cls._activity_collection(db)
        cursor = (
            col.find({"project_id": str(project_id), "student_id": str(student_id)})
            .sort("timestamp", -1)
            .limit(limit)
        )
        return [serialize_mongo_doc(d) for d in cursor]

    @classmethod
    def get_activity_by_task(cls, task_id: str, student_id: str, db=None) -> List[Dict[str, Any]]:
        col = cls._activity_collection(db)
        cursor = (
            col.find({"task_id": str(task_id), "student_id": str(student_id)})
            .sort("timestamp", -1)
            .limit(30)
        )
        return [serialize_mongo_doc(d) for d in cursor]

    @classmethod
    def _enrich_for_kanban(cls, item: Dict[str, Any], milestone_titles: Dict[str, str]) -> Dict[str, Any]:
        raw_status = str(item.get("status") or "backlog").strip()
        item["is_delayed"] = raw_status.lower() == "delayed"
        item["milestone_status"] = raw_status
        item["status"] = _normalize_status(raw_status)
        item["checklist_percentage"] = _compute_checklist_percentage(item.get("subtasks") or [])
        if not item.get("dueDate") and item.get("due_date"):
            item["dueDate"] = str(item["due_date"])[:10]
        if not item.get("due_date") and item.get("dueDate"):
            item["due_date"] = str(item["dueDate"])[:10]
        mid = str(item.get("milestone_id") or "")
        if (not item.get("milestone") or item.get("milestone") == "Unassigned") and mid and mid in milestone_titles:
            item["milestone"] = milestone_titles[mid]
        if not item.get("assignee") and item.get("assigned_member"):
            item["assignee"] = item["assigned_member"]
        if item.get("dependencies") is None:
            item["dependencies"] = []
        if "completion_evidence" not in item:
            item["completion_evidence"] = None
        if item.get("milestone_id") is not None:
            item["milestone_id"] = str(item["milestone_id"])
        if item.get("assigned_to") is not None:
            item["assigned_to"] = str(item["assigned_to"])
        return item

    @classmethod
    def get_tasks_by_project(
        cls, project_id: str, student_id: Optional[str] = None, db=None
    ) -> List[Dict[str, Any]]:
        database = db if db is not None else get_mongo_db()
        col = cls._collection(database)
        query: Dict[str, Any] = {"project_id": str(project_id)}
        if student_id:
            query["student_id"] = str(student_id)
        ms_titles: Dict[str, str] = {}
        try:
            for m in database[Config.MONGODB_COLLECTION_MILESTONES].find({"project_id": str(project_id)}):
                t = m.get("title") or ""
                if m.get("id"):
                    ms_titles[str(m["id"])] = t
                if m.get("_id"):
                    ms_titles[str(m["_id"])] = t
        except Exception:
            pass
        cursor = col.find(query).sort("created_at", -1)
        return [cls._enrich_for_kanban(serialize_mongo_doc(d), ms_titles) for d in cursor]

    @classmethod
    def get_tasks_by_student(cls, student_id: str, db=None) -> List[Dict[str, Any]]:
        database = db if db is not None else get_mongo_db()
        col = cls._collection(database)
        cursor = col.find({"student_id": str(student_id)}).sort("created_at", -1)
        return [cls._enrich_for_kanban(serialize_mongo_doc(d), {}) for d in cursor]

    @classmethod
    def get_task_by_id(cls, task_id: str, db=None) -> Optional[Dict[str, Any]]:
        col = cls._collection(db)
        doc = col.find_one({"$or": [{"id": str(task_id)}, {"task_id": str(task_id)}]})
        if not doc:
            return None
        item = serialize_mongo_doc(doc)
        item["checklist_percentage"] = _compute_checklist_percentage(item.get("subtasks") or [])
        return item

    @classmethod
    def create_task(cls, task_data: Dict[str, Any], db=None) -> Dict[str, Any]:
        database = db if db is not None else get_mongo_db()
        col = cls._collection(database)
        now = datetime.now(timezone.utc).isoformat()
        task_id = str(task_data.get("task_id") or task_data.get("id") or f"TASK-{uuid.uuid4().hex[:6].upper()}")
        subtasks = task_data.get("subtasks") or []
        status = _normalize_status(task_data.get("status") or "backlog")
        project_id = str(task_data.get("project_id") or "")
        student_id = str(task_data.get("student_id") or "")

        due_str = str(task_data.get("dueDate") or task_data.get("due_date") or "")[:10]
        milestone_name = str(task_data.get("milestone") or "Unassigned")
        milestone_id = task_data.get("milestone_id")
        if not milestone_id and milestone_name and milestone_name != "Unassigned":
            try:
                m_doc = database[Config.MONGODB_COLLECTION_MILESTONES].find_one(
                    {"project_id": project_id, "title": milestone_name}
                )
                if m_doc:
                    milestone_id = str(m_doc.get("id") or m_doc.get("_id"))
            except Exception:
                pass
        elif milestone_id and (not milestone_name or milestone_name == "Unassigned"):
            try:
                m_doc = database[Config.MONGODB_COLLECTION_MILESTONES].find_one(
                    {"project_id": project_id, "id": str(milestone_id)}
                )
                if m_doc:
                    milestone_name = m_doc.get("title") or milestone_name
            except Exception:
                pass

        week_num = task_data.get("week_number")
        if week_num is None and due_str:
            try:
                for wk in database[Config.MONGODB_COLLECTION_WEEKLY_PLANS].find({"project_id": project_id}).sort("week_number", 1):
                    if str(wk.get("start_date") or "")[:10] <= due_str <= str(wk.get("end_date") or "")[:10]:
                        week_num = wk.get("week_number")
                        break
            except Exception:
                pass

        from services.progress_intelligence import (
            sanitize_completion_evidence,
            validate_task_dependencies,
        )

        clean_deps = validate_task_dependencies(
            database, project_id, task_id, task_data.get("dependencies")
        )
        clean_evidence = sanitize_completion_evidence(task_data.get("completion_evidence"))

        payload = {
            "id": task_id,
            "task_id": task_id,
            "project_id": project_id,
            "student_id": student_id,
            "title": str(task_data.get("title") or "Untitled Task").strip(),
            "description": str(task_data.get("description") or "").strip(),
            "status": status,
            "priority": str(task_data.get("priority") or "P1"),
            "assignee": task_data.get("assignee") or {"name": "Student Researcher"},
            "assigned_to": str(task_data.get("assigned_to") or student_id),
            "milestone": milestone_name,
            "milestone_id": str(milestone_id) if milestone_id else None,
            "week_number": week_num,
            "start_date": str(task_data.get("start_date") or now[:10]),
            "dueDate": due_str,
            "due_date": due_str,
            "completed_at": now if status == "completed" else None,
            "dependencies": clean_deps,
            "completion_evidence": clean_evidence,
            "subtasks": subtasks,
            "checklist_percentage": _compute_checklist_percentage(subtasks),
            "tags": task_data.get("tags") or [],
            "commitHash": str(task_data.get("commitHash") or ""),
            "created_at": now,
            "updated_at": now,
        }

        col.update_one({"id": task_id}, {"$set": payload}, upsert=True)
        cls.log_activity(
            task_id=task_id,
            project_id=project_id,
            student_id=student_id,
            action="TASK_CREATED",
            details=f"Created task in '{status}' ({payload['priority']}, milestone: {payload['milestone']})",
            task_title=payload["title"],
            db=database,
        )
        MilestoneRepository.recalculate_project_milestones(project_id, student_id, db=database)
        logger.info(f"Task '{task_id}' created in MongoDB Atlas.")
        return serialize_mongo_doc(payload)

    @classmethod
    def update_task(
        cls, task_id: str, updates: Dict[str, Any], student_id: Optional[str] = None, db=None
    ) -> Optional[Dict[str, Any]]:
        database = db if db is not None else get_mongo_db()
        col = cls._collection(database)
        query: Dict[str, Any] = {"$or": [{"id": str(task_id)}, {"task_id": str(task_id)}]}
        if student_id:
            query["student_id"] = str(student_id)

        existing = col.find_one(query)
        if not existing:
            return None

        allowed = {
            "title", "description", "status", "priority", "milestone",
            "milestone_id", "dueDate", "due_date", "start_date", "week_number",
            "assigned_to", "subtasks", "tags", "assignee", "commitHash",
            "dependencies", "completion_evidence",
        }
        clean = {k: v for k, v in updates.items() if k in allowed}
        if "dependencies" in clean:
            from services.progress_intelligence import validate_task_dependencies

            clean["dependencies"] = validate_task_dependencies(
                database,
                str(existing.get("project_id") or ""),
                str(existing.get("id") or task_id),
                clean["dependencies"],
            )
        if "completion_evidence" in clean:
            from services.progress_intelligence import sanitize_completion_evidence

            clean["completion_evidence"] = sanitize_completion_evidence(clean["completion_evidence"])
        if "status" in clean:
            clean["status"] = _normalize_status(clean["status"])
            clean["completed_at"] = datetime.now(timezone.utc).isoformat() if clean["status"] == "completed" else None
        if "dueDate" in clean and "due_date" not in clean:
            clean["due_date"] = str(clean["dueDate"] or "")[:10]
        elif "due_date" in clean and "dueDate" not in clean:
            clean["dueDate"] = str(clean["due_date"] or "")[:10]
        if "subtasks" in clean:
            clean["checklist_percentage"] = _compute_checklist_percentage(clean["subtasks"] or [])

        clean["updated_at"] = datetime.now(timezone.utc).isoformat()
        col.update_one(query, {"$set": clean})

        updated_doc = col.find_one(query)
        result = cls._enrich_for_kanban(serialize_mongo_doc(updated_doc), {})

        # Record descriptive activity log
        changes = []
        if "status" in clean and clean["status"] != existing.get("status"):
            changes.append(f"Moved from {existing.get('status')} to {clean['status']}")
        if "priority" in clean and clean["priority"] != existing.get("priority"):
            changes.append(f"Priority changed to {clean['priority']}")
        if "subtasks" in clean:
            done_c = sum(1 for s in (clean["subtasks"] or []) if s.get("done"))
            tot_c = len(clean["subtasks"] or [])
            changes.append(f"Checklist updated ({done_c}/{tot_c})")
        if "title" in clean or "description" in clean or "milestone" in clean:
            changes.append("Task details updated")

        cls.log_activity(
            task_id=task_id,
            project_id=existing.get("project_id", ""),
            student_id=existing.get("student_id", ""),
            action="TASK_UPDATED",
            details="; ".join(changes) if changes else "Task modified",
            task_title=result.get("title", ""),
            db=database,
        )
        MilestoneRepository.recalculate_project_milestones(
            existing.get("project_id", ""), existing.get("student_id", ""), db=database
        )
        if "status" in clean and clean["status"] != existing.get("status"):
            try:
                from agents.progress_tracking_agent import ProgressTrackingAgent
                from repositories.project_repository import ProjectRepository

                proj = ProjectRepository(db=database).get_project_by_id(str(existing.get("project_id") or ""))
                if proj:
                    ProgressTrackingAgent(database).evaluate_project_progress(
                        proj,
                        persist_snapshot=True,
                        snapshot_source="kanban_status_update",
                    )
            except Exception as snap_exc:
                logger.debug("Optional Kanban snapshot skipped: %s", snap_exc)
        return result

    @classmethod
    def delete_task(cls, task_id: str, student_id: Optional[str] = None, db=None) -> bool:
        database = db if db is not None else get_mongo_db()
        col = cls._collection(database)
        query: Dict[str, Any] = {"$or": [{"id": str(task_id)}, {"task_id": str(task_id)}]}
        if student_id:
            query["student_id"] = str(student_id)
        existing = col.find_one(query)
        if not existing:
            return False

        result = col.delete_one(query)
        if result.deleted_count > 0:
            cls.log_activity(
                task_id=task_id,
                project_id=existing.get("project_id", ""),
                student_id=existing.get("student_id", ""),
                action="TASK_DELETED",
                details=f"Deleted task '{existing.get('title', task_id)}'",
                task_title=existing.get("title", ""),
                db=database,
            )
            MilestoneRepository.recalculate_project_milestones(
                existing.get("project_id", ""), existing.get("student_id", ""), db=database
            )
            return True
        return False
