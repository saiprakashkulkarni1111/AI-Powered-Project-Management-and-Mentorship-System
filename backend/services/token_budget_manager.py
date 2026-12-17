"""
Model-aware Token Budgeting, Context Compression, Cumulative TPM Tracking,
and Payload Reduction Utilities for Groq / Conversational Mentor Agent.

Respects provider-imposed TPM limits (e.g. Groq 8000 TPM) via configurable local
request budgets without assuming local config can increase provider quotas.
"""

from __future__ import annotations

import json
import math
import os
import threading
import time
from collections import deque
from typing import Any, Optional

from config import Config


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        raw = getattr(Config, name, default)
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        raw = getattr(Config, name, default)
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default


def _env_str(name: str, default: str) -> str:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        raw = getattr(Config, name, default)
    return str(raw or default).strip()


def get_groq_tpm_limit() -> int:
    """Configured organization/model TPM limit (advisory cap, default 8000)."""
    return max(1000, _env_int("GROQ_TPM_LIMIT", 8000))


def get_mentor_request_token_budget() -> int:
    """Configured target per-request total token budget (input + reserved output)."""
    return max(1024, _env_int("MENTOR_REQUEST_TOKEN_BUDGET", 6000))


def get_mentor_max_completion_tokens() -> int:
    """Configured maximum completion tokens per mentor call."""
    return max(128, _env_int("MENTOR_MAX_COMPLETION_TOKENS", 1024))


def get_mentor_history_limit() -> int:
    """Maximum recent messages included in raw conversation history."""
    return max(2, _env_int("MENTOR_HISTORY_MESSAGE_LIMIT", 8))


def get_mentor_summary_trigger() -> int:
    """Message count threshold beyond which older turns are compressed into a rolling summary."""
    return max(4, _env_int("MENTOR_SUMMARY_TRIGGER_MESSAGES", 12))


def get_rate_limit_max_wait_seconds() -> float:
    """Maximum bounded sleep for rate-limit recovery in seconds."""
    return max(0.0, _env_float("GROQ_RATE_LIMIT_MAX_WAIT_SECONDS", 8.0))


# ============================================================
# MODEL-AWARE PROFILES & REASONING EFFORT
# ============================================================

_REASONING_EFFORT_MODELS = (
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3-32b",
)

_MODEL_CONTEXT_WINDOWS: dict[str, int] = {
    "openai/gpt-oss-120b": 131072,
    "openai/gpt-oss-20b": 131072,
    "llama-3.1-8b-instant": 131072,
    "llama-3.3-70b-versatile": 131072,
    "qwen/qwen3-32b": 131072,
}


def supports_reasoning_effort(model_name: Optional[str]) -> bool:
    """Return True if the target Groq model supports the `reasoning_effort` parameter."""
    key = str(model_name or "").strip().lower()
    if not key:
        return False
    return any(key == m or key.startswith("openai/gpt-oss") for m in _REASONING_EFFORT_MODELS)


def get_effective_reasoning_effort(model_name: Optional[str], override: Optional[str] = None) -> Optional[str]:
    """Return a valid reasoning_effort for supported models, or None if unsupported."""
    if not supports_reasoning_effort(model_name):
        return None
    val = str(override or _env_str("MENTOR_REASONING_EFFORT", "low")).strip().lower()
    if val not in ("none", "default", "low", "medium", "high"):
        val = "low"
    # qwen3 uses none/default; gpt-oss supports low/medium/high
    if "gpt-oss" in str(model_name or "").lower() and val == "none":
        return "low"
    return val


def get_model_token_budget(model_name: Optional[str] = None) -> dict[str, int]:
    """Compute effective per-request and completion token budgets for a given model."""
    tpm_limit = get_groq_tpm_limit()
    configured_req = get_mentor_request_token_budget()
    configured_comp = get_mentor_max_completion_tokens()

    # Keep a safety margin under the configured provider TPM limit so one call + overhead stays below 413
    safe_tpm_cap = int(tpm_limit * 0.85)
    effective_request_budget = min(configured_req, safe_tpm_cap)
    effective_request_budget = max(1500, effective_request_budget)

    context_window = _MODEL_CONTEXT_WINDOWS.get(str(model_name or "").strip().lower(), 131072)
    effective_request_budget = min(effective_request_budget, context_window)
    max_completion = min(configured_comp, max(256, effective_request_budget // 3))

    return {
        "tpm_limit": tpm_limit,
        "request_budget": effective_request_budget,
        "max_completion_tokens": max_completion,
        "context_window": context_window,
    }


# ============================================================
# CONSERVATIVE TOKEN ESTIMATION
# ============================================================


def estimate_text_tokens(text: Any) -> int:
    """Conservative token estimate (~3.5 chars/token) to stay safely under Groq's tokenizer."""
    if text is None:
        return 0
    s = text if isinstance(text, str) else json.dumps(text, default=str, separators=(",", ":"))
    if not s:
        return 0
    return max(1, math.ceil(len(s) / 3.5))


def estimate_messages_tokens(messages: list[dict[str, Any]]) -> int:
    """Estimate prompt tokens across chat messages including role/tool-call framing overhead."""
    total = 8  # priming overhead
    for msg in messages or []:
        total += 4
        total += estimate_text_tokens(msg.get("role", ""))
        total += estimate_text_tokens(msg.get("content", ""))
        if msg.get("tool_calls"):
            total += estimate_text_tokens(msg["tool_calls"])
        if msg.get("name"):
            total += estimate_text_tokens(msg["name"])
    return total


def estimate_tools_tokens(tools: Optional[list[dict[str, Any]]]) -> int:
    if not tools:
        return 0
    return estimate_text_tokens(tools) + (len(tools) * 8)


def estimate_request_tokens(
    messages: list[dict[str, Any]],
    tools: Optional[list[dict[str, Any]]] = None,
    reserved_completion_tokens: int = 0,
) -> int:
    """Estimate total request footprint (prompt messages + tool definitions + reserved output)."""
    return (
        estimate_messages_tokens(messages)
        + estimate_tools_tokens(tools)
        + max(0, int(reserved_completion_tokens or 0))
    )


def compute_adaptive_completion_budget(
    *,
    messages: list[dict[str, Any]],
    tools: Optional[list[dict[str, Any]]] = None,
    model_name: Optional[str] = None,
    min_tokens: int = 200,
    preferred_max: Optional[int] = None,
) -> int:
    """Adaptively size `max_completion_tokens` so input + reserved output stays inside request budget."""
    profile = get_model_token_budget(model_name)
    cap = preferred_max if preferred_max is not None else profile["max_completion_tokens"]
    input_est = estimate_messages_tokens(messages) + estimate_tools_tokens(tools)
    remaining = profile["request_budget"] - input_est
    if remaining <= min_tokens:
        return min_tokens
    return max(min_tokens, min(int(cap), int(remaining)))


# ============================================================
# CUMULATIVE 60-SECOND SLIDING-WINDOW TPM BUDGET TRACKER
# ============================================================


class GroqCumulativeBudgetTracker:
    """Thread-safe 60-second sliding-window token tracker across Groq API calls.

    Coordinates cumulative pacing across multi-call turns and sequential requests
    without terminating conversations on lifetime token totals.
    """

    def __init__(self, window_seconds: float = 60.0):
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._events: deque[tuple[float, int]] = deque()

    def _prune(self, now: float) -> None:
        cutoff = now - self.window_seconds
        while self._events and self._events[0][0] < cutoff:
            self._events.popleft()

    def record(self, total_tokens: int, now: Optional[float] = None) -> None:
        tok = max(0, int(total_tokens or 0))
        if tok <= 0:
            return
        ts = now if now is not None else time.monotonic()
        with self._lock:
            self._prune(ts)
            self._events.append((ts, tok))

    def current_window_tokens(self, now: Optional[float] = None) -> int:
        ts = now if now is not None else time.monotonic()
        with self._lock:
            self._prune(ts)
            return sum(tok for _, tok in self._events)

    def remaining_window_budget(self, tpm_limit: Optional[int] = None, now: Optional[float] = None) -> int:
        limit = tpm_limit if tpm_limit is not None else get_groq_tpm_limit()
        used = self.current_window_tokens(now=now)
        return max(0, limit - used)

    def seconds_until_capacity(self, needed_tokens: int, tpm_limit: Optional[int] = None) -> float:
        limit = tpm_limit if tpm_limit is not None else get_groq_tpm_limit()
        now = time.monotonic()
        with self._lock:
            self._prune(now)
            used = sum(tok for _, tok in self._events)
            if used + needed_tokens <= limit or not self._events:
                return 0.0
            excess = (used + needed_tokens) - limit
            freed = 0
            for ts, tok in self._events:
                freed += tok
                if freed >= excess:
                    wait = (ts + self.window_seconds) - now
                    return max(0.0, wait)
            return 0.0

    def clear(self) -> None:
        with self._lock:
            self._events.clear()


_GLOBAL_CUMULATIVE_TRACKER = GroqCumulativeBudgetTracker()


def get_cumulative_tpm_tracker() -> GroqCumulativeBudgetTracker:
    return _GLOBAL_CUMULATIVE_TRACKER


# ============================================================
# CONTEXT COMPRESSION, HISTORY TRIMMING & TOOL COMPACTION
# ============================================================


def build_rolling_summary_deterministic(
    messages: list[dict[str, Any]],
    existing_summary: str = "",
    max_chars: int = 750,
) -> str:
    """Deterministically extract key facts from older conversation turns with 0 LLM tokens."""
    notes: list[str] = []
    if existing_summary:
        notes.append(existing_summary.strip())

    for m in messages:
        role = m.get("role") or "student"
        content = " ".join(str(m.get("content") or "").split())
        if not content:
            continue
        snippet = content[:130] + ("..." if len(content) > 130 else "")
        prefix = "Student" if role == "student" else "Mentor"
        entry = f"{prefix}: {snippet}"
        if entry not in notes:
            notes.append(entry)

    # Keep most recent high-signal notes within max_chars
    selected: list[str] = []
    total_len = 0
    for item in reversed(notes):
        if total_len + len(item) + 3 > max_chars and selected:
            break
        selected.append(item)
        total_len += len(item) + 3
    selected.reverse()
    return " | ".join(selected)[:max_chars]


def trim_history_to_budget(
    history_docs: list[dict[str, Any]],
    *,
    available_tokens: int,
    max_messages: Optional[int] = None,
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    """Return `(kept_llm_messages, dropped_history_docs)` fitting inside `available_tokens`."""
    limit = max_messages if max_messages is not None else get_mentor_history_limit()
    if not history_docs:
        return [], []

    recent = history_docs[-limit:]
    older_dropped = history_docs[:-limit] if len(history_docs) > limit else []

    kept_reversed: list[dict[str, str]] = []
    used_tokens = 0
    extra_dropped: list[dict[str, Any]] = []

    for idx, doc in enumerate(reversed(recent)):
        role_val = "assistant" if doc.get("role") == "mentor" else "user"
        raw_text = " ".join(str(doc.get("content") or "").split())
        if not raw_text:
            continue
        # Preserve more detail on the latest 2 messages; cap older turns tightly
        char_cap = 900 if idx < 2 else 360
        text_val = raw_text[:char_cap] + ("..." if len(raw_text) > char_cap else "")
        msg_tokens = estimate_text_tokens(text_val) + 6

        if used_tokens + msg_tokens > available_tokens and kept_reversed:
            extra_dropped.append(doc)
            continue
        kept_reversed.append({"role": role_val, "content": text_val})
        used_tokens += msg_tokens

    kept_reversed.reverse()
    extra_dropped.reverse()
    return kept_reversed, older_dropped + extra_dropped


def compact_tool_result_for_llm(fn_name: str, tool_output: dict[str, Any], max_chars: int = 1400) -> str:
    """Serialize a compact, high-signal tool output JSON string for Groq context efficiency."""
    if not isinstance(tool_output, dict):
        return json.dumps(tool_output, default=str, separators=(",", ":"))[:max_chars]

    if not tool_output.get("ok"):
        return json.dumps(tool_output, default=str, separators=(",", ":"))[:max_chars]

    res = tool_output.get("result")
    if not isinstance(res, dict):
        return json.dumps(tool_output, default=str, separators=(",", ":"))[:max_chars]

    compact_res: dict[str, Any] = dict(res)

    if fn_name == "get_tasks":
        tasks = res.get("tasks") or []
        compact_res = {
            "count": res.get("count", len(tasks)),
            "tasks": [
                {
                    "id": t.get("id") or t.get("task_id"),
                    "title": str(t.get("title") or "")[:80],
                    "status": t.get("status"),
                    "priority": t.get("priority"),
                    "due_date": t.get("due_date") or t.get("deadline"),
                    "is_overdue": bool(t.get("is_overdue")),
                }
                for t in tasks[:15]
                if isinstance(t, dict)
            ],
        }
    elif fn_name == "get_milestones":
        ms = res.get("milestones") or []
        compact_res = {
            "count": res.get("count", len(ms)),
            "milestones": [
                {
                    "id": m.get("id"),
                    "title": str(m.get("title") or "")[:80],
                    "status": m.get("status"),
                    "progress_pct": m.get("progress_pct"),
                    "deadline": m.get("deadline"),
                    "completed_tasks": m.get("completed_tasks"),
                    "total_tasks": m.get("total_tasks"),
                }
                for m in ms[:10]
                if isinstance(m, dict)
            ],
        }
    elif fn_name in ("get_upcoming_deadlines", "detect_delayed_tasks"):
        def _slim(items: Any, cap: int = 6) -> list[dict[str, Any]]:
            return [
                {
                    "id": x.get("id") or x.get("task_id"),
                    "title": str(x.get("title") or "")[:70],
                    "status": x.get("status"),
                    "due_date": x.get("due_date") or x.get("deadline"),
                }
                for x in (items or [])[:cap]
                if isinstance(x, dict)
            ]

        compact_res = {
            "project_deadline": res.get("project_deadline"),
            "remaining_days": res.get("remaining_days"),
            "overdue_tasks": _slim(res.get("overdue_tasks"), 6),
            "approaching_tasks": _slim(res.get("approaching_tasks"), 5),
            "upcoming_tasks": _slim(res.get("upcoming_tasks"), 5),
            "overdue_milestones": _slim(res.get("overdue_milestones") or res.get("delayed_milestones"), 5),
        }
    elif fn_name == "get_unresolved_blockers":
        blks = res.get("blockers") or []
        compact_res = {
            "count": res.get("count", len(blks)),
            "blockers": [
                {
                    "blocker_id": b.get("blocker_id"),
                    "title": str(b.get("title") or "")[:80],
                    "severity": b.get("severity"),
                    "status": b.get("status"),
                }
                for b in blks[:8]
                if isinstance(b, dict)
            ],
        }
    elif fn_name == "recommend_next_tasks":
        recs = res.get("recommended_tasks") or []
        compact_res = {
            "count": res.get("count", len(recs)),
            "recommended_tasks": [
                {
                    "id": t.get("id") or t.get("task_id"),
                    "title": str(t.get("title") or "")[:80],
                    "status": t.get("status"),
                    "priority": t.get("priority"),
                    "due_date": t.get("due_date") or t.get("deadline"),
                    "reason": str(t.get("recommendation_reason") or "")[:100],
                }
                for t in recs[:5]
                if isinstance(t, dict)
            ],
        }
    elif fn_name == "get_conversation_history":
        msgs = res.get("messages") or []
        compact_res = {
            "count": res.get("count", len(msgs)),
            "messages": [
                {"role": m.get("role"), "content": str(m.get("content") or "")[:150]}
                for m in msgs[-8:]
                if isinstance(m, dict)
            ],
        }
    elif fn_name in ("record_daily_checkin", "record_weekly_checkin"):
        compact_res = {
            "status": res.get("status"),
            "message": res.get("message"),
            "checkin_id": (res.get("checkin") or {}).get("checkin_id"),
            "period_key": (res.get("checkin") or {}).get("period_key"),
        }
    elif fn_name in ("get_project_risks", "assess_project_risks"):
        risks = res.get("risks") or []
        compact_res = {
            "summary": res.get("summary"),
            "risks": [
                {
                    "risk_id": r.get("risk_id"),
                    "title": str(r.get("title") or "")[:80],
                    "category": r.get("category"),
                    "severity": r.get("severity"),
                    "score": r.get("score"),
                    "status": r.get("status"),
                    "mitigations": [m.get("text") for m in (r.get("mitigations") or [])[:3]],
                }
                for r in risks[:6]
                if isinstance(r, dict)
            ],
        }
    elif fn_name in (
        "generate_project_synopsis",
        "generate_project_methodology",
        "generate_project_progress_report",
        "generate_project_documentation",
    ):
        compact_res = {
            "status": res.get("status"),
            "doc_id": res.get("doc_id"),
            "capability": res.get("capability") or res.get("report_type"),
            "version": res.get("version"),
            "title": res.get("title"),
            "library_document_id": res.get("library_document_id"),
            "sections_preview": res.get("sections_preview"),
        }
    elif fn_name == "get_project_team":
        members = res.get("members") or []
        compact_res = {
            "has_team_profiles": res.get("has_team_profiles"),
            "member_count": len(members),
            "members": [
                {"id": m.get("id"), "name": m.get("name"), "role": m.get("role"), "skills": (m.get("skills") or [])[:5], "responsibility": str(m.get("responsibility") or "")[:60]}
                for m in members[:8]
            ],
            "note": res.get("note"),
        }
    elif fn_name == "get_team_workload":
        members = res.get("members") or []
        compact_res = {
            "workload_calculable": res.get("workload_calculable", True),
            "unassigned_tasks_count": res.get("unassigned_tasks_count", 0),
            "members": [
                {
                    "name": m.get("name"),
                    "role": m.get("role"),
                    "assigned": m.get("assigned_tasks"),
                    "completed": m.get("completed_tasks"),
                    "overdue": m.get("overdue_tasks"),
                    "workload_pct": m.get("workload_pct"),
                    "contribution_pct": m.get("contribution_pct"),
                }
                for m in members[:8]
            ],
            "message": res.get("message"),
        }
    elif fn_name == "get_team_member_tasks":
        compact_res = {
            k: v for k, v in res.items() if k in ("member", "count")
        }
        if "tasks" in res:
            compact_res["tasks"] = [
                {"id": t.get("id"), "title": str(t.get("title") or "")[:60], "status": t.get("status"), "due_date": t.get("due_date"), "is_overdue": t.get("is_overdue")}
                for t in (res.get("tasks") or [])[:12]
            ]
        elif "grouped_tasks" in res:
            compact_res["grouped_tasks"] = [
                {"member": g.get("member"), "role": g.get("role"), "task_count": g.get("task_count"), "tasks": g.get("tasks", [])[:6]}
                for g in (res.get("grouped_tasks") or [])[:6]
            ]
    elif fn_name == "get_document_details":
        secs = res.get("sections") or {}
        compact_res = {
            "doc_id": res.get("doc_id"),
            "capability": res.get("capability"),
            "title": res.get("title"),
            "version": res.get("version"),
            "verified_metrics": res.get("verified_metrics"),
            "sections": {k: (v[:3] if isinstance(v, list) else str(v)[:220]) for k, v in list(secs.items())[:6]},
        }

    encoded = json.dumps({"ok": True, "tool": fn_name, "result": compact_res}, default=str, separators=(",", ":"))
    if len(encoded) <= max_chars:
        return encoded
    return encoded[: max_chars - 15] + '...[truncated]"}'
