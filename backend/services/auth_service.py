"""Authentication, email verification, password reset, and RBAC services backed by MongoDB Atlas."""

from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from functools import wraps
import hashlib
import re
import secrets
import smtplib
from typing import Any

import bcrypt
from flask import jsonify, session
from pymongo.errors import DuplicateKeyError

from config import Config
from db.mongo import get_db, id_match_candidates

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
ALLOWED_REGISTRATION_ROLES = ("student", "mentor")
ALL_SYSTEM_ROLES = ("student", "mentor", "admin")
SKILL_PROFICIENCIES = ("Beginner", "Intermediate", "Advanced")
VERIFICATION_TTL_HOURS = 24
RESET_TOKEN_TTL_MINUTES = 30


class AuthServiceError(Exception):
    """Domain error for authentication and account management flows."""

    def __init__(self, message: str, status_code: int = 400, extra: dict[str, Any] | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.extra = extra or {}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _hash_token(raw_value: str) -> str:
    return hashlib.sha256(raw_value.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def validate_email_address(raw_email: Any) -> str:
    if not isinstance(raw_email, str) or not raw_email.strip():
        raise AuthServiceError("Email address is required.", 400)
    email = raw_email.strip().lower()
    if not EMAIL_REGEX.match(email):
        raise AuthServiceError("Please enter a valid email address.", 400)
    return email


def validate_password_strength(password: Any, confirm_password: Any = None, require_confirm: bool = True) -> str:
    if not isinstance(password, str) or not password:
        raise AuthServiceError("Password is required.", 400)
    if len(password) < 8:
        raise AuthServiceError("Password must contain at least 8 characters.", 400)
    if len(password.encode("utf-8")) > 72:
        raise AuthServiceError("Password must not exceed 72 bytes.", 400)
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise AuthServiceError("Password must include at least one letter and one number.", 400)
    if require_confirm and password != confirm_password:
        raise AuthServiceError("Passwords do not match.", 400)
    return password


def normalize_technical_skills(raw_skills: Any) -> list[dict[str, str]]:
    """Validate and deduplicate technical skills with proficiency levels."""
    if raw_skills is None:
        return []
    if not isinstance(raw_skills, list):
        raise AuthServiceError("technical_skills must be a list.", 400)

    normalized: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in raw_skills:
        if isinstance(item, str):
            name = item.strip()
            category = "Other"
            proficiency = "Beginner"
        elif isinstance(item, dict):
            name = str(item.get("name") or "").strip()
            category = str(item.get("category") or "Other").strip() or "Other"
            raw_prof = str(item.get("proficiency") or "Beginner").strip().capitalize()
            if raw_prof not in SKILL_PROFICIENCIES:
                raise AuthServiceError(
                    f"Invalid skill proficiency '{raw_prof}'. Choose Beginner, Intermediate, or Advanced.",
                    400,
                )
            proficiency = raw_prof
        else:
            raise AuthServiceError("Each technical skill entry must be an object or string.", 400)

        if not name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        normalized.append(
            {
                "name": name,
                "category": category,
                "proficiency": proficiency,
            }
        )
    return normalized


def serialize_public_user(user_doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(user_doc["_id"]),
        "name": user_doc.get("name", ""),
        "email": user_doc.get("email", ""),
        "role": (user_doc.get("role") or "student").lower(),
        "is_verified": bool(user_doc.get("is_verified", True)),
        "technical_skills": user_doc.get("technical_skills") or [],
    }


def _send_email_if_configured(recipient: str, subject: str, body: str) -> bool:
    """Send email via SMTP when configured; otherwise return False cleanly."""
    if not Config.SMTP_HOST:
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = Config.SMTP_FROM or Config.SMTP_USER or "no-reply@aetheris.edu"
    msg["To"] = recipient
    msg.set_content(body)

    with smtplib.SMTP(Config.SMTP_HOST, Config.SMTP_PORT, timeout=10) as server:
        server.starttls()
        if Config.SMTP_USER and Config.SMTP_PASSWORD:
            server.login(Config.SMTP_USER, Config.SMTP_PASSWORD)
        server.send_message(msg)
    return True


def _dev_tokens_allowed() -> bool:
    return not Config.SMTP_HOST and Config.ALLOW_DEV_AUTH_TOKENS


def register_user(db, payload: dict[str, Any]) -> dict[str, Any]:
    name = (payload.get("name") or "").strip()
    email = validate_email_address(payload.get("email"))
    role = (payload.get("role") or "student").strip().lower()

    if not name:
        raise AuthServiceError("Full name is required.", 400)
    if role not in ALLOWED_REGISTRATION_ROLES:
        raise AuthServiceError("Role must be either Student or Mentor.", 400)

    password = validate_password_strength(
        payload.get("password"),
        payload.get("confirm_password"),
        require_confirm=True,
    )
    technical_skills = normalize_technical_skills(payload.get("technical_skills"))

    now = _utc_now()

    doc = {
        "name": name,
        "email": email,
        "role": role,
        "password_hash": hash_password(password),
        "technical_skills": technical_skills,
        "is_verified": True,
        "verified_at": now,
        "reset_token_hash": None,
        "reset_token_expires_at": None,
        "created_at": now,
        "updated_at": now,
        "last_login_at": None,
    }

    try:
        res = db["users"].insert_one(doc)
    except DuplicateKeyError as exc:
        raise AuthServiceError("This email is already registered.", 409) from exc

    doc["_id"] = res.inserted_id
    return {
        "message": "Account created successfully. You can now sign in.",
        "requires_verification": False,
        "user": serialize_public_user(doc),
    }


def verify_user_email(db, payload: dict[str, Any]) -> dict[str, Any]:
    token = (payload.get("token") or "").strip()
    code = (payload.get("code") or "").strip()
    raw_email = payload.get("email")

    user = None
    if token:
        user = db["users"].find_one({"verification_token_hash": _hash_token(token)})
    elif code and raw_email:
        email = validate_email_address(raw_email)
        user = db["users"].find_one(
            {
                "email": email,
                "verification_code_hash": _hash_token(f"{email}:{code}"),
            }
        )
    else:
        raise AuthServiceError("Provide your email and verification code (or token).", 400)

    if not user:
        raise AuthServiceError("Invalid verification code or token.", 400)

    if user.get("is_verified"):
        return {
            "message": "Email is already verified. You can sign in.",
            "user": serialize_public_user(user),
        }

    expires_at = _as_utc(user.get("verification_expires_at"))
    if expires_at and expires_at < _utc_now():
        raise AuthServiceError("Verification code has expired. Request a new code.", 400)

    now = _utc_now()
    db["users"].update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "is_verified": True,
                "verified_at": now,
                "verification_code_hash": None,
                "verification_token_hash": None,
                "verification_expires_at": None,
                "updated_at": now,
            }
        },
    )
    updated = db["users"].find_one({"_id": user["_id"]})
    return {
        "message": "Email verified successfully. You can now sign in.",
        "user": serialize_public_user(updated),
    }


def resend_verification(db, raw_email: Any) -> dict[str, Any]:
    email = validate_email_address(raw_email)
    user = db["users"].find_one({"email": email})
    if not user:
        raise AuthServiceError("No account found for that email address.", 404)
    if user.get("is_verified"):
        raise AuthServiceError("This email address is already verified.", 400)

    verification_code = f"{secrets.randbelow(900000) + 100000}"
    verification_token = secrets.token_urlsafe(32)
    now = _utc_now()

    db["users"].update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "verification_code_hash": _hash_token(f"{email}:{verification_code}"),
                "verification_token_hash": _hash_token(verification_token),
                "verification_expires_at": now + timedelta(hours=VERIFICATION_TTL_HOURS),
                "updated_at": now,
            }
        },
    )

    email_sent = False
    try:
        email_sent = _send_email_if_configured(
            email,
            "Your new AETHERIS verification code",
            f"Your verification code is: {verification_code}\nToken: {verification_token}",
        )
    except Exception as mail_err:
        print("SMTP resend verification failed:", mail_err)

    response: dict[str, Any] = {
        "message": "A new verification code has been issued.",
        "email_sent": email_sent,
    }
    if _dev_tokens_allowed():
        response["dev_verification_code"] = verification_code
        response["dev_verification_token"] = verification_token
    return response


def login_user(db, payload: dict[str, Any]) -> dict[str, Any]:
    email = validate_email_address(payload.get("email"))
    password = payload.get("password") or ""
    remember_me = bool(payload.get("remember_me", False))

    if not password:
        raise AuthServiceError("Email and password are required.", 400)

    user = db["users"].find_one({"email": email})
    if not user or not verify_password(password, user.get("password_hash", "")):
        raise AuthServiceError("Invalid email or password.", 401)

    now = _utc_now()
    db["users"].update_one(
        {"_id": user["_id"]},
        {"$set": {"last_login_at": now, "updated_at": now}},
    )

    session.clear()
    session["user_id"] = str(user["_id"])
    session["user_role"] = (user.get("role") or "student").lower()
    session["user_email"] = user["email"]
    session.permanent = remember_me

    return {
        "message": "Login successful.",
        "remember_me": remember_me,
        "user": serialize_public_user(user),
    }


def get_session_user_doc(db) -> dict[str, Any]:
    session_user_id = session.get("user_id")
    session_email = session.get("user_email") or session.get("email")

    if not session_user_id and not session_email:
        raise AuthServiceError("Authentication required.", 401)

    or_clauses: list[dict[str, Any]] = []
    if session_user_id is not None and str(session_user_id).strip():
        candidates = id_match_candidates(session_user_id)
        if candidates:
            or_clauses.extend(
                [
                    {"_id": {"$in": candidates}},
                    {"id": {"$in": candidates}},
                    {"legacy_id": {"$in": candidates}},
                ]
            )
    if session_email:
        or_clauses.append({"email": str(session_email).strip().lower()})

    user = db["users"].find_one({"$or": or_clauses}) if or_clauses else None
    if not user:
        raise AuthServiceError("Authenticated session is invalid or expired.", 401)
    return user


def update_user_technical_skills(db, user_doc: dict[str, Any], raw_skills: Any) -> dict[str, Any]:
    """Update the authenticated user's technical skills inside MongoDB `users`."""
    skills = normalize_technical_skills(raw_skills)
    now = _utc_now()
    db["users"].update_one(
        {"_id": user_doc["_id"]},
        {"$set": {"technical_skills": skills, "updated_at": now}},
    )
    updated = db["users"].find_one({"_id": user_doc["_id"]})
    return serialize_public_user(updated)


def request_password_reset(db, raw_email: Any) -> dict[str, Any]:
    email = validate_email_address(raw_email)
    user = db["users"].find_one({"email": email})
    response: dict[str, Any] = {
        "message": "If an account exists for this email, a password reset link/token has been issued."
    }
    if not user:
        return response

    reset_token = secrets.token_urlsafe(24)
    now = _utc_now()
    db["users"].update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "reset_token_hash": _hash_token(reset_token),
                "reset_token_expires_at": now + timedelta(minutes=RESET_TOKEN_TTL_MINUTES),
                "updated_at": now,
            }
        },
    )

    try:
        _send_email_if_configured(
            email,
            "Reset your AETHERIS password",
            (
                f"Hello {user.get('name', 'User')},\n\n"
                f"Use this password reset token within {RESET_TOKEN_TTL_MINUTES} minutes:\n"
                f"{reset_token}"
            ),
        )
    except Exception as mail_err:
        print("SMTP reset password delivery failed:", mail_err)

    if _dev_tokens_allowed():
        response["dev_reset_token"] = reset_token
    return response


def reset_password(db, payload: dict[str, Any]) -> dict[str, Any]:
    token = (payload.get("token") or "").strip()
    if not token:
        raise AuthServiceError("Password reset token is required.", 400)

    new_password = validate_password_strength(
        payload.get("password"),
        payload.get("confirm_password"),
        require_confirm=True,
    )

    user = db["users"].find_one({"reset_token_hash": _hash_token(token)})
    if not user:
        raise AuthServiceError("Invalid or expired password reset token.", 400)

    expires_at = _as_utc(user.get("reset_token_expires_at"))
    if not expires_at or expires_at < _utc_now():
        raise AuthServiceError("Password reset token has expired. Please request a new one.", 400)

    now = _utc_now()
    db["users"].update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "password_hash": hash_password(new_password),
                "reset_token_hash": None,
                "reset_token_expires_at": None,
                "updated_at": now,
            }
        },
    )
    session.clear()
    return {"message": "Password has been reset successfully. Please sign in."}


def require_auth(*allowed_roles: str):
    """Decorator enforcing authenticated Flask session and optional RBAC roles."""

    normalized_roles = tuple(r.lower() for r in allowed_roles) if allowed_roles else ALL_SYSTEM_ROLES

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            try:
                db = get_db()
                user = get_session_user_doc(db)
            except AuthServiceError as err:
                return jsonify({"error": err.message, "message": err.message}), err.status_code

            user_role = (user.get("role") or "student").lower()
            if user_role not in normalized_roles:
                return (
                    jsonify(
                        {
                            "error": "Forbidden: insufficient role permissions.",
                            "message": "Forbidden: insufficient role permissions.",
                        }
                    ),
                    403,
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorator
