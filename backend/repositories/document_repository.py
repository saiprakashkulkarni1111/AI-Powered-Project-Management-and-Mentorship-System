"""
Document Repository for MongoDB Atlas persistence.
Manages research deliverables, project reports, and annotations in academic_mentor.documents.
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

logger = logging.getLogger("Aetheris.DocumentRepository")

class DocumentRepository:
    """Handles CRUD operations for student deliverables in MongoDB Atlas."""

    @staticmethod
    def _collection():
        db = get_mongo_db()
        return db[Config.MONGODB_COLLECTION_DOCUMENTS]

    @classmethod
    def get_documents_by_project(cls, project_id: str, student_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieve all documents belonging to a project (optionally scoped to student_id)."""
        try:
            col = cls._collection()
            query: Dict[str, Any] = {"project_id": project_id}
            if student_id is not None:
                query["student_id"] = str(student_id)
            cursor = col.find(query, {"_id": 0}).sort("created_at", -1)
            return list(cursor)
        except Exception as e:
            logger.error(f"Error fetching documents for project {project_id}: {e}")
            return []

    @classmethod
    def get_documents_by_student(cls, student_id: str) -> List[Dict[str, Any]]:
        """Retrieve all documents belonging to a student."""
        try:
            col = cls._collection()
            cursor = col.find({"student_id": student_id}, {"_id": 0}).sort("created_at", -1)
            return list(cursor)
        except Exception as e:
            logger.error(f"Error fetching documents for student {student_id}: {e}")
            return []

    @classmethod
    def get_document_by_id(cls, doc_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a single document by its unique ID."""
        try:
            col = cls._collection()
            return col.find_one({"id": doc_id}, {"_id": 0})
        except Exception as e:
            logger.error(f"Error finding document {doc_id}: {e}")
            return None

    @classmethod
    def create_document(cls, doc_data: Dict[str, Any]) -> Dict[str, Any]:
        """Insert a new deliverable into MongoDB Atlas."""
        try:
            col = cls._collection()
            now = datetime.utcnow().isoformat()
            doc_id = doc_data.get("id") or f"doc_{int(datetime.utcnow().timestamp() * 1000)}"
            
            payload = {
                "id": doc_id,
                "project_id": doc_data.get("project_id", ""),
                "student_id": doc_data.get("student_id", ""),
                "name": doc_data.get("name", "Untitled Deliverable"),
                "category": doc_data.get("category", "Research Deliverable"),
                "size": doc_data.get("size", "1.2 MB"),
                "version": doc_data.get("version", "v1.0"),
                "author": doc_data.get("author", "Student"),
                "status": doc_data.get("status", "Pending Review"),
                "summary": doc_data.get("summary", ""),
                "contentPreview": doc_data.get("contentPreview", ""),
                "annotations": doc_data.get("annotations", []),
                "created_at": now,
                "updatedAt": now
            }
            
            col.update_one({"id": doc_id}, {"$set": payload}, upsert=True)
            logger.info(f"Document {doc_id} ('{payload['name']}') saved to Atlas.")
            return payload
        except Exception as e:
            logger.error(f"Error creating document: {e}")
            raise

    @classmethod
    def delete_document(cls, doc_id: str) -> bool:
        """Delete a document by ID."""
        try:
            col = cls._collection()
            result = col.delete_one({"id": doc_id})
            return result.deleted_count > 0
        except Exception as e:
            logger.error(f"Error deleting document {doc_id}: {e}")
            return False

    @classmethod
    def add_annotation(cls, doc_id: str, annotation: Dict[str, Any]) -> bool:
        """Append an annotation / comment to a document."""
        try:
            col = cls._collection()
            ann_id = annotation.get("id") or f"ann_{int(datetime.utcnow().timestamp() * 1000)}"
            annotation["id"] = ann_id
            annotation["timestamp"] = annotation.get("timestamp") or datetime.utcnow().isoformat()
            annotation["resolved"] = False

            result = col.update_one(
                {"id": doc_id},
                {
                    "$push": {"annotations": annotation},
                    "$set": {"updatedAt": datetime.utcnow().isoformat()}
                }
            )
            return result.modified_count > 0
        except Exception as e:
            logger.error(f"Error adding annotation to {doc_id}: {e}")
            return False

    @classmethod
    def resolve_annotation(cls, doc_id: str, annotation_id: str) -> bool:
        """Mark an annotation as resolved."""
        try:
            col = cls._collection()
            result = col.update_one(
                {"id": doc_id, "annotations.id": annotation_id},
                {
                    "$set": {
                        "annotations.$.resolved": True,
                        "updatedAt": datetime.utcnow().isoformat()
                    }
                }
            )
            return result.modified_count > 0
        except Exception as e:
            logger.error(f"Error resolving annotation {annotation_id} in {doc_id}: {e}")
            return False
