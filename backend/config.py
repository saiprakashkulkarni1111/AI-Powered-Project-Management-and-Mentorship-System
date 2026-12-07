
import os
import re
from dotenv import load_dotenv

# Load environment variables from backend/.env or root .env (local development)
base_dir = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(base_dir, ".env")
if os.path.exists(env_path):
    load_dotenv(env_path, override=True)
else:
    load_dotenv(override=True)

_INSECURE_DEFAULT_SECRETS = {
    "",
    "aetheris-development-key",
    "aetheris-academic-secret-key-change-in-production",
    "dev",
    "secret",
    "changeme",
}


def sanitize_sensitive_text(text: str) -> str:
    """Redacts MongoDB credentials, API keys, and secret keys from logs/errors."""
    if not text:
        return ""
    sanitized = str(text)
    # Redact credentials in mongodb:// or mongodb+srv:// URIs
    sanitized = re.sub(
        r"(mongodb(?:\+srv)?://)([^:@/\s]+):([^@/\s]+)@",
        r"\1<redacted>:<redacted>@",
        sanitized,
        flags=re.IGNORECASE,
    )
    candidates = [
        os.getenv("MONGODB_URI"),
        os.getenv("GEMINI_API_KEY"),
        os.getenv("SECRET_KEY"),
        os.getenv("DB_PASSWORD"),
    ]
    cfg = globals().get("Config")
    if cfg is not None:
        candidates.extend([
            getattr(cfg, "MONGODB_URI", None),
            getattr(cfg, "GEMINI_API_KEY", None),
            getattr(cfg, "SECRET_KEY", None),
            getattr(cfg, "DB_PASSWORD", None),
        ])
    for secret_val in candidates:
        if secret_val and len(str(secret_val)) >= 4:
            sanitized = sanitized.replace(str(secret_val), "<REDACTED>")
    return sanitized


class Config:
    IS_PRODUCTION = bool(
        os.getenv("VERCEL")
        or os.getenv("RENDER")
        or os.getenv("FLASK_ENV", "").lower() == "production"
        or os.getenv("APP_ENV", "").lower() == "production"
    )

    SECRET_KEY = os.getenv("SECRET_KEY", "aetheris-development-key")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() in ("true", "1", "yes")

    # Frontend / CORS / Cookie Configuration
    FRONTEND_URL = os.getenv("FRONTEND_URL", "").strip().rstrip("/")
    CORS_ORIGINS = os.getenv("CORS_ORIGINS", FRONTEND_URL)
    SESSION_COOKIE_SAMESITE = os.getenv(
        "SESSION_COOKIE_SAMESITE",
        "None" if IS_PRODUCTION else "Lax",
    )

    # Timeouts (configurable via env)
    GEMINI_HTTP_TIMEOUT = int(os.getenv("GEMINI_HTTP_TIMEOUT", "180"))  # Seconds (180s for Gemini LLM)
    FEASIBILITY_ANALYSIS_TIMEOUT = int(os.getenv("FEASIBILITY_ANALYSIS_TIMEOUT", "240"))  # Seconds (240s total deadline)
    MONGODB_TIMEOUT_MS = int(os.getenv("MONGODB_TIMEOUT_MS", "15000"))  # Milliseconds (15s Atlas serverSelection/connect)

    # MySQL Configuration (Legacy fallback / Teammate module only)
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "aetheris")

    # MongoDB Atlas Configuration (Shared Database for Auth, Projects, Feasibility, Documents, Tasks)
    MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "academic_mentor")
    MONGODB_COLLECTION_USERS = os.getenv("MONGODB_COLLECTION_USERS", "users")
    MONGODB_COLLECTION_PROJECTS = os.getenv("MONGODB_COLLECTION_PROJECTS", "projects")
    MONGODB_COLLECTION_FEASIBILITY = os.getenv("MONGODB_COLLECTION_FEASIBILITY", "feasibility_reports")
    MONGODB_COLLECTION_DOCUMENTS = os.getenv("MONGODB_COLLECTION_DOCUMENTS", "documents")
    MONGODB_COLLECTION_TASKS = os.getenv("MONGODB_COLLECTION_TASKS", "tasks")

    # Configurable Feasibility Scoring Weights (Total must sum to 1.0)
    FEASIBILITY_WEIGHT_TECHNICAL = float(os.getenv("FEASIBILITY_WEIGHT_TECHNICAL", "0.30"))
    FEASIBILITY_WEIGHT_SKILL = float(os.getenv("FEASIBILITY_WEIGHT_SKILL", "0.25"))
    FEASIBILITY_WEIGHT_TIMELINE = float(os.getenv("FEASIBILITY_WEIGHT_TIMELINE", "0.25"))
    FEASIBILITY_WEIGHT_RESOURCE = float(os.getenv("FEASIBILITY_WEIGHT_RESOURCE", "0.20"))

    @classmethod
    def get_allowed_origins(cls):
        """Returns explicit localhost origins plus configured production origins (never wildcard)."""
        origins = [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
        raw_extra = os.getenv("CORS_ORIGINS", "") or os.getenv("FRONTEND_URL", "")
        for origin in raw_extra.split(","):
            cleaned = origin.strip().rstrip("/")
            if cleaned and cleaned != "*" and cleaned not in origins:
                origins.append(cleaned)
        return origins

    @classmethod
    def validate_production_security(cls):
        """Rejects missing or insecure default secrets in production environments."""
        is_prod = bool(
            os.getenv("VERCEL")
            or os.getenv("RENDER")
            or os.getenv("FLASK_ENV", "").lower() == "production"
            or os.getenv("APP_ENV", "").lower() == "production"
        )
        if not is_prod:
            return
        secret = (os.getenv("SECRET_KEY") or cls.SECRET_KEY or "").strip()
        if secret.lower() in _INSECURE_DEFAULT_SECRETS or len(secret) < 16:
            raise RuntimeError(
                "Insecure or missing SECRET_KEY in production. "
                "Set a strong random SECRET_KEY (>= 16 characters) in environment variables."
            )
