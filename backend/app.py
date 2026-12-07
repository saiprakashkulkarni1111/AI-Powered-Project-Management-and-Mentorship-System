import hashlib
import hmac
import os
import re
import secrets
import smtplib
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
from pymongo.errors import DuplicateKeyError, PyMongoError
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash


load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ALLOWED_ROLES = {"student", "faculty", "administrator"}
ALLOWED_ACCENTS = {"cyan", "emerald", "amber", "violet", "pink"}
OTP_LENGTH = 6
OTP_LIFETIME = timedelta(minutes=5)
OTP_RESEND_DELAY = timedelta(seconds=60)
OTP_MAX_ATTEMPTS = 5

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
    created_at_iso = (
        created_at.isoformat() if isinstance(created_at, datetime) else str(created_at or "")
    )
    return {
        "id": str(user["_id"]),
        "name": user.get("name", ""),
        "full_name": user.get("name", ""),
        "email": user["email"],
        "role": user["role"],
        "role_number": user.get("role_number", ""),
        "faculty_id": user.get("faculty_id", ""),
        "admin_id": user.get("admin_id", ""),
        "title": user.get("title", role_titles.get(user["role"], "Academic User")),
        "badge": user.get("badge", role_badges.get(user["role"], "Member")),
        "profile": user.get("profile", {}),
        "created_at": created_at_iso,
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
        except (jwt.InvalidTokenError, KeyError, TypeError):
            return jsonify(message="The access token is invalid or expired."), 401

        db = current_app.extensions["aetheris_db"]
        if db.revoked_tokens.find_one({"jti": payload["jti"]}):
            return jsonify(message="The access token has been revoked."), 401

        user = db.users.find_one({"_id": user_id, "status": "active"})
        if not user:
            return jsonify(message="The account is unavailable."), 401

        g.auth_user = user
        g.auth_payload = payload
        return handler(*args, **kwargs)

    return wrapped


def _create_indexes(db) -> None:
    db.users.create_index([("email", ASCENDING)], unique=True, name="email_unique")
    db.users.create_index(
        [("college_key", ASCENDING), ("role_number_key", ASCENDING)],
        unique=True,
        partialFilterExpression={"role": "student"},
        name="student_role_number_unique_per_college",
    )
    db.users.create_index(
        [("faculty_id_key", ASCENDING)],
        unique=True,
        partialFilterExpression={"role": "faculty"},
        name="faculty_id_unique",
    )
    db.auth_otps.create_index(
        [("expires_at", ASCENDING)],
        expireAfterSeconds=0,
        name="otp_expiry_ttl",
    )
    db.auth_otps.create_index(
        [("user_id", ASCENDING), ("created_at", DESCENDING)],
        name="otp_user_recent",
    )
    db.revoked_tokens.create_index(
        [("expires_at", ASCENDING)],
        expireAfterSeconds=0,
        name="revoked_token_expiry_ttl",
    )
    db.revoked_tokens.create_index(
        [("jti", ASCENDING)],
        unique=True,
        name="revoked_token_id_unique",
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
    flask_app.extensions["auth_required"] = auth_required

    origins = [
        origin.strip()
        for origin in flask_app.config["CORS_ORIGINS"].split(",")
        if origin.strip()
    ]
    CORS(flask_app, resources={r"/api/v1/*": {"origins": origins}})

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
            name = body.get("full_name", "").strip()
            role_number = body.get("role_number", "").strip()
            college_name = body.get("college_name", "").strip()
            department = body.get("department", "").strip()
            program = body.get("program", "").strip()
            academic_year = str(body.get("academic_year", "")).strip()
            skills = body.get("skills")
            required_values = (name, role_number, college_name, department, program, academic_year)
            if not all(required_values):
                return jsonify(message="Complete all required student and institution fields."), 400
            if not isinstance(skills, list) or not skills or any(not isinstance(skill, str) for skill in skills):
                return jsonify(message="Add at least one valid skill."), 400
            if len(skills) > 50 or any(len(skill.strip()) > 100 for skill in skills):
                return jsonify(message="Skills must be under 100 characters each, with at most 50 entries."), 400
            if len(name) > 120 or len(college_name) > 180:
                return jsonify(message="Name or college name is too long."), 400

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
                    "phone": str(body.get("phone", "")).strip(),
                    "skills": [skill.strip() for skill in skills if skill.strip()],
                    "avatar_accent": "cyan",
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
                    "avatar_accent": "cyan",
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
            return jsonify(message="The account could not be authenticated."), 401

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
                return jsonify(message="The account could not be authenticated."), 401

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
        body = request.get_json(silent=True) or {}
        role = g.auth_user["role"]
        update_doc: dict[str, Any] = {"updated_at": _utc_now()}

        if "full_name" in body:
            full_name = str(body.get("full_name") or "").strip()
            if len(full_name) < 2 or len(full_name) > 120:
                return jsonify(message="Full name must be between 2 and 120 characters."), 400
            update_doc["name"] = full_name

        common_string_limits = {
            "phone": 30,
            "bio": 400,
            "github_url": 200,
            "linkedin_url": 200,
            "portfolio_url": 200,
        }
        for field, max_len in common_string_limits.items():
            if field in body:
                val = str(body.get(field) or "").strip()
                if len(val) > max_len:
                    return jsonify(message=f"{field} exceeds maximum length of {max_len} characters."), 400
                update_doc[f"profile.{field}"] = val

        if "avatar_accent" in body:
            accent = str(body.get("avatar_accent") or "").strip().lower()
            if accent not in ALLOWED_ACCENTS:
                return jsonify(message="Invalid avatar accent color."), 400
            update_doc["profile.avatar_accent"] = accent

        if role == "student":
            student_fields = {
                "department": 120,
                "program": 120,
                "academic_year": 30,
                "specialization": 120,
            }
            for field, max_len in student_fields.items():
                if field in body:
                    val = str(body.get(field) or "").strip()
                    if len(val) > max_len:
                        return jsonify(message=f"{field} exceeds maximum length of {max_len} characters."), 400
                    update_doc[f"profile.{field}"] = val

            if "skills" in body:
                raw_skills = body.get("skills")
                if not isinstance(raw_skills, list):
                    return jsonify(message="Skills must be provided as a list."), 400
                cleaned_skills = [str(s).strip() for s in raw_skills if str(s).strip()]
                if len(cleaned_skills) > 50 or any(len(s) > 100 for s in cleaned_skills):
                    return jsonify(message="Provide up to 50 skills, each under 100 characters."), 400
                update_doc["profile.skills"] = cleaned_skills

        elif role == "faculty":
            faculty_fields = {
                "department": 120,
                "designation": 120,
            }
            for field, max_len in faculty_fields.items():
                if field in body:
                    val = str(body.get(field) or "").strip()
                    if len(val) > max_len:
                        return jsonify(message=f"{field} exceeds maximum length of {max_len} characters."), 400
                    update_doc[f"profile.{field}"] = val

            if "research_areas" in body:
                raw_areas = body.get("research_areas")
                if not isinstance(raw_areas, list):
                    return jsonify(message="Research areas must be provided as a list."), 400
                cleaned_areas = [str(a).strip() for a in raw_areas if str(a).strip()]
                if len(cleaned_areas) > 25 or any(len(a) > 100 for a in cleaned_areas):
                    return jsonify(message="Provide up to 25 research areas, each under 100 characters."), 400
                update_doc["profile.research_areas"] = cleaned_areas

        elif role == "administrator":
            admin_fields = {
                "college_address": 500,
                "designation": 120,
            }
            for field, max_len in admin_fields.items():
                if field in body:
                    val = str(body.get(field) or "").strip()
                    if len(val) > max_len:
                        return jsonify(message=f"{field} exceeds maximum length of {max_len} characters."), 400
                    update_doc[f"profile.{field}"] = val

        updated_user = database.users.find_one_and_update(
            {"_id": g.auth_user["_id"]},
            {"$set": update_doc},
            return_document=ReturnDocument.AFTER,
        )
        if not updated_user:
            return jsonify(message="User account not found."), 404

        return jsonify(user=_public_user(updated_user), message="Profile updated."), 200

    @flask_app.post("/api/v1/auth/logout")
    @auth_required
    def logout():
        database.revoked_tokens.insert_one(
            {
                "jti": g.auth_payload["jti"],
                "expires_at": datetime.fromtimestamp(g.auth_payload["exp"], timezone.utc),
            }
        )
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
                "avatar_accent": "emerald",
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

    @flask_app.errorhandler(Exception)
    def handle_unexpected_error(error):
        if isinstance(error, HTTPException):
            return jsonify(message=error.description or str(error)), error.code or 500
        current_app.logger.exception("Unhandled API error")
        return jsonify(
            message=f"{type(error).__name__}: {error}",
            error=type(error).__name__,
        ), 500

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
