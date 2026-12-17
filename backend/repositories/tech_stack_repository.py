"""MongoDB Repository for Technology Stack Recommendation Reports (`tech_stack_reports`)."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional
import uuid

from config import Config
from services.mongodb_service import get_mongo_db, serialize_mongo_doc

logger = logging.getLogger("Aetheris.TechStackRepository")


class TechStackRepository:
    def __init__(self, db: Any = None):
        self._db = db

    @property
    def db(self):
        return self._db if self._db is not None else get_mongo_db()

    @property
    def collection(self):
        database = self.db
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable for tech_stack_reports collection.")
        return database[Config.MONGODB_COLLECTION_TECH_STACK]

    def save_report(
        self,
        *,
        project_id: str,
        student_id: str,
        report: Dict[str, Any],
        model_used: str,
        usage: Optional[Dict[str, Any]] = None,
        preferences: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        col = self.collection
        existing_count = col.count_documents({"project_id": str(project_id), "student_id": str(student_id)})
        now_iso = datetime.now(timezone.utc).isoformat()
        doc = {
            "report_id": f"ts_{uuid.uuid4().hex[:12]}",
            "project_id": str(project_id),
            "student_id": str(student_id),
            "version": int(existing_count) + 1,
            "architecture_overview": report.get("architecture_overview") or "",
            "categories": report.get("categories") or [],
            "recommended_core_stack": report.get("recommended_core_stack") or [],
            "skill_gaps_and_learning": report.get("skill_gaps_and_learning") or [],
            "resource_and_budget_fit": report.get("resource_and_budget_fit") or "",
            "preferences": preferences or {},
            "model_used": model_used,
            "token_usage": usage or {},
            "created_at": now_iso,
        }
        col.insert_one(doc)
        return serialize_mongo_doc(doc)

    def get_latest_by_project(
        self, project_id: str, student_id: str
    ) -> Optional[Dict[str, Any]]:
        doc = self.collection.find_one(
            {"project_id": str(project_id), "student_id": str(student_id)},
            sort=[("created_at", -1)],
        )
        return serialize_mongo_doc(doc)

    def list_by_project(
        self, project_id: str, student_id: str, limit: int = 10
    ) -> List[Dict[str, Any]]:
        cursor = (
            self.collection.find({"project_id": str(project_id), "student_id": str(student_id)})
            .sort("created_at", -1)
            .limit(limit)
        )
        return [serialize_mongo_doc(d) for d in cursor]
