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

    # Dual-LLM Provider Routing Configuration (hybrid | groq | gemini)
    LLM_PROVIDER = os.getenv("LLM_PROVIDER", "hybrid").strip().lower()
    LLM_FALLBACK_ENABLED = os.getenv("LLM_FALLBACK_ENABLED", "true").lower() in ("true", "1", "yes")
    LLM_CIRCUIT_BREAKER_THRESHOLD = int(os.getenv("LLM_CIRCUIT_BREAKER_THRESHOLD", "3"))
    LLM_CIRCUIT_BREAKER_COOLDOWN_SECONDS = float(os.getenv("LLM_CIRCUIT_BREAKER_COOLDOWN_SECONDS", "60.0"))

    # Google Gemini AI Provider Configuration (google-genai SDK)
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    GEMINI_HTTP_TIMEOUT = int(os.getenv("GEMINI_HTTP_TIMEOUT", "90"))
    GEMINI_RETRY_ATTEMPTS = int(os.getenv("GEMINI_RETRY_ATTEMPTS", "2"))
    GEMINI_DEFAULT_MAX_OUTPUT_TOKENS = int(os.getenv("GEMINI_DEFAULT_MAX_OUTPUT_TOKENS", "4096"))

    # Groq AI Provider Configuration
    GROQ_API_KEY = os.getenv("GROQ_API_KEY")
    GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    GROQ_FALLBACK_MODELS = os.getenv("GROQ_FALLBACK_MODELS", "llama-3.1-8b-instant")
    GROQ_HTTP_TIMEOUT = int(os.getenv("GROQ_HTTP_TIMEOUT", "180"))  # Seconds
    # Groq Whisper Speech-to-Text Configuration (reuses GROQ_API_KEY)
    GROQ_WHISPER_MODEL = os.getenv("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo").strip() or "whisper-large-v3-turbo"
    GROQ_WHISPER_ENDPOINT = os.getenv(
        "GROQ_WHISPER_ENDPOINT",
        "https://api.groq.com/openai/v1/audio/transcriptions",
    ).strip() or "https://api.groq.com/openai/v1/audio/transcriptions"
    GROQ_WHISPER_TIMEOUT_SECONDS = float(os.getenv("GROQ_WHISPER_TIMEOUT_SECONDS", "45.0"))
    GROQ_WHISPER_MAX_AUDIO_BYTES = int(os.getenv("GROQ_WHISPER_MAX_AUDIO_BYTES", str(10 * 1024 * 1024)))
    GROQ_RETRY_ATTEMPTS = int(os.getenv("GROQ_RETRY_ATTEMPTS", "2"))
    GROQ_BACKOFF_BASE_SECONDS = float(os.getenv("GROQ_BACKOFF_BASE_SECONDS", "1.0"))
    GROQ_TIMEOUT_SECONDS = float(os.getenv("GROQ_TIMEOUT_SECONDS", "90"))
    GROQ_TPM_LIMIT = int(os.getenv("GROQ_TPM_LIMIT", "8000"))
    GROQ_RATE_LIMIT_MAX_WAIT_SECONDS = float(os.getenv("GROQ_RATE_LIMIT_MAX_WAIT_SECONDS", "8.0"))
    MENTOR_REQUEST_TOKEN_BUDGET = int(os.getenv("MENTOR_REQUEST_TOKEN_BUDGET", "6000"))
    MENTOR_MAX_COMPLETION_TOKENS = int(os.getenv("MENTOR_MAX_COMPLETION_TOKENS", "1024"))
    MENTOR_REASONING_EFFORT = os.getenv("MENTOR_REASONING_EFFORT", "low")
    MENTOR_HISTORY_MESSAGE_LIMIT = int(os.getenv("MENTOR_HISTORY_MESSAGE_LIMIT", "8"))
    MENTOR_SUMMARY_TRIGGER_MESSAGES = int(os.getenv("MENTOR_SUMMARY_TRIGGER_MESSAGES", "12"))
    DOCUMENTATION_REQUEST_TOKEN_BUDGET = int(os.getenv("DOCUMENTATION_REQUEST_TOKEN_BUDGET", "6500"))
    DOCUMENTATION_MAX_COMPLETION_TOKENS = int(os.getenv("DOCUMENTATION_MAX_COMPLETION_TOKENS", "2200"))
    RISK_MAX_COMPLETION_TOKENS = int(os.getenv("RISK_MAX_COMPLETION_TOKENS", "2000"))
    TECH_STACK_MAX_COMPLETION_TOKENS = int(os.getenv("TECH_STACK_MAX_COMPLETION_TOKENS", "2600"))
    RISK_MAX_COMPLETION_CEILING = int(os.getenv("RISK_MAX_COMPLETION_CEILING", "3000"))
    TECH_STACK_MAX_COMPLETION_CEILING = int(os.getenv("TECH_STACK_MAX_COMPLETION_CEILING", "3600"))
    FACULTY_MENTOR_SUMMARY_MAX_COMPLETION_TOKENS = int(os.getenv("FACULTY_MENTOR_SUMMARY_MAX_COMPLETION_TOKENS", "1400"))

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
    MONGODB_COLLECTION_SKILL_ASSESSMENT_SESSIONS = os.getenv("MONGODB_COLLECTION_SKILL_ASSESSMENT_SESSIONS", "skill_assessment_sessions")
    MONGODB_COLLECTION_WEEKLY_PLANS = os.getenv("MONGODB_COLLECTION_WEEKLY_PLANS", "weekly_plans")
    MONGODB_COLLECTION_WEEKLY_REPORTS = os.getenv("MONGODB_COLLECTION_WEEKLY_REPORTS", "weekly_reports")
    MONGODB_COLLECTION_DEADLINE_ALERTS = os.getenv("MONGODB_COLLECTION_DEADLINE_ALERTS", "deadline_alerts")
    MONGODB_COLLECTION_AI_PROPOSALS = os.getenv("MONGODB_COLLECTION_AI_PROPOSALS", "ai_planning_proposals")
    MONGODB_COLLECTION_TEAMS = os.getenv("MONGODB_COLLECTION_TEAMS", "teams")
    MONGODB_COLLECTION_AI_TOKEN_USAGE = os.getenv("MONGODB_COLLECTION_AI_TOKEN_USAGE", "ai_token_usage")
    MONGODB_COLLECTION_AI_CONVERSATIONS = os.getenv("MONGODB_COLLECTION_AI_CONVERSATIONS", "ai_conversations")
    MONGODB_COLLECTION_AI_MESSAGES = os.getenv("MONGODB_COLLECTION_AI_MESSAGES", "ai_messages")
    MONGODB_COLLECTION_STUDENT_CHECKINS = os.getenv("MONGODB_COLLECTION_STUDENT_CHECKINS", "student_checkins")
    MONGODB_COLLECTION_PROGRESS_UPDATES = os.getenv("MONGODB_COLLECTION_PROGRESS_UPDATES", "progress_updates")
    MONGODB_COLLECTION_PROGRESS_REPORTS = os.getenv("MONGODB_COLLECTION_PROGRESS_REPORTS", "progress_reports")
    MONGODB_COLLECTION_PROJECT_BLOCKERS = os.getenv("MONGODB_COLLECTION_PROJECT_BLOCKERS", "project_blockers")
    MONGODB_COLLECTION_TIMELINE_ADJUSTMENTS = os.getenv("MONGODB_COLLECTION_TIMELINE_ADJUSTMENTS", "timeline_adjustments")
    MONGODB_COLLECTION_NOTIFICATIONS = os.getenv("MONGODB_COLLECTION_NOTIFICATIONS", "notifications")
    MONGODB_COLLECTION_MENTOR_CONFIRMATIONS = os.getenv("MONGODB_COLLECTION_MENTOR_CONFIRMATIONS", "mentor_action_confirmations")
    MONGODB_COLLECTION_CONVERSATION_SUMMARIES = os.getenv("MONGODB_COLLECTION_CONVERSATION_SUMMARIES", "conversation_summaries")
    MONGODB_COLLECTION_DOCUMENTATION_REPORTS = os.getenv("MONGODB_COLLECTION_DOCUMENTATION_REPORTS", "documentation_reports")
    MONGODB_COLLECTION_DOCUMENTATION_TOKEN_USAGE = os.getenv("MONGODB_COLLECTION_DOCUMENTATION_TOKEN_USAGE", "documentation_token_usage")
    MONGODB_COLLECTION_PROJECT_RISKS = os.getenv("MONGODB_COLLECTION_PROJECT_RISKS", "project_risks")
    MONGODB_COLLECTION_TECH_STACK = os.getenv("MONGODB_COLLECTION_TECH_STACK", "tech_stack_reports")
    MONGODB_COLLECTION_MENTOR_SUMMARIES = os.getenv("MONGODB_COLLECTION_MENTOR_SUMMARIES", "mentor_summaries")
    MONGODB_COLLECTION_FACULTY_ASSIGNMENTS = os.getenv("MONGODB_COLLECTION_FACULTY_ASSIGNMENTS", "faculty_assignments")
    MONGODB_COLLECTION_ROLE_INVITATIONS = os.getenv("MONGODB_COLLECTION_ROLE_INVITATIONS", "role_invitations")
    MONGODB_COLLECTION_ROLE_REQUESTS = os.getenv("MONGODB_COLLECTION_ROLE_REQUESTS", "role_requests")

    # Mentor Connect Collections (Human-to-Human Faculty-Student Communication)
    MONGODB_COLLECTION_MC_CONVERSATIONS = os.getenv("MONGODB_COLLECTION_MC_CONVERSATIONS", "faculty_student_conversations")
    MONGODB_COLLECTION_MC_MESSAGES = os.getenv("MONGODB_COLLECTION_MC_MESSAGES", "faculty_student_messages")
    MONGODB_COLLECTION_MC_DOCUMENTS = os.getenv("MONGODB_COLLECTION_MC_DOCUMENTS", "shared_document_metadata")
    MONGODB_COLLECTION_MC_REVIEWS = os.getenv("MONGODB_COLLECTION_MC_REVIEWS", "document_reviews")
    MONGODB_COLLECTION_MC_REMINDERS = os.getenv("MONGODB_COLLECTION_MC_REMINDERS", "faculty_reminders")
    MONGODB_GRIDFS_MC_BUCKET = os.getenv("MONGODB_GRIDFS_MC_BUCKET", "mentor_connect_files")

    # Administrator onboarding codes for privileged registration (default empty = invitation-only)
    FACULTY_REGISTRATION_CODE = os.getenv("FACULTY_REGISTRATION_CODE", "").strip()
    ADMIN_REGISTRATION_CODE = os.getenv("ADMIN_REGISTRATION_CODE", "").strip()

    # Mentor Connect Upload & Polling Configuration
    MENTOR_CONNECT_MAX_FILE_BYTES = int(os.getenv("MENTOR_CONNECT_MAX_FILE_BYTES", str(10 * 1024 * 1024)))
    MENTOR_CONNECT_MAX_ATTACHMENTS_PER_MESSAGE = int(os.getenv("MENTOR_CONNECT_MAX_ATTACHMENTS_PER_MESSAGE", "5"))
    MENTOR_CONNECT_ALLOWED_EXTENSIONS = {".pdf", ".docx", ".pptx", ".xlsx", ".txt", ".png", ".jpg", ".jpeg"}
    MENTOR_CONNECT_POLL_INTERVAL_MS = int(os.getenv("MENTOR_CONNECT_POLL_INTERVAL_MS", "5000"))

    # Progress Health Assessment Configurable Thresholds
    PROGRESS_AT_RISK_GAP_PCT = float(os.getenv("PROGRESS_AT_RISK_GAP_PCT", "15.0"))
    PROGRESS_DELAYED_GAP_PCT = float(os.getenv("PROGRESS_DELAYED_GAP_PCT", "30.0"))
    PROGRESS_AT_RISK_OVERDUE_COUNT = int(os.getenv("PROGRESS_AT_RISK_OVERDUE_COUNT", "1"))
    PROGRESS_DELAYED_OVERDUE_COUNT = int(os.getenv("PROGRESS_DELAYED_OVERDUE_COUNT", "3"))
    PROGRESS_AT_RISK_BLOCKER_COUNT = int(os.getenv("PROGRESS_AT_RISK_BLOCKER_COUNT", "1"))
    PROGRESS_DELAYED_BLOCKER_COUNT = int(os.getenv("PROGRESS_DELAYED_BLOCKER_COUNT", "2"))

    # Optional Vercel Cron authorization secret for scheduled reminder triggers
    CRON_SECRET = os.getenv("CRON_SECRET", "")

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

    # Configurable Skill Assessment & Onboarding Thresholds
    SKILL_ASSESSMENT_MAX_TECHS = int(os.getenv("SKILL_ASSESSMENT_MAX_TECHS", "5"))
    SKILL_ASSESSMENT_FOUNDATIONAL_COUNT = int(os.getenv("SKILL_ASSESSMENT_FOUNDATIONAL_COUNT", "10"))
    SKILL_ASSESSMENT_MIN_COVERAGE_PER_TECH = int(os.getenv("SKILL_ASSESSMENT_MIN_COVERAGE_PER_TECH", "2"))
    SKILL_ASSESSMENT_EXPIRY_MINUTES = int(os.getenv("SKILL_ASSESSMENT_EXPIRY_MINUTES", "60"))
    SKILL_PROFICIENCY_INTERMEDIATE_THRESHOLD = float(os.getenv("SKILL_PROFICIENCY_INTERMEDIATE_THRESHOLD", "50.0"))
    SKILL_PROFICIENCY_ADVANCED_THRESHOLD = float(os.getenv("SKILL_PROFICIENCY_ADVANCED_THRESHOLD", "80.0"))
    SKILL_ASSESSMENT_RECOMMENDATIONS_ENABLED = os.getenv("SKILL_ASSESSMENT_RECOMMENDATIONS_ENABLED", "true").lower() in ("true", "1", "yes")
    SKILL_ASSESSMENT_MAX_COMPLETION_TOKENS_PER_QUESTION = int(os.getenv("SKILL_ASSESSMENT_MAX_COMPLETION_TOKENS_PER_QUESTION", "320"))
    SKILL_ASSESSMENT_MAX_COMPLETION_TOKENS_CAP = int(os.getenv("SKILL_ASSESSMENT_MAX_COMPLETION_TOKENS_CAP", "3600"))
    SKILL_ASSESSMENT_GENERATION_RETRIES = int(os.getenv("SKILL_ASSESSMENT_GENERATION_RETRIES", "2"))
    SKILL_ASSESSMENT_MAX_QUESTIONS_PER_CALL = int(os.getenv("SKILL_ASSESSMENT_MAX_QUESTIONS_PER_CALL", "5"))
    SKILL_ASSESSMENT_MAX_TOTAL_CALLS = int(os.getenv("SKILL_ASSESSMENT_MAX_TOTAL_CALLS", "18"))
