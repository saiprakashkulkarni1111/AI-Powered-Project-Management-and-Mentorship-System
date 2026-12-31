import hashlib
import hmac
import os
import re
import secrets
import smtplib
import threading
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from functools import wraps
from typing import Any

import certifi
import jwt
from bson import ObjectId
from dotenv import load_dotenv
from flask import Flask, current_app, g, jsonify, request
from flask_cors import CORS
from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError, OperationFailure, PyMongoError
from werkzeug.security import check_password_hash, generate_password_hash


load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ALLOWED_ROLES = {"student", "faculty", "administrator"}
ALLOWED_RESUME_VISIBILITIES = {"public", "faculty_only", "private"}
OTP_LENGTH = 6
OTP_LIFETIME = timedelta(minutes=5)
OTP_RESEND_DELAY = timedelta(seconds=60)
OTP_MAX_ATTEMPTS = 5


def _is_valid_http_url(value: str) -> bool:
    if not value:
        return True
    lowered = value.lower()
    return lowered.startswith("http://") or lowered.startswith("https://")


def _clean_string_list(value: Any, *, field_label: str, max_items: int, max_length: int = 100):
    if not isinstance(value, list):
        return None, f"{field_label} must be a list of strings."
    if len(value) > max_items:
        return None, f"{field_label} can contain at most {max_items} entries."
    cleaned = []
    for item in value:
        if not isinstance(item, str) or not item.strip() or len(item.strip()) > max_length:
            return (
                None,
                f"{field_label} must contain non-empty strings of at most {max_length} characters.",
            )
        cleaned.append(item.strip())
    return cleaned, None

app = Flask(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalized_email(value: Any) -> str:
    return value.strip().lower() if isinstance(value, str) else ""


def _api_role(value: Any) -> str:
    role = str(value or "").strip().lower()
    role_aliases = {
        "student": "student",
        "faculty": "faculty",
        "mentor": "faculty",
        "teacher": "faculty",
        "admin": "administrator",
        "administrator": "administrator",
        "department_admin": "administrator",
    }
    return role_aliases.get(role, "")


def _public_user(user: dict[str, Any]) -> dict[str, Any]:
    role_titles = {
        "student": "Student Researcher",
        "faculty": "Faculty Advisor",
        "administrator": "Academic Systems Administrator",
    }
    role_badges = {
        "student": "Student",
        "faculty": "Faculty / Mentor",
        "administrator": "System Admin",
    }
    created_at = user.get("created_at")
    return {
        "id": str(user["_id"]),
        "name": user.get("name", ""),
        "full_name": user.get("name", ""),
        "email": user["email"],
        "role": user["role"],
        "role_number": user.get("role_number"),
        "usn": user.get("role_number"),
        "faculty_id": user.get("faculty_id"),
        "admin_id": user.get("admin_id"),
        "created_at": created_at.isoformat() if isinstance(created_at, datetime) else created_at,
        "title": user.get("title", role_titles[user["role"]]),
        "badge": user.get("badge", role_badges[user["role"]]),
        "profile": user.get("profile", {}),
    }


def _issue_access_token(user: dict[str, Any]) -> str:
    now = _utc_now()
    expires_at = now + timedelta(minutes=current_app.config["JWT_ACCESS_TTL_MINUTES"])
    return jwt.encode(
        {
            "sub": str(user["_id"]),
            "role": user["role"],
            "jti": secrets.token_urlsafe(24),
            "iat": now,
            "exp": expires_at,
        },
        current_app.config["JWT_SECRET"],
        algorithm="HS256",
    )


def _session_response(user: dict[str, Any]):
    return jsonify(
        access_token=_issue_access_token(user),
        token_type="Bearer",
        user=_public_user(user),
    )


def _login_identifier_query(identifier: str) -> list[dict[str, Any]]:
    conditions = [
        {"email": _normalized_email(identifier)},
        {"role_number": identifier.strip()},
        {"faculty_id": identifier.strip()},
        {"admin_id": identifier.strip()},
    ]
    if ObjectId.is_valid(identifier):
        conditions.append({"_id": ObjectId(identifier)})
    return conditions


def _otp_digest(user_id: str, code: str) -> str:
    value = f"{user_id}:{code}".encode("utf-8")
    return hmac.new(
        current_app.config["JWT_SECRET"].encode("utf-8"),
        value,
        hashlib.sha256,
    ).hexdigest()


def _send_otp_email(recipient: str, code: str) -> None:
    host = current_app.config["SMTP_HOST"]
    if not host or not current_app.config["SMTP_FROM"]:
        raise RuntimeError("Email delivery is not configured.")

    message = EmailMessage()
    message["Subject"] = "Your Aetheris OS sign-in code"
    message["From"] = current_app.config["SMTP_FROM"]
    message["To"] = recipient
    message.set_content(
        f"Your Aetheris OS administrator sign-in code is {code}. "
        "It expires in five minutes. If you did not request it, ignore this email."
    )

    with smtplib.SMTP(host, current_app.config["SMTP_PORT"], timeout=10) as smtp:
        if current_app.config["SMTP_USE_TLS"]:
            smtp.starttls()
        username = current_app.config["SMTP_USERNAME"]
        if username:
            smtp.login(username, current_app.config["SMTP_PASSWORD"])
        smtp.send_message(message)


AUTH_CACHE_TTL_SECONDS = 15.0


class _AuthCache:
    """Thread-safe short-TTL cache for active user lookups and token checks."""

    def __init__(self, ttl_seconds: float = AUTH_CACHE_TTL_SECONDS):
        self.ttl = ttl_seconds
        self._lock = threading.Lock()
        self._users: dict[str, tuple[float, dict[str, Any]]] = {}
        self._valid_jtis: dict[str, float] = {}
        self._revoked_jtis: set[str] = set()

    def get_user(self, user_key: str) -> dict[str, Any] | None:
        now = time.monotonic()
        with self._lock:
            entry = self._users.get(user_key)
            if entry and entry[0] > now:
                return entry[1]
            self._users.pop(user_key, None)
            return None

    def set_user(self, user_key: str, user: dict[str, Any]) -> None:
        with self._lock:
            self._users[user_key] = (time.monotonic() + self.ttl, user)

    def invalidate_user(self, user_key: str) -> None:
        with self._lock:
            self._users.pop(user_key, None)

    def is_jti_revoked(self, jti: str) -> bool | None:
        now = time.monotonic()
        with self._lock:
            if jti in self._revoked_jtis:
                return True
            exp = self._valid_jtis.get(jti)
            if exp and exp > now:
                return False
            self._valid_jtis.pop(jti, None)
            return None

    def mark_jti_valid(self, jti: str) -> None:
        with self._lock:
            if jti not in self._revoked_jtis:
                self._valid_jtis[jti] = time.monotonic() + self.ttl

    def mark_jti_revoked(self, jti: str) -> None:
        with self._lock:
            self._valid_jtis.pop(jti, None)
            self._revoked_jtis.add(jti)


def auth_required(handler):
    @wraps(handler)
    def wrapped(*args, **kwargs):
        authorization = request.headers.get("Authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            return jsonify(message="Authentication is required."), 401

        try:
            payload = jwt.decode(
                token,
                current_app.config["JWT_SECRET"],
                algorithms=["HS256"],
            )
            user_id = ObjectId(payload["sub"])
            jti = payload["jti"]
        except (jwt.InvalidTokenError, KeyError, TypeError):
            return jsonify(message="The access token is invalid or expired."), 401

        db = current_app.extensions["aetheris_db"]
        cache: _AuthCache | None = current_app.extensions.get("auth_cache")
        revoked_status = cache.is_jti_revoked(jti) if cache else None
        if revoked_status is True:
            return jsonify(message="The access token has been revoked."), 401
        if revoked_status is None:
            if db.revoked_tokens.find_one({"jti": jti}, {"_id": 1}):
                if cache:
                    cache.mark_jti_revoked(jti)
                return jsonify(message="The access token has been revoked."), 401
            if cache:
                cache.mark_jti_valid(jti)

        user_key = str(user_id)
        user = cache.get_user(user_key) if cache else None
        if user is None:
            user = db.users.find_one({"_id": user_id, "status": "active"})
            if not user:
                return jsonify(message="The account is unavailable."), 401
            if cache:
                cache.set_user(user_key, user)

        g.auth_user = user
        g.auth_payload = payload
        return handler(*args, **kwargs)

    return wrapped


def _ensure_index(collection, keys, **kwargs) -> None:
    try:
        collection.create_index(keys, **kwargs)
    except OperationFailure as error:
        if error.code in (85, 86):
            return
        raise


def _create_indexes(db) -> None:
    _ensure_index(db.users, [("email", ASCENDING)], unique=True, name="email_unique")
    _ensure_index(
        db.users,
        [("college_key", ASCENDING), ("role_number_key", ASCENDING)],
        unique=True,
        partialFilterExpression={"role": "student"},
        name="student_role_number_unique_per_college",
    )
    _ensure_index(
        db.users,
        [("faculty_id_key", ASCENDING)],
        unique=True,
        partialFilterExpression={"role": "faculty"},
        name="faculty_id_unique",
    )
    _ensure_index(
        db.auth_otps,
        [("expires_at", ASCENDING)],
        expireAfterSeconds=0,
        name="otp_expiry_ttl",
    )
    _ensure_index(
        db.auth_otps,
        [("user_id", ASCENDING), ("created_at", DESCENDING)],
        name="otp_user_recent",
    )
    _ensure_index(
        db.revoked_tokens,
        [("expires_at", ASCENDING)],
        expireAfterSeconds=0,
        name="revoked_token_expiry_ttl",
    )
    _ensure_index(
        db.revoked_tokens,
        [("jti", ASCENDING)],
        unique=True,
        name="revoked_token_id_unique",
    )
    _ensure_index(
        db.token_usage_logs,
        [("project_id", ASCENDING)],
        name="token_usage_project",
    )
    _ensure_index(
        db.projects,
        [("owner_id", ASCENDING), ("updated_at", DESCENDING)],
        name="projects_owner_updated",
    )
    _ensure_index(
        db.projects,
        [("updated_at", DESCENDING)],
        name="projects_updated",
    )
    _ensure_index(
        db.project_checkins,
        [("project_id", ASCENDING), ("created_at", DESCENDING)],
        name="project_checkin_recent",
    )
    _ensure_index(
        db.project_documents,
        [("project_id", ASCENDING), ("generated_at", DESCENDING)],
        name="project_document_recent",
    )
    _ensure_index(
        db.audit_events,
        [("actor_id", ASCENDING), ("created_at", DESCENDING)],
        name="audit_actor_created",
    )
    _ensure_index(
        db.audit_events,
        [("created_at", DESCENDING)],
        name="audit_created",
    )
    _ensure_index(
        db.users,
        [("role", ASCENDING), ("status", ASCENDING)],
        name="users_role_status",
    )


def init_app(
    flask_app: Flask,
    test_config: dict[str, Any] | None = None,
    mongo_client=None,
) -> Flask:
    flask_app.config.from_mapping(
        MONGODB_URI=os.getenv("MONGODB_URI", ""),
        MONGODB_DATABASE=os.getenv("MONGODB_DATABASE", "aetheris"),
        JWT_SECRET=os.getenv("JWT_SECRET", ""),
        JWT_ACCESS_TTL_MINUTES=int(os.getenv("JWT_ACCESS_TTL_MINUTES", "60")),
        ADMIN_REGISTRATION_CODE=os.getenv("ADMIN_REGISTRATION_CODE", ""),
        CORS_ORIGINS=os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001",
        ),
        SMTP_HOST=os.getenv("SMTP_HOST", ""),
        SMTP_PORT=int(os.getenv("SMTP_PORT", "587")),
        SMTP_USERNAME=os.getenv("SMTP_USERNAME", ""),
        SMTP_PASSWORD=os.getenv("SMTP_PASSWORD", ""),
        SMTP_FROM=os.getenv("SMTP_FROM", ""),
        SMTP_USE_TLS=os.getenv("SMTP_USE_TLS", "true").lower() == "true",
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    if test_config:
        flask_app.config.update(test_config)

    if len(flask_app.config["JWT_SECRET"]) < 32:
        raise RuntimeError("Set JWT_SECRET to a random value at least 32 characters long.")
    if mongo_client is None and not flask_app.config["MONGODB_URI"]:
        raise RuntimeError("Set MONGODB_URI to your MongoDB connection string.")

    client = mongo_client or MongoClient(
        flask_app.config["MONGODB_URI"],
        tlsCAFile=certifi.where(),
    )
    database = client[flask_app.config["MONGODB_DATABASE"]]
    if mongo_client is None:
        try:
            client.admin.command("ping")
        except PyMongoError as error:
            client.close()
            raise RuntimeError("Could not connect to MongoDB. Check MONGODB_URI and database access.") from error

    _create_indexes(database)
    flask_app.extensions["aetheris_mongo_client"] = client
    flask_app.extensions["aetheris_db"] = database
    flask_app.extensions["auth_cache"] = _AuthCache()
    flask_app.extensions["auth_required"] = auth_required

    origins = [
        origin.strip()
        for origin in flask_app.config["CORS_ORIGINS"].split(",")
        if origin.strip()
    ]
    CORS(flask_app, resources={r"/api/v1/*": {"origins": origins}}, max_age=86400)

    from routes.skill_assessment import skill_assessment_bp
    from routes.project_agents import project_agents_bp

    if "skill_assessment" not in flask_app.blueprints:
        flask_app.register_blueprint(skill_assessment_bp)
    if "project_agents" not in flask_app.blueprints:
        flask_app.register_blueprint(project_agents_bp)

    @flask_app.get("/api/v1/health")
    def health():
        try:
            database.command("ping")
        except PyMongoError:
            current_app.logger.exception("MongoDB health check failed")
            return jsonify(status="error", database="unavailable"), 503
        return jsonify(status="ok", database="connected")

    @flask_app.post("/api/v1/auth/register")
    def register():
        body = request.get_json(silent=True) or {}
        role = _api_role(body.get("role"))
        if role not in {"student", "administrator"}:
            return jsonify(message="Only student and institution administrator registration is available."), 400

        password = body.get("password")
        if not isinstance(password, str) or len(password) < 8:
            return jsonify(message="Password must be at least 8 characters long."), 400

        email = _normalized_email(body.get("email") if role == "student" else body.get("manager_email"))
        if not EMAIL_PATTERN.fullmatch(email):
            return jsonify(message="Enter a valid institutional email address."), 400

        if role == "student":
            name = str(body.get("full_name", "")).strip()
            role_number = str(body.get("role_number") or body.get("usn") or "").strip()
            college_name = str(body.get("college_name", "")).strip()
            department = str(body.get("department", "")).strip()
            program = str(body.get("program", "")).strip()
            academic_year = str(body.get("academic_year", "")).strip()
            semester = str(body.get("semester", "")).strip()
            if not academic_year and semester:
                academic_year = semester
            if not semester and academic_year:
                semester = academic_year
            skills = body.get("skills")
            required_values = (name, role_number, college_name, department, program, semester or academic_year)
            if not all(required_values):
                return jsonify(message="Complete all required student and institution fields."), 400
            if not isinstance(skills, list) or not skills or any(not isinstance(skill, str) for skill in skills):
                return jsonify(message="Add at least one valid skill."), 400
            if len(skills) > 50 or any(len(skill.strip()) > 100 for skill in skills):
                return jsonify(message="Skills must be under 100 characters each, with at most 50 entries."), 400
            if len(name) > 120 or len(college_name) > 180 or len(semester) > 30:
                return jsonify(message="Name, college name, or semester value is too long."), 400

            raw_interests = body.get("interests", [])
            if raw_interests is None:
                raw_interests = []
            interests, interests_error = _clean_string_list(
                raw_interests, field_label="Interests", max_items=25, max_length=100
            )
            if interests_error:
                return jsonify(message=interests_error), 400

            address = body.get("address", "")
            country = body.get("country", "")
            state = body.get("state", "")
            city = body.get("city", "")
            linkedin_url = body.get("linkedin_url", "")
            github_url = body.get("github_url", "")
            portfolio_url = body.get("portfolio_url", "")
            bio = body.get("bio", "")
            resume_url = body.get("resume_url", "")
            resume_visibility = body.get("resume_visibility", "faculty_only")
            if resume_visibility is None or resume_visibility == "":
                resume_visibility = "faculty_only"

            string_limits = (
                ("address", address, 300),
                ("country", country, 80),
                ("state", state, 80),
                ("city", city, 80),
                ("linkedin_url", linkedin_url, 200),
                ("github_url", github_url, 200),
                ("portfolio_url", portfolio_url, 200),
                ("bio", bio, 400),
                ("resume_url", resume_url, 500),
            )
            for field_name, field_value, max_len in string_limits:
                if not isinstance(field_value, str) or len(field_value.strip()) > max_len:
                    return (
                        jsonify(
                            message=f"{field_name.replace('_', ' ').capitalize()} must be a string of at most {max_len} characters."
                        ),
                        400,
                    )

            for url_label, url_value in (
                ("LinkedIn URL", linkedin_url.strip()),
                ("GitHub URL", github_url.strip()),
                ("Portfolio URL", portfolio_url.strip()),
                ("Resume URL", resume_url.strip()),
            ):
                if not _is_valid_http_url(url_value):
                    return jsonify(message=f"{url_label} must start with http:// or https://."), 400

            if not isinstance(resume_visibility, str) or resume_visibility not in ALLOWED_RESUME_VISIBILITIES:
                return jsonify(message="Resume visibility must be public, faculty_only, or private."), 400

            user = {
                "role": "student",
                "name": name,
                "email": email,
                "college_key": college_name.casefold(),
                "role_number": role_number,
                "role_number_key": role_number.casefold(),
                "status": "active",
                "password_hash": generate_password_hash(password),
                "profile": {
                    "college_name": college_name,
                    "department": department,
                    "program": program,
                    "academic_year": academic_year,
                    "semester": semester,
                    "address": address.strip(),
                    "country": country.strip(),
                    "state": state.strip(),
                    "city": city.strip(),
                    "phone": str(body.get("phone", "")).strip(),
                    "bio": bio.strip(),
                    "skills": [skill.strip() for skill in skills if skill.strip()],
                    "interests": interests,
                    "linkedin_url": linkedin_url.strip(),
                    "github_url": github_url.strip(),
                    "portfolio_url": portfolio_url.strip(),
                    "resume_visibility": resume_visibility,
                    "resume_url": resume_url.strip(),
                },
                "created_at": _utc_now(),
            }
        else:
            college_name = str(body.get("college_name", "")).strip()
            college_code = str(body.get("college_code", "")).strip()
            college_address = str(body.get("college_address", "")).strip()
            manager_name = str(body.get("manager_name", "")).strip()
            configured_code = current_app.config["ADMIN_REGISTRATION_CODE"]
            if not configured_code:
                return jsonify(message="Administrator registration is not configured on the server."), 503
            if not hmac.compare_digest(college_code, configured_code):
                return jsonify(message="The institution registration code is not valid."), 403
            if not all((college_name, college_address, manager_name)):
                return jsonify(message="Complete all required institution administrator fields."), 400
            if len(college_name) > 180 or len(college_address) > 500 or len(manager_name) > 120:
                return jsonify(message="Institution or manager information is too long."), 400

            user = {
                "role": "administrator",
                "name": manager_name,
                "email": email,
                "admin_id": secrets.token_urlsafe(12),
                "status": "active",
                "password_hash": generate_password_hash(password),
                "profile": {
                    "college_name": college_name,
                    "college_address": college_address,
                    "phone": str(body.get("manager_phone", "")).strip(),
                },
                "created_at": _utc_now(),
            }

        try:
            user_id = database.users.insert_one(user).inserted_id
        except DuplicateKeyError:
            return jsonify(message="An account with this email or student role number already exists."), 409

        user["_id"] = user_id
        return _session_response(user), 201

    @flask_app.post("/api/v1/auth/login")
    def login():
        body = request.get_json(silent=True) or {}
        identifier = str(body.get("identifier") or body.get("email") or "").strip()
        role = _api_role(body.get("role"))
        if not identifier or role not in ALLOWED_ROLES:
            return jsonify(message="Enter an account identifier and select a valid portal."), 400

        user = database.users.find_one(
            {
                "role": role,
                "status": "active",
                "$or": _login_identifier_query(identifier),
            }
        )
        if not user:
            return (
                jsonify(
                    message="No account found with those details.",
                    code="ACCOUNT_NOT_FOUND",
                ),
                401,
            )

        otp = body.get("otp")
        if otp:
            if role != "administrator" or not isinstance(otp, str) or not otp.isdigit() or len(otp) != OTP_LENGTH:
                return jsonify(message="The administrator verification code is invalid."), 401
            now = _utc_now()
            otp_record = database.auth_otps.find_one(
                {
                    "user_id": str(user["_id"]),
                    "used": False,
                    "failed_attempts": {"$lt": OTP_MAX_ATTEMPTS},
                    "expires_at": {"$gt": now},
                },
                sort=[("created_at", DESCENDING)],
            )
            if not otp_record or not hmac.compare_digest(
                otp_record["code_hash"],
                _otp_digest(str(user["_id"]), otp),
            ):
                if otp_record:
                    database.auth_otps.update_one(
                        {"_id": otp_record["_id"], "used": False},
                        {"$inc": {"failed_attempts": 1}},
                    )
                return jsonify(message="The administrator verification code is invalid or expired."), 401

            consumed = database.auth_otps.update_one(
                {
                    "_id": otp_record["_id"],
                    "used": False,
                    "code_hash": otp_record["code_hash"],
                    "expires_at": {"$gt": now},
                },
                {"$set": {"used": True}},
            )
            if consumed.modified_count != 1:
                return jsonify(message="The administrator verification code has already been used."), 401
        else:
            password = body.get("password")
            if not isinstance(password, str) or not check_password_hash(user["password_hash"], password):
                return (
                    jsonify(
                        message="Invalid email or password.",
                        code="INVALID_CREDENTIALS",
                    ),
                    401,
                )

        return _session_response(user)

    @flask_app.post("/api/v1/auth/otp/request")
    def request_otp():
        body = request.get_json(silent=True) or {}
        identifier = str(body.get("identifier") or "").strip()
        role = _api_role(body.get("role"))
        if not identifier or role != "administrator":
            return jsonify(message="Enter an administrator email or ID."), 400

        user = database.users.find_one(
            {
                "role": "administrator",
                "status": "active",
                "$or": _login_identifier_query(identifier),
            }
        )
        if not user:
            return jsonify(message="If this administrator account is eligible, a sign-in code will be sent."), 200

        now = _utc_now()
        recent_otp = database.auth_otps.find_one(
            {"user_id": str(user["_id"])},
            sort=[("created_at", DESCENDING)],
        )
        if recent_otp:
            created_at = recent_otp["created_at"]
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            if now - created_at < OTP_RESEND_DELAY:
                return jsonify(message="Please wait before requesting another sign-in code."), 429

        code = f"{secrets.randbelow(10 ** OTP_LENGTH):0{OTP_LENGTH}d}"
        otp_record = {
            "user_id": str(user["_id"]),
            "code_hash": _otp_digest(str(user["_id"]), code),
            "created_at": now,
            "expires_at": now + OTP_LIFETIME,
            "failed_attempts": 0,
            "used": False,
        }
        otp_id = database.auth_otps.insert_one(otp_record).inserted_id
        try:
            _send_otp_email(user["email"], code)
        except (OSError, smtplib.SMTPException, RuntimeError) as error:
            database.auth_otps.delete_one({"_id": otp_id})
            current_app.logger.error("Unable to deliver administrator OTP: %s", error)
            return jsonify(message="Email delivery is not configured or is temporarily unavailable."), 503

        return jsonify(message="If this administrator account is eligible, a sign-in code has been sent."), 200

    @flask_app.get("/api/v1/auth/me")
    @auth_required
    def current_user():
        return jsonify(user=_public_user(g.auth_user))

    @flask_app.patch("/api/v1/auth/profile")
    @auth_required
    def update_profile():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify(message="Provide profile fields as a JSON object."), 400

        common_fields = {
            "full_name": ("name", 120),
            "phone": ("profile.phone", 30),
            "bio": ("profile.bio", 400),
            "github_url": ("profile.github_url", 200),
            "linkedin_url": ("profile.linkedin_url", 200),
            "portfolio_url": ("profile.portfolio_url", 200),
            "avatar_accent": ("profile.avatar_accent", None),
        }
        role_fields = {
            "student": {
                "department": ("profile.department", 120),
                "program": ("profile.program", 120),
                "academic_year": ("profile.academic_year", 30),
                "semester": ("profile.semester", 30),
                "specialization": ("profile.specialization", 120),
                "address": ("profile.address", 300),
                "country": ("profile.country", 80),
                "state": ("profile.state", 80),
                "city": ("profile.city", 80),
                "skills": ("profile.skills", None),
                "interests": ("profile.interests", None),
                "resume_visibility": ("profile.resume_visibility", None),
                "resume_url": ("profile.resume_url", 500),
            },
            "faculty": {
                "department": ("profile.department", 120),
                "designation": ("profile.designation", 120),
                "research_areas": ("profile.research_areas", None),
            },
            "administrator": {
                "college_address": ("profile.college_address", 500),
                "designation": ("profile.designation", 120),
            },
        }
        allowed_fields = {**common_fields, **role_fields[g.auth_user["role"]]}
        unsupported_fields = set(body) - set(allowed_fields)
        if unsupported_fields:
            return jsonify(message="One or more profile fields cannot be updated."), 400
        if not body:
            return jsonify(message="Provide at least one profile field to update."), 400

        update_doc = {}
        for field, value in body.items():
            path, max_length = allowed_fields[field]
            if field == "full_name":
                if (
                    not isinstance(value, str)
                    or len(value) > max_length
                    or len(value.strip()) < 2
                ):
                    return jsonify(message="Full name must be between 2 and 120 characters."), 400
                value = value.strip()
            elif field == "avatar_accent":
                if not isinstance(value, str) or value not in {
                    "cyan",
                    "emerald",
                    "amber",
                    "violet",
                    "pink",
                }:
                    return jsonify(message="Choose a valid avatar accent."), 400
            elif field == "resume_visibility":
                if not isinstance(value, str) or value not in ALLOWED_RESUME_VISIBILITIES:
                    return jsonify(message="Resume visibility must be public, faculty_only, or private."), 400
            elif field == "interests":
                cleaned_interests, interests_error = _clean_string_list(
                    value, field_label="Interests", max_items=25, max_length=100
                )
                if interests_error:
                    return jsonify(message=interests_error), 400
                value = cleaned_interests
            elif field in {"github_url", "linkedin_url", "portfolio_url", "resume_url"}:
                if not isinstance(value, str) or len(value) > max_length:
                    return jsonify(message=f"{field.replace('_', ' ').capitalize()} must be a string of at most {max_length} characters."), 400
                value = value.strip()
                if not _is_valid_http_url(value):
                    return jsonify(message=f"{field.replace('_', ' ').capitalize()} must start with http:// or https://."), 400
            elif field == "skills":
                if (
                    not isinstance(value, list)
                    or len(value) > 50
                    or any(
                        not isinstance(skill, str)
                        or not skill.strip()
                        or len(skill) > 100
                        for skill in value
                    )
                ):
                    return jsonify(message="Skills must contain up to 50 non-empty strings of at most 100 characters."), 400
                value = [skill.strip() for skill in value]
            elif field == "research_areas":
                if not isinstance(value, list) or len(value) > 25 or any(
                    not isinstance(area, str) for area in value
                ):
                    return jsonify(message="Research areas must be a list of up to 25 strings."), 400
                value = [area.strip() for area in value]
            else:
                if not isinstance(value, str) or len(value) > max_length:
                    return jsonify(message=f"{field.replace('_', ' ').capitalize()} must be a string of at most {max_length} characters."), 400
                value = value.strip()
            update_doc[path] = value

        updated_user = database.users.find_one_and_update(
            {"_id": g.auth_user["_id"]},
            {"$set": update_doc},
            return_document=ReturnDocument.AFTER,
        )
        if updated_user is None:
            return jsonify(message="User account not found."), 404
        cache = current_app.extensions.get("auth_cache")
        if cache:
            cache.set_user(str(updated_user["_id"]), updated_user)
        return jsonify(user=_public_user(updated_user), message="Profile updated.")

    @flask_app.post("/api/v1/auth/logout")
    @auth_required
    def logout():
        database.revoked_tokens.insert_one(
            {
                "jti": g.auth_payload["jti"],
                "expires_at": datetime.fromtimestamp(g.auth_payload["exp"], timezone.utc),
            }
        )
        cache = current_app.extensions.get("auth_cache")
        if cache:
            cache.mark_jti_revoked(g.auth_payload["jti"])
        return jsonify(message="Signed out."), 200

    @flask_app.post("/api/v1/admin/faculty")
    @auth_required
    def provision_faculty():
        if g.auth_user["role"] != "administrator":
            return jsonify(message="Administrator access is required."), 403

        body = request.get_json(silent=True) or {}
        name = str(body.get("full_name", "")).strip()
        email = _normalized_email(body.get("email"))
        faculty_id = str(body.get("faculty_id", "")).strip()
        password = body.get("password")
        if not all((name, faculty_id)) or not EMAIL_PATTERN.fullmatch(email):
            return jsonify(message="Provide a faculty name, valid email, and faculty ID."), 400
        if not isinstance(password, str) or len(password) < 8:
            return jsonify(message="Password must be at least 8 characters long."), 400

        faculty = {
            "role": "faculty",
            "name": name,
            "email": email,
            "faculty_id": faculty_id,
            "faculty_id_key": faculty_id.casefold(),
            "status": "active",
            "password_hash": generate_password_hash(password),
            "profile": {
                "department": str(body.get("department", "")).strip(),
                "college_name": g.auth_user.get("profile", {}).get("college_name", ""),
            },
            "created_at": _utc_now(),
        }
        try:
            inserted_id = database.users.insert_one(faculty).inserted_id
        except DuplicateKeyError:
            return jsonify(message="A user with this email or faculty ID already exists."), 409
        faculty["_id"] = inserted_id
        return jsonify(user=_public_user(faculty)), 201

    @flask_app.errorhandler(PyMongoError)
    def handle_database_error(error):
        current_app.logger.exception("MongoDB request failed")
        return jsonify(message="The database is temporarily unavailable. Please try again."), 503

    @flask_app.errorhandler(413)
    def handle_request_too_large(_error):
        return jsonify(message="The request is too large."), 413

    return flask_app


def create_app(test_config: dict[str, Any] | None = None, mongo_client=None) -> Flask:
    instance = Flask(__name__)
    return init_app(instance, test_config=test_config, mongo_client=mongo_client)


if os.getenv("MONGODB_URI") and len(os.getenv("JWT_SECRET", "")) >= 32:
    init_app(app)


if __name__ == "__main__":
    if "aetheris_db" not in app.extensions:
        init_app(app)
    app.run(host="127.0.0.1", port=5000, debug=False)