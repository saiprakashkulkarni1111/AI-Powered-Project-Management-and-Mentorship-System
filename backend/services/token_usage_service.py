"""Centralized AI Token Usage Extraction, Aggregation, and MongoDB Persistence Service."""

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import logging
from typing import Any, Iterator, Optional
import uuid

from bson import ObjectId

from config import Config
from services.mongodb_service import get_mongo_db, serialize_mongo_doc

logger = logging.getLogger("Aetheris.TokenUsage")


# Canonical agent display labels
AGENT_LABELS = {
    "feasibility_agent": "Feasibility Agent",
    "scope_agent": "Scope Definition Agent",
    "milestone_planning_agent": "Milestone & Timeline Agent",
    "skill_assessment": "Skill Assessment Agent",
    "report_generator": "Project Report Generator",
    "mentor_chat": "Academic Mentor Chat",
    "conversational_mentor": "Conversational Mentor Agent",
    "progress_tracking_agent": "Progress Tracking Agent",
    "risk_assessment_agent": "Risk Assessment Agent",
    "documentation_agent": "Documentation Generation Agent",
    "tech_stack_agent": "Tech Stack Recommendation Agent",
    "automated_mentor_summaries": "Automated Mentor Summaries",
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _safe_int(val: Any) -> Optional[int]:
    if val is None or isinstance(val, bool):
        return None
    try:
        parsed = int(val)
        return max(0, parsed)
    except (TypeError, ValueError):
        return None


def _read_attr_or_key(obj: Any, *keys: str) -> Any:
    if obj is None:
        return None
    for key in keys:
        if isinstance(obj, dict):
            if key in obj and obj[key] is not None:
                return obj[key]
        else:
            val = getattr(obj, key, None)
            if val is not None:
                return val
    return None


def empty_usage() -> dict[str, Any]:
    """Return an initialized empty token usage accumulator structure."""
    return {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "reasoning_tokens": 0,
        "total_tokens": 0,
        "calls": 0,
        "llm_call_count": 0,
        "retry_count": 0,
        "fallback_used": False,
        "usage_available": False,
        "usage_unavailable_calls": 0,
        "call_breakdown": [],
        "by_model": {},
        "by_provider": {},
    }


def extract_usage_metadata(
    response: Any,
    model_name: Optional[str] = None,
    provider: str = "groq",
) -> dict[str, Any]:
    """Extract actual token counts from Gemini `usage_metadata` or Groq `usage` cleanly.

    Never estimates token counts when usage metadata is absent.
    """
    meta = _read_attr_or_key(response, "usage_metadata", "usage")
    model_key = str(
        _read_attr_or_key(response, "model", "model_version") or model_name or "unknown"
    ).strip()
    prov_key = str(provider or "groq").strip().lower() or "groq"

    if meta is None:
        return {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "reasoning_tokens": 0,
            "total_tokens": 0,
            "calls": 1,
            "llm_call_count": 1,
            "retry_count": 0,
            "fallback_used": False,
            "provider": prov_key,
            "usage_available": False,
            "usage_unavailable_calls": 1,
            "call_breakdown": [
                {
                    "call_index": 1,
                    "provider": prov_key,
                    "model": model_key,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "reasoning_tokens": 0,
                    "total_tokens": 0,
                    "usage_available": False,
                }
            ],
            "by_model": {
                model_key: {
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "calls": 1,
                    "usage_available": False,
                }
            },
            "by_provider": {
                prov_key: {
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "reasoning_tokens": 0,
                    "total_tokens": 0,
                    "calls": 1,
                    "usage_available": False,
                }
            },
        }

    prompt_raw = _safe_int(
        _read_attr_or_key(meta, "prompt_token_count", "prompt_tokens", "input_tokens")
    )
    completion_raw = _safe_int(
        _read_attr_or_key(meta, "candidates_token_count", "completion_tokens", "output_tokens")
    )
    thoughts_raw = _safe_int(_read_attr_or_key(meta, "thoughts_token_count"))
    # Groq reports reasoning tokens inside completion_tokens_details.reasoning_tokens
    comp_details = _read_attr_or_key(meta, "completion_tokens_details")
    groq_reasoning_raw = _safe_int(_read_attr_or_key(comp_details, "reasoning_tokens"))
    reasoning_tokens = (thoughts_raw if thoughts_raw is not None else (groq_reasoning_raw or 0))
    total_raw = _safe_int(
        _read_attr_or_key(meta, "total_token_count", "total_tokens")
    )

    has_any = any(v is not None for v in (prompt_raw, completion_raw, total_raw))
    prompt_tokens = prompt_raw or 0
    completion_tokens = completion_raw or 0
    if total_raw is not None:
        total_tokens = total_raw
    elif has_any:
        total_tokens = prompt_tokens + completion_tokens + (thoughts_raw or 0)
    else:
        total_tokens = 0

    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "reasoning_tokens": reasoning_tokens,
        "total_tokens": total_tokens,
        "calls": 1,
        "llm_call_count": 1,
        "retry_count": 0,
        "fallback_used": False,
        "provider": prov_key,
        "usage_available": bool(has_any),
        "usage_unavailable_calls": 0 if has_any else 1,
        "call_breakdown": [
            {
                "call_index": 1,
                "provider": prov_key,
                "model": model_key,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "reasoning_tokens": reasoning_tokens,
                "total_tokens": total_tokens,
                "usage_available": bool(has_any),
            }
        ],
        "by_model": {
            model_key: {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "calls": 1,
                "usage_available": bool(has_any),
            }
        },
        "by_provider": {
            prov_key: {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "reasoning_tokens": reasoning_tokens,
                "total_tokens": total_tokens,
                "calls": 1,
                "usage_available": bool(has_any),
            }
        },
    }


def merge_usage(base: Optional[dict[str, Any]], addition: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Safely accumulate token usage across multiple AI calls/retries without mutation."""
    result = empty_usage()
    for part in (base, addition):
        if not isinstance(part, dict):
            continue
        p_calls = _safe_int(part.get("calls"))
        if p_calls is None:
            p_calls = _safe_int(part.get("llm_call_count")) or 0
        result["prompt_tokens"] += _safe_int(part.get("prompt_tokens")) or 0
        result["completion_tokens"] += _safe_int(part.get("completion_tokens")) or 0
        result["reasoning_tokens"] += _safe_int(part.get("reasoning_tokens")) or 0
        result["total_tokens"] += _safe_int(part.get("total_tokens")) or 0
        result["retry_count"] += _safe_int(part.get("retry_count")) or 0
        if part.get("fallback_used"):
            result["fallback_used"] = True
        result["calls"] += p_calls
        result["llm_call_count"] = result["calls"]
        if part.get("usage_available"):
            result["usage_available"] = True
        unavail = _safe_int(part.get("usage_unavailable_calls"))
        if unavail is not None:
            result["usage_unavailable_calls"] += unavail
        elif p_calls > 0 and not part.get("usage_available"):
            result["usage_unavailable_calls"] += p_calls

        for item in part.get("call_breakdown") or []:
            if not isinstance(item, dict):
                continue
            entry_item = dict(item)
            entry_item["call_index"] = len(result["call_breakdown"]) + 1
            result["call_breakdown"].append(entry_item)

        for mod_name, mod_stats in (part.get("by_model") or {}).items():
            if not isinstance(mod_stats, dict):
                continue
            entry = result["by_model"].setdefault(
                str(mod_name),
                {
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "calls": 0,
                    "usage_available": False,
                },
            )
            entry["prompt_tokens"] += _safe_int(mod_stats.get("prompt_tokens")) or 0
            entry["completion_tokens"] += _safe_int(mod_stats.get("completion_tokens")) or 0
            entry["total_tokens"] += _safe_int(mod_stats.get("total_tokens")) or 0
            entry["calls"] += _safe_int(mod_stats.get("calls")) or 0
            if mod_stats.get("usage_available"):
                entry["usage_available"] = True

        for prov_name, prov_stats in (part.get("by_provider") or {}).items():
            if not isinstance(prov_stats, dict):
                continue
            p_entry = result["by_provider"].setdefault(
                str(prov_name),
                {
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "reasoning_tokens": 0,
                    "total_tokens": 0,
                    "calls": 0,
                    "usage_available": False,
                },
            )
            p_entry["prompt_tokens"] += _safe_int(prov_stats.get("prompt_tokens")) or 0
            p_entry["completion_tokens"] += _safe_int(prov_stats.get("completion_tokens")) or 0
            p_entry["reasoning_tokens"] += _safe_int(prov_stats.get("reasoning_tokens")) or 0
            p_entry["total_tokens"] += _safe_int(prov_stats.get("total_tokens")) or 0
            p_entry["calls"] += _safe_int(prov_stats.get("calls")) or 0
            if prov_stats.get("usage_available"):
                p_entry["usage_available"] = True

    if result["total_tokens"] == 0 and (result["prompt_tokens"] or result["completion_tokens"]):
        result["total_tokens"] = result["prompt_tokens"] + result["completion_tokens"]
    return result


def _resolve_model_from_usage(usage: dict[str, Any], default_model: Optional[str]) -> str:
    by_model = usage.get("by_model") or {}
    if by_model:
        # Prefer the last recorded model if multiple calls used a fallback
        return list(by_model.keys())[-1]
    return str(default_model or getattr(Config, "GROQ_MODEL", None) or "openai/gpt-oss-120b")


def _safe_oid(val: Any) -> Optional[ObjectId]:
    if isinstance(val, ObjectId):
        return val
    if isinstance(val, str) and ObjectId.is_valid(val.strip()):
        return ObjectId(val.strip())
    return None


def _id_candidates(val: Any) -> list[Any]:
    if val is None:
        return []
    candidates: list[Any] = []
    oid = _safe_oid(val)
    if oid is not None:
        candidates.append(oid)
    str_val = str(val).strip()
    if str_val and str_val not in candidates:
        candidates.append(str_val)
    if str_val.isdigit():
        int_val = int(str_val)
        if int_val not in candidates:
            candidates.append(int_val)
    return candidates


def record_token_usage(
    db: Any = None,
    *,
    agent: str,
    operation: str,
    model_used: Optional[str] = None,
    usage: Optional[dict[str, Any]] = None,
    user_id: Any = None,
    project_id: Any = None,
    metadata: Optional[dict[str, Any]] = None,
    provider: str = "groq",
) -> Optional[dict[str, Any]]:
    """Persist one logical AI operation's token usage record to MongoDB `ai_token_usage`.

    Failures during token persistence never crash the caller's main AI workflow.
    """
    normalized = merge_usage(empty_usage(), usage)
    target_db = db if db is not None else get_mongo_db()
    if target_db is None:
        logger.warning("MongoDB unavailable; skipping ai_token_usage persistence for %s/%s", agent, operation)
        return None

    now = _utc_now()
    resolved_model = _resolve_model_from_usage(normalized, model_used)
    user_str = str(user_id).strip() if user_id is not None and str(user_id).strip() else None
    proj_str = str(project_id).strip() if project_id is not None and str(project_id).strip() else None

    meta = dict(metadata or {})
    turn_id = meta.get("turn_id")
    conversation_id = meta.get("conversation_id")
    assistant_message_id = meta.get("assistant_message_id")
    execution_id = meta.get("execution_id")
    execution_status = meta.get("execution_status") or meta.get("outcome") or "completed"
    is_deterministic = bool(
        meta.get("is_deterministic")
        or (
            normalized["calls"] == 0
            and str(execution_status).startswith(("deterministic", "blocked_by_scope"))
        )
    )

    doc = {
        "usage_id": f"tok_{uuid.uuid4().hex[:12]}",
        "turn_id": str(turn_id) if turn_id else None,
        "conversation_id": str(conversation_id) if conversation_id else None,
        "assistant_message_id": str(assistant_message_id) if assistant_message_id else None,
        "execution_id": str(execution_id) if execution_id else None,
        "execution_status": str(execution_status),
        "is_deterministic": is_deterministic,
        "agent": str(agent).strip() or "unknown",
        "agent_label": AGENT_LABELS.get(str(agent).strip(), str(agent).strip()),
        "operation": str(operation).strip() or "unknown",
        "provider": str(provider).strip() or "groq",
        "model": resolved_model,
        "prompt_tokens": normalized["prompt_tokens"],
        "completion_tokens": normalized["completion_tokens"],
        "reasoning_tokens": int(normalized.get("reasoning_tokens") or 0),
        "total_tokens": normalized["total_tokens"],
        "calls": normalized["calls"],
        "llm_call_count": normalized["calls"],
        "retry_count": int(normalized.get("retry_count") or meta.get("retry_count") or 0),
        "fallback_used": bool(normalized.get("fallback_used") or meta.get("fallback_used", False)),
        "fallback_from": meta.get("fallback_from"),
        "latency_ms": meta.get("latency_ms"),
        "usage_available": bool(normalized.get("usage_available", False)),
        "usage_unavailable_calls": int(normalized.get("usage_unavailable_calls") or 0),
        "call_breakdown": list(normalized.get("call_breakdown") or []),
        "by_model": normalized.get("by_model") or {},
        "by_provider": normalized.get("by_provider") or {},
        "user_id": user_str,
        "user_oid": _safe_oid(user_id),
        "project_id": proj_str,
        "project_oid": _safe_oid(project_id),
        "metadata": meta,
        "created_at": now,
    }

    try:
        col_name = getattr(Config, "MONGODB_COLLECTION_AI_TOKEN_USAGE", "ai_token_usage")
        res = target_db[col_name].insert_one(doc)
        doc["_id"] = res.inserted_id
        return serialize_mongo_doc(doc)
    except Exception as exc:
        logger.warning("Failed to record AI token usage (%s/%s): %s", agent, operation, exc)
        return None


# ==========================================
# SCOPED OPERATION TRACKER (NO DOUBLE-COUNTING)
# ==========================================


class ScopedTokenTracker:
    """Collects token usage for one logical AI operation (including retries/multi-calls)."""

    def __init__(
        self,
        *,
        db: Any = None,
        agent: str,
        operation: str,
        user_id: Any = None,
        project_id: Any = None,
        metadata: Optional[dict[str, Any]] = None,
    ):
        self.db = db
        self.agent = agent
        self.operation = operation
        self.user_id = user_id
        self.project_id = project_id
        self.metadata = dict(metadata or {})
        self.usage = empty_usage()
        self.last_model: Optional[str] = None
        self._flushed = False
        self.saved_record: Optional[dict[str, Any]] = None

    def add_call(self, usage_dict: Optional[dict[str, Any]], model_name: Optional[str] = None) -> None:
        if not usage_dict:
            return
        self.usage = merge_usage(self.usage, usage_dict)
        if model_name:
            self.last_model = model_name

    def flush(self, *, force: bool = False) -> Optional[dict[str, Any]]:
        if self._flushed:
            return self.saved_record
        if self.usage["calls"] == 0 and not force:
            self._flushed = True
            return None
        self._flushed = True
        by_prov = list((self.usage.get("by_provider") or {}).keys())
        resolved_provider = (
            "hybrid" if len(by_prov) > 1 else (by_prov[0] if len(by_prov) == 1 else str(self.metadata.get("provider") or "groq"))
        )
        self.saved_record = record_token_usage(
            self.db,
            agent=self.agent,
            operation=self.operation,
            model_used=self.last_model,
            usage=self.usage,
            user_id=self.user_id,
            project_id=self.project_id,
            metadata=self.metadata,
            provider=resolved_provider,
        )
        return self.saved_record


_ACTIVE_TRACKER: ContextVar[Optional[ScopedTokenTracker]] = ContextVar(
    "aetheris_active_token_tracker", default=None
)
_ACTIVE_CALL_STAGE: ContextVar[Optional[dict[str, str]]] = ContextVar(
    "aetheris_active_token_call_stage", default=None
)


def has_active_token_tracker() -> bool:
    """Return True when an outer ScopedTokenTracker is active in the current ContextVar."""
    return _ACTIVE_TRACKER.get() is not None


@contextmanager
def token_call_stage(stage: str, agent: Optional[str] = None) -> Iterator[None]:
    """Tag inner LLM calls with the logical stage/nested agent name for per-turn breakdown."""
    token = _ACTIVE_CALL_STAGE.set({"stage": str(stage), "agent": str(agent) if agent else ""})
    try:
        yield
    finally:
        _ACTIVE_CALL_STAGE.reset(token)


def report_llm_call_to_active_tracker(
    response: Any,
    model_name: Optional[str] = None,
    provider: str = "groq",
) -> dict[str, Any]:
    """Extract usage from an LLM response and add it once to the innermost active tracker."""
    usage = extract_usage_metadata(response, model_name=model_name, provider=provider)
    stage_info = _ACTIVE_CALL_STAGE.get()
    if stage_info and usage.get("call_breakdown"):
        for item in usage["call_breakdown"]:
            if stage_info.get("stage"):
                item["stage"] = stage_info["stage"]
            if stage_info.get("agent"):
                item["agent"] = stage_info["agent"]
                item["agent_label"] = AGENT_LABELS.get(stage_info["agent"], stage_info["agent"])
    tracker = _ACTIVE_TRACKER.get()
    if tracker is not None:
        tracker.add_call(usage, model_name=model_name)
    return usage


@contextmanager
def track_agent_tokens(
    db: Any = None,
    *,
    agent: str,
    operation: str,
    user_id: Any = None,
    project_id: Any = None,
    metadata: Optional[dict[str, Any]] = None,
    auto_flush: bool = True,
) -> Iterator[ScopedTokenTracker]:
    """Context manager scoping token collection to one logical agent invocation.

    Because `report_llm_call_to_active_tracker` pushes strictly to the innermost
    tracker on the ContextVar stack, nested orchestrator workflows cannot double-count
    individual agent calls.
    """
    tracker = ScopedTokenTracker(
        db=db,
        agent=agent,
        operation=operation,
        user_id=user_id,
        project_id=project_id,
        metadata=metadata,
    )
    token = _ACTIVE_TRACKER.set(tracker)
    try:
        yield tracker
    except Exception as exc:
        tracker.metadata.setdefault("outcome", "error")
        tracker.metadata.setdefault("error_type", type(exc).__name__)
        raise
    finally:
        _ACTIVE_TRACKER.reset(token)
        if auto_flush:
            tracker.flush()


# ==========================================
# QUERY & AGGREGATION APIS FOR MONGODB
# ==========================================


def build_usage_query(
    *,
    user_id: Any = None,
    project_id: Any = None,
    agent: Optional[str] = None,
    conversation_id: Optional[str] = None,
    turn_id: Optional[str] = None,
    allowed_project_ids: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Build a safe MongoDB filter scoped to authorized user/project parameters."""
    and_clauses: list[dict[str, Any]] = []

    if project_id is not None and str(project_id).strip():
        cands = _id_candidates(project_id)
        and_clauses.append({"$or": [{"project_id": {"$in": cands}}, {"project_oid": {"$in": cands}}]})

    if user_id is not None and str(user_id).strip():
        u_cands = _id_candidates(user_id)
        if allowed_project_ids:
            p_cands: list[Any] = []
            for apid in allowed_project_ids:
                p_cands.extend(_id_candidates(apid))
            and_clauses.append(
                {
                    "$or": [
                        {"user_id": {"$in": u_cands}},
                        {"user_oid": {"$in": u_cands}},
                        {"project_id": {"$in": p_cands}},
                        {"project_oid": {"$in": p_cands}},
                    ]
                }
            )
        else:
            and_clauses.append({"$or": [{"user_id": {"$in": u_cands}}, {"user_oid": {"$in": u_cands}}]})
    elif allowed_project_ids is not None:
        p_cands = []
        for apid in allowed_project_ids:
            p_cands.extend(_id_candidates(apid))
        and_clauses.append({"$or": [{"project_id": {"$in": p_cands}}, {"project_oid": {"$in": p_cands}}]})

    if agent and str(agent).strip():
        and_clauses.append({"agent": str(agent).strip()})

    if conversation_id and str(conversation_id).strip():
        and_clauses.append({"conversation_id": str(conversation_id).strip()})

    if turn_id and str(turn_id).strip():
        and_clauses.append({"turn_id": str(turn_id).strip()})

    if not and_clauses:
        return {}
    if len(and_clauses) == 1:
        return and_clauses[0]
    return {"$and": and_clauses}


def aggregate_token_usage(
    db: Any = None,
    *,
    user_id: Any = None,
    project_id: Any = None,
    agent: Optional[str] = None,
    conversation_id: Optional[str] = None,
    turn_id: Optional[str] = None,
    allowed_project_ids: Optional[list[str]] = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Aggregate cumulative totals (agent/model/project/conversation) plus verified per-turn records."""
    target_db = db if db is not None else get_mongo_db()
    if target_db is None:
        raise ConnectionError("MongoDB Atlas unavailable.")

    col_name = getattr(Config, "MONGODB_COLLECTION_AI_TOKEN_USAGE", "ai_token_usage")
    collection = target_db[col_name]
    query = build_usage_query(
        user_id=user_id,
        project_id=project_id,
        agent=agent,
        conversation_id=conversation_id,
        turn_id=turn_id,
        allowed_project_ids=allowed_project_ids,
    )

    all_docs = list(collection.find(query).sort("created_at", -1))

    total_prompt = 0
    total_completion = 0
    total_tokens = 0
    total_calls = 0
    by_agent: dict[str, dict[str, Any]] = {}
    by_model: dict[str, dict[str, Any]] = {}
    by_project: dict[str, dict[str, Any]] = {}
    by_conversation: dict[str, dict[str, Any]] = {}
    by_turn: list[dict[str, Any]] = []

    for d in all_docs:
        p = int(d.get("prompt_tokens") or 0)
        c = int(d.get("completion_tokens") or 0)
        t = int(d.get("total_tokens") or 0)
        raw_calls = d.get("llm_call_count") if d.get("llm_call_count") is not None else d.get("calls")
        calls = int(raw_calls) if raw_calls is not None else 1
        total_prompt += p
        total_completion += c
        total_tokens += t
        total_calls += calls

        ag = str(d.get("agent") or "unknown")
        ag_entry = by_agent.setdefault(
            ag,
            {
                "agent": ag,
                "agent_label": d.get("agent_label") or AGENT_LABELS.get(ag, ag),
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "calls": 0,
                "operations_count": 0,
            },
        )
        ag_entry["prompt_tokens"] += p
        ag_entry["completion_tokens"] += c
        ag_entry["total_tokens"] += t
        ag_entry["calls"] += calls
        ag_entry["operations_count"] += 1

        mod = str(d.get("model") or "unknown")
        mod_entry = by_model.setdefault(
            mod,
            {
                "model": mod,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "calls": 0,
                "operations_count": 0,
            },
        )
        mod_entry["prompt_tokens"] += p
        mod_entry["completion_tokens"] += c
        mod_entry["total_tokens"] += t
        mod_entry["calls"] += calls
        mod_entry["operations_count"] += 1

        pid = d.get("project_id")
        if pid:
            p_entry = by_project.setdefault(
                str(pid),
                {
                    "project_id": str(pid),
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "calls": 0,
                    "operations_count": 0,
                },
            )
            p_entry["prompt_tokens"] += p
            p_entry["completion_tokens"] += c
            p_entry["total_tokens"] += t
            p_entry["calls"] += calls
            p_entry["operations_count"] += 1

        cid = d.get("conversation_id")
        if cid:
            cid_str = str(cid)
            c_entry = by_conversation.setdefault(
                cid_str,
                {
                    "conversation_id": cid_str,
                    "project_id": str(pid) if pid else None,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "llm_call_count": 0,
                    "turns_count": 0,
                    "last_activity": d.get("created_at").isoformat() if hasattr(d.get("created_at"), "isoformat") else str(d.get("created_at") or ""),
                },
            )
            c_entry["prompt_tokens"] += p
            c_entry["completion_tokens"] += c
            c_entry["total_tokens"] += t
            c_entry["llm_call_count"] += calls
            c_entry["turns_count"] += 1

        tid = d.get("turn_id")
        if tid:
            ser = serialize_mongo_doc(d) or {}
            by_turn.append({
                "usage_id": ser.get("usage_id"),
                "turn_id": str(tid),
                "conversation_id": str(cid) if cid else None,
                "assistant_message_id": ser.get("assistant_message_id"),
                "project_id": str(pid) if pid else None,
                "agent": ag,
                "agent_label": ser.get("agent_label") or AGENT_LABELS.get(ag, ag),
                "operation": ser.get("operation"),
                "execution_status": ser.get("execution_status"),
                "is_deterministic": bool(ser.get("is_deterministic") or (calls == 0 and t == 0)),
                "model": mod,
                "prompt_tokens": p,
                "completion_tokens": c,
                "total_tokens": t,
                "calls": calls,
                "llm_call_count": calls,
                "usage_available": bool(ser.get("usage_available", False)),
                "usage_unavailable_calls": int(ser.get("usage_unavailable_calls") or 0),
                "call_breakdown": ser.get("call_breakdown") or [],
                "created_at": ser.get("created_at"),
            })

    safe_offset = max(0, int(offset or 0))
    safe_limit = max(1, min(200, int(limit or 50)))
    sliced_history = [serialize_mongo_doc(doc) for doc in all_docs[safe_offset : safe_offset + safe_limit]]
    sliced_turns = by_turn[safe_offset : safe_offset + safe_limit]

    agents_sorted = sorted(by_agent.values(), key=lambda x: x["total_tokens"], reverse=True)
    models_sorted = sorted(by_model.values(), key=lambda x: x["total_tokens"], reverse=True)
    projects_sorted = sorted(by_project.values(), key=lambda x: x["total_tokens"], reverse=True)
    conversations_sorted = sorted(by_conversation.values(), key=lambda x: str(x.get("last_activity") or ""), reverse=True)

    return {
        "summary": {
            "prompt_tokens": total_prompt,
            "completion_tokens": total_completion,
            "total_tokens": total_tokens,
            "calls": total_calls,
            "llm_call_count": total_calls,
            "records_count": len(all_docs),
            "turns_count": len(by_turn),
            "scope_label": "cumulative",
        },
        "by_agent": agents_sorted,
        "by_model": models_sorted,
        "by_project": projects_sorted,
        "by_conversation": conversations_sorted,
        "by_turn": sliced_turns,
        "total_turns_count": len(by_turn),
        "history": sliced_history,
        "total_history_count": len(all_docs),
    }
