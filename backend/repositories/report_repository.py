"""
Generated Reports Repository for MongoDB Atlas Persistence.
Stores Academic Synopsis, Project Methodology, and Progress Reports in 'generated_reports'.
Preserves full version history and strict student isolation.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

from config import Config
from services.mongodb_service import get_mongo_db, serialize_mongo_doc

logger = logging.getLogger("Aetheris.ReportRepository")


class ReportRepository:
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
            raise ConnectionError("MongoDB Atlas unavailable for generated_reports collection.")
        return database[Config.MONGODB_COLLECTION_GENERATED_REPORTS]

    def get_next_version(self, project_id: str, report_type: str) -> int:
        latest = self.collection.find_one(
            {"project_id": str(project_id), "report_type": str(report_type)},
            sort=[("version", -1), ("created_at", -1)],
        )
        if latest and isinstance(latest.get("version"), int):
            return latest["version"] + 1
        return 1

    def insert_report(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        if not doc.get("report_id"):
            doc["report_id"] = f"rep_{doc.get('report_type', 'doc')[:4]}_{uuid.uuid4().hex[:10]}"
        doc.setdefault("created_at", now)
        doc["updated_at"] = now
        self.collection.insert_one(doc)
        return serialize_mongo_doc(doc)

    def get_report_by_id(self, report_id: str) -> Optional[Dict[str, Any]]:
        doc = self.collection.find_one({"report_id": str(report_id)})
        return serialize_mongo_doc(doc)

    def get_reports_by_project(
        self, project_id: str, student_id: Optional[str] = None, report_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        query: Dict[str, Any] = {"project_id": str(project_id)}
        if student_id:
            query["student_id"] = str(student_id)
        if report_type:
            query["report_type"] = str(report_type)
        cursor = self.collection.find(query).sort("created_at", -1)
        return [serialize_mongo_doc(d) for d in cursor]

    def get_latest_by_project_and_type(
        self, project_id: str, report_type: str, student_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        query: Dict[str, Any] = {"project_id": str(project_id), "report_type": str(report_type)}
        if student_id:
            query["student_id"] = str(student_id)
        doc = self.collection.find_one(query, sort=[("created_at", -1)])
        return serialize_mongo_doc(doc)
