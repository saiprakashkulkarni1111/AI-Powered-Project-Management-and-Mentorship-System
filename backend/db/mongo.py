"""
Unified MongoDB Atlas Bridge for Milestone & Timeline Agent.
Routes all Milestone Agent persistence exclusively through AETHERIS's centralized
MongoDB Atlas service (`services.mongodb_service`) targeting `Config.MONGODB_DATABASE`
(`academic_mentor_integration`). Never connects to a separate testing database.
"""

from datetime import date, datetime
import logging
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.errors import AutoReconnect, ConnectionFailure, NetworkTimeout, ServerSelectionTimeoutError

from config import Config
from services.mongodb_service import (
    get_mongo_client as _central_get_client,
    get_mongo_db as _central_get_db,
    init_mongo_indexes,
    set_custom_mongo_db,
)

logger = logging.getLogger("aetheris.mongo")

_override_db = None


class MongoConfigError(RuntimeError):
    """Raised when MongoDB connection configuration is missing or invalid."""


def set_db_override(db: Any | None) -> None:
    """Override the active database handle (primarily for isolated unit/integration tests)."""
    global _override_db
    _override_db = db


def get_mongo_client():
    """Returns centralized PyMongo client configured from backend/.env."""
    uri = (Config.MONGODB_URI or "").strip()
    if not uri:
        raise MongoConfigError(
            "MONGODB_URI environment variable is not configured in backend/.env."
        )
    client = _central_get_client()
    if client is None:
        raise MongoConfigError("MongoDB Atlas PyMongo client could not be initialized.")
    return client


def get_db():
    """Return the centralized MongoDB database instance (`academic_mentor_integration`)."""
    if _override_db is not None:
        return _override_db
    db = _central_get_db()
    if db is None:
        raise MongoConfigError(
            f"MongoDB Atlas database '{Config.MONGODB_DATABASE}' is unavailable."
        )
    return db


def is_mongo_connection_error(exc: Exception) -> bool:
    """Identify transient or network/TLS connection failures in PyMongo."""
    if isinstance(
        exc,
        (ConnectionFailure, ServerSelectionTimeoutError, NetworkTimeout, AutoReconnect),
    ):
        return True
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "ssl handshake",
            "tlsv1_alert",
            "serverselectiontimeouterror",
            "connection refused",
            "timed out",
        )
    )


def format_mongo_error_message(exc: Exception, uri: str | None = None) -> str:
    """Format a safe, actionable MongoDB error without exposing credentials."""
    raw = str(exc)
    lower = raw.lower()
    if "tlsv1_alert_internal_error" in lower or "ssl handshake failed" in lower:
        return (
            f"MongoDB Atlas TLS handshake failed for '{Config.MONGODB_DATABASE}'. "
            "Verify that your current public IP is allowed in Atlas Network Access and the cluster is active."
        )
    if "serverselectiontimeouterror" in lower or isinstance(exc, ServerSelectionTimeoutError):
        return (
            f"Unable to reach MongoDB Atlas cluster for '{Config.MONGODB_DATABASE}' within timeout. "
            "Check Atlas Network Access IP permissions and connectivity."
        )
    return f"Database connection error for '{Config.MONGODB_DATABASE}': {type(exc).__name__}."


def parse_object_id(value: Any) -> ObjectId | None:
    """Parse a value into a BSON ObjectId if valid, otherwise return None."""
    if isinstance(value, ObjectId):
        return value
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    if not stripped:
        return None
    try:
        return ObjectId(stripped)
    except (InvalidId, TypeError):
        return None


def id_match_candidates(value: Any) -> list[Any]:
    """Return candidate identifier values (ObjectId and raw string/int) for cross-module lookup."""
    candidates: list[Any] = []
    if value is None:
        return candidates
    oid = parse_object_id(value)
    if oid is not None:
        candidates.append(oid)
    str_val = str(value).strip()
    if str_val and str_val not in candidates:
        candidates.append(str_val)
    if value not in candidates:
        candidates.append(value)
    if isinstance(value, str) and value.isdigit():
        int_val = int(value)
        if int_val not in candidates:
            candidates.append(int_val)
    return candidates


def serialize_value(value: Any) -> Any:
    """Recursively convert BSON/datetime objects into JSON-serializable primitives."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, list):
        return [serialize_value(item) for item in value]
    if isinstance(value, dict):
        result = {}
        for key, val in value.items():
            target_key = "id" if key == "_id" else key
            result[target_key] = serialize_value(val)
        # Preserve canonical id if explicitly set and non-empty
        if "id" in value and value["id"] and isinstance(value["id"], str):
            result["id"] = value["id"]
        return result
    return value


def serialize_doc(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    """Convert a MongoDB document into a JSON-ready dictionary with string `id`."""
    if doc is None:
        return None
    return serialize_value(doc)


def serialize_docs(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Serialize a list of MongoDB documents."""
    return [serialize_value(doc) for doc in docs]


def ensure_indexes(db=None) -> None:
    """Ensure idempotent indexes on centralized database (never drops existing indexes)."""
    target_db = db if db is not None else get_db()
    if db is not None:
        # Temporarily bind for init_mongo_indexes when running against isolated test db
        prev = _central_get_db()
        set_custom_mongo_db(target_db)
        try:
            init_mongo_indexes(target_db.name)
        finally:
            set_custom_mongo_db(prev)
    else:
        init_mongo_indexes()
