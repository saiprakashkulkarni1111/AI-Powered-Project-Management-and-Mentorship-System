"""
Authentication & Student Profile Blueprint.
Exclusively backed by MongoDB Atlas ('users' collection).
No runtime fallback to MySQL, PostgreSQL, SQLite, or in-memory stores.
"""

import hashlib
import hmac
import logging
import secrets
import sys
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import Blueprint, request, jsonify, session
from config import Config
from db.mongo import serialize_doc, serialize_docs
from repositories.user_repository import DuplicateEmailError, UserRepository, normalize_email
from services.mongodb_service import MONGO_CONNECTIVITY_ERRORS, get_mongo_db
from services.onboarding_guard import get_onboarding_snapshot

logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__)
user_repo = UserRepository()

# Password hashing helper (bcrypt primary, werkzeug PBKDF2 legacy verification)
try:
    import bcrypt

    def hash_password(password: str) -> str:
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    def verify_password(password: str, hashed: str) -> bool:
        if not hashed:
            return False
        if hashed.startswith("$2b$") or hashed.startswith("$2a$"):
            return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
        from werkzeug.security import check_password_hash
        return check_password_hash(hashed, password)

except ImportError:
    from werkzeug.security import generate_password_hash, check_password_hash

    def hash_password(password: str) -> str:
        return generate_password_hash(password)

    def verify_password(password: str, hashed: str) -> bool:
        if not hashed:
            return False
        if (hashed.startswith("$2b$") or hashed.startswith("$2a$")) and "bcrypt" in sys.modules:
            import bcrypt
            return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
        return check_password_hash(hashed, password)


def _format_user_response(user_doc: dict) -> dict:
    """Formats public user profile payload consistently with string user ID, MongoDB role, and onboarding state."""
    uid = str(user_doc.get("student_id") or user_doc.get("id"))
    onb = get_onboarding_snapshot(user_doc)
    return {
        "id": uid,
        "student_id": uid,
        "name": user_doc.get("name", ""),
        "email": user_doc.get("email", ""),
        "role": str(user_doc.get("role") or "student").strip().lower(),
        "skills": user_doc.get("skills") or [],
        "selected_technologies": onb["selected_technologies"],
        "no_prior_knowledge": onb["no_prior_knowledge"],
        "skill_profile": onb["skill_profile"],
        "academic_level": user_doc.get("academic_level", "Undergraduate"),
        "interests": user_doc.get("interests", ""),
        "timezone": user_doc.get("timezone") or "UTC",
        "last_selected_project_id": user_doc.get("last_selected_project_id"),
        "onboarding_required": onb["onboarding_required"],
        "onboarding_completed": onb["onboarding_completed"],
        "onboarding_status": onb["onboarding_status"],
        "onboarding_completed_at": onb["onboarding_completed_at"],
        "onboarding_assessment_id": onb["onboarding_assessment_id"],
    }


PRIVILEGED_ROLES = {"faculty", "mentor", "admin"}


def _normalize_registration_role(raw_role: str | None) -> str | None:
    clean = str(raw_role or "student").strip().lower()
    mapping = {
        "student": "student",
        "faculty": "faculty",
        "faculty/mentor": "faculty",
        "faculty_mentor": "faculty",
        "mentor": "mentor",
        "admin": "admin",
        "administrator": "admin",
    }
    return mapping.get(clean)


def _role_group(role: str) -> str:
    return "faculty" if role in ("faculty", "mentor") else role


def _parse_iso(val: object) -> datetime | None:
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(str(val).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _get_verified_session_user() -> tuple[dict | None, str | None, int]:
    """Resolves the authenticated user directly from MongoDB so role checks cannot be spoofed."""
    uid = session.get("user_id")
    if not uid:
        return None, "Authentication required.", 401
    try:
        user = user_repo.find_by_id(str(uid))
    except ConnectionError as db_err:
        return None, str(db_err), 503
    if not user:
        session.clear()
        return None, "Authenticated user account was not found.", 401
    session["role"] = str(user.get("role") or "student").strip().lower()
    return user, None, 200


def _admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user, err_msg, code = _get_verified_session_user()
        if not user:
            return jsonify({"success": False, "message": err_msg, "error": err_msg}), code
        if str(user.get("role") or "").strip().lower() != "admin":
            msg = "Access denied: administrator privileges required."
            return jsonify({"success": False, "message": msg, "error": msg}), 403
        return fn(user, *args, **kwargs)

    return wrapper


def _verify_and_consume_privileged_invite(
    *,
    target_role: str,
    email: str,
    invitation_code: str,
) -> tuple[bool, dict, str]:
    """
    Verifies administrator-issued invitation tokens (or explicit env onboarding secrets)
    before allowing Faculty/Mentor or Admin registration. Never permits public self-escalation.
    """
    clean_code = (invitation_code or "").strip()
    if not clean_code:
        role_label = "Administrator" if target_role == "admin" else "Faculty/Mentor"
        return (
            False,
            {},
            f"Registration as {role_label} requires a valid administrator invitation or approval code.",
        )

    # Check explicitly configured onboarding secrets first to avoid an unnecessary DB round-trip
    raw_secret = (
        Config.ADMIN_REGISTRATION_CODE
        if target_role == "admin"
        else Config.FACULTY_REGISTRATION_CODE
    )
    configured_secret = str(raw_secret or "").strip()
    if configured_secret and hmac.compare_digest(clean_code, configured_secret):
        return True, {"approval_source": "configured_onboarding_code"}, ""

    db = get_mongo_db()
    now = datetime.now(timezone.utc)
    if db is not None:
        inv_col = db[Config.MONGODB_COLLECTION_ROLE_INVITATIONS]
        code_hash = hashlib.sha256(clean_code.encode("utf-8")).hexdigest()
        invite = inv_col.find_one({"code_hash": code_hash})
        if invite:
            if invite.get("revoked"):
                return False, {}, "This invitation code has been revoked by an administrator."
            if invite.get("used"):
                return False, {}, "This invitation code has already been used."
            exp = _parse_iso(invite.get("expires_at"))
            if exp and exp < now:
                return False, {}, "This invitation code has expired."
            inv_role = _normalize_registration_role(invite.get("target_role"))
            if not inv_role or _role_group(inv_role) != _role_group(target_role):
                return False, {}, "This invitation code is not valid for the selected role."
            inv_email = normalize_email(invite.get("invited_email") or "")
            if inv_email and inv_email != email:
                return False, {}, "This invitation code is restricted to a different email address."

            consumed = inv_col.find_one_and_update(
                {"_id": invite["_id"], "used": False, "revoked": {"$ne": True}},
                {
                    "$set": {
                        "used": True,
                        "used_at": now.isoformat(),
                        "used_by_email": email,
                    }
                },
            )
            if not consumed:
                return False, {}, "This invitation code has already been redeemed."
            return (
                True,
                {
                    "approval_source": "admin_invitation",
                    "invitation_id": invite.get("invite_id"),
                    "invited_by": invite.get("created_by"),
                },
                "",
            )

    return False, {}, "Invalid or unauthorized invitation code for the selected role."


@auth_bp.route("/api/v1/auth/register", methods=["POST"])
@auth_bp.route("/api/auth/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}

    name = (data.get("name") or "").strip()
    email = normalize_email(data.get("email") or "")
    password = data.get("password") or ""
    raw_role = data.get("role")
    normalized_role = _normalize_registration_role(raw_role)
    invitation_code = (
        data.get("invitation_code")
        or data.get("approval_code")
        or data.get("invite_code")
        or ""
    )
    reg_request_id = str(data.get("registration_request_id") or "").strip()[:64] or None

    if not name or not email or not password:
        return jsonify({"success": False, "message": "All fields (name, email, password) are required."}), 400

    if not normalized_role:
        return jsonify({"success": False, "message": "Invalid role selected. Choose Student, Faculty/Mentor, or Admin."}), 400

    if "@" not in email or "." not in email.split("@")[-1]:
        return jsonify({"success": False, "message": "Please provide a valid email address."}), 400

    if len(password) < 8:
        return jsonify({"success": False, "message": "Password must contain at least 8 characters."}), 400

    def _bind_session(user_doc: dict) -> None:
        session.clear()
        session.permanent = True
        session["user_id"] = str(user_doc["id"])
        session["email"] = user_doc["email"]
        session["role"] = str(user_doc.get("role") or "student").strip().lower()

    try:
        existing_user = user_repo.find_by_email(email)
        if existing_user:
            # Idempotent recovery: if the previous request succeeded server-side after client timeout,
            # allow the exact same registration attempt (matching request ID + verified password) to sign in cleanly.
            if (
                reg_request_id
                and existing_user.get("registration_request_id") == reg_request_id
                and verify_password(password, existing_user.get("password_hash", ""))
            ):
                _bind_session(existing_user)
                return jsonify({
                    "success": True,
                    "already_created": True,
                    "message": "Your account was created successfully. Signed in without creating a duplicate.",
                    "user": _format_user_response(existing_user),
                }), 200
            return jsonify({"success": False, "message": "This email is already registered. Please sign in."}), 409

        extra_meta = {}
        if normalized_role in PRIVILEGED_ROLES:
            ok, invite_meta, err_msg = _verify_and_consume_privileged_invite(
                target_role=normalized_role,
                email=email,
                invitation_code=invitation_code,
            )
            if not ok:
                return jsonify({"success": False, "message": err_msg, "error": err_msg}), 403
            extra_meta = invite_meta

        if reg_request_id:
            extra_meta["registration_request_id"] = reg_request_id

        pw_hash = hash_password(password)
        created = user_repo.create_user(
            name=name,
            email=email,
            password_hash=pw_hash,
            role=normalized_role,
            academic_level=data.get("academic_level", "Undergraduate"),
            skills=data.get("skills") or [],
            extra_metadata=extra_meta,
            skip_email_precheck=True,
        )
        interests = str(data.get("interests") or "").strip()[:300]
        if interests:
            updated = user_repo.update_profile(str(created["id"]), {"interests": interests})
            if updated:
                created = updated

        _bind_session(created)

        return jsonify({
            "success": True,
            "message": f"{created['role'].title()} account created successfully in MongoDB Atlas.",
            "user": _format_user_response(created)
        }), 201

    except DuplicateEmailError:
        if reg_request_id:
            existing_user = user_repo.find_by_email(email)
            if (
                existing_user
                and existing_user.get("registration_request_id") == reg_request_id
                and verify_password(password, existing_user.get("password_hash", ""))
            ):
                _bind_session(existing_user)
                return jsonify({
                    "success": True,
                    "already_created": True,
                    "message": "Your account was created successfully. Signed in without creating a duplicate.",
                    "user": _format_user_response(existing_user),
                }), 200
        return jsonify({"success": False, "message": "This email is already registered. Please sign in."}), 409
    except MONGO_CONNECTIVITY_ERRORS as db_err:
        logger.error(f"MongoDB Atlas unavailable during registration: {db_err}")
        return jsonify({
            "success": False,
            "message": "Database unavailable: MongoDB Atlas connection failed. Cannot register account."
        }), 503
    except ValueError as val_err:
        return jsonify({"success": False, "message": str(val_err)}), 400
    except Exception as exc:
        logger.error(f"Registration error: {exc}", exc_info=True)
        return jsonify({"success": False, "message": "Failed to create account. Please try again."}), 500


@auth_bp.route("/api/v1/auth/login", methods=["POST"])
@auth_bp.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}

    email = normalize_email(data.get("email") or "")
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"success": False, "message": "Email and password are required."}), 400

    try:
        user = user_repo.find_by_email(email)
    except ConnectionError as db_err:
        logger.error(f"MongoDB Atlas unavailable during login: {db_err}")
        return jsonify({
            "success": False,
            "message": "Database unavailable: MongoDB Atlas connection failed."
        }), 503
    except Exception as exc:
        logger.error(f"Login query failure: {exc}")
        return jsonify({"success": False, "message": "Authentication service error."}), 500

    if not user or not verify_password(password, user.get("password_hash", "")):
        return jsonify({"success": False, "message": "Invalid email or password."}), 401

    session.clear()
    session.permanent = True
    session["user_id"] = str(user["id"])
    session["email"] = user["email"]
    session["role"] = str(user.get("role") or "student").strip().lower()

    return jsonify({
        "success": True,
        "message": "Login successful.",
        "user": _format_user_response(user)
    }), 200


@auth_bp.route("/api/v1/auth/me", methods=["GET"])
@auth_bp.route("/api/auth/me", methods=["GET"])
def get_current_user():
    """Restores authenticated user and authoritative MongoDB role on browser refresh."""
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"authenticated": False, "user": None}), 200

    try:
        user = user_repo.find_by_id(str(user_id))
    except ConnectionError as db_err:
        logger.error(f"MongoDB Atlas unavailable during /auth/me: {db_err}")
        return jsonify({
            "authenticated": False,
            "user": None,
            "error": "Database unavailable: MongoDB Atlas connection failed."
        }), 503

    if not user:
        session.clear()
        return jsonify({"authenticated": False, "user": None}), 200

    session["email"] = user.get("email", "")
    session["role"] = str(user.get("role") or "student").strip().lower()

    return jsonify({
        "authenticated": True,
        "user": _format_user_response(user)
    }), 200


@auth_bp.route("/api/v1/auth/profile", methods=["GET", "PUT"])
@auth_bp.route("/api/auth/profile", methods=["GET", "PUT"])
def student_profile_endpoint():
    """Gets or updates the authenticated student's persistent profile (skills, academic_level, interests, last project)."""
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"success": False, "message": "Authentication required."}), 401

    try:
        if request.method == "GET":
            user = user_repo.find_by_id(str(user_id))
            if not user:
                return jsonify({"success": False, "message": "User not found."}), 404
            return jsonify({"success": True, "user": _format_user_response(user)}), 200

        data = request.get_json(silent=True) or {}
        updated = user_repo.update_profile(str(user_id), data)
        if not updated:
            return jsonify({"success": False, "message": "Failed to update student profile."}), 404
        return jsonify({"success": True, "user": _format_user_response(updated)}), 200
    except ConnectionError as db_err:
        return jsonify({"success": False, "message": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Profile update error: {exc}")
        return jsonify({"success": False, "message": "Failed to update profile."}), 500


@auth_bp.route("/api/v1/auth/logout", methods=["POST"])
@auth_bp.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({
        "success": True,
        "message": "Logout successful."
    }), 200


# ============================================================
# Privileged Role Invitations & Approval Requests
# ============================================================

@auth_bp.route("/api/v1/auth/role-requests", methods=["POST"])
def submit_role_request():
    """Allows an authenticated user to request administrator approval for Faculty/Mentor or Admin role."""
    user, err_msg, code = _get_verified_session_user()
    if not user:
        return jsonify({"success": False, "message": err_msg, "error": err_msg}), code

    db = get_mongo_db()
    if db is None:
        return jsonify({"success": False, "message": "MongoDB Atlas unavailable."}), 503

    body = request.get_json(silent=True) or {}
    requested_role = _normalize_registration_role(body.get("requested_role") or body.get("role"))
    if requested_role not in PRIVILEGED_ROLES:
        return jsonify({"success": False, "message": "requested_role must be faculty, mentor, or admin."}), 400

    current_role = str(user.get("role") or "student").strip().lower()
    if current_role == requested_role or (_role_group(current_role) == _role_group(requested_role) and requested_role != "admin"):
        return jsonify({"success": False, "message": f"Account already holds the '{current_role}' role."}), 400

    req_col = db[Config.MONGODB_COLLECTION_ROLE_REQUESTS]
    existing_pending = req_col.find_one(
        {"user_id": str(user["id"]), "requested_role": requested_role, "status": "pending"}
    )
    if existing_pending:
        return jsonify({
            "success": True,
            "message": "An approval request for this role is already pending administrator review.",
            "data": serialize_doc(existing_pending),
        }), 200

    now_iso = datetime.now(timezone.utc).isoformat()
    doc = {
        "request_id": f"rreq_{uuid.uuid4().hex[:12]}",
        "user_id": str(user["id"]),
        "name": user.get("name", ""),
        "email": user.get("email", ""),
        "current_role": current_role,
        "requested_role": requested_role,
        "reason": str(body.get("reason") or "").strip()[:500],
        "status": "pending",
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    req_col.insert_one(doc)
    return jsonify({
        "success": True,
        "message": "Role upgrade request submitted for administrator approval.",
        "data": serialize_doc(doc),
    }), 202


@auth_bp.route("/api/v1/admin/invitations", methods=["GET"])
@_admin_required
def list_role_invitations(_admin_user):
    db = get_mongo_db()
    if db is None:
        return jsonify({"success": False, "message": "MongoDB Atlas unavailable."}), 503
    items = list(
        db[Config.MONGODB_COLLECTION_ROLE_INVITATIONS]
        .find({}, {"code_hash": 0})
        .sort("created_at", -1)
        .limit(100)
    )
    return jsonify({"success": True, "data": serialize_docs(items)}), 200


@auth_bp.route("/api/v1/admin/invitations", methods=["POST"])
@_admin_required
def create_role_invitation(admin_user):
    db = get_mongo_db()
    if db is None:
        return jsonify({"success": False, "message": "MongoDB Atlas unavailable."}), 503

    body = request.get_json(silent=True) or {}
    target_role = _normalize_registration_role(body.get("target_role") or body.get("role"))
    if target_role not in PRIVILEGED_ROLES:
        return jsonify({"success": False, "message": "target_role must be faculty, mentor, or admin."}), 400

    invited_email = normalize_email(body.get("email") or body.get("invited_email") or "")
    try:
        ttl_hours = max(1, min(720, int(body.get("expires_in_hours") or 72)))
    except (TypeError, ValueError):
        return jsonify({"success": False, "message": "expires_in_hours must be an integer."}), 400

    now = datetime.now(timezone.utc)
    prefix = "ADM" if target_role == "admin" else "FAC"
    raw_code = f"AETH-{prefix}-{secrets.token_hex(4).upper()}-{secrets.token_hex(4).upper()}"
    code_hash = hashlib.sha256(raw_code.encode("utf-8")).hexdigest()

    inv_doc = {
        "invite_id": f"inv_{uuid.uuid4().hex[:12]}",
        "code_hash": code_hash,
        "code_prefix": raw_code[:12] + "...",
        "target_role": target_role,
        "invited_email": invited_email or None,
        "used": False,
        "revoked": False,
        "created_by": str(admin_user["id"]),
        "created_by_email": admin_user.get("email", ""),
        "expires_at": (now + timedelta(hours=ttl_hours)).isoformat(),
        "created_at": now.isoformat(),
    }
    db[Config.MONGODB_COLLECTION_ROLE_INVITATIONS].insert_one(inv_doc)
    response_doc = serialize_doc({k: v for k, v in inv_doc.items() if k != "code_hash"})
    response_doc["invitation_code"] = raw_code
    return jsonify({"success": True, "data": response_doc}), 201


@auth_bp.route("/api/v1/admin/invitations/<invite_id>", methods=["DELETE"])
@_admin_required
def revoke_role_invitation(_admin_user, invite_id: str):
    db = get_mongo_db()
    if db is None:
        return jsonify({"success": False, "message": "MongoDB Atlas unavailable."}), 503
    res = db[Config.MONGODB_COLLECTION_ROLE_INVITATIONS].update_one(
        {"invite_id": str(invite_id).strip(), "used": False},
        {"$set": {"revoked": True, "revoked_at": datetime.now(timezone.utc).isoformat()}},
    )
    if res.matched_count == 0:
        return jsonify({"success": False, "message": "Unused invitation not found."}), 404
    return jsonify({"success": True, "message": "Invitation revoked."}), 200


@auth_bp.route("/api/v1/admin/role-requests", methods=["GET"])
@_admin_required
def list_role_requests(_admin_user):
    db = get_mongo_db()
    if db is None:
        return jsonify({"success": False, "message": "MongoDB Atlas unavailable."}), 503
    items = list(db[Config.MONGODB_COLLECTION_ROLE_REQUESTS].find({}).sort("created_at", -1).limit(100))
    return jsonify({"success": True, "data": serialize_docs(items)}), 200


@auth_bp.route("/api/v1/admin/role-requests/<request_id>/decision", methods=["POST"])
@_admin_required
def decide_role_request(admin_user, request_id: str):
    db = get_mongo_db()
    if db is None:
        return jsonify({"success": False, "message": "MongoDB Atlas unavailable."}), 503

    body = request.get_json(silent=True) or {}
    decision = str(body.get("decision") or "").strip().lower()
    if decision not in ("approve", "reject"):
        return jsonify({"success": False, "message": "decision must be 'approve' or 'reject'."}), 400

    req_col = db[Config.MONGODB_COLLECTION_ROLE_REQUESTS]
    req_doc = req_col.find_one({"request_id": str(request_id).strip()})
    if not req_doc:
        return jsonify({"success": False, "message": "Role request not found."}), 404
    if req_doc.get("status") != "pending":
        return jsonify({"success": False, "message": "Role request has already been processed."}), 409

    now_iso = datetime.now(timezone.utc).isoformat()
    new_status = "approved" if decision == "approve" else "rejected"
    if decision == "approve":
        user_repo.update_user_role(str(req_doc["user_id"]), str(req_doc["requested_role"]))

    req_col.update_one(
        {"_id": req_doc["_id"]},
        {
            "$set": {
                "status": new_status,
                "reviewed_by": str(admin_user["id"]),
                "reviewed_at": now_iso,
                "updated_at": now_iso,
            }
        },
    )
    updated = serialize_doc(req_col.find_one({"_id": req_doc["_id"]}))
    return jsonify({"success": True, "data": updated}), 200
