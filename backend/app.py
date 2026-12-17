
from flask import Flask, jsonify
try:
    from flask_cors import CORS
except ImportError:
    # Graceful fallback for test environments without flask-cors
    def CORS(app, *args, **kwargs):
        pass
from config import Config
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
from services.mongodb_service import init_mongo_indexes
from services.workflow_runner import workflow_runner

app = Flask(__name__)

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

# Attempt MongoDB index initialization and crash recovery
try:
    init_mongo_indexes()
    workflow_runner.recover_interrupted_workflows()
except Exception as _e:
    pass


@app.route("/")
def home():
    return jsonify({
        "message": "AETHERIS Flask Backend is running!",
        "status": "success"
    })


if __name__ == "__main__":
    app.run(debug=True, port=5000)
