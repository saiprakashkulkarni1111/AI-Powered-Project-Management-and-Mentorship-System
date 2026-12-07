"""
MongoDB Atlas User Repository.
Handles persistent user accounts, student profiles, and secure authentication records in MongoDB Atlas.
Includes automatic safe migration from legacy SQLite/MySQL stores.
"""

import os
import sqlite3
import logging
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone
from config import Config, sanitize_sensitive_text
from services.mongodb_service import get_mongo_db, serialize_mongo_doc

logger = logging.getLogger(__name__)


class UserRepository:
    def __init__(self, db=None):
        self._db = db

    @property
    def collection(self):
        db = self._db or get_mongo_db()
        if db is None:
            raise RuntimeError("MongoDB Atlas database unavailable for user repository.")
        return db[Config.MONGODB_COLLECTION_USERS]

    def find_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        """Finds user by email (case-insensitive). Raises RuntimeError if DB is unavailable."""
        clean_email = email.strip().lower()
        try:
            doc = self.collection.find_one({"email": clean_email})
            return serialize_mongo_doc(doc)
        except Exception as exc:
            logger.error(f"Error querying user by email: {sanitize_sensitive_text(str(exc))}")
            raise RuntimeError("Authentication database is unavailable.") from None

    def find_by_id(self, user_id: Any) -> Optional[Dict[str, Any]]:
        """Finds user by their unique ID (string or numeric). Raises RuntimeError if DB is unavailable."""
        str_id = str(user_id).strip()
        try:
            doc = self.collection.find_one({
                "$or": [
                    {"id": str_id},
                    {"id": int(str_id)} if str_id.isdigit() else {"id": str_id}
                ]
            })
            return serialize_mongo_doc(doc)
        except Exception as exc:
            logger.error(f"Error querying user by id: {sanitize_sensitive_text(str(exc))}")
            raise RuntimeError("Authentication database is unavailable.") from None

    def create_user(
        self,
        name: str,
        email: str,
        password_hash: str,
        role: str = "student",
        skills: Optional[List[str]] = None,
        academic_level: Optional[str] = "Undergraduate"
    ) -> Dict[str, Any]:
        """Creates a new user record in MongoDB Atlas."""
        clean_email = email.strip().lower()
        clean_name = name.strip()
        now_iso = datetime.now(timezone.utc).isoformat()

        # Find next available numeric-string ID or unique identifier
        existing = self.find_by_email(clean_email)
        if existing:
            raise ValueError(f"Email '{clean_email}' is already registered.")

        # Determine next ID based on existing documents count or max id
        try:
            total_count = self.collection.count_documents({})
            next_id_num = total_count + 1
            # Check if collision
            while self.collection.find_one({"id": str(next_id_num)}):
                next_id_num += 1
            user_id = str(next_id_num)
        except Exception:
            user_id = str(int(datetime.now(timezone.utc).timestamp() * 1000))

        user_doc = {
            "id": user_id,
            "name": clean_name,
            "email": clean_email,
            "password_hash": password_hash,
            "role": role,
            "skills": skills or [],
            "academic_level": academic_level or "Undergraduate",
            "created_at": now_iso,
            "updated_at": now_iso
        }

        self.collection.insert_one(user_doc)
        logger.info(f"Created student user '{clean_name}' (ID: {user_id}) in MongoDB Atlas.")
        return serialize_mongo_doc(user_doc)

    def update_profile(self, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Updates user profile attributes (skills, academic_level, etc.)."""
        str_id = str(user_id).strip()
        clean_updates = {k: v for k, v in updates.items() if k not in ("_id", "id", "email", "password_hash")}
        clean_updates["updated_at"] = datetime.now(timezone.utc).isoformat()

        try:
            self.collection.update_one(
                {"$or": [{"id": str_id}, {"id": int(str_id)} if str_id.isdigit() else {"id": str_id}]},
                {"$set": clean_updates}
            )
            return self.find_by_id(str_id)
        except Exception as exc:
            logger.error(f"Failed to update profile for user {str_id}: {exc}")
            return None

    def migrate_from_sqlite(self, sqlite_path: str):
        """
        Safely migrates any existing student and mentor accounts from local auth.db into MongoDB Atlas.
        Idempotent: skips accounts already in Atlas.
        """
        if not os.path.exists(sqlite_path):
            return

        try:
            conn = sqlite3.connect(sqlite_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, email, password_hash, role, created_at FROM users")
            rows = cursor.fetchall()
            conn.close()

            migrated_count = 0
            for row in rows:
                email = str(row["email"]).strip().lower()
                existing = self.collection.find_one({"email": email})
                if not existing:
                    user_doc = {
                        "id": str(row["id"]),
                        "name": str(row["name"]),
                        "email": email,
                        "password_hash": str(row["password_hash"]),
                        "role": str(row["role"]),
                        "skills": [],
                        "academic_level": "Undergraduate",
                        "created_at": str(row["created_at"]) if row["created_at"] else datetime.now(timezone.utc).isoformat(),
                        "updated_at": datetime.now(timezone.utc).isoformat()
                    }
                    self.collection.insert_one(user_doc)
                    migrated_count += 1

            if migrated_count > 0:
                logger.info(f"Migrated {migrated_count} legacy user(s) from SQLite to MongoDB Atlas.")
        except Exception as exc:
            logger.warning(f"Safe SQLite user migration encountered note: {exc}")
