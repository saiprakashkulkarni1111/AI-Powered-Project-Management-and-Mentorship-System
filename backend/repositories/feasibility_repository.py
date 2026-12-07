"""
Feasibility Repository.
Handles all MongoDB CRUD operations, duplicate detection, and query filters
for the feasibility_reports collection.
"""

import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

from config import Config, sanitize_sensitive_text
from services.mongodb_service import get_mongo_db, serialize_mongo_doc, init_mongo_indexes

logger = logging.getLogger(__name__)


def compute_input_hash(
    project_id: str,
    problem_statement: str,
    student_skills: List[str],
    duration: Optional[int],
    student_id: Optional[str] = None,
    clarification_answers: Optional[Dict[str, str]] = None,
    previous_report_id: Optional[str] = None,
) -> str:
    """
    Computes a deterministic hash of core project inputs to detect rapid duplicates.
    Includes student identity, clarification answers, and predecessor report ID
    so changes in revisions always produce a new distinct hash.
    """
    clean_statement = " ".join(problem_statement.strip().lower().split())
    sorted_skills = ",".join(sorted(s.strip().lower() for s in student_skills))
    answers_str = ""
    if clarification_answers:
        sorted_answers = sorted((k.strip().lower(), v.strip().lower()) for k, v in clarification_answers.items())
        answers_str = json.dumps(sorted_answers)
    raw_key = (
        f"{student_id or ''}::{project_id}::{clean_statement}::{sorted_skills}::"
        f"{duration}::{answers_str}::{previous_report_id or ''}"
    )
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


class FeasibilityRepository:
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
                "MongoDB connection is not available. Please verify database connectivity and configuration."
            )
        return database[Config.MONGODB_COLLECTION_FEASIBILITY]

    def insert_report(self, report_doc: Dict[str, Any]) -> str:
        """
        Inserts a new feasibility report document.
        Returns the unique report_id.
        """
        # Ensure input hash is computed if not present
        if "input_hash" not in report_doc:
            orig = report_doc.get("original_input", {})
            report_doc["input_hash"] = compute_input_hash(
                report_doc.get("project_id", ""),
                orig.get("problem_statement", ""),
                orig.get("student_skills", []),
                report_doc.get("project_duration"),
                student_id=report_doc.get("student_id"),
                clarification_answers=orig.get("clarification_answers"),
                previous_report_id=report_doc.get("previous_report_id"),
            )

        # Ensure timestamps
        now_iso = datetime.now(timezone.utc).isoformat()
        if "created_at" not in report_doc:
            report_doc["created_at"] = now_iso
        report_doc["updated_at"] = now_iso

        self.collection.insert_one(report_doc)
        logger.info(
            f"Inserted feasibility report: {report_doc.get('report_id')} "
            f"(v{report_doc.get('report_version', 1)} for project {report_doc.get('project_id')})"
        )
        return report_doc["report_id"]

    def get_report_by_id(self, report_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a specific report by unique report_id."""
        doc = self.collection.find_one({"report_id": report_id})
        return serialize_mongo_doc(doc)

    def get_latest_by_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves the most recent feasibility report for a given project."""
        doc = self.collection.find_one(
            {"project_id": project_id},
            sort=[("created_at", -1)]
        )
        return serialize_mongo_doc(doc)

    def get_history_by_project(self, project_id: str, limit: int = 15) -> List[Dict[str, Any]]:
        """Retrieves a historical list of past feasibility reports for a given project in chronological order."""
        cursor = self.collection.find(
            {"project_id": project_id},
            sort=[("created_at", -1)]
        ).limit(limit)
        return [serialize_mongo_doc(doc) for doc in cursor]

    def get_next_report_version(self, project_id: str) -> int:
        """Determines the next sequential report_version for a project."""
        latest = self.collection.find_one(
            {"project_id": project_id},
            sort=[("report_version", -1), ("created_at", -1)]
        )
        if latest and "report_version" in latest and isinstance(latest["report_version"], int):
            return latest["report_version"] + 1
        count = self.collection.count_documents({"project_id": project_id})
        return count + 1

    def get_latest_by_student(self, student_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves the most recent feasibility report for a student across all their projects."""
        doc = self.collection.find_one(
            {"student_id": str(student_id)},
            sort=[("created_at", -1)]
        )
        return serialize_mongo_doc(doc)

    def get_reports_by_student(self, student_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Retrieves all feasibility reports belonging to a student across projects in chronological order."""
        cursor = self.collection.find(
            {"student_id": str(student_id)},
            sort=[("created_at", -1)]
        ).limit(limit)
        return [serialize_mongo_doc(doc) for doc in cursor]

    def find_recent_duplicate(
        self,
        project_id: str,
        input_hash: str,
        max_age_seconds: int = 60,
        student_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Checks if an identical analysis was submitted within the last max_age_seconds.
        Scopes duplicate check to project and student identity.
        """
        query: Dict[str, Any] = {
            "project_id": project_id,
            "input_hash": input_hash
        }
        if student_id:
            query["student_id"] = str(student_id)

        doc = self.collection.find_one(
            query,
            sort=[("created_at", -1)]
        )
        if not doc:
            return None

        # Check timestamp
        try:
            created_str = doc.get("created_at", "")
            created_time = datetime.fromisoformat(created_str.replace("Z", "+00:00"))
            now = datetime.now(timezone.utc)
            if (now - created_time).total_seconds() <= max_age_seconds:
                return serialize_mongo_doc(doc)
        except Exception:
            pass

        return None
