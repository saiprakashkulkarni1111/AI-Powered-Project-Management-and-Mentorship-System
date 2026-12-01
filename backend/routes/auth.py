"""MongoDB-backed Authentication & Account Management routes."""

from flask import Blueprint, jsonify, request, session
from pymongo.errors import PyMongoError

from db.mongo import (
    MongoConfigError,
    format_mongo_error_message,
    get_db,
    is_mongo_connection_error,
)
from services.auth_service import (
    AuthServiceError,
    get_session_user_doc,
    login_user,
    register_user,
    request_password_reset,
    reset_password,
    serialize_public_user,
    update_user_technical_skills,
)

auth_bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth")


def _error_response(err: AuthServiceError):
    body = {"error": err.message, "message": err.message, **err.extra}
    return jsonify(body), err.status_code


@auth_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    try:
        db = get_db()
        result = register_user(db, data)
        return jsonify(result), 201
    except AuthServiceError as err:
        return _error_response(err)
    except MongoConfigError as err:
        return jsonify({"error": str(err), "message": str(err)}), 503
    except PyMongoError as err:
        if is_mongo_connection_error(err):
            msg = format_mongo_error_message(err)
            return jsonify({"error": msg, "message": msg}), 503
        return jsonify({"error": "Database error occurred.", "message": "Database error occurred."}), 500


@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    try:
        db = get_db()
        result = login_user(db, data)
        return jsonify(result), 200
    except AuthServiceError as err:
        return _error_response(err)
    except MongoConfigError as err:
        return jsonify({"error": str(err), "message": str(err)}), 503
    except PyMongoError as err:
        if is_mongo_connection_error(err):
            msg = format_mongo_error_message(err)
            return jsonify({"error": msg, "message": msg}), 503
        return jsonify({"error": "Database error occurred.", "message": "Database error occurred."}), 500


@auth_bp.route("/me", methods=["GET"])
def me():
    try:
        db = get_db()
        user = get_session_user_doc(db)
        return jsonify({"user": serialize_public_user(user)}), 200
    except AuthServiceError as err:
        return _error_response(err)
    except MongoConfigError as err:
        return jsonify({"error": str(err), "message": str(err)}), 503
    except PyMongoError as err:
        if is_mongo_connection_error(err):
            msg = format_mongo_error_message(err)
            return jsonify({"error": msg, "message": msg}), 503
        return jsonify({"error": "Database error occurred.", "message": "Database error occurred."}), 500


@auth_bp.route("/skills", methods=["GET", "PUT"])
def manage_skills():
    try:
        db = get_db()
        user = get_session_user_doc(db)
        if request.method == "GET":
            return jsonify({"technical_skills": user.get("technical_skills") or []}), 200
        data = request.get_json(silent=True) or {}
        updated = update_user_technical_skills(db, user, data.get("technical_skills", []))
        return (
            jsonify(
                {
                    "message": "Technical skills updated successfully.",
                    "technical_skills": updated["technical_skills"],
                    "user": updated,
                }
            ),
            200,
        )
    except AuthServiceError as err:
        return _error_response(err)
    except MongoConfigError as err:
        return jsonify({"error": str(err), "message": str(err)}), 503
    except PyMongoError as err:
        if is_mongo_connection_error(err):
            msg = format_mongo_error_message(err)
            return jsonify({"error": msg, "message": msg}), 503
        return jsonify({"error": "Database error occurred.", "message": "Database error occurred."}), 500


@auth_bp.route("/forgot-password", methods=["POST"])
def forgot_password():
    data = request.get_json(silent=True) or {}
    try:
        db = get_db()
        result = request_password_reset(db, data.get("email"))
        return jsonify(result), 200
    except AuthServiceError as err:
        return _error_response(err)
    except MongoConfigError as err:
        return jsonify({"error": str(err), "message": str(err)}), 503
    except PyMongoError as err:
        if is_mongo_connection_error(err):
            msg = format_mongo_error_message(err)
            return jsonify({"error": msg, "message": msg}), 503
        return jsonify({"error": "Database error occurred.", "message": "Database error occurred."}), 500


@auth_bp.route("/reset-password", methods=["POST"])
def reset_password_route():
    data = request.get_json(silent=True) or {}
    try:
        db = get_db()
        result = reset_password(db, data)
        return jsonify(result), 200
    except AuthServiceError as err:
        return _error_response(err)
    except MongoConfigError as err:
        return jsonify({"error": str(err), "message": str(err)}), 503
    except PyMongoError as err:
        if is_mongo_connection_error(err):
            msg = format_mongo_error_message(err)
            return jsonify({"error": msg, "message": msg}), 503
        return jsonify({"error": "Database error occurred.", "message": "Database error occurred."}), 500


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logout successful."}), 200
