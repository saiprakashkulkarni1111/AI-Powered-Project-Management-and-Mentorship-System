"""Authenticated Flask Blueprint for AI Token Usage Analytics & History."""

import logging
from typing import Any, Optional

from bson import ObjectId
from flask import Blueprint, jsonify, request, session

from config import Config
from repositories.user_repository import UserRepository
from services.mongodb_service import get_mongo_db
from services.token_usage_service import _id_candidates, aggregate_token_usage

logger = logging.getLogger("Aetheris.TokenUsageRoute")

token_usage_bp = Blueprint("token_usage", __name__)


def _current_session_identity(db) -> tuple[Optional[str], str]:
    uid = session.get("user_id")
    if not uid:
        return None, "student"
    uid_str = str(uid).strip()
    role = str(session.get("role") or session.get("user_role") or "").strip().lower()
    if not role and db is not None:
        try:
            user = UserRepository(db=db).find_by_id(uid_str)
            if user:
                role = str(user.get("role") or "student").strip().lower()
        except Exception:
            role = "student"
    return uid_str, role or "student"


def _student_accessible_project_ids(db, uid: str) -> list[str]:
    u_cands = _id_candidates(uid)
    proj_col = db[Config.MONGODB_COLLECTION_PROJECTS]
    docs = list(
        proj_col.find(
            {
                "$or": [
                    {"student_id": {"$in": u_cands}},
                    {"owner_id": {"$in": u_cands}},
                    {"member_ids": {"$in": u_cands}},
                    {"team_members.id": {"$in": u_cands}},
                ]
            },
            {"project_id": 1, "id": 1, "_id": 1},
        )
    )
    pids: list[str] = []
    for d in docs:
        for field in ("project_id", "id", "_id"):
            val = d.get(field)
            if val is not None:
                s = str(val).strip()
                if s and s not in pids:
                    pids.append(s)
    return pids


def _authorize_project_access(db, project_id: str, uid: str, role: str) -> tuple[bool, int, str]:
    pid = str(project_id).strip()
    p_cands = _id_candidates(pid)
    if ObjectId.is_valid(pid) and ObjectId(pid) not in p_cands:
        p_cands.append(ObjectId(pid))

    proj_doc = db[Config.MONGODB_COLLECTION_PROJECTS].find_one(
        {"$or": [{"project_id": {"$in": p_cands}}, {"id": {"$in": p_cands}}, {"_id": {"$in": p_cands}}, {"code": pid}]}
    )

    if role in ("mentor", "admin"):
        if proj_doc is None:
            has_usage = db[Config.MONGODB_COLLECTION_AI_TOKEN_USAGE].find_one(
                {"$or": [{"project_id": {"$in": p_cands}}, {"project_oid": {"$in": p_cands}}]}
            )
            if not has_usage:
                return False, 404, "Project not found."
        return True, 200, ""

    u_cands = set(str(c) for c in _id_candidates(uid))
    if proj_doc is not None:
        owners = set()
        for field in ("student_id", "owner_id"):
            if proj_doc.get(field) is not None:
                owners.add(str(proj_doc.get(field)))
        for m in proj_doc.get("member_ids") or []:
            owners.add(str(m))
        for tm in proj_doc.get("team_members") or []:
            if isinstance(tm, dict) and tm.get("id") is not None:
                owners.add(str(tm["id"]))
        # Also check teams collection membership if used by Milestone Agent
        team_doc = db[Config.MONGODB_COLLECTION_TEAMS].find_one(
            {"$or": [{"project_id": {"$in": p_cands}}]}
        )
        if team_doc:
            for tm in team_doc.get("members") or []:
                if isinstance(tm, dict) and tm.get("id") is not None:
                    owners.add(str(tm["id"]))
        if owners.intersection(u_cands):
            return True, 200, ""
        return False, 403, "Unauthorized: you do not have access to this project's token usage."

    # Project not in `projects` collection: check token usage ownership directly
    tok_col = db[Config.MONGODB_COLLECTION_AI_TOKEN_USAGE]
    any_tok = tok_col.find_one({"$or": [{"project_id": {"$in": p_cands}}, {"project_oid": {"$in": p_cands}}]})
    if any_tok is not None:
        own_tok = tok_col.find_one(
            {
                "$and": [
                    {"$or": [{"project_id": {"$in": p_cands}}, {"project_oid": {"$in": p_cands}}]},
                    {"$or": [{"user_id": {"$in": list(u_cands)}}, {"user_oid": {"$in": _id_candidates(uid)}}]},
                ]
            }
        )
        if own_tok is not None:
            return True, 200, ""
        return False, 403, "Unauthorized: you do not have access to this project's token usage."

    return False, 404, "Project not found."


def _parse_scope_args(db, uid: str, role: str):
    project_id = (request.args.get("project_id") or "").strip() or None
    agent = (request.args.get("agent") or "").strip() or None
    conversation_id = (request.args.get("conversation_id") or "").strip() or None
    turn_id = (request.args.get("turn_id") or "").strip() or None
    requested_uid = (request.args.get("user_id") or "").strip() or None
    try:
        limit = int(request.args.get("limit", 50))
    except (TypeError, ValueError):
        limit = 50
    try:
        offset = int(request.args.get("offset", 0))
    except (TypeError, ValueError):
        offset = 0

    if requested_uid and role not in ("mentor", "admin") and requested_uid != uid:
        return None, (jsonify({"success": False, "error": "Unauthorized: cannot view another user's token usage."}), 403)

    if project_id:
        allowed, code, msg = _authorize_project_access(db, project_id, uid, role)
        if not allowed:
            return None, (jsonify({"success": False, "error": msg}), code)

    if role in ("mentor", "admin"):
        return {
            "user_id": requested_uid,
            "project_id": project_id,
            "agent": agent,
            "conversation_id": conversation_id,
            "turn_id": turn_id,
            "allowed_project_ids": None,
            "limit": limit,
            "offset": offset,
        }, None

    # Student role: strictly restricted to authenticated student and their accessible projects
    allowed_pids = _student_accessible_project_ids(db, uid)
    return {
        "user_id": uid,
        "project_id": project_id,
        "agent": agent,
        "conversation_id": conversation_id,
        "turn_id": turn_id,
        "allowed_project_ids": None if project_id else allowed_pids,
        "limit": limit,
        "offset": offset,
    }, None


@token_usage_bp.route("/api/v1/token-usage/summary", methods=["GET"])
@token_usage_bp.route("/api/token-usage/summary", methods=["GET"])
def get_token_usage_summary_endpoint():
    db = get_mongo_db()
    if db is None:
        return jsonify({"success": False, "error": "Database unavailable."}), 503
    uid, role = _current_session_identity(db)
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    scope_args, err_resp = _parse_scope_args(db, uid, role)
    if err_resp:
        return err_resp

    data = aggregate_token_usage(db, **scope_args)
    return jsonify({"success": True, **data}), 200


@token_usage_bp.route("/api/v1/token-usage/by-agent", methods=["GET"])
@token_usage_bp.route("/api/token-usage/by-agent", methods=["GET"])
def get_token_usage_by_agent_endpoint():
    db = get_mongo_db()
    if db is None:
        return jsonify({"success": False, "error": "Database unavailable."}), 503
    uid, role = _current_session_identity(db)
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    scope_args, err_resp = _parse_scope_args(db, uid, role)
    if err_resp:
        return err_resp

    data = aggregate_token_usage(db, **scope_args)
    return jsonify({
        "success": True,
        "summary": data["summary"],
        "by_agent": data["by_agent"],
        "by_model": data["by_model"],
    }), 200


@token_usage_bp.route("/api/v1/token-usage/projects/<project_id>", methods=["GET"])
@token_usage_bp.route("/api/token-usage/projects/<project_id>", methods=["GET"])
def get_project_token_usage_endpoint(project_id: str):
    db = get_mongo_db()
    if db is None:
        return jsonify({"success": False, "error": "Database unavailable."}), 503
    uid, role = _current_session_identity(db)
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    allowed, code, msg = _authorize_project_access(db, project_id, uid, role)
    if not allowed:
        return jsonify({"success": False, "error": msg}), code

    agent = (request.args.get("agent") or "").strip() or None
    try:
        limit = int(request.args.get("limit", 50))
    except (TypeError, ValueError):
        limit = 50
    try:
        offset = int(request.args.get("offset", 0))
    except (TypeError, ValueError):
        offset = 0

    data = aggregate_token_usage(
        db,
        project_id=project_id,
        agent=agent,
        limit=limit,
        offset=offset,
    )
    return jsonify({"success": True, "project_id": project_id, **data}), 200


@token_usage_bp.route("/api/v1/token-usage/history", methods=["GET"])
@token_usage_bp.route("/api/token-usage/history", methods=["GET"])
def get_token_usage_history_endpoint():
    db = get_mongo_db()
    if db is None:
        return jsonify({"success": False, "error": "Database unavailable."}), 503
    uid, role = _current_session_identity(db)
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    scope_args, err_resp = _parse_scope_args(db, uid, role)
    if err_resp:
        return err_resp

    data = aggregate_token_usage(db, **scope_args)
    return jsonify({
        "success": True,
        "history": data["history"],
        "total": data["total_history_count"],
        "limit": scope_args["limit"],
        "offset": scope_args["offset"],
        "summary": data["summary"],
        "by_turn": data["by_turn"],
        "by_conversation": data["by_conversation"],
    }), 200


@token_usage_bp.route("/api/v1/token-usage/turns", methods=["GET"])
@token_usage_bp.route("/api/token-usage/turns", methods=["GET"])
def get_token_usage_by_turn_endpoint():
    """Return strictly separated per-turn and per-conversation token usage."""
    db = get_mongo_db()
    if db is None:
        return jsonify({"success": False, "error": "Database unavailable."}), 503
    uid, role = _current_session_identity(db)
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    scope_args, err_resp = _parse_scope_args(db, uid, role)
    if err_resp:
        return err_resp

    data = aggregate_token_usage(db, **scope_args)
    return jsonify({
        "success": True,
        "scope": "per_turn",
        "turns": data["by_turn"],
        "total_turns": data["total_turns_count"],
        "by_conversation": data["by_conversation"],
        "summary": data["summary"],
        "limit": scope_args["limit"],
        "offset": scope_args["offset"],
    }), 200
