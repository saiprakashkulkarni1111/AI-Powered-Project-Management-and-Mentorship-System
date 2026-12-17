"""
Document Repository for MongoDB Atlas & GridFS Persistence.
Manages manually uploaded project deliverables (stored as binaries in GridFS)
and automatically generated agent/blueprint reports with strict student ownership.
"""

import logging
import os
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any, Tuple

from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from config import Config
from services.mongodb_service import get_mongo_db, get_gridfs, serialize_mongo_doc

logger = logging.getLogger("Aetheris.DocumentRepository")

_INVALID_DOC_IDS = {"", "none", "null", "undefined", "nan"}


class DocumentConflictError(Exception):
    """Raised when a document save hits an unresolvable unique identifier conflict."""


def _format_bytes(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.1f} MB"
    return f"{max(1, round(num_bytes / 1024))} KB"


class DocumentRepository:
    """Handles persistent document metadata & GridFS binary storage in MongoDB Atlas."""

    @staticmethod
    def _collection(db=None):
        database = db if db is not None else get_mongo_db()
        if database is None:
            raise ConnectionError("MongoDB Atlas connection unavailable for documents collection.")
        return database[Config.MONGODB_COLLECTION_DOCUMENTS]

    @classmethod
    def get_documents_by_project(
        cls, project_id: str, student_id: Optional[str] = None, db=None
    ) -> List[Dict[str, Any]]:
        """Retrieve all stored documents belonging to a project with student isolation."""
        col = cls._collection(db)
        query: Dict[str, Any] = {"project_id": str(project_id)}
        if student_id:
            query["student_id"] = str(student_id)
        cursor = col.find(query).sort("created_at", -1)
        return [serialize_mongo_doc(d) for d in cursor]

    @classmethod
    def get_documents_by_student(cls, student_id: str, db=None) -> List[Dict[str, Any]]:
        """Retrieve all stored documents belonging to a student."""
        col = cls._collection(db)
        cursor = col.find({"student_id": str(student_id)}).sort("created_at", -1)
        return [serialize_mongo_doc(d) for d in cursor]

    @staticmethod
    def _normalize_doc_id(raw_value: Any) -> Optional[str]:
        if raw_value is None:
            return None
        text = str(raw_value).strip()
        if not text or text.lower() in _INVALID_DOC_IDS:
            return None
        return text

    @classmethod
    def resolve_document_ids(cls, doc_data: Dict[str, Any]) -> Tuple[str, str, bool]:
        """
        Resolve canonical non-null (`id`, `document_id`) pair for the `documents` collection.
        Returns `(id_val, document_id_val, explicit_id_supplied)`.
        """
        raw_id = cls._normalize_doc_id(doc_data.get("id"))
        raw_doc_id = cls._normalize_doc_id(doc_data.get("document_id"))
        if raw_id and raw_doc_id:
            return raw_id, raw_doc_id, True
        if raw_id:
            return raw_id, raw_id, True
        if raw_doc_id:
            return raw_doc_id, raw_doc_id, True
        generated = f"doc_{uuid.uuid4().hex[:12]}"
        return generated, generated, False

    @classmethod
    def get_document_by_id(cls, doc_id: str, db=None) -> Optional[Dict[str, Any]]:
        """Retrieve a single document metadata record by unique `id` or `document_id`."""
        col = cls._collection(db)
        norm_id = str(doc_id)
        doc = col.find_one({"$or": [{"id": norm_id}, {"document_id": norm_id}]})
        return serialize_mongo_doc(doc)

    @classmethod
    def create_document(cls, doc_data: Dict[str, Any], db=None) -> Dict[str, Any]:
        """Insert or update metadata for a document record in MongoDB Atlas with non-null `document_id`."""
        col = cls._collection(db)
        now = datetime.now(timezone.utc).isoformat()
        doc_id, document_id, explicit_id = cls.resolve_document_ids(doc_data)

        payload = {
            "id": doc_id,
            "document_id": document_id,
            "project_id": str(doc_data.get("project_id") or ""),
            "student_id": str(doc_data.get("student_id") or ""),
            "name": str(doc_data.get("name") or doc_data.get("title") or "Untitled Deliverable"),
            "title": str(doc_data.get("title") or doc_data.get("name") or "Untitled Deliverable"),
            "category": str(doc_data.get("category") or "Reference Document"),
            "document_source": str(doc_data.get("document_source") or "uploaded"),  # uploaded | generated
            "document_type": doc_data.get("document_type"),
            "capability": doc_data.get("capability"),
            "documentation_doc_id": doc_data.get("documentation_doc_id"),
            "report_type": doc_data.get("report_type"),
            "source_report_id": doc_data.get("source_report_id"),
            "size": str(doc_data.get("size") or "1 KB"),
            "file_size_bytes": int(doc_data.get("file_size_bytes") or 0),
            "mime_type": str(doc_data.get("mime_type") or "application/octet-stream"),
            "gridfs_file_id": doc_data.get("gridfs_file_id"),
            "version": str(doc_data.get("version") or "v1.0"),
            "author": str(doc_data.get("author") or "Student"),
            "status": str(doc_data.get("status") or "Saved"),
            "summary": str(doc_data.get("summary") or ""),
            "contentPreview": str(doc_data.get("contentPreview") or ""),
            "annotations": doc_data.get("annotations") or [],
            "created_at": doc_data.get("created_at") or now,
            "updatedAt": now,
            "updated_at": now,
        }

        existing = col.find_one({"$or": [{"id": doc_id}, {"document_id": document_id}]})
        if existing:
            if (
                existing.get("student_id")
                and payload.get("student_id")
                and str(existing["student_id"]) != str(payload["student_id"])
            ):
                raise PermissionError("Access denied: document identifier belongs to another student.")
            if not doc_data.get("created_at") and existing.get("created_at"):
                payload["created_at"] = existing["created_at"]
            payload["id"] = cls._normalize_doc_id(existing.get("id")) or doc_id
            payload["document_id"] = cls._normalize_doc_id(existing.get("document_id")) or document_id
            try:
                col.update_one({"_id": existing["_id"]}, {"$set": payload})
            except DuplicateKeyError:
                logger.warning("DuplicateKeyError updating existing document '%s'.", payload["id"])
                raise DocumentConflictError(
                    "Unable to save document due to a duplicate identifier conflict. Please try again."
                )
            logger.info(f"Document '{payload['id']}' ('{payload['name']}') updated in Atlas.")
            return serialize_mongo_doc(payload)

        max_attempts = 4 if not explicit_id else 2
        for attempt in range(max_attempts):
            try:
                col.insert_one(dict(payload))
                logger.info(f"Document '{payload['id']}' ('{payload['name']}') saved to Atlas.")
                return serialize_mongo_doc(payload)
            except DuplicateKeyError:
                race_existing = col.find_one(
                    {"$or": [{"id": payload["id"]}, {"document_id": payload["document_id"]}]}
                )
                if race_existing:
                    if (
                        race_existing.get("student_id")
                        and payload.get("student_id")
                        and str(race_existing["student_id"]) != str(payload["student_id"])
                    ):
                        raise PermissionError(
                            "Access denied: document identifier belongs to another student."
                        )
                    if explicit_id:
                        if not doc_data.get("created_at") and race_existing.get("created_at"):
                            payload["created_at"] = race_existing["created_at"]
                        payload["id"] = cls._normalize_doc_id(race_existing.get("id")) or payload["id"]
                        payload["document_id"] = (
                            cls._normalize_doc_id(race_existing.get("document_id"))
                            or payload["document_id"]
                        )
                        try:
                            col.update_one({"_id": race_existing["_id"]}, {"$set": payload})
                        except DuplicateKeyError:
                            raise DocumentConflictError(
                                "Unable to save document due to a duplicate identifier conflict. Please try again."
                            )
                        return serialize_mongo_doc(payload)
                if not explicit_id and attempt < max_attempts - 1:
                    fresh_id = f"doc_{uuid.uuid4().hex[:12]}"
                    payload["id"] = fresh_id
                    payload["document_id"] = fresh_id
                    continue
                logger.warning("DuplicateKeyError inserting document '%s'.", payload["id"])
                raise DocumentConflictError(
                    "Unable to save document due to a duplicate identifier conflict. Please try again."
                )

        raise DocumentConflictError(
            "Unable to save document due to a duplicate identifier conflict. Please try again."
        )

    @classmethod
    def store_uploaded_file(
        cls,
        file_bytes: bytes,
        filename: str,
        mime_type: str,
        project_id: str,
        student_id: str,
        title: Optional[str] = None,
        category: str = "Reference Document",
        summary: str = "",
        author: str = "Student",
        version: str = "v1.0",
        db=None,
    ) -> Dict[str, Any]:
        """Stores file bytes into MongoDB GridFS and saves metadata into documents collection."""
        database = db if db is not None else get_mongo_db()
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable for GridFS upload.")

        fs = get_gridfs(database)
        doc_id = f"doc_{uuid.uuid4().hex[:10]}"
        safe_name = os.path.basename(filename).strip() or f"document_{doc_id}.bin"
        ext = os.path.splitext(safe_name)[1].lower()

        gridfs_id = fs.put(
            file_bytes,
            filename=safe_name,
            content_type=mime_type or "application/octet-stream",
            metadata={
                "doc_id": doc_id,
                "project_id": str(project_id),
                "student_id": str(student_id),
            },
        )

        # Safe local preview ONLY for plain text formats (never sends private uploads to Gemini)
        preview_text = ""
        if ext in {".txt", ".md", ".tex", ".csv"}:
            try:
                preview_text = file_bytes[:4000].decode("utf-8", errors="replace")
            except Exception:
                preview_text = f"Text file: {safe_name}"
        else:
            preview_text = (
                f"Stored file: {safe_name}\n"
                f"Type: {mime_type or ext}\n"
                f"Size: {_format_bytes(len(file_bytes))}\n"
                f"Storage: MongoDB GridFS (ID: {str(gridfs_id)})\n"
                f"Click 'Download' to retrieve the original file."
            )

        return cls.create_document(
            {
                "id": doc_id,
                "document_id": doc_id,
                "project_id": str(project_id),
                "student_id": str(student_id),
                "name": safe_name,
                "title": title or safe_name,
                "category": category or "Reference Document",
                "document_source": "uploaded",
                "size": _format_bytes(len(file_bytes)),
                "file_size_bytes": len(file_bytes),
                "mime_type": mime_type or "application/octet-stream",
                "gridfs_file_id": str(gridfs_id),
                "version": version,
                "author": author,
                "status": "Uploaded",
                "summary": summary or f"Uploaded {category} for project {project_id}.",
                "contentPreview": preview_text,
            },
            db=database,
        )

    @classmethod
    def get_uploaded_file_bytes(cls, doc_id: str, db=None) -> Optional[Tuple[bytes, str, str]]:
        """Reads stored binary bytes from MongoDB GridFS for download."""
        database = db if db is not None else get_mongo_db()
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable.")
        doc = cls.get_document_by_id(doc_id, db=database)
        if not doc or not doc.get("gridfs_file_id"):
            return None

        fs = get_gridfs(database)
        try:
            oid = ObjectId(doc["gridfs_file_id"])
        except Exception:
            oid = doc["gridfs_file_id"]

        if not fs.exists(oid):
            return None
        grid_out = fs.get(oid)
        return (
            grid_out.read(),
            doc.get("name") or "download.bin",
            doc.get("mime_type") or "application/octet-stream",
        )

    @classmethod
    def delete_document(cls, doc_id: str, student_id: Optional[str] = None, db=None) -> bool:
        """Deletes document metadata and associated GridFS binary blob with ownership check."""
        database = db if db is not None else get_mongo_db()
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable.")
        col = cls._collection(database)

        query: Dict[str, Any] = {"$or": [{"id": str(doc_id)}, {"document_id": str(doc_id)}]}
        if student_id:
            query["student_id"] = str(student_id)

        doc = col.find_one(query)
        if not doc:
            return False

        # Clean up GridFS blob if present
        if doc.get("gridfs_file_id"):
            try:
                fs = get_gridfs(database)
                oid = ObjectId(doc["gridfs_file_id"])
                if fs.exists(oid):
                    fs.delete(oid)
            except Exception as fs_err:
                logger.warning(f"GridFS delete warning for {doc_id}: {fs_err}")

        result = col.delete_one(query)
        return result.deleted_count > 0

    @classmethod
    def add_annotation(cls, doc_id: str, annotation: Dict[str, Any], db=None) -> bool:
        """Append an annotation / comment to a document."""
        col = cls._collection(db)
        ann_id = annotation.get("id") or f"ann_{int(datetime.now(timezone.utc).timestamp() * 1000)}"
        annotation["id"] = ann_id
        annotation["timestamp"] = annotation.get("timestamp") or datetime.now(timezone.utc).isoformat()
        annotation["resolved"] = False

        now_iso = datetime.now(timezone.utc).isoformat()
        result = col.update_one(
            {"$or": [{"id": str(doc_id)}, {"document_id": str(doc_id)}]},
            {
                "$push": {"annotations": annotation},
                "$set": {"updatedAt": now_iso, "updated_at": now_iso},
            },
        )
        return result.modified_count > 0

    @classmethod
    def resolve_annotation(cls, doc_id: str, annotation_id: str, db=None) -> bool:
        """Mark an annotation as resolved."""
        col = cls._collection(db)
        now_iso = datetime.now(timezone.utc).isoformat()
        result = col.update_one(
            {
                "$or": [{"id": str(doc_id)}, {"document_id": str(doc_id)}],
                "annotations.id": annotation_id,
            },
            {
                "$set": {
                    "annotations.$.resolved": True,
                    "updatedAt": now_iso,
                    "updated_at": now_iso,
                }
            },
        )
        return result.modified_count > 0
