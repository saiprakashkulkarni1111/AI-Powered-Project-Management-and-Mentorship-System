"""
MongoDB Atlas User Repository.
Handles persistent user accounts, student profiles, and authentication records
exclusively in MongoDB Atlas. Never falls back to SQLite or MySQL at runtime.
"""

import logging
import uuid
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone
from pymongo.errors import DuplicateKeyError
from config import Config
from services.mongodb_service import get_mongo_db, serialize_mongo_doc

logger = logging.getLogger(__name__)


class DuplicateEmailError(ValueError):
    """Raised when registering an email address that already exists in MongoDB Atlas."""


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
        extra_metadata: Optional[Dict[str, Any]] = None,
        skip_email_precheck: bool = False,
    ) -> Dict[str, Any]:
        """
        Creates a new user record in MongoDB Atlas with a permanent role-prefixed unique ID.
        Enforces email uniqueness atomically via DuplicateKeyError handling so retries never create duplicates.
        Always sets mandatory student onboarding flags server-side (never client-controlled).
        """
        clean_email = normalize_email(email)
        clean_name = (name or "").strip()
        clean_role = str(role or "student").strip().lower()
        if clean_role not in {"student", "faculty", "mentor", "admin"}:
            raise ValueError(f"Unsupported role '{role}'.")
        now_iso = datetime.now(timezone.utc).isoformat()

        if not skip_email_precheck:
            existing = self.find_by_email(clean_email)
            if existing:
                raise DuplicateEmailError(f"Email '{clean_email}' is already registered.")

        id_prefix = (
            "adm"
            if clean_role == "admin"
            else ("fac" if clean_role in ("faculty", "mentor") else "stu")
        )
        if preferred_id:
            permanent_id = str(preferred_id).strip()
            while self.find_by_id(permanent_id):
                permanent_id = f"{id_prefix}_{uuid.uuid4().hex[:12]}"
        else:
            permanent_id = f"{id_prefix}_{uuid.uuid4().hex[:12]}"

        is_student = clean_role == "student"
        for _attempt in range(3):
            user_doc = {
                "id": permanent_id,
                "student_id": permanent_id,
                "name": clean_name,
                "email": clean_email,
                "password_hash": password_hash,
                "role": clean_role,
                "skills": skills or [],
                "selected_technologies": skills or [],
                "no_prior_knowledge": False,
                "skill_profile": {},
                "academic_level": academic_level or "Undergraduate",
                "interests": "",
                "timezone": "UTC",
                "last_selected_project_id": None,
                # Mandatory server-enforced onboarding state (never client-controlled)
                "onboarding_required": True if is_student else False,
                "onboarding_completed": False if is_student else True,
                "onboarding_status": "pending_tech_selection" if is_student else "completed",
                "onboarding_completed_at": None if is_student else now_iso,
                "onboarding_assessment_id": None,
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            if isinstance(extra_metadata, dict):
                for k, v in extra_metadata.items():
                    if k not in user_doc and v is not None:
                        user_doc[k] = v

            try:
                self.collection.insert_one(user_doc)
                break
            except DuplicateKeyError as dup_err:
                err_str = str(dup_err).lower()
                if "email" in err_str or self.find_by_email(clean_email) is not None:
                    raise DuplicateEmailError(f"Email '{clean_email}' is already registered.") from dup_err
                permanent_id = f"{id_prefix}_{uuid.uuid4().hex[:12]}"
        else:
            raise RuntimeError("Failed to allocate unique user identifier after retries.")

        logger.info(f"Created user '{clean_email}' (role={clean_role}) with permanent ID '{permanent_id}' in MongoDB Atlas.")
        result = serialize_mongo_doc(user_doc)
        result.pop("password_hash", None)
        return result

    def update_user_role(self, user_id: str, new_role: str) -> Optional[Dict[str, Any]]:
        """Explicitly updates a user's role in MongoDB Atlas (caller must enforce admin authorization)."""
        clean_role = str(new_role or "").strip().lower()
        if clean_role not in {"student", "faculty", "mentor", "admin"}:
            raise ValueError(f"Unsupported role '{new_role}'.")
        str_id = str(user_id).strip()
        or_clauses: List[Dict[str, Any]] = [{"id": str_id}, {"student_id": str_id}]
        if str_id.isdigit():
            or_clauses.append({"id": int(str_id)})
        self.collection.update_one(
            {"$or": or_clauses},
            {"$set": {"role": clean_role, "updated_at": datetime.now(timezone.utc).isoformat()}},
        )
        return self.find_by_id(str_id)

    def update_profile(self, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Updates safe user profile attributes.

        Explicitly forbids mutating server-controlled onboarding/assessment fields
        (`onboarding_required`, `onboarding_completed`, `onboarding_status`, `onboarding_completed_at`,
        `onboarding_assessment_id`, `skill_profile`, `role`).
        """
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

    def update_onboarding_and_skills_server(self, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Internal server-only helper to update onboarding status, selected technologies, and skill_profile."""
        str_id = str(user_id).strip()
        allowed_internal = {
            "skills",
            "selected_technologies",
            "no_prior_knowledge",
            "skill_profile",
            "onboarding_completed",
            "onboarding_status",
            "onboarding_completed_at",
            "onboarding_assessment_id",
        }
        clean_updates = {k: v for k, v in updates.items() if k in allowed_internal}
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
