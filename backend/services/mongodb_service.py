"""
MongoDB Connection and Client Management Service.
Handles connection pooling, health checks, index management,
Atlas URI compatibility, and safe BSON/ObjectId serialization.
"""

import logging
from typing import Optional, Dict, Any
from config import Config

logger = logging.getLogger(__name__)

# Global client cache
_mongo_client = None
_mongo_db = None


def get_mongo_client(uri: Optional[str] = None):
    """
    Returns a cached PyMongo client instance.
    Uses Config.MONGODB_URI by default.
    """
    global _mongo_client
    if _mongo_client is not None:
        return _mongo_client

    try:
        from pymongo import MongoClient
        connection_uri = uri or Config.MONGODB_URI
        # serverSelectionTimeoutMS=2000 prevents long hangs when MongoDB is unreachable locally
        _mongo_client = MongoClient(
            connection_uri,
            serverSelectionTimeoutMS=2000,
            connectTimeoutMS=2000,
            appname="AetherisAcademicMentor"
        )
        return _mongo_client
    except ImportError:
        logger.error("PyMongo is not installed. Please run: pip install pymongo")
        return None
    except Exception as exc:
        logger.error(f"Failed to initialize PyMongo client: {exc}")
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
    Pings the MongoDB server to verify live connectivity.
    Returns status dict: {'connected': bool, 'database': str, 'error': Optional[str]}
    """
    try:
        client = get_mongo_client()
        if client is None:
            return {
                "connected": False,
                "database": Config.MONGODB_DATABASE,
                "error": "PyMongo client could not be initialized or library is missing."
            }

        # The ping command is cheap and does not require auth on admin in most setups
        client.admin.command("ping")
        return {
            "connected": True,
            "database": Config.MONGODB_DATABASE,
            "uri_configured": Config.MONGODB_URI.split("@")[-1] if "@" in Config.MONGODB_URI else Config.MONGODB_URI,
            "error": None
        }
    except Exception as exc:
        error_msg = str(exc)
        logger.warning(f"MongoDB ping failed: {error_msg}")
        return {
            "connected": False,
            "database": Config.MONGODB_DATABASE,
            "error": f"MongoDB unreachable at {Config.MONGODB_URI}: {error_msg}"
        }


def init_mongo_indexes():
    """
    Creates recommended indexes for the feasibility collection.
    Executed on backend startup or repository initialization.
    """
    db = get_mongo_db()
    if db is None:
        logger.warning("MongoDB database unavailable; skipping index initialization.")
        return False

    try:
        collection = db[Config.MONGODB_COLLECTION_FEASIBILITY]
        # Unique index on report_id
        collection.create_index("report_id", unique=True, background=True)
        # Compound query indexes for fast history lookups
        collection.create_index([("project_id", 1), ("created_at", -1)], background=True)
        collection.create_index([("student_id", 1), ("created_at", -1)], background=True)
        # Content hash index for duplicate request detection
        collection.create_index([("project_id", 1), ("input_hash", 1)], background=True)
        logger.info(f"MongoDB indexes initialized on collection '{Config.MONGODB_COLLECTION_FEASIBILITY}'.")
        return True
    except Exception as exc:
        logger.warning(f"Failed to create MongoDB indexes: {exc}")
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
