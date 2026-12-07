"""
Task Repository for MongoDB Atlas persistence.
Manages student tasks and kanban board states in academic_mentor.tasks.
"""

import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
try:
    from services.mongodb_service import get_mongo_db
    from config import Config
except ImportError:
    from backend.services.mongodb_service import get_mongo_db
    from backend.config import Config

logger = logging.getLogger("Aetheris.TaskRepository")

class TaskRepository:
    """Handles CRUD operations for student tasks in MongoDB Atlas."""

    @staticmethod
    def _collection():
        db = get_mongo_db()
        return db[Config.MONGODB_COLLECTION_TASKS]

    @classmethod
    def get_tasks_by_project(cls, project_id: str, student_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieve all tasks for a project (optionally scoped to student_id)."""
        try:
            col = cls._collection()
            query: Dict[str, Any] = {"project_id": project_id}
            if student_id is not None:
                query["student_id"] = str(student_id)
            cursor = col.find(query, {"_id": 0}).sort("created_at", 1)
            return list(cursor)
        except Exception as e:
            logger.error(f"Error fetching tasks for project {project_id}: {e}")
            return []

    @classmethod
    def get_task_by_id(cls, task_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a single task by ID."""
        try:
            col = cls._collection()
            return col.find_one({"id": task_id}, {"_id": 0})
        except Exception as e:
            logger.error(f"Error finding task {task_id}: {e}")
            return None

    @classmethod
    def get_tasks_by_student(cls, student_id: str) -> List[Dict[str, Any]]:
        """Retrieve all tasks assigned to a student."""
        try:
            col = cls._collection()
            cursor = col.find({"student_id": student_id}, {"_id": 0}).sort("created_at", 1)
            return list(cursor)
        except Exception as e:
            logger.error(f"Error fetching tasks for student {student_id}: {e}")
            return []

    @classmethod
    def create_task(cls, task_data: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new task in MongoDB Atlas."""
        try:
            col = cls._collection()
            now = datetime.utcnow().isoformat()
            task_id = task_data.get("id") or f"TASK-{int(datetime.utcnow().timestamp() * 1000) % 10000}"
            
            payload = {
                "id": task_id,
                "project_id": task_data.get("project_id", ""),
                "student_id": task_data.get("student_id", ""),
                "title": task_data.get("title", "Untitled Task"),
                "description": task_data.get("description", ""),
                "status": task_data.get("status", "todo"),
                "priority": task_data.get("priority", "P1"),
                "assignee": task_data.get("assignee") or {"name": "Student Researcher"},
                "milestone": task_data.get("milestone", "Milestone 1"),
                "dueDate": task_data.get("dueDate", "End of Sprint"),
                "subtasks": task_data.get("subtasks", []),
                "tags": task_data.get("tags", []),
                "commitHash": task_data.get("commitHash", ""),
                "created_at": now,
                "updated_at": now
            }
            
            col.update_one({"id": task_id}, {"$set": payload}, upsert=True)
            logger.info(f"Task {task_id} ('{payload['title']}') created in Atlas.")
            return payload
        except Exception as e:
            logger.error(f"Error creating task: {e}")
            raise

    @classmethod
    def update_task(cls, task_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Update fields of an existing task."""
        try:
            col = cls._collection()
            updates["updated_at"] = datetime.utcnow().isoformat()
            col.update_one({"id": task_id}, {"$set": updates})
            return col.find_one({"id": task_id}, {"_id": 0})
        except Exception as e:
            logger.error(f"Error updating task {task_id}: {e}")
            return None

    @classmethod
    def delete_task(cls, task_id: str) -> bool:
        """Delete a task by ID."""
        try:
            col = cls._collection()
            result = col.delete_one({"id": task_id})
            return result.deleted_count > 0
        except Exception as e:
            logger.error(f"Error deleting task {task_id}: {e}")
            return False
