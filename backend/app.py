
import os
import sys
import threading
from flask import Flask, jsonify, request, session
try:
    from flask_cors import CORS
except ImportError:
    # Graceful fallback for test environments without flask-cors
    def CORS(app, *args, **kwargs):
        pass
from config import Config
from db.mongo import id_match_candidates
from services.mongodb_service import get_mongo_db, init_mongo_indexes
from services.onboarding_guard import check_onboarding_gate
try:
    from routes.auth import auth_bp
except Exception:
    auth_bp = None

try:
    from routes.skill_assessment import skill_assessment_bp
except Exception:
    skill_assessment_bp = None

from routes.feasibility import feasibility_bp
from routes.scope import scope_bp
from routes.workflows import workflows_bp
from routes.projects import projects_bp
from routes.documents import documents_bp
from routes.tasks import tasks_bp
from routes.milestones import milestones_bp
from routes.milestone_timeline import milestone_timeline_bp
from routes.reports import reports_bp
from routes.token_usage import token_usage_bp
from routes.mentor import mentor_bp
from routes.progress import progress_bp
from routes.documentation import documentation_bp
from routes.risk import risk_bp
from routes.tech_stack import tech_stack_bp
from routes.faculty_mentor import faculty_mentor_bp
from routes.mentor_connect import mentor_connect_bp
from services.workflow_runner import workflow_runner

app = Flask(__name__)


@app.before_request
def enforce_protected_route_rbac():
    """Defense-in-depth RBAC guard for faculty and admin route prefixes backed by MongoDB roles."""
    if request.method == "OPTIONS":
        return None
    path = request.path or ""
    is_admin_path = path.startswith("/api/v1/admin/") or path.startswith("/api/v1/faculty/assignments")
    is_faculty_path = path.startswith("/api/v1/faculty/")
    if not is_admin_path and not is_faculty_path:
        return None

    uid = session.get("user_id")
    email = session.get("email") or session.get("user_email")
    if not uid and not email:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    db = get_mongo_db()
    if db is None:
        return None

    clauses = []
    if uid is not None and str(uid).strip():
        cands = id_match_candidates(uid)
        if cands:
            clauses.extend([{"_id": {"$in": cands}}, {"id": {"$in": cands}}, {"student_id": {"$in": cands}}])
    if email and isinstance(email, str) and email.strip():
        clauses.append({"email": email.strip().lower()})

    user = db[Config.MONGODB_COLLECTION_USERS].find_one({"$or": clauses}, {"role": 1}) if clauses else None
    if not user:
        return jsonify({"success": False, "error": "Authenticated user account was not found."}), 401

    role = str(user.get("role") or "student").strip().lower()
    if is_admin_path and role != "admin":
        return jsonify({"success": False, "error": "Access denied: administrator role is required."}), 403
    if is_faculty_path and role not in ("mentor", "faculty", "admin"):
        return jsonify({"success": False, "error": "Access denied: faculty or mentor role is required."}), 403
    return None

# Application configuration
app.config["SECRET_KEY"] = Config.SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = False  # Local development only
app.config["MAX_CONTENT_LENGTH"] = Config.MAX_UPLOAD_SIZE_BYTES + (1024 * 1024)

# Allow React frontend to communicate with Flask
CORS(
    app,
    supports_credentials=True,
    origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ]
)

# Register authentication and agent routes
if auth_bp:
    app.register_blueprint(auth_bp)
if skill_assessment_bp:
    app.register_blueprint(skill_assessment_bp)
app.register_blueprint(feasibility_bp)
app.register_blueprint(scope_bp)
app.register_blueprint(workflows_bp)
app.register_blueprint(projects_bp)
app.register_blueprint(documents_bp)
app.register_blueprint(tasks_bp)
app.register_blueprint(milestones_bp)
app.register_blueprint(milestone_timeline_bp)
app.register_blueprint(reports_bp)
app.register_blueprint(token_usage_bp)
app.register_blueprint(mentor_bp)
app.register_blueprint(progress_bp)
app.register_blueprint(documentation_bp)
app.register_blueprint(risk_bp)
app.register_blueprint(tech_stack_bp)
app.register_blueprint(faculty_mentor_bp)
app.register_blueprint(mentor_connect_bp)

_startup_lock = threading.Lock()
_startup_started = False


def _schedule_startup_maintenance():
    """Run Atlas index verification and crash recovery asynchronously once in serving processes."""
    global _startup_started
    if app.config.get("TESTING") or os.getenv("PYTEST_CURRENT_TEST") or "pytest" in sys.modules:
        return
    if __name__ == "__main__" and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        return
    with _startup_lock:
        if _startup_started:
            return
        _startup_started = True

    def _bg():
        try:
            init_mongo_indexes()
            workflow_runner.recover_interrupted_workflows()
        except Exception:
            pass

    threading.Thread(target=_bg, name="AetherisStartupMaintenance", daemon=True).start()


if __name__ != "__main__":
    _schedule_startup_maintenance()


# Mandatory onboarding enforcement for all newly registered students across protected APIs
_ONBOARDING_EXEMPT_PREFIXES = (
    "/api/v1/auth/",
    "/api/auth/",
    "/api/v1/skill-assessment/",
    "/api/v1/cron/",
)


@app.before_request
def _enforce_student_onboarding_gate():
    if request.method == "OPTIONS":
        return None
    path = request.path or "/"
    if not path.startswith("/api/"):
        return None
    if any(path.startswith(prefix) for prefix in _ONBOARDING_EXEMPT_PREFIXES):
        return None
    uid = session.get("user_id")
    if not uid:
        return None
    blocked = check_onboarding_gate(str(uid))
    if blocked is not None:
        return blocked
    return None


@app.route("/")
def home():
    return jsonify({
        "message": "AETHERIS Flask Backend is running!",
        "status": "success"
    })


if __name__ == "__main__":
    _schedule_startup_maintenance()
    app.run(debug=True, port=5000)
