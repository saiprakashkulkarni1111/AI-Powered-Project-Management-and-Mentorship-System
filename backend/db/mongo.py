"""Centralized MongoDB Atlas connection layer, serialization helpers, diagnostics, and index setup."""

from datetime import date, datetime
import logging
import os
from threading import Lock
from typing import Any
from urllib.parse import urlparse

from bson import ObjectId
from bson.errors import InvalidId
import certifi
import dns.resolver
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.errors import AutoReconnect, ConnectionFailure, NetworkTimeout, ServerSelectionTimeoutError

from config import Config

logger = logging.getLogger("aetheris.mongo")

_client_lock = Lock()
_mongo_client: MongoClient | None = None
_mongo_client_uri: str | None = None
_override_db = None


class MongoConfigError(RuntimeError):
    """Raised when MongoDB connection configuration is missing or invalid."""


def set_db_override(db: Any | None) -> None:
    """Override the active database handle (primarily for isolated unit/integration tests)."""
    global _override_db
    _override_db = db


def _int_setting(env_name: str, config_attr: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(env_name)
    if raw is None or not str(raw).strip():
        raw = getattr(Config, config_attr, default)
    try:
        parsed = int(raw)
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(maximum, parsed))


def get_mongo_connection_settings() -> dict[str, Any]:
    """Return current MongoDB URI, DB name, timeout, and pool configuration."""
    mongo_uri = (os.getenv("MONGO_URI") or Config.MONGO_URI or "").strip()
    db_name = (os.getenv("MONGO_DB_NAME") or Config.MONGO_DB_NAME or "aetheris").strip() or "aetheris"
    return {
        "uri": mongo_uri,
        "db_name": db_name,
        "server_selection_timeout_ms": _int_setting(
            "MONGO_SERVER_SELECTION_TIMEOUT_MS", "MONGO_SERVER_SELECTION_TIMEOUT_MS", 20000, 1000, 60000
        ),
        "connect_timeout_ms": _int_setting(
            "MONGO_CONNECT_TIMEOUT_MS", "MONGO_CONNECT_TIMEOUT_MS", 20000, 1000, 60000
        ),
        "socket_timeout_ms": _int_setting(
            "MONGO_SOCKET_TIMEOUT_MS", "MONGO_SOCKET_TIMEOUT_MS", 30000, 1000, 120000
        ),
        "max_pool_size": _int_setting("MONGO_MAX_POOL_SIZE", "MONGO_MAX_POOL_SIZE", 50, 1, 200),
        "min_pool_size": _int_setting("MONGO_MIN_POOL_SIZE", "MONGO_MIN_POOL_SIZE", 1, 0, 50),
    }


def sanitize_mongo_target(uri: str | None) -> dict[str, Any]:
    """Extract non-secret scheme and hostname details from a MongoDB connection URI."""
    cleaned = (uri or "").strip()
    if not cleaned:
        return {"scheme": None, "host": None, "safe_uri": None, "uses_srv": False}
    parsed = urlparse(cleaned)
    scheme = parsed.scheme or "mongodb"
    host = parsed.hostname or None
    port = f":{parsed.port}" if parsed.port else ""
    safe_host = f"{host}{port}" if host else "<unknown-host>"
    return {
        "scheme": scheme,
        "host": host,
        "safe_uri": f"{scheme}://<redacted>@{safe_host}",
        "uses_srv": scheme == "mongodb+srv",
    }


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
    target = sanitize_mongo_target(uri if uri is not None else (os.getenv("MONGO_URI") or Config.MONGO_URI))
    host = target.get("host") or "configured cluster"
    raw = str(exc)
    lower = raw.lower()
    if "tlsv1_alert_internal_error" in lower or "ssl handshake failed" in lower:
        return (
            f"MongoDB Atlas TLS handshake failed for '{host}' ({type(exc).__name__}). "
            "Verify that your current public IP is allowed in Atlas Network Access, "
            "the cluster is active (not paused/retired), and backend/.env contains the intended MONGO_URI."
        )
    if "serverselectiontimeouterror" in lower or isinstance(exc, ServerSelectionTimeoutError):
        return (
            f"Unable to reach MongoDB cluster '{host}' within the configured selection timeout. "
            "Check Atlas Network Access IP permissions, DNS SRV resolution, and internet connectivity."
        )
    return f"Database connection error for '{host}': {type(exc).__name__}."


def _build_client_kwargs(settings: dict[str, Any]) -> dict[str, Any]:
    uri_lower = settings["uri"].lower()
    uses_tls = (
        uri_lower.startswith("mongodb+srv://")
        or ".mongodb.net" in uri_lower
        or "tls=true" in uri_lower
        or "ssl=true" in uri_lower
    )
    kwargs: dict[str, Any] = {
        "serverSelectionTimeoutMS": settings["server_selection_timeout_ms"],
        "connectTimeoutMS": settings["connect_timeout_ms"],
        "socketTimeoutMS": settings["socket_timeout_ms"],
        "maxPoolSize": settings["max_pool_size"],
        "minPoolSize": settings["min_pool_size"],
        "maxIdleTimeMS": 60000,
        "waitQueueTimeoutMS": 10000,
        "heartbeatFrequencyMS": 10000,
        "retryWrites": True,
        "retryReads": True,
    }
    if uses_tls:
        # Strict TLS verification using certifi Mozilla CA bundle (never disable verification)
        kwargs["tls"] = True
        kwargs["tlsCAFile"] = certifi.where()
    return kwargs


def get_mongo_client() -> MongoClient:
    """Return a thread-safe singleton pooled PyMongo client configured from backend/.env."""
    global _mongo_client, _mongo_client_uri

    settings = get_mongo_connection_settings()
    mongo_uri = settings["uri"]
    if not mongo_uri:
        raise MongoConfigError(
            "MONGO_URI environment variable is not configured. "
            "Set MONGO_URI in backend/.env to connect to MongoDB Atlas."
        )

    with _client_lock:
        if _mongo_client is not None and _mongo_client_uri != mongo_uri:
            _mongo_client.close()
            _mongo_client = None
            _mongo_client_uri = None

        if _mongo_client is None:
            client_kwargs = _build_client_kwargs(settings)
            target = sanitize_mongo_target(mongo_uri)
            logger.info(
                "Initializing singleton MongoClient env=%s target=%s db=%s timeouts_ms=(sel=%s,conn=%s,sock=%s) pool=(min=%s,max=%s) tls=%s",
                getattr(Config, "ENV_FILE_PATH", "backend/.env"),
                target["safe_uri"],
                settings["db_name"],
                client_kwargs["serverSelectionTimeoutMS"],
                client_kwargs["connectTimeoutMS"],
                client_kwargs["socketTimeoutMS"],
                client_kwargs["minPoolSize"],
                client_kwargs["maxPoolSize"],
                bool(client_kwargs.get("tls")),
            )
            _mongo_client = MongoClient(mongo_uri, **client_kwargs)
            _mongo_client_uri = mongo_uri
        return _mongo_client


def get_db():
    """Return the configured MongoDB database instance."""
    if _override_db is not None:
        return _override_db

    settings = get_mongo_connection_settings()
    return get_mongo_client()[settings["db_name"]]


def close_mongo_client() -> None:
    """Close and reset the cached MongoClient singleton."""
    global _mongo_client, _mongo_client_uri
    with _client_lock:
        if _mongo_client is not None:
            _mongo_client.close()
            _mongo_client = None
            _mongo_client_uri = None


def diagnose_mongo_connection(run_ping: bool = True) -> dict[str, Any]:
    """Return sanitized MongoDB Atlas connectivity, DNS SRV, TLS, and pool diagnostics."""
    settings = get_mongo_connection_settings()
    target = sanitize_mongo_target(settings["uri"])
    ca_path = certifi.where()
    diag: dict[str, Any] = {
        "env_file": getattr(Config, "ENV_FILE_PATH", "backend/.env"),
        "configured": bool(settings["uri"]),
        "host": target["host"],
        "scheme": target["scheme"],
        "db_name": settings["db_name"],
        "timeouts_ms": {
            "serverSelectionTimeoutMS": settings["server_selection_timeout_ms"],
            "connectTimeoutMS": settings["connect_timeout_ms"],
            "socketTimeoutMS": settings["socket_timeout_ms"],
        },
        "pool": {
            "minPoolSize": settings["min_pool_size"],
            "maxPoolSize": settings["max_pool_size"],
        },
        "tls_verification": True,
        "tls_ca_file_exists": os.path.exists(ca_path),
        "srv_targets": [],
        "dns_ok": None,
        "ping_ok": None,
        "error": None,
    }
    if not settings["uri"]:
        diag["error"] = "MONGO_URI is not configured in backend/.env."
        return diag

    if target["uses_srv"] and target["host"]:
        try:
            answers = dns.resolver.resolve(f"_mongodb._tcp.{target['host']}", "SRV")
            diag["srv_targets"] = [f"{str(r.target).rstrip('.')}:{r.port}" for r in answers]
            diag["dns_ok"] = True
        except Exception as dns_exc:
            diag["dns_ok"] = False
            diag["error"] = f"DNS SRV lookup failed for '{target['host']}': {type(dns_exc).__name__}"

    if run_ping:
        try:
            client = get_mongo_client()
            res = client.admin.command("ping")
            diag["ping_ok"] = res.get("ok") == 1
        except Exception as ping_exc:
            diag["ping_ok"] = False
            diag["error"] = format_mongo_error_message(ping_exc, settings["uri"])
            logger.warning("MongoDB ping diagnostic failed: %s", diag["error"])

    return diag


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


def _create_indexes(database) -> None:
    database["users"].create_index(
        [("email", ASCENDING)],
        unique=True,
        name="email_1",
    )
    database["users"].create_index(
        [("role", ASCENDING)],
        name="idx_users_role",
    )

    database["milestones"].create_index(
        [("project_id", ASCENDING), ("start_date", ASCENDING), ("deadline", ASCENDING)],
        name="idx_milestones_project_chronology",
    )
    database["weekly_plans"].create_index(
        [("project_id", ASCENDING), ("week_number", ASCENDING)],
        unique=True,
        name="uniq_weekly_plans_project_week",
    )
    database["tasks"].create_index(
        [("project_id", ASCENDING), ("week_number", ASCENDING)],
        name="idx_tasks_project_week",
    )
    database["tasks"].create_index(
        [("project_id", ASCENDING), ("assigned_to", ASCENDING)],
        name="idx_tasks_project_assignee",
    )
    database["tasks"].create_index(
        [("project_id", ASCENDING), ("status", ASCENDING)],
        name="project_id_1_status_1",
    )
    database["tasks"].create_index(
        [("project_id", ASCENDING), ("due_date", ASCENDING)],
        name="idx_tasks_project_due",
    )
    database["tasks"].create_index(
        [("project_id", ASCENDING), ("milestone_id", ASCENDING)],
        name="idx_tasks_project_milestone",
    )
    database["weekly_reports"].create_index(
        [("project_id", ASCENDING), ("week_number", ASCENDING), ("generated_at", DESCENDING)],
        name="idx_weekly_reports_project_week_date",
    )
    database["deadline_alerts"].create_index(
        [("project_id", ASCENDING), ("resolved", ASCENDING), ("due_date", ASCENDING)],
        name="idx_deadline_alerts_project_active",
    )
    database["deadline_alerts"].create_index(
        [
            ("project_id", ASCENDING),
            ("entity_type", ASCENDING),
            ("entity_id", ASCENDING),
            ("severity", ASCENDING),
        ],
        unique=True,
        name="uniq_deadline_alerts_entity_severity",
    )
    database["ai_planning_proposals"].create_index(
        [("project_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_ai_proposals_project_created",
    )
    database["ai_planning_proposals"].create_index(
        [("project_id", ASCENDING), ("status", ASCENDING)],
        name="idx_ai_proposals_project_status",
    )


def ensure_indexes(db=None) -> None:
    """Create idempotent indexes with one transient-connection retry."""
    database = db if db is not None else get_db()
    try:
        _create_indexes(database)
    except (AutoReconnect, NetworkTimeout) as transient_err:
        logger.warning(
            "Transient MongoDB error during ensure_indexes (%s); retrying once.",
            type(transient_err).__name__,
        )
        _create_indexes(database)
