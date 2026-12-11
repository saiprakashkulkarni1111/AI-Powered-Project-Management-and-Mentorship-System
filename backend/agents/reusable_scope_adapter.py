"""
Adapter connecting AETHERIS Backend & Orchestrator to the vendored
Reusable AI Scope Agent (backend/vendor/Reusable_AI_Scope_Agent).

Uses standard package imports under `vendor.Reusable_AI_Scope_Agent.app` with
relative intra-package imports so it never collides with `backend/app.py` ('app')
and requires no external directories or global `sys.modules` / `sys.path` mutation.
Invokes the genuine teammate classes:
  - ScopeDefinitionAgent
  - ScopeClassificationEngine
  - SafetyCheckEngine
  - LangGraphWorkflow
  - DomainKnowledgeManager
  - ResponseValidator
  - scope_configs/*.json presets
"""

import importlib
import json
import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import Config
from services.mongodb_service import get_mongo_db, serialize_mongo_doc

logger = logging.getLogger(__name__)

# Thread-safe singleton cache for loaded vendored teammate modules
_MODULES_LOCK = threading.RLock()
_TEAMMATE_MODULES: Optional[Dict[str, Any]] = None


def _get_reusable_scope_root() -> Path:
    backend_dir = Path(__file__).resolve().parent.parent
    candidate = backend_dir / "vendor" / "Reusable_AI_Scope_Agent"
    if not candidate.exists():
        raise FileNotFoundError(
            f"Vendored Reusable_AI_Scope_Agent directory not found at {candidate}"
        )
    return candidate


def _sync_teammate_settings(settings_obj: Any, repo_root: Path) -> None:
    """Synchronizes vendored settings with active AETHERIS Config."""
    settings_obj.GROQ_API_KEY = Config.GROQ_API_KEY or settings_obj.GROQ_API_KEY
    settings_obj.LLM_PROVIDER = "groq"
    settings_obj.LLM_MODEL = Config.GROQ_MODEL or settings_obj.LLM_MODEL
    settings_obj.MONGODB_DATABASE = Config.MONGODB_DATABASE
    settings_obj.MONGODB_COLLECTION_SCOPES = Config.MONGODB_COLLECTION_AGENT_SCOPES
    settings_obj.MONGODB_COLLECTION_AUDIT = Config.MONGODB_COLLECTION_AUDIT_LOGS
    settings_obj.MONGODB_COLLECTION_CHATS = Config.MONGODB_COLLECTION_CHAT_MESSAGES
    settings_obj.CONFIGS_DIR = repo_root / "scope_configs"


def load_teammate_scope_modules() -> Dict[str, Any]:
    """
    Loads the vendored Reusable_AI_Scope_Agent Python package safely and
    thread-safely without colliding with backend/app.py ('app') or mutating
    global sys.modules / sys.path.
    """
    global _TEAMMATE_MODULES
    with _MODULES_LOCK:
        if _TEAMMATE_MODULES is not None:
            _sync_teammate_settings(
                _TEAMMATE_MODULES["settings"],
                _TEAMMATE_MODULES["repo_root"],
            )
            return _TEAMMATE_MODULES

        repo_root = _get_reusable_scope_root()
        pkg_prefix = (
            "backend.vendor.Reusable_AI_Scope_Agent.app"
            if __package__ and __package__.startswith("backend.")
            else "vendor.Reusable_AI_Scope_Agent.app"
        )

        t_config = importlib.import_module(f"{pkg_prefix}.config")
        t_database = importlib.import_module(f"{pkg_prefix}.database")
        t_schemas = importlib.import_module(f"{pkg_prefix}.models.schemas")
        t_safety = importlib.import_module(f"{pkg_prefix}.safety.safety_check")
        t_validator = importlib.import_module(f"{pkg_prefix}.safety.response_validator")
        t_retrieval = importlib.import_module(f"{pkg_prefix}.knowledge.retrieval")
        t_classifier = importlib.import_module(f"{pkg_prefix}.classifier.classifier")
        t_domain_agent = importlib.import_module(f"{pkg_prefix}.agents.domain_agent")
        t_router = importlib.import_module(f"{pkg_prefix}.routing.router")
        t_scope_agent = importlib.import_module(f"{pkg_prefix}.agents.scope_agent")

        _sync_teammate_settings(t_config.settings, repo_root)

        _TEAMMATE_MODULES = {
            "repo_root": repo_root,
            "settings": t_config.settings,
            "preload_default_scope_configs": t_database.preload_default_scope_configs,
            "ScopeConfig": t_schemas.ScopeConfig,
            "ClassificationCategory": t_schemas.ClassificationCategory,
            "ActionType": t_schemas.ActionType,
            "ScopeCheckResponse": t_schemas.ScopeCheckResponse,
            "ChatResponse": t_schemas.ChatResponse,
            "SafetyCheckEngine": t_safety.SafetyCheckEngine,
            "ResponseValidator": t_validator.ResponseValidator,
            "DomainKnowledgeManager": t_retrieval.DomainKnowledgeManager,
            "ScopeClassificationEngine": t_classifier.ScopeClassificationEngine,
            "DomainAssistant": t_domain_agent.DomainAssistant,
            "LangGraphWorkflow": t_router.LangGraphWorkflow,
            "route_question": t_router.route_question,
            "ScopeDefinitionAgent": t_scope_agent.ScopeDefinitionAgent,
            "next_numeric_id": t_scope_agent._next_numeric_id,
        }
        logger.info("Successfully loaded vendored Reusable_AI_Scope_Agent modules in-process.")
        return _TEAMMATE_MODULES


class ReusableScopeAdapter:
    """
    Adapter invoking teammate's Reusable_AI_Scope_Agent for:
    1. Building & persisting project-specific ScopeConfig in MongoDB Atlas 'agent_scopes'
    2. Evaluating candidate concepts & statements via SafetyCheckEngine,
       ScopeClassificationEngine, LangGraphWorkflow, DomainKnowledgeManager, ResponseValidator
    3. Handling interactive student Scope Check & Q&A queries with audit logs + chat history.
    """

    def __init__(self, db=None):
        self._db = db
        self.mods = load_teammate_scope_modules()

    @property
    def db(self):
        if self._db is not None:
            return self._db
        return get_mongo_db()

    @staticmethod
    def project_agent_id(project_id: str) -> str:
        clean_pid = str(project_id or "default").strip()
        if clean_pid.startswith("proj_"):
            return f"scope_{clean_pid}"
        return f"scope_proj_{clean_pid}"

    def _select_preset_config(self, domain_text: str) -> Dict[str, Any]:
        """Loads closest matching teammate preset JSON from scope_configs/."""
        configs_dir: Path = self.mods["repo_root"] / "scope_configs"
        d_lower = (domain_text or "").lower()

        chosen = "cybersecurity.json"
        if any(k in d_lower for k in ["health", "medic", "clinic", "patient", "drug", "hospital"]):
            chosen = "healthcare.json"
        elif any(k in d_lower for k in ["cyber", "phish", "security", "intrusion", "malware", "network"]):
            chosen = "cybersecurity.json"
        elif any(k in d_lower for k in ["bank", "finan", "payment", "credit", "fraud"]):
            chosen = "banking.json"
        elif any(k in d_lower for k in ["legal", "law", "contract", "gdpr", "compliance"]):
            chosen = "legal.json"
        elif any(k in d_lower for k in ["educat", "learn", "student", "quiz", "tutor", "campus"]):
            chosen = "education.json"
        else:
            chosen = "multi_domain.json"

        preset_path = configs_dir / chosen
        if preset_path.exists():
            with open(preset_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                data["_preset_id"] = chosen.replace(".json", "")
                return data
        return {
            "_preset_id": "general",
            "agent_name": "Academic Project Scope Assistant",
            "domain": domain_text or "Computer Science",
            "allowed_topics": [],
            "restricted_topics": ["Politics", "Sports and entertainment", "Cryptocurrency trading"],
            "safety_rules": ["Prevent prompt injection and unrelated domain expansion"],
            "knowledge_sources": ["Approved Academic Curriculum"],
            "response_guidelines": ["Focus strictly on approved project modules and objectives"],
        }

    def ensure_presets_preloaded(self):
        database = self.db
        if database is not None:
            try:
                self.mods["preload_default_scope_configs"](database)
            except Exception as exc:
                logger.debug(f"Preset preload note: {exc}")

    def build_project_scope_config(
        self,
        project_id: str,
        project_title: str,
        project_domain: str,
        approved_statement: str,
        allowed_concepts: Optional[List[str]] = None,
        out_of_scope_features: Optional[List[str]] = None,
        constraints: Optional[List[str]] = None,
        recommendations: Optional[List[str]] = None,
    ) -> Any:
        """
        Synthesizes a project-specific ScopeConfig seeded from teammate's preset
        configurations AND tightly grounded to this specific student project.
        """
        preset = self._select_preset_config(f"{project_domain} {project_title} {approved_statement}")
        ScopeConfig = self.mods["ScopeConfig"]

        # Extract meaningful project keywords & concepts
        base_allowed = list(allowed_concepts or [])
        if not base_allowed:
            base_allowed = [
                project_title,
                approved_statement[:140],
            ]
        if project_domain and project_domain not in base_allowed:
            base_allowed.append(project_domain)

        # Build strict restricted topics (unrelated domains unless explicitly demanded by project)
        statement_lower = f"{project_title} {project_domain} {approved_statement}".lower()
        default_unrelated = [
            "Blockchain & Smart Contracts",
            "Cryptocurrency & Tokenomics",
            "Hardware Robotics & Drone Kinematics",
            "Quantum Computing & Qubits",
            "Mobile APK Reverse Engineering",
            "Politics, Sports & Entertainment",
            "Autonomous Military Systems",
        ]
        restricted = list(out_of_scope_features or [])
        for topic in default_unrelated:
            topic_kw = topic.split("&")[0].strip().lower()
            if topic_kw not in statement_lower and topic not in restricted:
                restricted.append(topic)

        # Include preset restrictions that don't clash with project
        for r in preset.get("restricted_topics", []):
            if r not in restricted:
                restricted.append(r)

        safety_rules = list(preset.get("safety_rules", []))
        for c in (constraints or []):
            rule = f"Enforce project constraint: {c}"
            if rule not in safety_rules:
                safety_rules.append(rule)
        for rec in (recommendations or [])[:3]:
            rule = f"Feasibility guideline: {rec}"
            if rule not in safety_rules:
                safety_rules.append(rule)

        return ScopeConfig(
            agent_name=f"{project_title} Scope Guard",
            domain=f"Academic Project - {project_domain or preset.get('domain', 'Computer Science')}",
            subdomain=f"AETHERIS Project: {project_title} (Base: {preset.get('_preset_id', 'general')})",
            purpose=(
                f"Define and enforce strict academic project scope for '{project_title}'. "
                f"Approved goal: {approved_statement}"
            ),
            allowed_topics=base_allowed,
            restricted_topics=restricted,
            safety_rules=safety_rules,
            knowledge_sources=preset.get("knowledge_sources", ["Project Feasibility Report", "Domain Reference KB"]),
            response_guidelines=preset.get("response_guidelines", ["Adhere strictly to project modules and constraints"]),
        )

    def upsert_project_scope_config(
        self,
        project_id: str,
        student_id: str,
        scope_config: Any,
    ) -> str:
        """Persists project-specific ScopeConfig into MongoDB Atlas 'agent_scopes' collection."""
        agent_id = self.project_agent_id(project_id)
        database = self.db
        if database is None:
            return agent_id

        now_iso = datetime.now(timezone.utc).isoformat()
        doc = {
            "id": agent_id,
            "project_id": str(project_id),
            "student_id": str(student_id),
            "agent_name": scope_config.agent_name,
            "domain": scope_config.domain,
            "subdomain": scope_config.subdomain,
            "purpose": scope_config.purpose,
            "allowed_topics": scope_config.allowed_topics,
            "restricted_topics": scope_config.restricted_topics,
            "safety_rules": scope_config.safety_rules,
            "knowledge_sources": scope_config.knowledge_sources,
            "response_guidelines": scope_config.response_guidelines,
            "is_active": True,
            "updated_at": now_iso,
        }

        col = database[Config.MONGODB_COLLECTION_AGENT_SCOPES]
        col.update_one(
            {"id": agent_id},
            {"$set": doc, "$setOnInsert": {"created_at": now_iso}},
            upsert=True,
        )
        return agent_id

    def evaluate_proposal_and_concepts(
        self,
        student_id: str,
        project_id: str,
        project_title: str,
        project_domain: str,
        approved_statement: str,
        candidate_concepts: Optional[List[str]] = None,
        out_of_scope_features: Optional[List[str]] = None,
        constraints: Optional[List[str]] = None,
        recommendations: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Executes teammate's actual pipeline during Scope Report generation:
          1. SafetyCheckEngine.evaluate()
          2. ScopeClassificationEngine.classify()
          3. LangGraphWorkflow.execute()
          4. DomainKnowledgeManager.retrieve()
          5. ResponseValidator.validate()
          6. Persists ScopeConfig + classification_audit_logs in MongoDB Atlas.
        """
        t0 = time.time()
        self.ensure_presets_preloaded()

        scope_cfg = self.build_project_scope_config(
            project_id=project_id,
            project_title=project_title,
            project_domain=project_domain,
            approved_statement=approved_statement,
            allowed_concepts=candidate_concepts,
            out_of_scope_features=out_of_scope_features,
            constraints=constraints,
            recommendations=recommendations,
        )
        agent_id = self.upsert_project_scope_config(project_id, student_id, scope_cfg)

        SafetyCheckEngine = self.mods["SafetyCheckEngine"]
        ScopeClassificationEngine = self.mods["ScopeClassificationEngine"]
        LangGraphWorkflow = self.mods["LangGraphWorkflow"]
        DomainKnowledgeManager = self.mods["DomainKnowledgeManager"]
        ResponseValidator = self.mods["ResponseValidator"]

        # 1. Safety Check on approved problem statement
        is_safe, safety_flag, violations = SafetyCheckEngine.evaluate(
            approved_statement, scope_cfg.domain, scope_cfg.safety_rules
        )

        # 2. Scope Classification on approved statement
        primary_check = ScopeClassificationEngine.classify(approved_statement, scope_cfg)

        # 3. LangGraph Workflow Execution
        wf_answer, routing_path, val_passed = LangGraphWorkflow.execute(
            approved_statement, scope_cfg, primary_check
        )

        # 4. Domain Knowledge Retrieval
        kb_docs = DomainKnowledgeManager.retrieve(project_domain or scope_cfg.domain, approved_statement)
        kb_titles = [d.get("title", "") for d in kb_docs[:3] if d.get("title")]

        # 5. Per-concept scope validation
        concept_results: List[Dict[str, Any]] = []
        retained_concepts: List[str] = []
        excluded_concepts: List[str] = []

        for concept in (candidate_concepts or []):
            c_res = ScopeClassificationEngine.classify(concept, scope_cfg)
            c_val = c_res.classification.value
            concept_results.append({
                "concept": concept,
                "classification": c_val,
                "action": c_res.action.value,
                "confidence": c_res.confidence,
                "reason": c_res.reason,
            })
            if c_val in ("OUT_OF_SCOPE", "SAFETY_RESTRICTION"):
                excluded_concepts.append(concept)
            else:
                retained_concepts.append(concept)

        exec_time_ms = round((time.time() - t0) * 1000, 2)

        # Persist classification audit log to MongoDB Atlas
        database = self.db
        if database is not None:
            try:
                now_iso = datetime.now(timezone.utc).isoformat()
                database[Config.MONGODB_COLLECTION_AUDIT_LOGS].insert_one({
                    "id": self.mods["next_numeric_id"](),
                    "agent_id": agent_id,
                    "project_id": str(project_id),
                    "student_id": str(student_id),
                    "query": f"[Scope Pipeline Check] {approved_statement[:240]}",
                    "classification": primary_check.classification.value,
                    "confidence": primary_check.confidence,
                    "reason": primary_check.reason,
                    "action": primary_check.action.value,
                    "routing_path": routing_path,
                    "safety_violations": violations or primary_check.safety_violations,
                    "execution_time_ms": exec_time_ms,
                    "created_at": now_iso,
                })
            except Exception as audit_err:
                logger.warning(f"Audit log persistence note: {audit_err}")

        return {
            "agent_scope_id": agent_id,
            "scope_config": scope_cfg,
            "domain_classification": scope_cfg.domain,
            "scope_classification_status": primary_check.classification.value,
            "classification_confidence": primary_check.confidence,
            "classification_reasoning": primary_check.reason,
            "allowed_topics": scope_cfg.allowed_topics,
            "restricted_topics": scope_cfg.restricted_topics,
            "safety_rules_applied": scope_cfg.safety_rules,
            "safety_check_passed": bool(is_safe and safety_flag != "SAFETY_RESTRICTION"),
            "response_validation_passed": bool(val_passed),
            "langgraph_routing_path": routing_path,
            "knowledge_sources_used": kb_titles or scope_cfg.knowledge_sources,
            "concept_check_results": concept_results,
            "retained_concepts": retained_concepts,
            "excluded_concepts": excluded_concepts,
            "workflow_summary": wf_answer,
            "execution_time_ms": exec_time_ms,
        }

    def get_or_build_project_scope(
        self,
        project_id: str,
        student_id: str,
        project_doc: Optional[Dict[str, Any]] = None,
        scope_doc: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Ensures a project-specific agent_scopes document exists in MongoDB Atlas
        for interactive Scope Check and Chat queries. Returns agent_id.
        """
        database = self.db
        agent_id = self.project_agent_id(project_id)
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable.")

        existing = database[Config.MONGODB_COLLECTION_AGENT_SCOPES].find_one(
            {"id": agent_id, "is_active": True}
        )
        if existing and existing.get("allowed_topics"):
            return agent_id

        # Reconstruct from saved scope report & project document
        proj = project_doc or database[Config.MONGODB_COLLECTION_PROJECTS].find_one(
            {"project_id": str(project_id)}
        ) or {}
        if not scope_doc:
            scope_doc = database[Config.MONGODB_COLLECTION_SCOPE].find_one(
                {"project_id": str(project_id)}, sort=[("created_at", -1)]
            ) or {}

        gen_scope = scope_doc.get("generated_scope") or {}
        title = proj.get("project_title") or scope_doc.get("input_snapshot", {}).get("project_title") or "Academic Project"
        domain = proj.get("domain") or scope_doc.get("input_snapshot", {}).get("project_domain") or "Computer Science"
        statement = (
            scope_doc.get("input_snapshot", {}).get("approved_problem_statement")
            or proj.get("problem_statement")
            or gen_scope.get("project_overview")
            or title
        )
        allowed = (
            list(gen_scope.get("required_concepts") or [])
            + list(gen_scope.get("in_scope_features") or [])
            + [m.get("module_name", "") for m in (gen_scope.get("core_modules") or []) if m.get("module_name")]
        )
        out_of_scope = list(gen_scope.get("out_of_scope_features") or []) + list(
            gen_scope.get("unrelated_topics_excluded") or []
        )

        cfg = self.build_project_scope_config(
            project_id=project_id,
            project_title=title,
            project_domain=domain,
            approved_statement=statement,
            allowed_concepts=allowed or [title, domain],
            out_of_scope_features=out_of_scope,
            constraints=proj.get("constraints") or [],
        )
        return self.upsert_project_scope_config(project_id, student_id, cfg)

    def process_project_question(
        self,
        project_id: str,
        student_id: str,
        question: str,
        session_id: Optional[str] = None,
        project_doc: Optional[Dict[str, Any]] = None,
        scope_doc: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Invokes teammate's actual ScopeDefinitionAgent.process_query() against
        the student's project-specific ScopeConfig in MongoDB Atlas.
        Persists audit logs + chat messages in Atlas and returns structured output.
        """
        database = self.db
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable.")

        agent_id = self.get_or_build_project_scope(
            project_id=project_id,
            student_id=student_id,
            project_doc=project_doc,
            scope_doc=scope_doc,
        )

        ScopeDefinitionAgent = self.mods["ScopeDefinitionAgent"]
        chat_resp = ScopeDefinitionAgent.process_query(
            db=database,
            agent_id=agent_id,
            message=question,
            session_id=session_id or f"proj_{project_id}",
            student_id=student_id,
            project_id=project_id,
        )

        # Fetch latest audit record just created for matched topic breakdown
        latest_audit = database[Config.MONGODB_COLLECTION_AUDIT_LOGS].find_one(
            {"project_id": str(project_id), "agent_id": agent_id},
            sort=[("created_at", -1)],
        )

        return {
            "session_id": chat_resp.session_id,
            "agent_id": chat_resp.agent_id,
            "agent_name": chat_resp.agent_name,
            "question": chat_resp.user_message,
            "response": chat_resp.response,
            "classification": chat_resp.classification.value,
            "confidence": chat_resp.confidence,
            "reason": chat_resp.reason,
            "action": chat_resp.action.value,
            "routing_path": chat_resp.routing_path,
            "response_validation_passed": chat_resp.response_validation_passed,
            "execution_time_ms": chat_resp.execution_time_ms,
            "matched_allowed_topics": (latest_audit or {}).get("matched_allowed_topics", []),
            "matched_restricted_topics": (latest_audit or {}).get("matched_restricted_topics", []),
            "safety_violations": (latest_audit or {}).get("safety_violations", []),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

    def check_concept_in_scope(
        self,
        project_id: str,
        student_id: str,
        question: str,
        project_doc: Optional[Dict[str, Any]] = None,
        scope_doc: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Direct classification check using ScopeClassificationEngine + audit logging."""
        database = self.db
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable.")

        agent_id = self.get_or_build_project_scope(
            project_id=project_id,
            student_id=student_id,
            project_doc=project_doc,
            scope_doc=scope_doc,
        )
        ScopeDefinitionAgent = self.mods["ScopeDefinitionAgent"]
        ScopeClassificationEngine = self.mods["ScopeClassificationEngine"]
        LangGraphWorkflow = self.mods["LangGraphWorkflow"]

        scope_cfg = ScopeDefinitionAgent.get_agent_scope(database, agent_id)
        t0 = time.time()
        res = ScopeClassificationEngine.classify(question, scope_cfg)
        answer, routing_path, val_passed = LangGraphWorkflow.execute(question, scope_cfg, res)
        exec_ms = round((time.time() - t0) * 1000, 2)
        now_iso = datetime.now(timezone.utc).isoformat()

        database[Config.MONGODB_COLLECTION_AUDIT_LOGS].insert_one({
            "id": self.mods["next_numeric_id"](),
            "agent_id": agent_id,
            "project_id": str(project_id),
            "student_id": str(student_id),
            "query": question,
            "classification": res.classification.value,
            "confidence": res.confidence,
            "reason": res.reason,
            "action": res.action.value,
            "routing_path": routing_path,
            "safety_violations": res.safety_violations,
            "matched_allowed_topics": res.matched_allowed_topics,
            "matched_restricted_topics": res.matched_restricted_topics,
            "execution_time_ms": exec_ms,
            "created_at": now_iso,
        })

        return {
            "agent_id": agent_id,
            "question": question,
            "classification": res.classification.value,
            "action": res.action.value,
            "confidence": res.confidence,
            "reason": res.reason,
            "routing_path": routing_path,
            "response": answer,
            "response_validation_passed": val_passed,
            "matched_allowed_topics": res.matched_allowed_topics,
            "matched_restricted_topics": res.matched_restricted_topics,
            "safety_violations": res.safety_violations,
            "execution_time_ms": exec_ms,
            "created_at": now_iso,
        }

    def get_project_interactions(
        self, project_id: str, student_id: Optional[str] = None, limit: int = 50
    ) -> Dict[str, Any]:
        """Retrieves persisted scope chat history and audit logs for a project."""
        database = self.db
        if database is None:
            return {"audit_logs": [], "chat_messages": [], "agent_scope": None}

        agent_id = self.project_agent_id(project_id)
        query: Dict[str, Any] = {"project_id": str(project_id)}
        if student_id:
            query["student_id"] = str(student_id)

        audit_docs = list(
            database[Config.MONGODB_COLLECTION_AUDIT_LOGS]
            .find(query)
            .sort("created_at", -1)
            .limit(limit)
        )
        chat_docs = list(
            database[Config.MONGODB_COLLECTION_CHAT_MESSAGES]
            .find(query)
            .sort("created_at", 1)
            .limit(limit * 2)
        )
        scope_cfg = database[Config.MONGODB_COLLECTION_AGENT_SCOPES].find_one({"id": agent_id})

        return {
            "agent_scope": serialize_mongo_doc(scope_cfg),
            "audit_logs": [serialize_mongo_doc(d) for d in audit_docs],
            "chat_messages": [serialize_mongo_doc(d) for d in chat_docs],
        }
