import hashlib
import hmac
import os
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from functools import wraps
from typing import Any

import jwt
from bson import ObjectId
from flask import Flask, current_app, g, jsonify, request, session
from flask_cors import CORS
from dotenv import load_dotenv
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.errors import DuplicateKeyError, PyMongoError
from werkzeug.security import check_password_hash, generate_password_hash

from db.mongo import (
    MongoConfigError,
    diagnose_mongo_connection,
    format_mongo_error_message,
    get_db,
    is_mongo_connection_error,
)
from routes.auth import auth_bp
from routes.milestone_timeline import milestone_timeline_bp
from routes.skill_assessment import skill_assessment_bp
from services.auth_service import (
    AuthServiceError,
    get_session_user_doc,
    login_user as session_login_user,
    serialize_public_user,
)


ALLOWED_ROLES = {"student", "faculty", "administrator"}
OTP_LENGTH = 6
OTP_LIFETIME = timedelta(minutes=5)
OTP_RESEND_DELAY = timedelta(seconds=60)
OTP_MAX_ATTEMPTS = 5


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalized_email(value: Any) -> str:
    return value.strip().lower() if isinstance(value, str) else ""


def _is_valid_email(value: str) -> bool:
    if len(value) > 254 or any(character.isspace() for character in value):
        return False

    local, separator, domain = value.partition("@")
    if not separator or not local or len(local) > 64 or not domain or "@" in domain:
        return False

    labels = domain.split(".")
    return len(labels) >= 2 and all(0 < len(label) <= 63 for label in labels)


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
    return {
        "id": str(user["_id"]),
        "name": user.get("name", ""),
        "full_name": user.get("name", ""),
        "email": user["email"],
        "role": user["role"],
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


def create_app(test_config: dict[str, Any] | None = None, mongo_client=None) -> Flask:
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

    app = Flask(__name__)
    app.config.from_mapping(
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
        app.config.update(test_config)

    if len(app.config["JWT_SECRET"]) < 32:
        raise RuntimeError("Set JWT_SECRET to a random value at least 32 characters long.")
    app.config["SECRET_KEY"] = app.config.get("SECRET_KEY") or app.config["JWT_SECRET"]
    if mongo_client is None and not app.config["MONGODB_URI"]:
        raise RuntimeError("Set MONGODB_URI to your MongoDB connection string.")

    client = mongo_client or MongoClient(app.config["MONGODB_URI"])
    database = client[app.config["MONGODB_DATABASE"]]
    if mongo_client is None:
        try:
            client.admin.command("ping")
        except PyMongoError as error:
            client.close()
            raise RuntimeError("Could not connect to MongoDB. Check MONGODB_URI and database access.") from error

    _create_indexes(database)
    app.extensions["aetheris_mongo_client"] = client
    app.extensions["aetheris_db"] = database

    app.register_blueprint(milestone_timeline_bp)
    app.register_blueprint(skill_assessment_bp)

    @app.before_request
    def authenticate_milestone_requests():
        if request.blueprint != milestone_timeline_bp.name:
            return None
        if not request.headers.get("Authorization") and session.get("user_id"):
            return None

        @auth_required
        def authenticate():
            return None

        return authenticate()

    origins = [
        origin.strip()
        for origin in app.config["CORS_ORIGINS"].split(",")
        if origin.strip()
    ]
    CORS(app, resources={r"/api/v1/*": {"origins": origins}}, supports_credentials=True)

    @app.get("/api/v1/health")
    def health():
        try:
            database.command("ping")
        except PyMongoError:
            current_app.logger.exception("MongoDB health check failed")
            return jsonify(status="error", database="unavailable"), 503
        return jsonify(status="ok", database="connected")

    @app.get("/api/v1/health/db")
    def db_health():
        diagnostics = diagnose_mongo_connection(run_ping=True)
        return jsonify(diagnostics), 200 if diagnostics.get("ping_ok") else 503

    @app.post("/api/v1/auth/register")
    def register():
        body = request.get_json(silent=True) or {}
        role = _api_role(body.get("role"))
        if role not in {"student", "administrator"}:
            return jsonify(message="Only student and institution administrator registration is available."), 400

        password = body.get("password")
        if not isinstance(password, str) or len(password) < 8:
            return jsonify(message="Password must be at least 8 characters long."), 400

        email = _normalized_email(body.get("email") if role == "student" else body.get("manager_email"))
        if not _is_valid_email(email):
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
        session["user_id"] = str(user_id)
        session["email"] = user["email"]
        return _session_response(user), 201

    @app.post("/api/v1/auth/login")
    def login():
        body = request.get_json(silent=True) or {}
        if not body.get("role"):
            try:
                return jsonify(session_login_user(get_db(), body)), 200
            except AuthServiceError as error:
                return jsonify(error=error.message, message=error.message), error.status_code
            except MongoConfigError:
                message = "Database is unavailable."
                return jsonify(error=message, message=message), 503
            except PyMongoError as error:
                if is_mongo_connection_error(error):
                    message = format_mongo_error_message(error)
                    return jsonify(error=message, message=message), 503
                return jsonify(error="Database error occurred.", message="Database error occurred."), 500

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

        session.clear()
        session["user_id"] = str(user["_id"])
        session["email"] = user["email"]
        return _session_response(user)

    @app.post("/api/v1/auth/otp/request")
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

    @app.get("/api/v1/auth/me")
    def current_user():
        if request.headers.get("Authorization"):
            @auth_required
            def jwt_current_user():
                return jsonify(user=_public_user(g.auth_user))

            return jwt_current_user()

        try:
            return jsonify(user=serialize_public_user(get_session_user_doc(get_db())))
        except AuthServiceError as error:
            return jsonify(error=error.message, message=error.message), error.status_code

    @app.post("/api/v1/auth/logout")
    def logout():
        if request.headers.get("Authorization"):
            @auth_required
            def revoke_token():
                database.revoked_tokens.insert_one(
                    {
                        "jti": g.auth_payload["jti"],
                        "expires_at": datetime.fromtimestamp(g.auth_payload["exp"], timezone.utc),
                    }
                )
                session.clear()
                return jsonify(message="Signed out."), 200

            return revoke_token()

        session.clear()
        return jsonify(message="Signed out."), 200

    @app.post("/api/v1/admin/faculty")
    @auth_required
    def provision_faculty():
        if g.auth_user["role"] != "administrator":
            return jsonify(message="Administrator access is required."), 403

        body = request.get_json(silent=True) or {}
        name = str(body.get("full_name", "")).strip()
        email = _normalized_email(body.get("email"))
        faculty_id = str(body.get("faculty_id", "")).strip()
        password = body.get("password")
        if not all((name, faculty_id)) or not _is_valid_email(email):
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
            faculty_id = database.users.insert_one(faculty).inserted_id
        except DuplicateKeyError:
            return jsonify(message="A user with this email or faculty ID already exists."), 409
        faculty["_id"] = faculty_id
        return jsonify(user=_public_user(faculty)), 201

    @app.errorhandler(PyMongoError)
    def handle_database_error(error):
        current_app.logger.exception("MongoDB request failed")
        return jsonify(message="The database is temporarily unavailable. Please try again."), 503

    @app.errorhandler(413)
    def handle_request_too_large(_error):
        return jsonify(message="The request is too large."), 413

    app.register_blueprint(auth_bp)
    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)