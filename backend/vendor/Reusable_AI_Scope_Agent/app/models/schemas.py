from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict

class ClassificationCategory(str, Enum):
    WITHIN_SCOPE = "WITHIN_SCOPE"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    SAFETY_RESTRICTION = "SAFETY_RESTRICTION"

class ActionType(str, Enum):
    ALLOW = "ALLOW"
    REJECT = "REJECT"
    CLARIFY = "CLARIFY"
    SAFETY_RESPONSE = "SAFETY_RESPONSE"

# Scope Configuration Schema
class ScopeConfig(BaseModel):
    agent_name: str = Field(..., description="Name of the domain agent, e.g., Drug Interaction Assistant")
    domain: str = Field(..., description="High-level domain, e.g., Healthcare")
    subdomain: Optional[str] = Field(None, description="Specialized subdomain, e.g., Drug-Drug Interactions")
    purpose: str = Field(..., description="Primary purpose of this AI assistant")
    allowed_topics: List[str] = Field(..., description="List of topics permitted for processing")
    restricted_topics: List[str] = Field(..., description="List of topics strictly prohibited or out of scope")
    safety_rules: List[str] = Field(..., description="Safety and policy enforcement rules")
    knowledge_sources: Optional[List[str]] = Field(default_factory=list, description="Approved knowledge sources")
    response_guidelines: Optional[List[str]] = Field(default_factory=list, description="Guidelines for response generation")

class AgentCreate(ScopeConfig):
    pass

class AgentUpdate(BaseModel):
    agent_name: Optional[str] = None
    domain: Optional[str] = None
    subdomain: Optional[str] = None
    purpose: Optional[str] = None
    allowed_topics: Optional[List[str]] = None
    restricted_topics: Optional[List[str]] = None
    safety_rules: Optional[List[str]] = None
    knowledge_sources: Optional[List[str]] = None
    response_guidelines: Optional[List[str]] = None

class AgentResponse(ScopeConfig):
    id: str
    is_active: bool = True
    created_at: str
    updated_at: str

    model_config = ConfigDict(from_attributes=True)

# Scope Classification Request & Response
class ScopeCheckRequest(BaseModel):
    agent_id: Optional[str] = None
    question: str = Field(..., description="User query to evaluate against scope")
    scope_config: Optional[ScopeConfig] = Field(None, description="Optional dynamic scope config override")

class ScopeCheckResponse(BaseModel):
    classification: ClassificationCategory
    reason: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    action: ActionType
    safety_violations: List[str] = Field(default_factory=list)
    matched_allowed_topics: List[str] = Field(default_factory=list)
    matched_restricted_topics: List[str] = Field(default_factory=list)

# Chat Request & Response
class ChatRequest(BaseModel):
    agent_id: str = Field(..., description="Target Agent ID")
    message: str = Field(..., description="User message")
    session_id: Optional[str] = Field(None, description="Conversation session ID")

class ChatResponse(BaseModel):
    session_id: str
    agent_id: str
    agent_name: str
    user_message: str
    response: str
    classification: ClassificationCategory
    confidence: float
    reason: str
    action: ActionType
    routing_path: str
    response_validation_passed: bool
    execution_time_ms: float

# Audit Log Schema
class AuditLogResponse(BaseModel):
    id: int
    agent_id: str
    query: str
    classification: str
    confidence: float
    reason: str
    action: str
    safety_violations: List[str]
    execution_time_ms: float
    created_at: str

    model_config = ConfigDict(from_attributes=True)
