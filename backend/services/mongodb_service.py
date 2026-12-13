"""
MongoDB Connection and Client Management Service.
Handles persistent connection pooling, GridFS file storage access, health checks,
index management across all integrated collections, Atlas URI compatibility,
and safe BSON/ObjectId serialization.
"""

import logging
from typing import Optional, Dict, Any
from datetime import datetime, timezone
from config import Config

logger = logging.getLogger(__name__)

# Global client cache
_mongo_client = None
_mongo_db = None


def get_mongo_client(uri: Optional[str] = None):
    """
    Returns a cached PyMongo client instance.
    Reuses persistent client across backend requests.
    Uses Config.MONGODB_URI and Config.MONGODB_TIMEOUT_MS (15000ms default for Atlas).
    Never falls back to another database engine.
    """
    global _mongo_client
    if _mongo_client is not None:
        return _mongo_client

    try:
        from pymongo import MongoClient
        connection_uri = uri or Config.MONGODB_URI
        timeout_ms = getattr(Config, "MONGODB_TIMEOUT_MS", 15000)

        client_kwargs: Dict[str, Any] = {
            "serverSelectionTimeoutMS": timeout_ms,
            "connectTimeoutMS": timeout_ms,
            "socketTimeoutMS": timeout_ms,
            "appname": "AetherisAcademicMentor",
        }

        # Use certifi CA bundle if targeting mongodb+srv / TLS
        if "mongodb+srv" in connection_uri or "tls=true" in connection_uri.lower():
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
        logger.error(f"Failed to initialize PyMongo client: {exc}")
        return None


def get_mongo_db(db_name: Optional[str] = None):
    """
    Returns the target database instance.
    Defaults to Config.MONGODB_DATABASE ('academic_mentor_integration').
    Never silently switches back to another database.
    """
    global _mongo_db
    target_db_name = db_name or Config.MONGODB_DATABASE
    if _mongo_db is not None and getattr(_mongo_db, "name", None) == target_db_name:
        return _mongo_db

    client = get_mongo_client()
    if client is None:
        return None

    db_instance = client[target_db_name]
    if db_name is None:
        _mongo_db = db_instance
    return db_instance


def get_gridfs(db=None):
    """Returns a GridFS instance for binary document persistence in MongoDB."""
    target_db = db if db is not None else get_mongo_db()
    if target_db is None:
        raise ConnectionError("MongoDB Atlas connection unavailable for GridFS storage.")
    import gridfs
    return gridfs.GridFS(target_db)


def verify_mongo_connection(db_name: Optional[str] = None) -> Dict[str, Any]:
    """
    Pings MongoDB Atlas and verifies both read and write permissions on the target database.
    Masks credentials to avoid credential leakage in API responses.
    """
    target_db_name = db_name or Config.MONGODB_DATABASE
    try:
        client = get_mongo_client()
        if client is None:
            return {
                "connected": False,
                "database": target_db_name,
                "read_write_verified": False,
                "error": "PyMongo client could not be initialized or library is missing."
            }

        client.admin.command("ping")

        db = client[target_db_name]
        test_col = db["_conn_test"]
        now_iso = datetime.now(timezone.utc).isoformat()
        test_col.update_one(
            {"_id": "healthcheck"},
            {"$set": {"last_verified": now_iso, "verified_database": target_db_name}},
            upsert=True
        )

        cluster_info = Config.MONGODB_URI.split("@")[-1] if "@" in Config.MONGODB_URI else "configured"
        cluster_host = cluster_info.split("/")[0]

        return {
            "connected": True,
            "database": target_db_name,
            "cluster": cluster_host,
            "read_write_verified": True,
            "error": None
        }
    except Exception as exc:
        error_msg = str(exc)
        logger.warning(f"MongoDB connection verification failed for database '{target_db_name}': {error_msg}")

        user_guidance = None
        if "code': 8000" in error_msg or "not allowed to do action" in error_msg:
            user_guidance = (
                f"Atlas user lacks required permissions on database '{target_db_name}'. "
                f"In MongoDB Atlas: go to Database Access -> Edit User -> Built-in / Specific Privileges, "
                f"and grant 'readWrite' privileges for database '{target_db_name}'."
            )
        elif "TLSV1_ALERT_INTERNAL_ERROR" in error_msg or "SSL handshake failed" in error_msg:
            user_guidance = (
                f"TLS handshake rejected by MongoDB Atlas for '{target_db_name}'. "
                f"Verify that your current IP address is whitelisted under Atlas Network Access "
                f"(or add 0.0.0.0/0 temporarily) and that the cluster is active (not paused)."
            )

        return {
            "connected": False,
            "database": target_db_name,
            "read_write_verified": False,
            "error": user_guidance or f"MongoDB Atlas connection failed: {error_msg}",
            "details": user_guidance
        }


def init_mongo_indexes(db_name: Optional[Any] = None):
    """Creates recommended indexes for all integrated collections in MongoDB Atlas."""
    if db_name is not None and not isinstance(db_name, str):
        db = db_name
    else:
        db = get_mongo_db(db_name)
    if db is None:
        logger.warning("MongoDB database unavailable; skipping index initialization.")
        return False

    try:
        # 1. Users
        users_col = db[Config.MONGODB_COLLECTION_USERS]
        users_col.create_index("email", unique=True, background=True)
        users_col.create_index("id", unique=True, background=True)

        # 2. Projects
        proj_col = db[Config.MONGODB_COLLECTION_PROJECTS]
        proj_col.create_index("project_id", unique=True, background=True)
        proj_col.create_index([("student_id", 1), ("updated_at", -1)], background=True)

        # 3. Feasibility Reports
        feas_col = db[Config.MONGODB_COLLECTION_FEASIBILITY]
        feas_col.create_index("report_id", unique=True, background=True)
        feas_col.create_index([("project_id", 1), ("created_at", -1)], background=True)
        feas_col.create_index([("student_id", 1), ("created_at", -1)], background=True)
        feas_col.create_index([("project_id", 1), ("input_hash", 1)], background=True)

        # 4. Scope Reports
        scope_col = db[Config.MONGODB_COLLECTION_SCOPE]
        scope_col.create_index("scope_report_id", unique=True, background=True)
        scope_col.create_index([("project_id", 1), ("created_at", -1)], background=True)
        scope_col.create_index([("student_id", 1), ("created_at", -1)], background=True)
        scope_col.create_index("feasibility_report_id", background=True)
        scope_col.create_index("workflow_id", background=True)

        # 5. Agent Workflows & Executions
        wf_col = db[Config.MONGODB_COLLECTION_WORKFLOWS]
        wf_col.create_index("workflow_id", unique=True, background=True)
        wf_col.create_index([("project_id", 1), ("student_id", 1)], background=True)
        wf_col.create_index([("student_id", 1), ("updated_at", -1)], background=True)
        wf_col.create_index("workflow_status", background=True)

        exec_col = db[Config.MONGODB_COLLECTION_EXECUTIONS]
        exec_col.create_index("execution_id", unique=True, background=True)
        exec_col.create_index([("workflow_id", 1), ("started_at", -1)], background=True)
        exec_col.create_index([("project_id", 1), ("agent_name", 1)], background=True)

        # 6. Teammate Scope Agent Collections (agent_scopes, audit_logs, chat_messages)
        scopes_col = db[Config.MONGODB_COLLECTION_AGENT_SCOPES]
        scopes_col.create_index("id", unique=True, background=True)
        scopes_col.create_index("project_id", background=True)

        audit_col = db[Config.MONGODB_COLLECTION_AUDIT_LOGS]
        audit_col.create_index([("project_id", 1), ("created_at", -1)], background=True)
        audit_col.create_index([("student_id", 1), ("created_at", -1)], background=True)
        audit_col.create_index("agent_id", background=True)

        chat_col = db[Config.MONGODB_COLLECTION_CHAT_MESSAGES]
        chat_col.create_index([("project_id", 1), ("created_at", 1)], background=True)
        chat_col.create_index([("student_id", 1), ("session_id", 1)], background=True)

        # 7. Documents & Generated Reports
        doc_col = db[Config.MONGODB_COLLECTION_DOCUMENTS]
        doc_col.create_index("id", unique=True, background=True)
        doc_col.create_index("document_id", unique=True, background=True)
        doc_col.create_index([("project_id", 1), ("student_id", 1), ("created_at", -1)], background=True)

        rep_col = db[Config.MONGODB_COLLECTION_GENERATED_REPORTS]
        rep_col.create_index("report_id", unique=True, background=True)
        rep_col.create_index([("project_id", 1), ("report_type", 1), ("created_at", -1)], background=True)
        rep_col.create_index([("student_id", 1), ("created_at", -1)], background=True)

        # 8. Milestones, Tasks & Task Activity Logs
        ms_col = db[Config.MONGODB_COLLECTION_MILESTONES]
        ms_col.create_index("id", unique=True, background=True)
        ms_col.create_index([("project_id", 1), ("student_id", 1)], background=True)
        ms_col.create_index(
            [("project_id", 1), ("start_date", 1), ("deadline", 1)],
            name="idx_milestones_project_chronology",
            background=True,
        )

        task_col = db[Config.MONGODB_COLLECTION_TASKS]
        task_col.create_index("id", unique=True, background=True)
        task_col.create_index([("project_id", 1), ("status", 1)], background=True)
        task_col.create_index([("student_id", 1), ("updated_at", -1)], background=True)
        task_col.create_index(
            [("project_id", 1), ("week_number", 1)],
            name="idx_tasks_project_week",
            background=True,
        )
        task_col.create_index(
            [("project_id", 1), ("due_date", 1)],
            name="idx_tasks_project_due",
            background=True,
        )
        task_col.create_index(
            [("project_id", 1), ("milestone_id", 1)],
            name="idx_tasks_project_milestone",
            background=True,
        )

        tlog_col = db[Config.MONGODB_COLLECTION_TASK_ACTIVITY]
        tlog_col.create_index("log_id", unique=True, background=True)
        tlog_col.create_index([("project_id", 1), ("timestamp", -1)], background=True)
        tlog_col.create_index([("task_id", 1), ("timestamp", -1)], background=True)

        # 9. Skill Assessments
        skill_col = db[Config.MONGODB_COLLECTION_SKILL_ASSESSMENTS]
        skill_col.create_index("assessment_id", unique=True, background=True)
        skill_col.create_index([("student_id", 1), ("created_at", -1)], background=True)

        # 10. Milestone & Timeline Agent Collections (weekly_plans, weekly_reports, deadline_alerts, ai_planning_proposals)
        wp_col = db[Config.MONGODB_COLLECTION_WEEKLY_PLANS]
        wp_col.create_index(
            [("project_id", 1), ("week_number", 1)],
            name="uniq_weekly_plans_project_week",
            unique=True,
            background=True,
        )

        wr_col = db[Config.MONGODB_COLLECTION_WEEKLY_REPORTS]
        wr_col.create_index(
            [("project_id", 1), ("week_number", 1), ("generated_at", -1)],
            name="idx_weekly_reports_project_week_date",
            background=True,
        )

        da_col = db[Config.MONGODB_COLLECTION_DEADLINE_ALERTS]
        da_col.create_index(
            [("project_id", 1), ("resolved", 1), ("due_date", 1)],
            name="idx_deadline_alerts_project_active",
            background=True,
        )
        da_col.create_index(
            [("project_id", 1), ("entity_type", 1), ("entity_id", 1), ("severity", 1)],
            name="uniq_deadline_alerts_entity_severity",
            unique=True,
            background=True,
        )

        ap_col = db[Config.MONGODB_COLLECTION_AI_PROPOSALS]
        ap_col.create_index(
            [("project_id", 1), ("created_at", -1)],
            name="idx_ai_proposals_project_created",
            background=True,
        )
        ap_col.create_index(
            [("project_id", 1), ("status", 1)],
            name="idx_ai_proposals_project_status",
            background=True,
        )

        # 11. Documentation Generation Agent Collections (documentation_reports, documentation_token_usage)
        docgen_col = db[Config.MONGODB_COLLECTION_DOCUMENTATION_REPORTS]
        docgen_col.create_index("doc_id", unique=True, background=True)
        docgen_col.create_index(
            [("project_id", 1), ("capability", 1), ("version", -1)],
            background=True,
        )
        docgen_col.create_index([("student_id", 1), ("created_at", -1)], background=True)

        doctok_col = db[Config.MONGODB_COLLECTION_DOCUMENTATION_TOKEN_USAGE]
        doctok_col.create_index("usage_id", unique=True, background=True)
        doctok_col.create_index([("student_id", 1), ("created_at", -1)], background=True)
        doctok_col.create_index(
            [("project_id", 1), ("capability", 1), ("created_at", -1)],
            background=True,
        )
        doctok_col.create_index([("doc_id", 1), ("created_at", -1)], background=True)

        logger.info(f"MongoDB Atlas indexes initialized successfully on '{db.name}'.")
        return True
    except Exception as exc:
        logger.warning(f"Failed to create MongoDB indexes: {exc}")
        return False


def _serialize_mongo_value(val: Any) -> Any:
    from bson import ObjectId
    from datetime import date as _date

    if isinstance(val, ObjectId):
        return str(val)
    if isinstance(val, (datetime, _date)):
        return val.isoformat()
    if isinstance(val, dict):
        return {k: _serialize_mongo_value(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_serialize_mongo_value(v) for v in val]
    return val


def serialize_mongo_doc(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Safely and recursively serializes MongoDB documents for JSON HTTP responses."""
    if doc is None:
        return None

    return {k: _serialize_mongo_value(v) for k, v in dict(doc).items()}


def set_custom_mongo_db(custom_db):
    """Helper to inject mock db for automated unit tests ONLY."""
    global _mongo_db
    _mongo_db = custom_db
