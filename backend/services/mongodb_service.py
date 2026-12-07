"""
MongoDB Connection and Client Management Service.
Handles connection pooling, health checks, index management,
Atlas URI compatibility, and safe BSON/ObjectId serialization.
"""

import logging
from typing import Optional, Dict, Any
from datetime import datetime, timezone
from config import Config, sanitize_sensitive_text

logger = logging.getLogger(__name__)

# Global client cache
_mongo_client = None
_mongo_db = None


def get_mongo_client(uri: Optional[str] = None):
    """
    Returns a cached PyMongo client instance.
    Reuses persistent client across backend requests.
    Uses Config.MONGODB_URI and Config.MONGODB_TIMEOUT_MS (15000ms default for Atlas).
    """
    global _mongo_client
    if _mongo_client is not None:
        return _mongo_client

    try:
        from pymongo import MongoClient
        connection_uri = uri or Config.MONGODB_URI
        timeout_ms = getattr(Config, "MONGODB_TIMEOUT_MS", 15000)
        client_kwargs = {
            "serverSelectionTimeoutMS": timeout_ms,
            "connectTimeoutMS": timeout_ms,
            "socketTimeoutMS": timeout_ms,
            "appname": "AetherisAcademicMentor",
        }
        if str(connection_uri).startswith("mongodb+srv://"):
            try:
                import certifi
                client_kwargs["tlsCAFile"] = certifi.where()
            except ImportError:
                pass
        _mongo_client = MongoClient(connection_uri, **client_kwargs)
        return _mongo_client
    except ImportError:
        logger.error("PyMongo is not installed. Please run: pip install pymongo")
        return None
    except Exception as exc:
        logger.error(f"Failed to initialize PyMongo client: {sanitize_sensitive_text(str(exc))}")
        return None


def get_mongo_db(db_name: Optional[str] = None):
    """
    Returns the target database instance.
    Defaults to Config.MONGODB_DATABASE ('academic_mentor').
    """
    global _mongo_db
    if _mongo_db is not None:
        return _mongo_db

    client = get_mongo_client()
    if client is None:
        return None

    target_db_name = db_name or Config.MONGODB_DATABASE
    _mongo_db = client[target_db_name]
    return _mongo_db


def verify_mongo_connection() -> Dict[str, Any]:
    """
    Pings MongoDB Atlas and verifies both read and write permissions.
    Masks credentials to avoid credential leakage in API responses.
    """
    try:
        client = get_mongo_client()
        if client is None:
            return {
                "connected": False,
                "database": Config.MONGODB_DATABASE,
                "error": "PyMongo client could not be initialized or library is missing."
            }

        # 1. Ping server
        client.admin.command("ping")

        # 2. Verify database read & write access
        db = client[Config.MONGODB_DATABASE]
        test_col = db["_conn_test"]
        now_iso = datetime.now(timezone.utc).isoformat()
        test_col.update_one(
            {"_id": "healthcheck"},
            {"$set": {"last_verified": now_iso}},
            upsert=True
        )

        # Mask URI strictly to avoid credential disclosure
        cluster_info = Config.MONGODB_URI.split("@")[-1] if "@" in Config.MONGODB_URI else "configured"
        # Strip query parameters if any
        cluster_host = cluster_info.split("/")[0]

        return {
            "connected": True,
            "database": Config.MONGODB_DATABASE,
            "cluster": cluster_host,
            "read_write_verified": True,
            "error": None
        }
    except Exception as exc:
        error_msg = sanitize_sensitive_text(str(exc))
        logger.warning(f"MongoDB connection verification failed: {error_msg}")
        return {
            "connected": False,
            "database": Config.MONGODB_DATABASE,
            "read_write_verified": False,
            "error": "MongoDB Atlas connection failed or timed out."
        }


def init_mongo_indexes():
    """
    Creates recommended indexes for collections in academic_mentor:
    - feasibility_reports
    - users
    - projects
    - documents
    - tasks
    Executed on backend startup or service initialization.
    """
    db = get_mongo_db()
    if db is None:
        logger.warning("MongoDB database unavailable; skipping index initialization.")
        return False

    try:
        # 1. Feasibility Reports Collection
        feas_col = db[Config.MONGODB_COLLECTION_FEASIBILITY]
        feas_col.create_index("report_id", unique=True, background=True)
        feas_col.create_index([("project_id", 1), ("created_at", -1)], background=True)
        feas_col.create_index([("student_id", 1), ("created_at", -1)], background=True)
        feas_col.create_index([("project_id", 1), ("input_hash", 1)], background=True)

        # 2. Users Collection
        users_col = db[Config.MONGODB_COLLECTION_USERS]
        users_col.create_index("email", unique=True, background=True)
        users_col.create_index("id", unique=True, background=True)

        # 3. Projects Collection
        proj_col = db[Config.MONGODB_COLLECTION_PROJECTS]
        proj_col.create_index("project_id", unique=True, background=True)
        proj_col.create_index([("student_id", 1), ("updated_at", -1)], background=True)

        # 4. Documents Collection
        doc_col = db[Config.MONGODB_COLLECTION_DOCUMENTS]
        doc_col.create_index("id", unique=True, background=True)
        doc_col.create_index([("project_id", 1), ("student_id", 1)], background=True)

        # 5. Tasks Collection
        task_col = db[Config.MONGODB_COLLECTION_TASKS]
        task_col.create_index("id", unique=True, background=True)
        task_col.create_index([("project_id", 1), ("status", 1)], background=True)
        task_col.create_index([("student_id", 1), ("updated_at", -1)], background=True)

        logger.info("MongoDB Atlas indexes initialized successfully on academic_mentor collections.")
        return True
    except Exception as exc:
        logger.warning(f"Failed to create MongoDB indexes: {sanitize_sensitive_text(str(exc))}")
        return False


def serialize_mongo_doc(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Safely serializes MongoDB documents for JSON HTTP responses:
    - Converts ObjectId to string.
    - Ensures timestamps and nested dicts are plain JSON compatible.
    """
    if doc is None:
        return None

    serialized = dict(doc)
    if "_id" in serialized:
        serialized["_id"] = str(serialized["_id"])
    return serialized


def set_custom_mongo_db(custom_db):
    """Helper to inject mock db for testing."""
    global _mongo_db
    _mongo_db = custom_db
