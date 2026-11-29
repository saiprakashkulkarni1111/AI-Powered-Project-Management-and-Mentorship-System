import os
import sqlite3
import logging
from flask import Blueprint, request, jsonify, session
from config import Config

logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__)

# Password hashing helper with fallback between bcrypt and werkzeug.security
try:
    import bcrypt

    def hash_password(password: str) -> str:
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    def verify_password(password: str, hashed: str) -> bool:
        if hashed.startswith("$2b$") or hashed.startswith("$2a$"):
            return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
        from werkzeug.security import check_password_hash
        return check_password_hash(hashed, password)

except ImportError:
    from werkzeug.security import generate_password_hash, check_password_hash

    def hash_password(password: str) -> str:
        return generate_password_hash(password)

    def verify_password(password: str, hashed: str) -> bool:
        if (hashed.startswith("$2b$") or hashed.startswith("$2a$")) and "bcrypt" in sys.modules:
            import bcrypt
            return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
        return check_password_hash(hashed, password)


# Database connection with MySQL preference and SQLite local fallback
def get_sqlite_conn():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data_dir = os.path.join(base_dir, "data")
    os.makedirs(data_dir, exist_ok=True)
    db_path = os.path.join(data_dir, "auth.db")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'student',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        # Seed test student and mentor if not present
        cur = conn.cursor()
        cur.execute("SELECT id FROM users WHERE email = 'student@academic.edu'")
        if not cur.fetchone():
            cur.execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("Student Researcher", "student@academic.edu", hash_password("CapstonePass2026!"), "student")
            )
        cur.execute("SELECT id FROM users WHERE email = 'elena.vance@mit.edu'")
        if not cur.fetchone():
            cur.execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("Dr. Elena Vance", "elena.vance@mit.edu", hash_password("CapstonePass2026!"), "mentor")
            )
    return conn


def get_mysql_conn():
    try:
        import mysql.connector
        return mysql.connector.connect(
            host=Config.DB_HOST,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            database=Config.DB_NAME,
            connection_timeout=2
        )
    except Exception as exc:
        logger.debug(f"MySQL unavailable, falling back to local SQLite: {exc}")
        return None


def db_find_user_by_email(email: str):
    email = email.strip().lower()
    mysql_conn = get_mysql_conn()
    if mysql_conn:
        try:
            cursor = mysql_conn.cursor(dictionary=True)
            cursor.execute("SELECT id, name, email, password_hash, role FROM users WHERE email = %s", (email,))
            user = cursor.fetchone()
            cursor.close()
            mysql_conn.close()
            return user
        except Exception as e:
            logger.warning(f"MySQL query error: {e}")
            if mysql_conn.is_connected():
                mysql_conn.close()

    # SQLite fallback
    conn = get_sqlite_conn()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, email, password_hash, role FROM users WHERE email = ?", (email,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return dict(row)
    return None


def db_find_user_by_id(user_id):
    mysql_conn = get_mysql_conn()
    if mysql_conn:
        try:
            cursor = mysql_conn.cursor(dictionary=True)
            cursor.execute("SELECT id, name, email, password_hash, role FROM users WHERE id = %s", (user_id,))
            user = cursor.fetchone()
            cursor.close()
            mysql_conn.close()
            return user
        except Exception as e:
            logger.warning(f"MySQL query error: {e}")
            if mysql_conn.is_connected():
                mysql_conn.close()

    # SQLite fallback
    conn = get_sqlite_conn()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, email, password_hash, role FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return dict(row)
    return None


def db_create_user(name: str, email: str, password_hash: str, role: str = "student"):
    email = email.strip().lower()
    name = name.strip()
    mysql_conn = get_mysql_conn()
    if mysql_conn:
        try:
            cursor = mysql_conn.cursor()
            cursor.execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (%s, %s, %s, %s)",
                (name, email, password_hash, role)
            )
            mysql_conn.commit()
            new_id = cursor.lastrowid
            cursor.close()
            mysql_conn.close()
            return new_id
        except Exception as e:
            logger.warning(f"MySQL insert error: {e}")
            if mysql_conn.is_connected():
                mysql_conn.close()

    # SQLite fallback
    conn = get_sqlite_conn()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
        (name, email, password_hash, role)
    )
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()
    return new_id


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

    # Check for duplicate email
    existing_user = db_find_user_by_email(email)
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
    except Exception as e:
        logger.error(f"Registration failure: {e}")
        return jsonify({"success": False, "message": "Failed to create account. Please try again."}), 500


@auth_bp.route("/api/v1/auth/login", methods=["POST"])
@auth_bp.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}

    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"success": False, "message": "Email and password are required."}), 400

    user = db_find_user_by_email(email)
    if not user or not verify_password(password, user["password_hash"]):
        return jsonify({"success": False, "message": "Invalid email or password."}), 401

    session.clear()
    session["user_id"] = user["id"]

    return jsonify({
        "success": True,
        "message": "Login successful.",
        "user": {
            "id": user["id"],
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

    user = db_find_user_by_id(user_id)
    if not user:
        session.clear()
        return jsonify({"authenticated": False, "user": None}), 200

    return jsonify({
        "authenticated": True,
        "user": {
            "id": user["id"],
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
