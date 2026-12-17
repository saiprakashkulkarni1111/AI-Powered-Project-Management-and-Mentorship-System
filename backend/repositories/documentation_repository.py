"""
Repository for the AETHERIS Documentation Generation Agent.

Manages MongoDB persistence across:
1. documentation_reports: Versioned Synopsis, Methodology, and Progress Reports.
2. documentation_token_usage: Documentation-specific analytics records (capability breakdown)
   paired with shared `ai_token_usage` tracking without double-counting.
"""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional
import uuid

from pymongo.errors import DuplicateKeyError

from config import Config
from repositories.document_repository import DocumentConflictError
from services.mongodb_service import get_mongo_db, serialize_mongo_doc

logger = logging.getLogger("Aetheris.DocumentationRepository")


class DocumentationRepository:
    def __init__(self, db=None):
        self._db = db

    @property
    def db(self):
        return self._db if self._db is not None else get_mongo_db()

    @property
    def docs_collection(self):
        database = self.db
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable for documentation_reports collection.")
        return database[Config.MONGODB_COLLECTION_DOCUMENTATION_REPORTS]

    @property
    def token_collection(self):
        database = self.db
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable for documentation_token_usage collection.")
        return database[Config.MONGODB_COLLECTION_DOCUMENTATION_TOKEN_USAGE]

    # ==========================================================================
    # Documentation Reports Persistence & Versioning
    # ==========================================================================

    def get_next_version(self, project_id: str, capability: str) -> int:
        latest = self.docs_collection.find_one(
            {"project_id": str(project_id), "capability": str(capability)},
            sort=[("version", -1), ("created_at", -1)],
        )
        if latest and isinstance(latest.get("version"), int):
            return latest["version"] + 1
        return 1

    def insert_document(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        payload = dict(doc)
        explicit_doc_id = bool(str(payload.get("doc_id") or "").strip())
        if not explicit_doc_id:
            cap = str(payload.get("capability") or "doc")
            payload["doc_id"] = f"docgen_{cap[:4]}_{uuid.uuid4().hex[:12]}"
        payload.setdefault("created_at", now)
        payload["updated_at"] = now
        for attempt in range(3):
            try:
                self.docs_collection.insert_one(dict(payload))
                return serialize_mongo_doc(payload)
            except DuplicateKeyError:
                if not explicit_doc_id and attempt < 2:
                    cap = str(payload.get("capability") or "doc")
                    payload["doc_id"] = f"docgen_{cap[:4]}_{uuid.uuid4().hex[:12]}"
                    continue
                logger.warning("DuplicateKeyError inserting documentation report '%s'.", payload.get("doc_id"))
                raise DocumentConflictError(
                    "Unable to save generated report due to a duplicate identifier conflict. Please try again."
                )
        raise DocumentConflictError(
            "Unable to save generated report due to a duplicate identifier conflict. Please try again."
        )

    def get_document_by_id(self, doc_id: str) -> Optional[Dict[str, Any]]:
        doc = self.docs_collection.find_one({"doc_id": str(doc_id)})
        return serialize_mongo_doc(doc)

    def get_documents_by_project(
        self,
        project_id: str,
        student_id: Optional[str] = None,
        capability: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query: Dict[str, Any] = {"project_id": str(project_id)}
        if student_id:
            query["student_id"] = str(student_id)
        if capability:
            query["capability"] = str(capability)
        cursor = self.docs_collection.find(query).sort([("created_at", -1), ("version", -1)])
        return [serialize_mongo_doc(d) for d in cursor]

    def get_latest_by_project_and_capability(
        self, project_id: str, capability: str, student_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        query: Dict[str, Any] = {"project_id": str(project_id), "capability": str(capability)}
        if student_id:
            query["student_id"] = str(student_id)
        doc = self.docs_collection.find_one(query, sort=[("version", -1), ("created_at", -1)])
        return serialize_mongo_doc(doc)

    def update_document_fields(
        self, doc_id: str, student_id: str, updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat()
        update_payload = dict(updates)
        update_payload["updated_at"] = now
        self.docs_collection.update_one(
            {"doc_id": str(doc_id), "student_id": str(student_id)},
            {"$set": update_payload},
        )
        return self.get_document_by_id(doc_id)

    # ==========================================================================
    # Documentation Capability Token Analytics (`documentation_token_usage`)
    # ==========================================================================

    def insert_token_usage(self, usage_doc: Dict[str, Any]) -> Dict[str, Any]:
        payload = dict(usage_doc)
        if not payload.get("usage_id"):
            payload["usage_id"] = f"tok_{uuid.uuid4().hex[:12]}"
        payload.setdefault("created_at", datetime.now(timezone.utc).isoformat())
        self.token_collection.insert_one(payload)
        return serialize_mongo_doc(payload)

    def list_token_usage(
        self,
        student_id: str,
        project_id: Optional[str] = None,
        capability: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        query: Dict[str, Any] = {"student_id": str(student_id)}
        if project_id:
            query["project_id"] = str(project_id)
        if capability:
            query["capability"] = str(capability)
        cursor = self.token_collection.find(query).sort("created_at", -1).limit(max(1, min(500, limit)))
        return [serialize_mongo_doc(d) for d in cursor]

    def summarize_token_usage(
        self,
        student_id: str,
        project_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        query: Dict[str, Any] = {"student_id": str(student_id)}
        if project_id:
            query["project_id"] = str(project_id)

        cursor = self.token_collection.find(
            query,
            {
                "capability": 1,
                "operation": 1,
                "model": 1,
                "prompt_tokens": 1,
                "completion_tokens": 1,
                "thoughts_tokens": 1,
                "total_tokens": 1,
            },
        )
        summary: Dict[str, Any] = {
            "total_prompt_tokens": 0,
            "total_completion_tokens": 0,
            "total_thoughts_tokens": 0,
            "total_tokens": 0,
            "call_count": 0,
            "by_capability": {
                "synopsis": {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                "methodology": {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                "progress": {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            },
            "by_operation": {},
            "by_model": {},
        }
        for r in cursor:
            p_tok = int(r.get("prompt_tokens") or 0)
            c_tok = int(r.get("completion_tokens") or 0)
            th_tok = int(r.get("thoughts_tokens") or 0)
            tot = int(r.get("total_tokens") or (p_tok + c_tok + th_tok))
            summary["total_prompt_tokens"] += p_tok
            summary["total_completion_tokens"] += c_tok
            summary["total_thoughts_tokens"] += th_tok
            summary["total_tokens"] += tot
            summary["call_count"] += 1

            cap = str(r.get("capability") or "")
            if cap in summary["by_capability"]:
                bucket = summary["by_capability"][cap]
                bucket["calls"] += 1
                bucket["prompt_tokens"] += p_tok
                bucket["completion_tokens"] += c_tok
                bucket["total_tokens"] += tot

            op = str(r.get("operation") or "full_generate")
            if op not in summary["by_operation"]:
                summary["by_operation"][op] = {"calls": 0, "total_tokens": 0}
            summary["by_operation"][op]["calls"] += 1
            summary["by_operation"][op]["total_tokens"] += tot

            mdl = str(r.get("model") or "unknown")
            if mdl not in summary["by_model"]:
                summary["by_model"][mdl] = {"calls": 0, "total_tokens": 0}
            summary["by_model"][mdl]["calls"] += 1
            summary["by_model"][mdl]["total_tokens"] += tot

        return summary
