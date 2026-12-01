"""
Scope Repository.
Handles all MongoDB CRUD operations, version tracking, and query filters
for the scope_reports collection in MongoDB Atlas.
"""

import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

from config import Config
from services.mongodb_service import get_mongo_db, serialize_mongo_doc

logger = logging.getLogger(__name__)


class ScopeRepository:
    def __init__(self, db=None):
        self._db = db

    @property
    def db(self):
        if self._db is not None:
            return self._db
        return get_mongo_db()

    @property
    def collection(self):
        database = self.db
        if database is None:
            raise ConnectionError(
                f"MongoDB Atlas connection unavailable for scope reports collection."
            )
        col_name = getattr(Config, "MONGODB_COLLECTION_SCOPE", "scope_reports")
        return database[col_name]

    def insert_report(self, report_doc: Dict[str, Any]) -> str:
        """
        Inserts a new academic scope report document into MongoDB Atlas.
        Returns the unique scope_report_id.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        if "created_at" not in report_doc:
            report_doc["created_at"] = now_iso
        report_doc["updated_at"] = now_iso

        self.collection.insert_one(report_doc)
        logger.info(
            f"Inserted scope report: {report_doc.get('scope_report_id')} "
            f"(v{report_doc.get('scope_version', 1)} for project {report_doc.get('project_id')})"
        )
        return report_doc["scope_report_id"]

    def get_report_by_id(self, scope_report_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a specific scope report by unique scope_report_id."""
        doc = self.collection.find_one({"scope_report_id": scope_report_id})
        return serialize_mongo_doc(doc)

    def get_latest_by_project(
        self, project_id: str, student_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Retrieves the most recent scope report for a project, optionally filtered by student_id.
        """
        query: Dict[str, Any] = {"project_id": str(project_id)}
        if student_id:
            query["student_id"] = str(student_id)

        doc = self.collection.find_one(query, sort=[("created_at", -1)])
        return serialize_mongo_doc(doc)

    def get_history_by_project(
        self, project_id: str, student_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Returns all historical scope report versions for a project in reverse chronological order.
        """
        query: Dict[str, Any] = {"project_id": str(project_id)}
        if student_id:
            query["student_id"] = str(student_id)

        cursor = self.collection.find(query, sort=[("created_at", -1)])
        return [serialize_mongo_doc(doc) for doc in cursor if doc]

    def get_next_scope_version(self, project_id: str) -> int:
        """
        Calculates the next version integer for this project's scope reports.
        """
        latest = self.get_latest_by_project(project_id)
        if not latest:
            return 1
        return latest.get("scope_version", 1) + 1

    def mark_reports_stale(
        self, project_id: str, student_id: Optional[str] = None
    ) -> int:
        """
        Marks existing downstream scope reports as 'stale' when upstream feasibility changes.
        """
        query: Dict[str, Any] = {"project_id": str(project_id), "scope_status": "completed"}
        if student_id:
            query["student_id"] = str(student_id)

        res = self.collection.update_many(
            query,
            {"$set": {"scope_status": "stale", "updated_at": datetime.now(timezone.utc).isoformat()}}
        )
        return res.modified_count
