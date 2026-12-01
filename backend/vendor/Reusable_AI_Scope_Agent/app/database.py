"""
MongoDB Atlas Database Connection and Management Service for Reusable AI Scope Agent.
Uses MongoDB Atlas exclusively at runtime (no PostgreSQL, SQLite, or in-memory fallbacks).
"""

import json
import logging
import os
from datetime import datetime, timezone
from typing import Optional, Generator

from pymongo import MongoClient
from pymongo.database import Database
from .config import settings

logger = logging.getLogger("scope_agent.database")

DB_ENGINE_TYPE = "MongoDB Atlas"

# Global client cache
_mongo_client: Optional[MongoClient] = None
_mongo_db: Optional[Database] = None


def get_mongo_client() -> MongoClient:
    """
    Returns or initializes the cached PyMongo client.
    Never silently falls back to an in-memory DB during normal application runtime.
    Only allows explicit mongomock injection when running automated pytest suites.
    """
    global _mongo_client
    if _mongo_client is not None:
        return _mongo_client

    try:
        timeout_ms = getattr(settings, "MONGODB_TIMEOUT_MS", 15000)
        kwargs = {
            "serverSelectionTimeoutMS": timeout_ms,
            "connectTimeoutMS": timeout_ms,
            "socketTimeoutMS": timeout_ms,
            "appname": "AetherisScopeAgent",
        }
        if "mongodb+srv" in settings.MONGODB_URI or "tls=true" in settings.MONGODB_URI.lower():
            try:
                import certifi
                kwargs["tlsCAFile"] = certifi.where()
            except ImportError:
                pass

        _mongo_client = MongoClient(settings.MONGODB_URI, **kwargs)
        _mongo_client.admin.command("ping")
        cluster_display = settings.MONGODB_URI.split("@")[-1] if "@" in settings.MONGODB_URI else "configured"
        logger.info(f"Connected successfully to MongoDB Atlas cluster at {cluster_display}")
        return _mongo_client
    except Exception as exc:
        if os.getenv("PYTEST_CURRENT_TEST"):
            logger.info("Pytest environment detected without live MongoDB; using mongomock for test isolation.")
            import mongomock
            _mongo_client = mongomock.MongoClient()
            return _mongo_client
        logger.error(f"MongoDB Atlas connection failed for Scope Agent: {exc}")
        raise ConnectionError(f"MongoDB Atlas unavailable: {exc}") from exc


def get_mongo_database(db_name: Optional[str] = None) -> Database:
    """Returns the MongoDB database instance."""
    global _mongo_db
    target_name = db_name or settings.MONGODB_DATABASE
    if _mongo_db is not None and getattr(_mongo_db, "name", None) == target_name:
        return _mongo_db

    client = get_mongo_client()
    db = client[target_name]
    if db_name is None:
        _mongo_db = db
    return db


def get_db() -> Generator[Database, None, None]:
    """FastAPI database dependency yielding MongoDB Database."""
    db = get_mongo_database()
    try:
        yield db
    finally:
        pass


def preload_default_scope_configs(db: Database):
    """Preloads domain scope configs from scope_configs/*.json into MongoDB Atlas agent_scopes."""
    configs_dir = settings.CONFIGS_DIR
    if not configs_dir.exists():
        return
    scopes_col = db[settings.MONGODB_COLLECTION_SCOPES]
    for config_file in sorted(configs_dir.glob("*.json")):
        agent_id = config_file.stem.lower()
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            now_iso = datetime.now(timezone.utc).isoformat()
            doc = {
                "id": agent_id,
                "agent_name": data.get("agent_name", agent_id.capitalize()),
                "domain": data.get("domain", "General"),
                "subdomain": data.get("subdomain"),
                "purpose": data.get("purpose", ""),
                "allowed_topics": data.get("allowed_topics", []),
                "restricted_topics": data.get("restricted_topics", []),
                "safety_rules": data.get("safety_rules", []),
                "knowledge_sources": data.get("knowledge_sources", []),
                "response_guidelines": data.get("response_guidelines", []),
                "is_active": True,
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            res = scopes_col.update_one(
                {"id": agent_id},
                {"$setOnInsert": doc},
                upsert=True,
            )
            if res.upserted_id is not None:
                logger.info(f"Preloaded agent scope '{agent_id}' into MongoDB Atlas.")
        except Exception as err:
            logger.error(f"Failed to load config {config_file}: {err}")


def init_db():
    """
    Initializes MongoDB collections, indexes, and preloads default
    domain configurations from scope_configs/ folder into MongoDB Atlas.
    """
    global DB_ENGINE_TYPE
    db = get_mongo_database()

    try:
        scopes_col = db[settings.MONGODB_COLLECTION_SCOPES]
        scopes_col.create_index("id", unique=True, background=True)
        scopes_col.create_index("domain", background=True)

        audit_col = db[settings.MONGODB_COLLECTION_AUDIT]
        audit_col.create_index([("agent_id", 1), ("created_at", -1)], background=True)
        audit_col.create_index("classification", background=True)

        chat_col = db[settings.MONGODB_COLLECTION_CHATS]
        chat_col.create_index([("session_id", 1), ("created_at", 1)], background=True)
        chat_col.create_index("agent_id", background=True)

        reports_col = db[settings.MONGODB_COLLECTION_SCOPE_REPORTS]
        reports_col.create_index("scope_report_id", unique=True, background=True)
        reports_col.create_index([("project_id", 1), ("created_at", -1)], background=True)
        reports_col.create_index("student_id", background=True)

        DB_ENGINE_TYPE = "MongoDB Atlas"
        logger.info(f"MongoDB collections and indexes initialized successfully on database '{db.name}'.")
    except Exception as exc:
        logger.warning(f"Index creation note on MongoDB database '{db.name}': {exc}")

    preload_default_scope_configs(db)


def set_custom_mongo_db(custom_db: Database):
    """Helper to inject custom or mock MongoDB database during automated pytest runs ONLY."""
    global _mongo_db
    _mongo_db = custom_db
