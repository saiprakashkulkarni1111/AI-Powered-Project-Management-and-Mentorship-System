
from datetime import timedelta
import logging
from flask import Flask, jsonify
from flask_cors import CORS
from config import Config
from db.mongo import (
    MongoConfigError,
    diagnose_mongo_connection,
    ensure_indexes,
    format_mongo_error_message,
    get_mongo_connection_settings,
    sanitize_mongo_target,
)
from routes.auth import auth_bp
from routes.skill_assessment import skill_assessment_bp
from routes.milestone_timeline import milestone_timeline_bp

logging.basicConfig(level=logging.INFO)
mongo_logger = logging.getLogger("aetheris.mongo")

app = Flask(__name__)

# Application configuration
app.config["SECRET_KEY"] = Config.SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = False  # Local development only
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)
app.config["SESSION_REFRESH_EACH_REQUEST"] = True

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

# Register blueprints
app.register_blueprint(auth_bp)
app.register_blueprint(skill_assessment_bp)
app.register_blueprint(milestone_timeline_bp)

# Ensure MongoDB indexes when MONGO_URI is configured
try:
    settings = get_mongo_connection_settings()
    if settings["uri"]:
        target = sanitize_mongo_target(settings["uri"])
        mongo_logger.info(
            "Starting with env=%s host=%s db=%s timeouts_ms=(%s/%s/%s)",
            Config.ENV_FILE_PATH,
            target["host"],
            settings["db_name"],
            settings["server_selection_timeout_ms"],
            settings["connect_timeout_ms"],
            settings["socket_timeout_ms"],
        )
        ensure_indexes()
except MongoConfigError:
    pass
except Exception as mongo_err:
    mongo_logger.warning("MongoDB index initialization deferred: %s", format_mongo_error_message(mongo_err))


@app.route("/")
def home():
    return jsonify({
        "message": "AETHERIS Flask Backend is running!",
        "status": "success"
    })


@app.route("/api/v1/health/db")
def db_health():
    diag = diagnose_mongo_connection(run_ping=True)
    status_code = 200 if diag.get("ping_ok") else 503
    return jsonify(diag), status_code


if __name__ == "__main__":
    app.run(debug=True, port=5000)
