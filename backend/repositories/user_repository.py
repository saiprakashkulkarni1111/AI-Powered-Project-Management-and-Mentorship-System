"""
MongoDB Atlas User Repository.
Handles persistent user accounts, student profiles, and authentication records
exclusively in MongoDB Atlas. Never falls back to SQLite or MySQL at runtime.
"""

import logging
import uuid
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone
from config import Config
from services.mongodb_service import get_mongo_db, serialize_mongo_doc

logger = logging.getLogger(__name__)


def normalize_email(email: str) -> str:
    """Consistently normalizes email addresses (trimmed lowercase)."""
    return (email or "").strip().lower()


class UserRepository:
    def __init__(self, db=None):
        self._db = db

    @property
    def collection(self):
        db = self._db if self._db is not None else get_mongo_db()
        if db is None:
            raise ConnectionError("MongoDB Atlas database unavailable for user repository.")
        return db[Config.MONGODB_COLLECTION_USERS]

    def find_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        """Finds user by normalized email in MongoDB Atlas."""
        clean_email = normalize_email(email)
        if not clean_email:
            return None
        doc = self.collection.find_one({"email": clean_email})
        if doc:
            doc = serialize_mongo_doc(doc)
            doc["id"] = str(doc.get("id", ""))
            doc["student_id"] = str(doc.get("student_id") or doc["id"])
        return doc

    def find_by_id(self, user_id: Any) -> Optional[Dict[str, Any]]:
        """Finds user by permanent unique ID (handles string or legacy numeric types)."""
        str_id = str(user_id).strip()
        if not str_id:
            return None

        or_clauses: List[Dict[str, Any]] = [
            {"id": str_id},
            {"student_id": str_id},
        ]
        if str_id.isdigit():
            or_clauses.append({"id": int(str_id)})
            or_clauses.append({"student_id": int(str_id)})

        doc = self.collection.find_one({"$or": or_clauses})
        if doc:
            doc = serialize_mongo_doc(doc)
            doc["id"] = str(doc.get("id", ""))
            doc["student_id"] = str(doc.get("student_id") or doc["id"])
        return doc

    def create_user(
        self,
        name: str,
        email: str,
        password_hash: str,
        role: str = "student",
        skills: Optional[List[str]] = None,
        academic_level: Optional[str] = "Undergraduate",
        preferred_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Creates a new user record in MongoDB Atlas with a permanent unique student ID.
        Does NOT overwrite or generate new IDs for already-registered emails.
        """
        clean_email = normalize_email(email)
        clean_name = (name or "").strip()
        now_iso = datetime.now(timezone.utc).isoformat()

        existing = self.find_by_email(clean_email)
        if existing:
            raise ValueError(f"Email '{clean_email}' is already registered.")

        permanent_id = str(preferred_id).strip() if preferred_id else f"stu_{uuid.uuid4().hex[:12]}"
        # Guarantee uniqueness
        while self.find_by_id(permanent_id):
            permanent_id = f"stu_{uuid.uuid4().hex[:12]}"

        user_doc = {
            "id": permanent_id,
            "student_id": permanent_id,
            "name": clean_name,
            "email": clean_email,
            "password_hash": password_hash,
            "role": role,
            "skills": skills or [],
            "academic_level": academic_level or "Undergraduate",
            "interests": "",
            "timezone": "UTC",
            "last_selected_project_id": None,
            "created_at": now_iso,
            "updated_at": now_iso,
        }

        self.collection.insert_one(user_doc)
        logger.info(f"Created user '{clean_email}' with permanent ID '{permanent_id}' in MongoDB Atlas.")
        result = serialize_mongo_doc(user_doc)
        result.pop("password_hash", None)
        return result

    def update_profile(self, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Updates user profile attributes (skills, academic_level, interests, timezone, last_selected_project_id, name)."""
        str_id = str(user_id).strip()
        allowed_fields = {"name", "skills", "academic_level", "interests", "timezone", "last_selected_project_id"}
        clean_updates = {k: v for k, v in updates.items() if k in allowed_fields}
        if not clean_updates:
            return self.find_by_id(str_id)

        clean_updates["updated_at"] = datetime.now(timezone.utc).isoformat()

        or_clauses: List[Dict[str, Any]] = [{"id": str_id}, {"student_id": str_id}]
        if str_id.isdigit():
            or_clauses.append({"id": int(str_id)})

        self.collection.update_one({"$or": or_clauses}, {"$set": clean_updates})
        return self.find_by_id(str_id)

    def ensure_default_accounts(self, hash_fn):
        """
        Ensures default test mentor/student accounts exist in Atlas ONLY if explicitly missing,
        preserving existing records and IDs non-destructively.
        """
        try:
            if not self.find_by_email("student@academic.edu"):
                self.create_user(
                    name="Student Researcher",
                    email="student@academic.edu",
                    password_hash=hash_fn("CapstonePass2026!"),
                    role="student",
                    preferred_id="stu_demo_academic",
                )
            if not self.find_by_email("elena.vance@mit.edu"):
                self.create_user(
                    name="Dr. Elena Vance",
                    email="elena.vance@mit.edu",
                    password_hash=hash_fn("CapstonePass2026!"),
                    role="mentor",
                    preferred_id="mentor_elena_vance",
                )
        except Exception as exc:
            logger.debug(f"Default account check skipped: {exc}")
