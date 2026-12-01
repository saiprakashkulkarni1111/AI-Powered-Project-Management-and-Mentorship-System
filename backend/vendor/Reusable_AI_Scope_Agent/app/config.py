import os
from pathlib import Path
from pydantic import BaseModel
from dotenv import load_dotenv

# Load .env file if present inside vendored package; otherwise inherit backend env
BASE_DIR = Path(__file__).resolve().parent.parent
_LOCAL_ENV = BASE_DIR / ".env"
if _LOCAL_ENV.exists():
    load_dotenv(_LOCAL_ENV)


class Settings(BaseModel):
    PROJECT_NAME: str = "Reusable AI Scope Definition Agent"
    VERSION: str = "1.1.0"
    API_V1_STR: str = "/api/v1"

    # MongoDB Atlas Configuration (shared AETHERIS integration database)
    MONGODB_URI: str = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    MONGODB_DATABASE: str = os.getenv("MONGODB_DATABASE", "academic_mentor_integration")
    MONGODB_COLLECTION_SCOPES: str = os.getenv("MONGODB_COLLECTION_SCOPES", "agent_scopes")
    MONGODB_COLLECTION_AUDIT: str = os.getenv("MONGODB_COLLECTION_AUDIT", "classification_audit_logs")
    MONGODB_COLLECTION_CHATS: str = os.getenv("MONGODB_COLLECTION_CHATS", "chat_messages")
    MONGODB_COLLECTION_SCOPE_REPORTS: str = os.getenv("MONGODB_COLLECTION_SCOPE_REPORTS", "scope_reports")
    MONGODB_TIMEOUT_MS: int = int(os.getenv("MONGODB_TIMEOUT_MS", "15000"))

    # LLM Settings
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "gemini")
    LLM_MODEL: str = os.getenv("GEMINI_MODEL") or os.getenv("LLM_MODEL", "gemini-3.1-flash-lite")

    # Host & Port
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", 8000))
    DEBUG: bool = os.getenv("DEBUG", "True").lower() in ("true", "1")

    # Configs directory
    CONFIGS_DIR: Path = BASE_DIR / "scope_configs"


settings = Settings()
