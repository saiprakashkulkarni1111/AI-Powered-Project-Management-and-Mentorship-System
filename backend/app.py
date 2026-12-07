import logging
import os
from urllib.parse import urlparse
from flask import Flask, jsonify, request

try:
    from flask_cors import CORS
except ImportError:
    # Graceful fallback for minimal test environments without flask-cors
    def CORS(app, *args, **kwargs):
        pass

from config import Config, sanitize_sensitive_text
from routes.auth import auth_bp
from routes.feasibility import feasibility_bp
from routes.projects import projects_bp
from routes.documents import documents_bp
from routes.tasks import tasks_bp

logger = logging.getLogger("Aetheris.App")

try:
    from routes.skill_assessment import skill_assessment_bp
except Exception as _skill_err:
    logger.warning(
        "Teammate Skill Assessment blueprint skipped during startup: %s",
        sanitize_sensitive_text(str(_skill_err)),
    )
    skill_assessment_bp = None


def _is_production_env() -> bool:
    return bool(
        os.getenv("VERCEL")
        or os.getenv("RENDER")
        or os.getenv("FLASK_ENV", "").lower() == "production"
        or os.getenv("APP_ENV", "").lower() == "production"
    )


def create_app() -> Flask:
    """Application factory configuring security, CORS, cookies, and blueprints."""
    Config.validate_production_security()

    flask_app = Flask(__name__)
    is_prod = _is_production_env()

    secret_key = (os.getenv("SECRET_KEY") or Config.SECRET_KEY).strip()
    samesite_policy = os.getenv(
        "SESSION_COOKIE_SAMESITE",
        "None" if is_prod else "Lax",
    )
    secure_cookie = is_prod or (samesite_policy.lower() == "none")

    flask_app.config["SECRET_KEY"] = secret_key
    flask_app.config["SESSION_COOKIE_HTTPONLY"] = True
    flask_app.config["SESSION_COOKIE_SAMESITE"] = samesite_policy
    flask_app.config["SESSION_COOKIE_SECURE"] = secure_cookie

    allowed_origins = Config.get_allowed_origins()
    CORS(
        flask_app,
        supports_credentials=True,
        origins=allowed_origins,
    )

    @flask_app.before_request
    def enforce_csrf_origin_policy():
        """Protects credentialed state-changing endpoints against cross-site request forgery."""
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            origin = request.headers.get("Origin")
            if origin:
                clean_origin = origin.strip().rstrip("/")
                if clean_origin not in allowed_origins:
                    return jsonify({
                        "success": False,
                        "error": "Forbidden: Request origin is not authorized.",
                    }), 403
            else:
                referer = request.headers.get("Referer")
                if referer:
                    parsed = urlparse(referer)
                    if parsed.scheme and parsed.netloc:
                        ref_origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
                        if ref_origin not in allowed_origins:
                            return jsonify({
                                "success": False,
                                "error": "Forbidden: Request referer origin is not authorized.",
                            }), 403

    # Register authentication and agent blueprints (auth is mandatory)
    flask_app.register_blueprint(auth_bp)
    if skill_assessment_bp:
        flask_app.register_blueprint(skill_assessment_bp)
    flask_app.register_blueprint(feasibility_bp)
    flask_app.register_blueprint(projects_bp)
    flask_app.register_blueprint(documents_bp)
    flask_app.register_blueprint(tasks_bp)

    @flask_app.route("/")
    def home():
        return jsonify({
            "message": "AETHERIS Flask Backend is running!",
            "status": "success",
        })

    return flask_app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True, port=5000)
