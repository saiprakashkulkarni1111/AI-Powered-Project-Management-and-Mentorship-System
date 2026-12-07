"""
Authentication Blueprint (MongoDB Atlas Only).
Handles student registration, login, session verification, and logout
using persistent user accounts in MongoDB Atlas (`academic_mentor.users`).
No automatic SQLite or MySQL fallbacks or import-time migrations.
"""

import logging
from flask import Blueprint, request, jsonify, session
from werkzeug.security import generate_password_hash, check_password_hash

from config import sanitize_sensitive_text
from repositories.user_repository import UserRepository

logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__)
user_repo = UserRepository()


def hash_password(password: str) -> str:
    """Hashes passwords using Werkzeug (scrypt/pbkdf2)."""
    return generate_password_hash(password)


def verify_password(password: str, hashed: str) -> bool:
    """
    Verifies password against stored hash.
    Supports Werkzeug hashes (scrypt/pbkdf2) and safely checks optional bcrypt
    only if installed, failing closed without crashing if unavailable.
    """
    if not hashed or not password:
        return False

    if hashed.startswith("$2b$") or hashed.startswith("$2a$"):
        try:
            import bcrypt
            return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
        except ImportError:
            logger.warning("Encountered bcrypt hash but bcrypt package is not installed.")
            return False

    try:
        return check_password_hash(hashed, password)
    except Exception:
        return False


def db_find_user_by_email(email: str):
    """Queries user by email exclusively from MongoDB Atlas."""
    return user_repo.find_by_email(email)


def db_find_user_by_id(user_id):
    """Queries user by ID exclusively from MongoDB Atlas."""
    return user_repo.find_by_id(user_id)


def db_create_user(name: str, email: str, password_hash: str, role: str = "student"):
    """Creates a user exclusively in MongoDB Atlas."""
    user_doc = user_repo.create_user(
        name=name.strip(),
        email=email.strip().lower(),
        password_hash=password_hash,
        role=role,
    )
    return str(user_doc["id"])


# ============================================================
# AUTHENTICATION ENDPOINTS
# ============================================================

@auth_bp.route("/api/v1/auth/register", methods=["POST"])
@auth_bp.route("/api/auth/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}

    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not name or not email or not password:
        return jsonify({"success": False, "message": "All fields (name, email, password) are required."}), 400

    if "@" not in email or "." not in email:
        return jsonify({"success": False, "message": "Please provide a valid email address."}), 400

    if len(password) < 8:
        return jsonify({"success": False, "message": "Password must contain at least 8 characters."}), 400

    try:
        existing_user = db_find_user_by_email(email)
    except Exception as db_err:
        logger.error("Registration lookup error: %s", sanitize_sensitive_text(str(db_err)))
        return jsonify({
            "success": False,
            "message": "Authentication service is temporarily unavailable. Please try again shortly."
        }), 503

    if existing_user:
        return jsonify({"success": False, "message": "This email is already registered."}), 409

    try:
        pw_hash = hash_password(password)
        new_id = db_create_user(name=name, email=email, password_hash=pw_hash, role="student")

        # Automatically log in the registered student
        session.clear()
        session["user_id"] = new_id

        return jsonify({
            "success": True,
            "message": "Student account created successfully.",
            "user": {
                "id": new_id,
                "name": name,
                "email": email,
                "role": "student"
            }
        }), 201
    except ValueError as val_err:
        return jsonify({"success": False, "message": str(val_err)}), 409
    except Exception as e:
        logger.error("Registration failure: %s", sanitize_sensitive_text(str(e)))
        return jsonify({
            "success": False,
            "message": "Authentication service is temporarily unavailable. Please try again shortly."
        }), 503


@auth_bp.route("/api/v1/auth/login", methods=["POST"])
@auth_bp.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}

    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"success": False, "message": "Email and password are required."}), 400

    try:
        user = db_find_user_by_email(email)
    except Exception as db_err:
        logger.error("Login database lookup error: %s", sanitize_sensitive_text(str(db_err)))
        return jsonify({
            "success": False,
            "message": "Authentication service is temporarily unavailable. Please try again shortly."
        }), 503

    if not user or not verify_password(password, user.get("password_hash", "")):
        return jsonify({"success": False, "message": "Invalid email or password."}), 401

    session.clear()
    session["user_id"] = str(user["id"])

    return jsonify({
        "success": True,
        "message": "Login successful.",
        "user": {
            "id": str(user["id"]),
            "name": user["name"],
            "email": user["email"],
            "role": user["role"]
        }
    }), 200


@auth_bp.route("/api/v1/auth/me", methods=["GET"])
@auth_bp.route("/api/auth/me", methods=["GET"])
def get_current_user():
    """Restores authenticated user from session on browser refresh."""
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"authenticated": False, "user": None}), 200

    try:
        user = db_find_user_by_id(user_id)
    except Exception as db_err:
        logger.error("Session lookup error: %s", sanitize_sensitive_text(str(db_err)))
        return jsonify({
            "authenticated": False,
            "user": None,
            "error": "Authentication service is temporarily unavailable."
        }), 503

    if not user:
        session.clear()
        return jsonify({"authenticated": False, "user": None}), 200

    return jsonify({
        "authenticated": True,
        "user": {
            "id": str(user["id"]),
            "name": user["name"],
            "email": user["email"],
            "role": user["role"]
        }
    }), 200


@auth_bp.route("/api/v1/auth/logout", methods=["POST"])
@auth_bp.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({
        "success": True,
        "message": "Logout successful."
    }), 200
