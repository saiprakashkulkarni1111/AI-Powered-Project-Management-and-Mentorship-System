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

    # Groq AI Provider Configuration (Primary AI Engine)
    GROQ_API_KEY = os.getenv("GROQ_API_KEY")
    GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    GROQ_FALLBACK_MODELS = os.getenv("GROQ_FALLBACK_MODELS", "llama-3.1-8b-instant")
    GROQ_HTTP_TIMEOUT = int(os.getenv("GROQ_HTTP_TIMEOUT", "180"))  # Seconds
    GROQ_RETRY_ATTEMPTS = int(os.getenv("GROQ_RETRY_ATTEMPTS", "2"))
    GROQ_BACKOFF_BASE_SECONDS = float(os.getenv("GROQ_BACKOFF_BASE_SECONDS", "1.0"))
    GROQ_TIMEOUT_SECONDS = float(os.getenv("GROQ_TIMEOUT_SECONDS", "90"))

    DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() in ("true", "1", "yes")

    # Timeouts (configurable via env)
    FEASIBILITY_ANALYSIS_TIMEOUT = int(os.getenv("FEASIBILITY_ANALYSIS_TIMEOUT", "240"))  # Seconds
    MONGODB_TIMEOUT_MS = int(os.getenv("MONGODB_TIMEOUT_MS", "15000"))  # Milliseconds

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
    MONGODB_COLLECTION_AI_TOKEN_USAGE = os.getenv("MONGODB_COLLECTION_AI_TOKEN_USAGE", "ai_token_usage")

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
