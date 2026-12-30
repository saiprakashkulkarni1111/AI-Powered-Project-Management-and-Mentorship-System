"""
Milestone Repository for MongoDB Atlas Persistence.
Manages manually created milestones and calculates task-driven completion percentages:
  Task weightings:
    - completed: 100%
    - in_review: 75%
    - in_progress: subtask completion % (or 50% if no subtasks)
    - backlog: subtask completion % (or 0% if no subtasks)
  Milestone completion_percentage = average progress of associated tasks
  (or 100% if manually marked 'completed' with 0 tasks; 0% otherwise).
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any

from config import Config
from services.mongodb_service import get_mongo_db, serialize_mongo_doc

logger = logging.getLogger("Aetheris.MilestoneRepository")


def compute_task_progress(task: Dict[str, Any]) -> int:
    status = str(task.get("status") or "backlog").strip().lower()
    if status == "completed":
        return 100
    if status == "in_review":
        return 75

    subtasks = task.get("subtasks") or []
    if subtasks:
        done_count = sum(1 for st in subtasks if st.get("done"))
        pct = round((done_count / len(subtasks)) * 100)
        if status in ("in_progress", "in progress"):
            return max(25, pct)
        return pct

    return 50 if status in ("in_progress", "in progress") else 0


def _normalize_milestone_status_for_ui(status: str) -> str:
    clean = str(status or "upcoming").strip().lower()
    if clean in ("completed", "done"):
        return "completed"
    if clean in ("in_progress", "in progress"):
        return "in_progress"
    if clean == "delayed":
        return "delayed"
    if clean in ("not started", "not_started", "upcoming", "pending"):
        return "upcoming"
    return clean or "upcoming"


class MilestoneRepository:
    @staticmethod
    def _collection(db=None):
        database = db if db is not None else get_mongo_db()
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable for milestones collection.")
        return database[Config.MONGODB_COLLECTION_MILESTONES]

    @classmethod
    def get_milestones_by_project(
        cls, project_id: str, student_id: Optional[str] = None, db=None
    ) -> List[Dict[str, Any]]:
        database = db if db is not None else get_mongo_db()
        col = cls._collection(database)
        query: Dict[str, Any] = {"project_id": str(project_id)}
        if student_id:
            query["student_id"] = str(student_id)

        milestones = [serialize_mongo_doc(d) for d in col.find(query).sort("created_at", 1)]
        tasks_col = database[Config.MONGODB_COLLECTION_TASKS]
        task_query: Dict[str, Any] = {"project_id": str(project_id)}
        if student_id:
            task_query["student_id"] = str(student_id)
        project_tasks = [serialize_mongo_doc(t) for t in tasks_col.find(task_query)]

        for m in milestones:
            m_id = str(m.get("id") or m.get("_id") or "")
            m_oid_str = str(m.get("_id") or "")
            m_title = m.get("title")
            associated = [
                t for t in project_tasks
                if (t.get("milestone_id") and str(t.get("milestone_id")) in (m_id, m_oid_str))
                or (t.get("milestone") and t.get("milestone") == m_title)
            ]
            m["associated_tasks"] = associated
            m["task_count"] = len(associated)
            m["status"] = _normalize_milestone_status_for_ui(m.get("status", "upcoming"))
            if not m.get("target_date") and m.get("deadline"):
                m["target_date"] = m["deadline"]
            if not m.get("dueDate") and m.get("deadline"):
                m["dueDate"] = m["deadline"]
            if associated:
                m["progress"] = round(
                    sum(compute_task_progress(t) for t in associated) / len(associated)
                )
            elif m.get("status") == "completed":
                m["progress"] = 100
            else:
                m["progress"] = int(m.get("progress") or 0)
            m["completion_percentage"] = m["progress"]

        return milestones

    @classmethod
    def get_milestone_by_id(cls, milestone_id: str, db=None) -> Optional[Dict[str, Any]]:
        col = cls._collection(db)
        doc = col.find_one({"id": str(milestone_id)})
        return serialize_mongo_doc(doc)

    @classmethod
    def create_milestone(cls, data: Dict[str, Any], db=None) -> Dict[str, Any]:
        col = cls._collection(db)
        now = datetime.now(timezone.utc).isoformat()
        m_id = str(data.get("id") or f"ms_{uuid.uuid4().hex[:8]}")
        status = str(data.get("status") or "upcoming")
        payload = {
            "id": m_id,
            "project_id": str(data.get("project_id") or ""),
            "student_id": str(data.get("student_id") or ""),
            "title": str(data.get("title") or "Untitled Milestone").strip(),
            "description": str(data.get("description") or "").strip(),
            "deliverables": data.get("deliverables") if isinstance(data.get("deliverables"), list) else str(data.get("deliverables") or data.get("description") or "").strip(),
            "start_date": str(data.get("start_date") or ""),
            "target_date": str(data.get("target_date") or data.get("deadline") or data.get("dueDate") or ""),
            "deadline": str(data.get("deadline") or data.get("target_date") or data.get("dueDate") or ""),
            "dueDate": str(data.get("target_date") or data.get("deadline") or data.get("dueDate") or ""),
            "priority": str(data.get("priority") or "Medium"),
            "status": status,
            "source": str(data.get("source") or "manual"),  # manual | ai_generated
            "progress": 100 if status.lower() == "completed" else int(data.get("progress") or 0),
            "completion_percentage": 100 if status.lower() == "completed" else int(data.get("progress") or 0),
            "created_at": now,
            "updated_at": now,
        }
        col.insert_one(payload)
        return serialize_mongo_doc(payload)

    @classmethod
    def update_milestone(
        cls, milestone_id: str, student_id: str, updates: Dict[str, Any], db=None
    ) -> Optional[Dict[str, Any]]:
        database = db if db is not None else get_mongo_db()
        col = cls._collection(database)
        existing = col.find_one({"id": str(milestone_id), "student_id": str(student_id)})
        if not existing:
            return None

        allowed = {
            "title", "description", "deliverables", "start_date",
            "target_date", "dueDate", "status", "progress", "completion_percentage"
        }
        clean = {k: v for k, v in updates.items() if k in allowed}
        if "target_date" in clean and "dueDate" not in clean:
            clean["dueDate"] = clean["target_date"]
        if clean.get("status") == "completed":
            clean["progress"] = 100
            clean["completion_percentage"] = 100

        clean["updated_at"] = datetime.now(timezone.utc).isoformat()
        col.update_one({"id": str(milestone_id), "student_id": str(student_id)}, {"$set": clean})

        # Recalculate associated tasks & overall project progress
        cls.recalculate_project_milestones(existing["project_id"], student_id, db=database)
        refreshed = cls.get_milestones_by_project(existing["project_id"], student_id, db=database)
        return next((m for m in refreshed if m["id"] == str(milestone_id)), cls.get_milestone_by_id(milestone_id, db=database))

    @classmethod
    def delete_milestone(cls, milestone_id: str, student_id: str, db=None) -> bool:
        database = db if db is not None else get_mongo_db()
        col = cls._collection(database)
        existing = col.find_one({"id": str(milestone_id), "student_id": str(student_id)})
        if not existing:
            return False
        res = col.delete_one({"id": str(milestone_id), "student_id": str(student_id)})
        if res.deleted_count > 0:
            cls.recalculate_project_milestones(existing["project_id"], student_id, db=database)
            return True
        return False

    @classmethod
    def recalculate_project_milestones(cls, project_id: str, student_id: str, db=None) -> int:
        """
        Recalculates each milestone's progress from linked Kanban tasks and updates
        project overall progress percentage in projects collection.
        """
        database = db if db is not None else get_mongo_db()
        if database is None or not project_id:
            return 0

        col = cls._collection(database)
        milestones = cls.get_milestones_by_project(project_id, student_id, db=database)
        now_iso = datetime.now(timezone.utc).isoformat()

        for m in milestones:
            associated = m.get("associated_tasks") or []
            if associated:
                pct = m["progress"]
                new_status = m.get("status", "upcoming")
                if pct == 100:
                    new_status = "completed"
                elif pct > 0 and new_status == "upcoming":
                    new_status = "in_progress"
                col.update_one(
                    {"id": m["id"]},
                    {
                        "$set": {
                            "progress": pct,
                            "completion_percentage": pct,
                            "status": new_status,
                            "updated_at": now_iso,
                        }
                    },
                )

        # Compute distinct milestone average progress (weighted subtask/in-progress credit)
        milestone_avg_progress = 0
        if milestones:
            milestone_avg_progress = round(
                sum(m.get("progress", 0) for m in milestones) / len(milestones)
            )

        # Canonical project progress matches ProgressTrackingAgent & MilestoneService:
        # completed_tasks / total_tasks when tasks exist; else completed_milestones / total_milestones.
        tasks = list(
            database[Config.MONGODB_COLLECTION_TASKS].find(
                {"project_id": str(project_id), "student_id": str(student_id)}
            )
        )
        if tasks:
            completed_tasks = sum(
                1 for t in tasks if str(t.get("status") or "").strip().lower() in ("completed", "done")
            )
            overall = round((completed_tasks / len(tasks)) * 100)
        elif milestones:
            completed_ms = sum(
                1 for m in milestones if str(m.get("status") or "").strip().lower() in ("completed", "done")
            )
            overall = round((completed_ms / len(milestones)) * 100)
        else:
            overall = 0

        database[Config.MONGODB_COLLECTION_PROJECTS].update_one(
            {"project_id": str(project_id), "student_id": str(student_id)},
            {
                "$set": {
                    "progress": overall,
                    "milestone_avg_progress": milestone_avg_progress,
                    "updated_at": now_iso,
                }
            },
        )
        return overall
