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
        "total_tokens": 0,
        "calls": 0,
        "usage_available": False,
        "by_model": {},
    }


def extract_usage_metadata(response: Any, model_name: Optional[str] = None) -> dict[str, Any]:
    """Extract actual token counts from Gemini `usage_metadata` or `usage` metadata cleanly.

    Never estimates token counts when usage metadata is absent.
    """
    meta = _read_attr_or_key(response, "usage_metadata", "usage")
    model_key = str(
        _read_attr_or_key(response, "model", "model_version") or model_name or "unknown"
    ).strip()

    if meta is None:
        return {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "calls": 1,
            "usage_available": False,
            "by_model": {
                model_key: {
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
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
    thoughts_raw = _safe_int(_read_attr_or_key(meta, "thoughts_token_count")) or 0
    total_raw = _safe_int(
        _read_attr_or_key(meta, "total_token_count", "total_tokens")
    )

    has_any = any(v is not None for v in (prompt_raw, completion_raw, total_raw))
    prompt_tokens = prompt_raw or 0
    # Include thinking tokens in output/completion only if reported separately and total omits candidates?
    # Keep actual reported candidates/completion tokens exact; preserve provider's total_token_count when given.
    completion_tokens = completion_raw or 0
    if total_raw is not None:
        total_tokens = total_raw
    elif has_any:
        total_tokens = prompt_tokens + completion_tokens + thoughts_raw
    else:
        total_tokens = 0

    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "calls": 1,
        "usage_available": bool(has_any),
        "by_model": {
            model_key: {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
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
        result["prompt_tokens"] += _safe_int(part.get("prompt_tokens")) or 0
        result["completion_tokens"] += _safe_int(part.get("completion_tokens")) or 0
        result["total_tokens"] += _safe_int(part.get("total_tokens")) or 0
        result["calls"] += _safe_int(part.get("calls")) or 0
        if part.get("usage_available"):
            result["usage_available"] = True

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

    doc = {
        "usage_id": f"tok_{uuid.uuid4().hex[:12]}",
        "agent": str(agent).strip() or "unknown",
        "agent_label": AGENT_LABELS.get(str(agent).strip(), str(agent).strip()),
        "operation": str(operation).strip() or "unknown",
        "provider": str(provider).strip() or "gemini",
        "model": resolved_model,
        "prompt_tokens": normalized["prompt_tokens"],
        "completion_tokens": normalized["completion_tokens"],
        "total_tokens": normalized["total_tokens"],
        "calls": normalized["calls"],
        "usage_available": bool(normalized.get("usage_available", False)),
        "by_model": normalized.get("by_model") or {},
        "user_id": user_str,
        "user_oid": _safe_oid(user_id),
        "project_id": proj_str,
        "project_oid": _safe_oid(project_id),
        "metadata": metadata or {},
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
        self.saved_record = record_token_usage(
            self.db,
            agent=self.agent,
            operation=self.operation,
            model_used=self.last_model,
            usage=self.usage,
            user_id=self.user_id,
            project_id=self.project_id,
            metadata=self.metadata,
        )
        return self.saved_record


_ACTIVE_TRACKER: ContextVar[Optional[ScopedTokenTracker]] = ContextVar(
    "aetheris_active_token_tracker", default=None
)


def report_llm_call_to_active_tracker(
    response: Any,
    model_name: Optional[str] = None,
) -> dict[str, Any]:
    """Extract usage from an LLM response and add it once to the innermost active tracker."""
    usage = extract_usage_metadata(response, model_name=model_name)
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
    allowed_project_ids: Optional[list[str]] = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Aggregate totals, agent breakdown, model breakdown, and recent history."""
    target_db = db if db is not None else get_mongo_db()
    if target_db is None:
        raise ConnectionError("MongoDB Atlas unavailable.")

    col_name = getattr(Config, "MONGODB_COLLECTION_AI_TOKEN_USAGE", "ai_token_usage")
    collection = target_db[col_name]
    query = build_usage_query(
        user_id=user_id,
        project_id=project_id,
        agent=agent,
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

    for d in all_docs:
        p = int(d.get("prompt_tokens") or 0)
        c = int(d.get("completion_tokens") or 0)
        t = int(d.get("total_tokens") or 0)
        calls = int(d.get("calls") or 1)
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

    safe_offset = max(0, int(offset or 0))
    safe_limit = max(1, min(200, int(limit or 50)))
    sliced_history = [serialize_mongo_doc(doc) for doc in all_docs[safe_offset : safe_offset + safe_limit]]

    agents_sorted = sorted(by_agent.values(), key=lambda x: x["total_tokens"], reverse=True)
    models_sorted = sorted(by_model.values(), key=lambda x: x["total_tokens"], reverse=True)
    projects_sorted = sorted(by_project.values(), key=lambda x: x["total_tokens"], reverse=True)

    return {
        "summary": {
            "prompt_tokens": total_prompt,
            "completion_tokens": total_completion,
            "total_tokens": total_tokens,
            "calls": total_calls,
            "records_count": len(all_docs),
        },
        "by_agent": agents_sorted,
        "by_model": models_sorted,
        "by_project": projects_sorted,
        "history": sliced_history,
        "total_history_count": len(all_docs),
    }
