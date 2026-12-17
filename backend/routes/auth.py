"""
Authentication & Student Profile Blueprint.
Exclusively backed by MongoDB Atlas ('users' collection).
No runtime fallback to MySQL, PostgreSQL, SQLite, or in-memory stores.
"""

import logging
import sys
from flask import Blueprint, request, jsonify, session
from repositories.user_repository import UserRepository, normalize_email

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
    """Formats public user profile payload consistently with string student_id."""
    uid = str(user_doc.get("student_id") or user_doc.get("id"))
    return {
        "id": uid,
        "student_id": uid,
        "name": user_doc.get("name", ""),
        "email": user_doc.get("email", ""),
        "role": user_doc.get("role", "student"),
        "skills": user_doc.get("skills") or [],
        "academic_level": user_doc.get("academic_level", "Undergraduate"),
        "interests": user_doc.get("interests", ""),
        "timezone": user_doc.get("timezone") or "UTC",
        "last_selected_project_id": user_doc.get("last_selected_project_id"),
    }


@auth_bp.route("/api/v1/auth/register", methods=["POST"])
@auth_bp.route("/api/auth/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}

    name = (data.get("name") or "").strip()
    email = normalize_email(data.get("email") or "")
    password = data.get("password") or ""

    if not name or not email or not password:
        return jsonify({"success": False, "message": "All fields (name, email, password) are required."}), 400

    if "@" not in email or "." not in email.split("@")[-1]:
        return jsonify({"success": False, "message": "Please provide a valid email address."}), 400

    if len(password) < 8:
        return jsonify({"success": False, "message": "Password must contain at least 8 characters."}), 400

    try:
        existing_user = user_repo.find_by_email(email)
        if existing_user:
            return jsonify({"success": False, "message": "This email is already registered. Please sign in."}), 409

        pw_hash = hash_password(password)
        created = user_repo.create_user(
            name=name,
            email=email,
            password_hash=pw_hash,
            role="student",
            academic_level=data.get("academic_level", "Undergraduate"),
            skills=data.get("skills") or [],
        )

        # Bind permanent student ID to authenticated server session
        session.clear()
        session.permanent = True
        session["user_id"] = str(created["id"])
        session["email"] = created["email"]
        session["role"] = created["role"]

        return jsonify({
            "success": True,
            "message": "Student account created successfully in MongoDB Atlas.",
            "user": _format_user_response(created)
        }), 201

    except ConnectionError as db_err:
        logger.error(f"MongoDB Atlas unavailable during registration: {db_err}")
        return jsonify({
            "success": False,
            "message": "Database unavailable: MongoDB Atlas connection failed. Cannot register account."
        }), 503
    except ValueError as val_err:
        return jsonify({"success": False, "message": str(val_err)}), 409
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
    session["role"] = user.get("role", "student")

    return jsonify({
        "success": True,
        "message": "Login successful.",
        "user": _format_user_response(user)
    }), 200


@auth_bp.route("/api/v1/auth/me", methods=["GET"])
@auth_bp.route("/api/auth/me", methods=["GET"])
def get_current_user():
    """Restores authenticated user from session on browser refresh."""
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
