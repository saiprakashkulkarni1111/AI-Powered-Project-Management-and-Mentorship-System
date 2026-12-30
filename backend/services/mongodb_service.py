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
_custom_mongo_db_active = False

try:
    from pymongo.errors import (
        AutoReconnect as _PyMongoAutoReconnect,
        ConnectionFailure as _PyMongoConnectionFailure,
        NetworkTimeout as _PyMongoNetworkTimeout,
        ServerSelectionTimeoutError as _PyMongoServerSelectionTimeoutError,
    )
    MONGO_CONNECTIVITY_ERRORS: tuple[type[BaseException], ...] = (
        ConnectionError,
        _PyMongoConnectionFailure,
        _PyMongoServerSelectionTimeoutError,
        _PyMongoNetworkTimeout,
        _PyMongoAutoReconnect,
    )
except ImportError:  # pragma: no cover
    MONGO_CONNECTIVITY_ERRORS = (ConnectionError,)


def is_mongo_connectivity_error(exc: BaseException) -> bool:
    """Return True strictly for OS/PyMongo database connectivity and timeout errors."""
    return isinstance(exc, MONGO_CONNECTIVITY_ERRORS)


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
    Never silently falls back to live Atlas when a custom test DB override is active.
    """
    global _mongo_db
    if _custom_mongo_db_active and db_name is None:
        return _mongo_db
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


def _safe_create_index(col, keys, **kwargs):
    """Idempotently create an index without failing or dropping if an equivalent exists under another name."""
    try:
        col.create_index(keys, **kwargs)
    except Exception as exc:
        code = getattr(exc, "code", None)
        if code in (85, 86) or "already exists with a different name" in str(exc):
            logger.debug(f"Index already present on '{col.name}' ({keys}): {exc}")
            return
        raise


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
        _safe_create_index(users_col, "email", unique=True, background=True)
        _safe_create_index(users_col, "id", unique=True, background=True)

        # 2. Projects
        proj_col = db[Config.MONGODB_COLLECTION_PROJECTS]
        _safe_create_index(proj_col, "project_id", unique=True, background=True)
        _safe_create_index(proj_col, [("student_id", 1), ("updated_at", -1)], background=True)

        # 3. Feasibility Reports
        feas_col = db[Config.MONGODB_COLLECTION_FEASIBILITY]
        _safe_create_index(feas_col, "report_id", unique=True, background=True)
        _safe_create_index(feas_col, [("project_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(feas_col, [("student_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(feas_col, [("project_id", 1), ("input_hash", 1)], background=True)

        # 4. Scope Reports
        scope_col = db[Config.MONGODB_COLLECTION_SCOPE]
        _safe_create_index(scope_col, "scope_report_id", unique=True, background=True)
        _safe_create_index(scope_col, [("project_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(scope_col, [("student_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(scope_col, "feasibility_report_id", background=True)
        _safe_create_index(scope_col, "workflow_id", background=True)

        # 5. Agent Workflows & Executions
        wf_col = db[Config.MONGODB_COLLECTION_WORKFLOWS]
        _safe_create_index(wf_col, "workflow_id", unique=True, background=True)
        _safe_create_index(wf_col, [("project_id", 1), ("student_id", 1)], background=True)
        _safe_create_index(wf_col, [("student_id", 1), ("updated_at", -1)], background=True)
        _safe_create_index(wf_col, "workflow_status", background=True)

        exec_col = db[Config.MONGODB_COLLECTION_EXECUTIONS]
        _safe_create_index(exec_col, "execution_id", unique=True, background=True)
        _safe_create_index(exec_col, [("workflow_id", 1), ("started_at", -1)], background=True)
        _safe_create_index(exec_col, [("project_id", 1), ("agent_name", 1)], background=True)

        # 6. Teammate Scope Agent Collections (agent_scopes, audit_logs, chat_messages)
        scopes_col = db[Config.MONGODB_COLLECTION_AGENT_SCOPES]
        _safe_create_index(scopes_col, "id", unique=True, background=True)
        _safe_create_index(scopes_col, "project_id", background=True)

        audit_col = db[Config.MONGODB_COLLECTION_AUDIT_LOGS]
        _safe_create_index(audit_col, [("project_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(audit_col, [("student_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(audit_col, "agent_id", background=True)

        chat_col = db[Config.MONGODB_COLLECTION_CHAT_MESSAGES]
        _safe_create_index(chat_col, [("project_id", 1), ("created_at", 1)], background=True)
        _safe_create_index(chat_col, [("student_id", 1), ("session_id", 1)], background=True)

        # 7. Documents & Generated Reports
        doc_col = db[Config.MONGODB_COLLECTION_DOCUMENTS]
        _safe_create_index(doc_col, "id", unique=True, background=True)
        _safe_create_index(doc_col, "document_id", unique=True, background=True)
        _safe_create_index(doc_col, [("project_id", 1), ("student_id", 1), ("created_at", -1)], background=True)

        rep_col = db[Config.MONGODB_COLLECTION_GENERATED_REPORTS]
        _safe_create_index(rep_col, "report_id", unique=True, background=True)
        _safe_create_index(rep_col, [("project_id", 1), ("report_type", 1), ("created_at", -1)], background=True)
        _safe_create_index(rep_col, [("student_id", 1), ("created_at", -1)], background=True)

        # 8. Milestones, Tasks & Task Activity Logs
        ms_col = db[Config.MONGODB_COLLECTION_MILESTONES]
        _safe_create_index(ms_col, "id", unique=True, background=True)
        _safe_create_index(ms_col, [("project_id", 1), ("student_id", 1)], background=True)
        _safe_create_index(
            ms_col,
            [("project_id", 1), ("start_date", 1), ("deadline", 1)],
            name="idx_milestones_project_chronology",
            background=True,
        )

        task_col = db[Config.MONGODB_COLLECTION_TASKS]
        _safe_create_index(task_col, "id", unique=True, background=True)
        _safe_create_index(task_col, [("project_id", 1), ("status", 1)], background=True)
        _safe_create_index(task_col, [("student_id", 1), ("updated_at", -1)], background=True)
        _safe_create_index(task_col, [("project_id", 1), ("week_number", 1)], background=True)
        _safe_create_index(task_col, [("project_id", 1), ("due_date", 1)], background=True)
        _safe_create_index(task_col, [("project_id", 1), ("milestone_id", 1)], background=True)

        tlog_col = db[Config.MONGODB_COLLECTION_TASK_ACTIVITY]
        _safe_create_index(tlog_col, "log_id", unique=True, background=True)
        _safe_create_index(tlog_col, [("project_id", 1), ("timestamp", -1)], background=True)
        _safe_create_index(tlog_col, [("task_id", 1), ("timestamp", -1)], background=True)

        # 9. Skill Assessments & Active Sessions
        skill_col = db[Config.MONGODB_COLLECTION_SKILL_ASSESSMENTS]
        _safe_create_index(skill_col, "assessment_id", unique=True, background=True)
        _safe_create_index(skill_col, [("student_id", 1), ("created_at", -1)], background=True)

        skill_sess_col = db[Config.MONGODB_COLLECTION_SKILL_ASSESSMENT_SESSIONS]
        _safe_create_index(skill_sess_col, "assessment_id", unique=True, background=True)
        _safe_create_index(skill_sess_col, [("student_id", 1), ("status", 1), ("updated_at", -1)], background=True)
        _safe_create_index(skill_sess_col, [("student_id", 1), ("mode", 1), ("status", 1)], background=True)

        # 10. Milestone & Timeline Agent Collections (weekly_plans, weekly_reports, deadline_alerts, ai_planning_proposals)
        wp_col = db[Config.MONGODB_COLLECTION_WEEKLY_PLANS]
        _safe_create_index(wp_col, [("project_id", 1), ("week_number", 1)], unique=True, background=True)

        wr_col = db[Config.MONGODB_COLLECTION_WEEKLY_REPORTS]
        _safe_create_index(wr_col, [("project_id", 1), ("week_number", 1), ("generated_at", -1)], background=True)

        da_col = db[Config.MONGODB_COLLECTION_DEADLINE_ALERTS]
        _safe_create_index(da_col, [("project_id", 1), ("resolved", 1), ("due_date", 1)], background=True)
        _safe_create_index(
            da_col,
            [("project_id", 1), ("entity_type", 1), ("entity_id", 1), ("severity", 1)],
            unique=True,
            background=True,
        )

        ap_col = db[Config.MONGODB_COLLECTION_AI_PROPOSALS]
        _safe_create_index(ap_col, [("project_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(ap_col, [("project_id", 1), ("status", 1)], background=True)

        # 11. AI Token Usage Tracking (`ai_token_usage`)
        tok_col = db[Config.MONGODB_COLLECTION_AI_TOKEN_USAGE]
        _safe_create_index(tok_col, "usage_id", unique=True, background=True)
        _safe_create_index(tok_col, [("user_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(tok_col, [("project_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(tok_col, [("agent", 1), ("created_at", -1)], background=True)
        _safe_create_index(tok_col, [("turn_id", 1)], background=True)
        _safe_create_index(tok_col, [("conversation_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(tok_col, [("assistant_message_id", 1)], background=True)
        _safe_create_index(tok_col, [("created_at", -1)], background=True)

        # 12. Conversational Mentor & Progress Tracking Collections
        conv_col = db[Config.MONGODB_COLLECTION_AI_CONVERSATIONS]
        _safe_create_index(conv_col, "conversation_id", unique=True, background=True)
        _safe_create_index(conv_col, [("student_id", 1), ("project_id", 1), ("updated_at", -1)], background=True)

        msg_col = db[Config.MONGODB_COLLECTION_AI_MESSAGES]
        _safe_create_index(msg_col, "message_id", unique=True, background=True)
        _safe_create_index(msg_col, [("conversation_id", 1), ("created_at", 1)], background=True)
        _safe_create_index(msg_col, [("turn_id", 1)], background=True)
        _safe_create_index(msg_col, [("student_id", 1), ("project_id", 1), ("created_at", -1)], background=True)

        chk_col = db[Config.MONGODB_COLLECTION_STUDENT_CHECKINS]
        _safe_create_index(chk_col, "checkin_id", unique=True, background=True)
        _safe_create_index(chk_col, [("student_id", 1), ("project_id", 1), ("checkin_type", 1), ("period_key", 1)], unique=True, background=True)
        _safe_create_index(chk_col, [("project_id", 1), ("created_at", -1)], background=True)

        pu_col = db[Config.MONGODB_COLLECTION_PROGRESS_UPDATES]
        _safe_create_index(pu_col, "update_id", unique=True, background=True)
        _safe_create_index(pu_col, [("project_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(
            pu_col,
            [("project_id", 1), ("record_type", 1), ("created_at", -1)],
            name="idx_progress_snapshots",
            background=True,
        )
        _safe_create_index(pu_col, [("student_id", 1), ("created_at", -1)], background=True)

        pr_col = db[Config.MONGODB_COLLECTION_PROGRESS_REPORTS]
        _safe_create_index(pr_col, "report_id", unique=True, background=True)
        _safe_create_index(pr_col, [("project_id", 1), ("report_type", 1), ("created_at", -1)], background=True)

        blk_col = db[Config.MONGODB_COLLECTION_PROJECT_BLOCKERS]
        _safe_create_index(blk_col, "blocker_id", unique=True, background=True)
        _safe_create_index(blk_col, [("project_id", 1), ("status", 1), ("created_at", -1)], background=True)

        ta_col = db[Config.MONGODB_COLLECTION_TIMELINE_ADJUSTMENTS]
        _safe_create_index(ta_col, "adjustment_id", unique=True, background=True)
        _safe_create_index(ta_col, [("project_id", 1), ("status", 1), ("created_at", -1)], background=True)

        notif_col = db[Config.MONGODB_COLLECTION_NOTIFICATIONS]
        _safe_create_index(notif_col, "notification_id", unique=True, background=True)
        _safe_create_index(notif_col, [("student_id", 1), ("unread", 1), ("created_at", -1)], background=True)

        conf_col = db[Config.MONGODB_COLLECTION_MENTOR_CONFIRMATIONS]
        _safe_create_index(conf_col, "confirmation_id", unique=True, background=True)
        _safe_create_index(conf_col, [("student_id", 1), ("project_id", 1), ("status", 1)], background=True)

        csum_col = db[Config.MONGODB_COLLECTION_CONVERSATION_SUMMARIES]
        _safe_create_index(csum_col, "summary_id", unique=True, background=True)
        _safe_create_index(csum_col, [("project_id", 1), ("summary_type", 1), ("created_at", -1)], background=True)

        # 13. Documentation Generation Agent Collections
        docrep_col = db[Config.MONGODB_COLLECTION_DOCUMENTATION_REPORTS]
        _safe_create_index(docrep_col, "doc_id", unique=True, background=True)
        _safe_create_index(docrep_col, [("project_id", 1), ("capability", 1), ("version", -1)], background=True)
        _safe_create_index(docrep_col, [("student_id", 1), ("created_at", -1)], background=True)

        doctok_col = db[Config.MONGODB_COLLECTION_DOCUMENTATION_TOKEN_USAGE]
        _safe_create_index(doctok_col, "usage_id", unique=True, background=True)
        _safe_create_index(doctok_col, [("student_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(doctok_col, [("project_id", 1), ("capability", 1), ("created_at", -1)], background=True)
        _safe_create_index(doctok_col, [("doc_id", 1), ("created_at", -1)], background=True)

        # 14. Risk Assessment & Mitigation Agent Collection
        risk_col = db[Config.MONGODB_COLLECTION_PROJECT_RISKS]
        _safe_create_index(risk_col, "risk_id", unique=True, background=True)
        _safe_create_index(risk_col, [("project_id", 1), ("status", 1), ("score", -1)], background=True)
        _safe_create_index(risk_col, [("student_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(risk_col, [("project_id", 1), ("normalized_title", 1)], background=True)

        # 15. Technology Stack Recommendation Agent Collection
        tech_col = db[Config.MONGODB_COLLECTION_TECH_STACK]
        _safe_create_index(tech_col, "report_id", unique=True, background=True)
        _safe_create_index(tech_col, [("project_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(tech_col, [("student_id", 1), ("created_at", -1)], background=True)

        # 16. Automated Mentor Summaries Collection
        msum_col = db[Config.MONGODB_COLLECTION_MENTOR_SUMMARIES]
        _safe_create_index(msum_col, "summary_id", unique=True, background=True)
        _safe_create_index(
            msum_col,
            [("faculty_id", 1), ("entity_type", 1), ("entity_key", 1)],
            unique=True,
            background=True,
        )
        _safe_create_index(msum_col, [("project_id", 1), ("updated_at", -1)], background=True)

        # 17. Role Invitations & Approval Requests
        inv_col = db[Config.MONGODB_COLLECTION_ROLE_INVITATIONS]
        _safe_create_index(inv_col, "invite_id", unique=True, background=True)
        _safe_create_index(inv_col, "code_hash", unique=True, background=True)

        req_col = db[Config.MONGODB_COLLECTION_ROLE_REQUESTS]
        _safe_create_index(req_col, "request_id", unique=True, background=True)
        _safe_create_index(req_col, [("email", 1), ("status", 1)], background=True)

        # 18. Centralized Faculty-Student/Team/Project Assignments Collection
        fa_col = db[Config.MONGODB_COLLECTION_FACULTY_ASSIGNMENTS]
        _safe_create_index(fa_col, "assignment_id", unique=True, background=True)
        _safe_create_index(fa_col, "faculty_id", unique=True, background=True)
        _safe_create_index(fa_col, "student_ids", background=True)
        _safe_create_index(fa_col, "team_ids", background=True)
        _safe_create_index(fa_col, "project_ids", background=True)

        # 19. Mentor Connect (Human-to-Human Faculty-Student Communication)
        mc_conv_col = db[Config.MONGODB_COLLECTION_MC_CONVERSATIONS]
        _safe_create_index(mc_conv_col, "conversation_id", unique=True, background=True)
        _safe_create_index(
            mc_conv_col,
            [("project_id", 1), ("student_id", 1), ("faculty_id", 1)],
            unique=True,
            background=True,
        )
        _safe_create_index(mc_conv_col, [("student_id", 1), ("last_message_at", -1)], background=True)
        _safe_create_index(mc_conv_col, [("faculty_id", 1), ("last_message_at", -1)], background=True)

        mc_msg_col = db[Config.MONGODB_COLLECTION_MC_MESSAGES]
        _safe_create_index(mc_msg_col, "message_id", unique=True, background=True)
        _safe_create_index(mc_msg_col, [("conversation_id", 1), ("seq", 1)], unique=True, background=True)
        _safe_create_index(mc_msg_col, [("conversation_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(
            mc_msg_col,
            [("conversation_id", 1), ("sender_id", 1), ("client_message_id", 1)],
            unique=True,
            partialFilterExpression={"client_message_id": {"$type": "string"}},
            background=True,
        )
        _safe_create_index(mc_msg_col, [("conversation_id", 1), ("recipient_id", 1), ("read_at", 1)], background=True)

        mc_doc_col = db[Config.MONGODB_COLLECTION_MC_DOCUMENTS]
        _safe_create_index(mc_doc_col, "document_id", unique=True, background=True)
        _safe_create_index(mc_doc_col, [("conversation_id", 1), ("uploaded_at", -1)], background=True)
        _safe_create_index(mc_doc_col, [("project_id", 1), ("student_id", 1), ("uploaded_at", -1)], background=True)
        _safe_create_index(mc_doc_col, "storage_id", unique=True, background=True)

        mc_rev_col = db[Config.MONGODB_COLLECTION_MC_REVIEWS]
        _safe_create_index(mc_rev_col, "review_id", unique=True, background=True)
        _safe_create_index(mc_rev_col, [("document_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(mc_rev_col, [("project_id", 1), ("created_at", -1)], background=True)

        mc_rem_col = db[Config.MONGODB_COLLECTION_MC_REMINDERS]
        _safe_create_index(mc_rem_col, "reminder_id", unique=True, background=True)
        _safe_create_index(mc_rem_col, [("project_id", 1), ("student_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(mc_rem_col, [("faculty_id", 1), ("created_at", -1)], background=True)
        _safe_create_index(
            mc_rem_col,
            "dedup_key",
            unique=True,
            partialFilterExpression={"dedup_key": {"$type": "string"}},
            background=True,
        )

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
    """Helper to inject mock/custom db for automated unit tests ONLY."""
    global _mongo_db, _custom_mongo_db_active
    _mongo_db = custom_db
    _custom_mongo_db_active = custom_db is not None
