import os
from dotenv import load_dotenv

# Load environment variables from backend/.env or root .env
base_dir = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(base_dir, ".env")
if os.path.exists(env_path):
    load_dotenv(env_path, override=True)
else:
    load_dotenv(override=True)


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "aetheris-development-key")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() in ("true", "1", "yes")

    # Timeouts (configurable via env)
    GEMINI_HTTP_TIMEOUT = int(os.getenv("GEMINI_HTTP_TIMEOUT", "180"))  # Seconds
    FEASIBILITY_ANALYSIS_TIMEOUT = int(os.getenv("FEASIBILITY_ANALYSIS_TIMEOUT", "240"))  # Seconds
    MONGODB_TIMEOUT_MS = int(os.getenv("MONGODB_TIMEOUT_MS", "15000"))  # Milliseconds
    GEMINI_FALLBACK_MODELS = os.getenv("GEMINI_FALLBACK_MODELS", "")
    GEMINI_RETRY_ATTEMPTS = int(os.getenv("GEMINI_RETRY_ATTEMPTS", "2"))
    GEMINI_BACKOFF_BASE_SECONDS = float(os.getenv("GEMINI_BACKOFF_BASE_SECONDS", "1.0"))
    GEMINI_TIMEOUT_SECONDS = float(os.getenv("GEMINI_TIMEOUT_SECONDS", "90"))

    # Dedicated Documentation Generation Agent Gemini Configuration
    # Isolated from shared GEMINI_API_KEY (never falls back to GEMINI_API_KEY)
    DOCUMENTATION_GEMINI_API_KEY = os.getenv("DOCUMENTATION_GEMINI_API_KEY")
    DOCUMENTATION_GEMINI_MODEL = os.getenv("DOCUMENTATION_GEMINI_MODEL", "gemini-3.1-flash-lite")
    DOCUMENTATION_GEMINI_TIMEOUT_SECONDS = int(os.getenv("DOCUMENTATION_GEMINI_TIMEOUT_SECONDS", "180"))
    DOCUMENTATION_GEMINI_RETRY_ATTEMPTS = int(os.getenv("DOCUMENTATION_GEMINI_RETRY_ATTEMPTS", "2"))
    DOCUMENTATION_GEMINI_BACKOFF_BASE_SECONDS = float(os.getenv("DOCUMENTATION_GEMINI_BACKOFF_BASE_SECONDS", "1.0"))

    # MongoDB Atlas Configuration (Exclusively used database)
    MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "academic_mentor_integration")

    # Core & Agent Collections
    MONGODB_COLLECTION_USERS = os.getenv("MONGODB_COLLECTION_USERS", "users")
    MONGODB_COLLECTION_PROJECTS = os.getenv("MONGODB_COLLECTION_PROJECTS", "projects")
    MONGODB_COLLECTION_FEASIBILITY = os.getenv("MONGODB_COLLECTION_FEASIBILITY", "feasibility_reports")
    MONGODB_COLLECTION_SCOPE = os.getenv("MONGODB_COLLECTION_SCOPE", "scope_reports")
    MONGODB_COLLECTION_WORKFLOWS = os.getenv("MONGODB_COLLECTION_WORKFLOWS", "agent_workflows")
    MONGODB_COLLECTION_EXECUTIONS = os.getenv("MONGODB_COLLECTION_EXECUTIONS", "agent_executions")
    MONGODB_COLLECTION_AGENT_SCOPES = os.getenv("MONGODB_COLLECTION_AGENT_SCOPES", "agent_scopes")
    MONGODB_COLLECTION_AUDIT_LOGS = os.getenv("MONGODB_COLLECTION_AUDIT_LOGS", "classification_audit_logs")
    MONGODB_COLLECTION_CHAT_MESSAGES = os.getenv("MONGODB_COLLECTION_CHAT_MESSAGES", "chat_messages")
    MONGODB_COLLECTION_DOCUMENTS = os.getenv("MONGODB_COLLECTION_DOCUMENTS", "documents")
    MONGODB_COLLECTION_GENERATED_REPORTS = os.getenv("MONGODB_COLLECTION_GENERATED_REPORTS", "generated_reports")
    MONGODB_COLLECTION_MILESTONES = os.getenv("MONGODB_COLLECTION_MILESTONES", "milestones")
    MONGODB_COLLECTION_TASKS = os.getenv("MONGODB_COLLECTION_TASKS", "tasks")
    MONGODB_COLLECTION_TASK_ACTIVITY = os.getenv("MONGODB_COLLECTION_TASK_ACTIVITY", "task_activity_logs")
    MONGODB_COLLECTION_SKILL_ASSESSMENTS = os.getenv("MONGODB_COLLECTION_SKILL_ASSESSMENTS", "skill_assessments")
    MONGODB_COLLECTION_WEEKLY_PLANS = os.getenv("MONGODB_COLLECTION_WEEKLY_PLANS", "weekly_plans")
    MONGODB_COLLECTION_WEEKLY_REPORTS = os.getenv("MONGODB_COLLECTION_WEEKLY_REPORTS", "weekly_reports")
    MONGODB_COLLECTION_DEADLINE_ALERTS = os.getenv("MONGODB_COLLECTION_DEADLINE_ALERTS", "deadline_alerts")
    MONGODB_COLLECTION_AI_PROPOSALS = os.getenv("MONGODB_COLLECTION_AI_PROPOSALS", "ai_planning_proposals")
    MONGODB_COLLECTION_TEAMS = os.getenv("MONGODB_COLLECTION_TEAMS", "teams")
    MONGODB_COLLECTION_DOCUMENTATION_REPORTS = os.getenv(
        "MONGODB_COLLECTION_DOCUMENTATION_REPORTS", "documentation_reports"
    )
    MONGODB_COLLECTION_DOCUMENTATION_TOKEN_USAGE = os.getenv(
        "MONGODB_COLLECTION_DOCUMENTATION_TOKEN_USAGE", "documentation_token_usage"
    )

    # Upload limits (16 MB max per file)
    MAX_UPLOAD_SIZE_BYTES = int(os.getenv("MAX_UPLOAD_SIZE_BYTES", str(16 * 1024 * 1024)))
    ALLOWED_UPLOAD_EXTENSIONS = {
        ".pdf", ".docx", ".doc", ".txt", ".tex", ".md", ".pptx", ".csv", ".png", ".jpg", ".jpeg"
    }

    # Configurable Feasibility Scoring Weights (Total must sum to 1.0)
    FEASIBILITY_WEIGHT_TECHNICAL = float(os.getenv("FEASIBILITY_WEIGHT_TECHNICAL", "0.30"))
    FEASIBILITY_WEIGHT_SKILL = float(os.getenv("FEASIBILITY_WEIGHT_SKILL", "0.25"))
    FEASIBILITY_WEIGHT_TIMELINE = float(os.getenv("FEASIBILITY_WEIGHT_TIMELINE", "0.25"))
    FEASIBILITY_WEIGHT_RESOURCE = float(os.getenv("FEASIBILITY_WEIGHT_RESOURCE", "0.20"))
