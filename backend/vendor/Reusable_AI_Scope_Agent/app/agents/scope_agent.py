import time
import threading
import uuid
import logging
from datetime import datetime, timezone
from typing import Optional, Any
from ..config import settings
from ..models.schemas import ScopeConfig, ScopeCheckResponse, ChatResponse
from ..classifier.classifier import ScopeClassificationEngine
from ..routing.router import LangGraphWorkflow

logger = logging.getLogger("scope_agent.agent")

_ID_LOCK = threading.Lock()
_LAST_NUMERIC_ID = 0


def _next_numeric_id() -> int:
    """Thread-safe monotonic millisecond-scale numeric ID generator."""
    global _LAST_NUMERIC_ID
    with _ID_LOCK:
        candidate = int(time.time() * 1000)
        if candidate <= _LAST_NUMERIC_ID:
            candidate = _LAST_NUMERIC_ID + 1
        _LAST_NUMERIC_ID = candidate
        return candidate

class ScopeDefinitionAgent:
    """
    Main Scope Definition Agent coordinator.
    Acts as the control mechanism between the user and domain-specific AI assistants,
    persisting audit logs and conversation history in MongoDB Atlas.
    """

    @classmethod
    def get_agent_scope(cls, db: Any, agent_id: str) -> Optional[ScopeConfig]:
        """Fetches agent scope configuration from MongoDB Atlas."""
        scopes_col = db[settings.MONGODB_COLLECTION_SCOPES]
        agent_doc = scopes_col.find_one({"id": agent_id, "is_active": True})
        if not agent_doc:
            return None
        return ScopeConfig(
            agent_name=agent_doc.get("agent_name", ""),
            domain=agent_doc.get("domain", ""),
            subdomain=agent_doc.get("subdomain"),
            purpose=agent_doc.get("purpose", ""),
            allowed_topics=agent_doc.get("allowed_topics") or [],
            restricted_topics=agent_doc.get("restricted_topics") or [],
            safety_rules=agent_doc.get("safety_rules") or [],
            knowledge_sources=agent_doc.get("knowledge_sources") or [],
            response_guidelines=agent_doc.get("response_guidelines") or []
        )

    @classmethod
    def process_query(
        cls,
        db: Any,
        agent_id: str,
        message: str,
        session_id: Optional[str] = None,
        student_id: Optional[str] = None,
        project_id: Optional[str] = None,
    ) -> ChatResponse:
        start_time = time.time()
        sid = session_id or str(uuid.uuid4())

        # 1. Retrieve Scope Configuration from MongoDB Atlas
        scope = cls.get_agent_scope(db, agent_id)
        if not scope:
            raise ValueError(f"Agent with ID '{agent_id}' not found or inactive in database.")

        # 2. Scope Classification
        scope_result: ScopeCheckResponse = ScopeClassificationEngine.classify(message, scope)

        # 3. LangGraph Workflow Execution & Routing
        final_answer, routing_path, val_passed = LangGraphWorkflow.execute(message, scope, scope_result)
        exec_time = round((time.time() - start_time) * 1000, 2)
        now_iso = datetime.now(timezone.utc).isoformat()

        # 4. Save Audit Log to MongoDB Atlas
        try:
            audit_doc = {
                "id": _next_numeric_id(),  # Numeric ID compatible with AuditLogResponse schema
                "agent_id": agent_id,
                "student_id": str(student_id) if student_id else None,
                "project_id": str(project_id) if project_id else None,
                "query": message,
                "classification": scope_result.classification.value,
                "confidence": scope_result.confidence,
                "reason": scope_result.reason,
                "action": scope_result.action.value,
                "routing_path": routing_path,
                "safety_violations": scope_result.safety_violations,
                "matched_allowed_topics": scope_result.matched_allowed_topics,
                "matched_restricted_topics": scope_result.matched_restricted_topics,
                "execution_time_ms": exec_time,
                "created_at": now_iso
            }
            db[settings.MONGODB_COLLECTION_AUDIT].insert_one(audit_doc)

            # 5. Save Chat Interaction to MongoDB Atlas
            user_msg = {
                "id": _next_numeric_id(),
                "session_id": sid,
                "agent_id": agent_id,
                "student_id": str(student_id) if student_id else None,
                "project_id": str(project_id) if project_id else None,
                "role": "user",
                "content": message,
                "classification": scope_result.classification.value,
                "metadata_json": {"confidence": scope_result.confidence},
                "created_at": now_iso
            }
            bot_msg = {
                "id": _next_numeric_id(),
                "session_id": sid,
                "agent_id": agent_id,
                "student_id": str(student_id) if student_id else None,
                "project_id": str(project_id) if project_id else None,
                "role": "assistant",
                "content": final_answer,
                "classification": scope_result.classification.value,
                "action": scope_result.action.value,
                "reason": scope_result.reason,
                "metadata_json": {
                    "routing_path": routing_path,
                    "execution_time_ms": exec_time,
                    "response_validation_passed": val_passed,
                    "matched_allowed_topics": scope_result.matched_allowed_topics,
                    "matched_restricted_topics": scope_result.matched_restricted_topics,
                    "safety_violations": scope_result.safety_violations,
                },
                "created_at": now_iso
            }
            db[settings.MONGODB_COLLECTION_CHATS].insert_many([user_msg, bot_msg])
        except Exception as e:
            logger.error(f"Error persisting interaction to MongoDB Atlas: {e}")

        return ChatResponse(
            session_id=sid,
            agent_id=agent_id,
            agent_name=scope.agent_name,
            user_message=message,
            response=final_answer,
            classification=scope_result.classification,
            confidence=scope_result.confidence,
            reason=scope_result.reason,
            action=scope_result.action,
            routing_path=routing_path,
            response_validation_passed=val_passed,
            execution_time_ms=exec_time
        )
