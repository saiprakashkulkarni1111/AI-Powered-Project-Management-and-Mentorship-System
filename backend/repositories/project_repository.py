"""
MongoDB Atlas Project Repository.
Manages student projects, proposal configurations, and lifecycle metadata in MongoDB Atlas.
Guarantees student isolation and enables multi-project management.
"""

import logging
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone
from config import Config
from services.mongodb_service import get_mongo_db, serialize_mongo_doc

logger = logging.getLogger(__name__)


class ProjectRepository:
    def __init__(self, db=None):
        self._db = db

    @property
    def collection(self):
        db = self._db if self._db is not None else get_mongo_db()
        if db is None:
            raise ConnectionError("MongoDB Atlas database unavailable for project repository.")
        return db[Config.MONGODB_COLLECTION_PROJECTS]

    def get_projects_by_student(self, student_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Retrieves all projects belonging to the authenticated student in reverse chronological order."""
        str_uid = str(student_id).strip()
        cursor = self.collection.find(
            {"student_id": str_uid},
            sort=[("updated_at", -1)]
        ).limit(limit)
        return [serialize_mongo_doc(doc) for doc in cursor]

    def get_project_by_id(self, project_id: str, student_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Retrieves a project by its canonical project_id (or ObjectId / legacy id).
        If student_id is provided, enforces student isolation (cannot access others' projects).
        Database exceptions propagate so callers do not confuse DB errors with 404 Not Found.
        """
        pid = str(project_id).strip()
        id_or = [{"project_id": pid}, {"id": pid}, {"code": pid}]
        try:
            from bson import ObjectId
            if ObjectId.is_valid(pid):
                id_or.append({"_id": ObjectId(pid)})
        except Exception:
            pass

        query: Dict[str, Any] = {"$or": id_or}
        if student_id:
            str_uid = str(student_id).strip()
            query = {
                "$and": [
                    {"$or": id_or},
                    {"$or": [{"student_id": str_uid}, {"owner_id": str_uid}]},
                ]
            }

        doc = self.collection.find_one(query)
        return serialize_mongo_doc(doc)

    def upsert_project(self, project_data: Dict[str, Any], student_id: str) -> Dict[str, Any]:
        """
        Creates or updates a student project document in MongoDB Atlas.
        Preserves original fields while updating timestamp and avoiding null project_id duplicates.
        """
        str_uid = str(student_id).strip()
        project_id = str(project_data.get("project_id") or project_data.get("id") or f"proj_{int(datetime.now(timezone.utc).timestamp()*1000)}").strip()
        now_iso = datetime.now(timezone.utc).isoformat()

        existing = self.collection.find_one({"project_id": project_id})

        # Base fields (preserve existing values when partial update omits them)
        ex = existing or {}
        doc_update = {
            "project_id": project_id,
            "student_id": str_uid,
            "project_title": project_data.get("project_title") or project_data.get("title") or ex.get("project_title") or ex.get("title") or "Academic Capstone Project",
            "title": project_data.get("project_title") or project_data.get("title") or ex.get("title") or ex.get("project_title") or "Academic Capstone Project",
            "problem_statement": project_data.get("problem_statement") if "problem_statement" in project_data else (project_data.get("description") if "description" in project_data else ex.get("problem_statement") or ex.get("description") or ""),
            "domain": project_data.get("domain") or ex.get("domain") or "Computer Science / AI",
            "academic_level": project_data.get("academic_level") or ex.get("academic_level") or "Undergraduate",
            "student_skills": project_data.get("student_skills") if "student_skills" in project_data else (ex.get("student_skills") or []),
            "team_size": project_data.get("team_size") or ex.get("team_size") or 1,
            "duration_weeks": project_data.get("duration_weeks") or ex.get("duration_weeks") or 12,
            "available_hours_per_week": project_data.get("available_hours_per_week") or ex.get("available_hours_per_week") or 15,
            "budget": project_data.get("budget") or ex.get("budget") or "Not decided",
            "preferred_technologies": project_data.get("preferred_technologies") if "preferred_technologies" in project_data else (ex.get("preferred_technologies") or []),
            "available_resources": project_data.get("available_resources") if "available_resources" in project_data else (ex.get("available_resources") or []),
            "constraints": project_data.get("constraints") if "constraints" in project_data else (ex.get("constraints") or []),
            "updated_at": now_iso
        }

        # Preserve & update optional Technology Stack / Milestone Agent / Faculty Assignment fields cleanly
        for opt_field in (
            "selected_technologies",
            "technology_stack",
            "objectives",
            "expected_outcome",
            "start_date",
            "deadline",
            "total_weeks",
            "team_profiles",
            "progress",
        ):
            if opt_field in project_data:
                doc_update[opt_field] = project_data[opt_field]
            elif opt_field in ex:
                doc_update[opt_field] = ex[opt_field]

        for advisor_field in ("mentor_id", "faculty_id"):
            if advisor_field in project_data:
                raw_val = project_data[advisor_field]
                doc_update[advisor_field] = (
                    str(raw_val).strip()
                    if raw_val is not None and str(raw_val).strip()
                    else None
                )
            elif advisor_field in ex:
                doc_update[advisor_field] = ex[advisor_field]

        # Keep latest feasibility fields if already evaluated
        if "latest_report_id" in project_data:
            doc_update["latest_report_id"] = project_data["latest_report_id"]
        if "latest_verdict" in project_data:
            doc_update["latest_verdict"] = project_data["latest_verdict"]
        if "latest_score" in project_data:
            doc_update["latest_score"] = project_data["latest_score"]
        if "latest_version" in project_data:
            doc_update["latest_version"] = project_data["latest_version"]

        if not existing:
            doc_update["created_at"] = now_iso
            self.collection.insert_one(doc_update)
            logger.info(f"Created new project '{project_id}' for student '{str_uid}' in Atlas.")
        else:
            # Enforce that existing project belongs to student
            if str(existing.get("student_id")) != str_uid:
                raise PermissionError("Unauthorized: Cannot modify a project belonging to another student.")
            self.collection.update_one(
                {"project_id": project_id},
                {"$set": doc_update}
            )
            logger.info(f"Updated project '{project_id}' for student '{str_uid}' in Atlas.")

        return self.get_project_by_id(project_id, student_id=str_uid)

    def update_project_fields(
        self,
        project_id: str,
        fields: Dict[str, Any],
        student_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Safely update a subset of fields on an owned project record."""
        query: Dict[str, Any] = {"$or": [{"project_id": str(project_id)}, {"id": str(project_id)}]}
        if student_id is not None:
            query["student_id"] = str(student_id)
        existing = self.collection.find_one(query)
        if not existing:
            return None
        updates = dict(fields or {})
        updates.setdefault("updated_at", datetime.now(timezone.utc).isoformat())
        self.collection.update_one({"_id": existing["_id"]}, {"$set": updates})
        return self.get_project_by_id(str(project_id), student_id=student_id)

    def update_feasibility_metadata(
        self,
        project_id: str,
        student_id: str,
        report_id: str,
        score: Optional[float],
        verdict: str,
        report_version: int = 1
    ):
        """Updates project with latest successful feasibility analysis results."""
        now_iso = datetime.now(timezone.utc).isoformat()
        try:
            self.collection.update_one(
                {"project_id": str(project_id), "student_id": str(student_id)},
                {
                    "$set": {
                        "latest_report_id": report_id,
                        "latest_score": score,
                        "latest_verdict": verdict,
                        "latest_version": report_version,
                        "updated_at": now_iso
                    }
                }
            )
        except Exception as exc:
            logger.warning(f"Could not update project feasibility metadata: {exc}")

    def delete_project(self, project_id: str, student_id: str) -> bool:
        """Deletes a project owned by the authenticated student."""
        try:
            res = self.collection.delete_one({"project_id": str(project_id), "student_id": str(student_id)})
            return res.deleted_count > 0
        except Exception as exc:
            logger.error(f"Failed to delete project '{project_id}': {exc}")
            return False
