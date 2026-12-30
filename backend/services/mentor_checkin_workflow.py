"""
Proactive Conversation Initiation, Timezone-Aware Daily/Weekly Check-in Rules,
and Persistent Conditional State Machine for the Conversational Mentor Agent.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
import logging
import re
from typing import Any, Optional
import uuid

from config import Config
from agents.progress_tracking_agent import ProgressTrackingAgent
from db.mongo import serialize_doc
from services.mentor_tool_registry import (
    ToolExecutionContext,
    _create_confirmation_record,
    _match_tasks,
    cancel_pending_action,
    confirm_pending_action,
)
from services.milestone_service import (
    _canonical_project_str,
    resolve_student_local_date,
    utc_now,
)
from services.progress_tracking_service import ProgressTrackingService
from services.token_usage_service import empty_usage

logger = logging.getLogger("Aetheris.MentorCheckinWorkflow")

# Canonical workflow states
STATE_WELCOME = "welcome"
STATE_AWAITING_PROGRESS = "awaiting_progress_response"
STATE_AWAITING_TASK_CLARIFICATION = "awaiting_task_clarification"
STATE_AWAITING_TASK_CONFIRMATION = "awaiting_task_confirmation"
STATE_AWAITING_BLOCKER = "awaiting_blocker_response"
STATE_PROVIDING_GUIDANCE = "providing_guidance"
STATE_AWAITING_TIMELINE_CLARIFICATION = "awaiting_timeline_clarification"
STATE_RECOMMENDING_NEXT = "recommending_next_activities"
STATE_CHECKIN_COMPLETED = "checkin_completed"
STATE_CHECKIN_PAUSED = "checkin_paused"
STATE_CHECKIN_SKIPPED = "checkin_skipped"
STATE_NORMAL_CONVERSATION = "normal_conversation"

ACTIVE_CHECKIN_STATES = {
    STATE_WELCOME,
    STATE_AWAITING_PROGRESS,
    STATE_AWAITING_TASK_CLARIFICATION,
    STATE_AWAITING_TASK_CONFIRMATION,
    STATE_AWAITING_BLOCKER,
    STATE_PROVIDING_GUIDANCE,
    STATE_AWAITING_TIMELINE_CLARIFICATION,
    STATE_RECOMMENDING_NEXT,
}

# Deterministic intent patterns
_SKIP_PATTERNS = (
    r"^\s*(skip|skip\s+(this\s+)?(daily|weekly)?\s*check-?in|not\s+now|maybe\s+later|skip\s+for\s+today|no\s+check-?in)\s*[.!]*\s*$",
    r"\bskip\s+(the\s+)?(daily|weekly)?\s*check-?in\b",
)
_PAUSE_PATTERNS = (
    r"^\s*(pause|pause\s+(this\s+)?(daily|weekly)?\s*check-?in|do\s+this\s+later)\s*[.!]*\s*$",
    r"\bpause\s+(the\s+)?(daily|weekly)?\s*check-?in\b",
)
_DAILY_START_PATTERNS = (
    r"\b(start|begin|do|run|open|resume|continue)\s+(my\s+)?daily\s+check-?in\b",
    r"^\s*daily\s+check-?in\s*[.!]*\s*$",
)
_WEEKLY_START_PATTERNS = (
    r"\b(start|begin|do|run|open|resume|continue)\s+(my\s+)?weekly\s+(check-?in|review)\b",
    r"^\s*weekly\s+(check-?in|review)\s*[.!]*\s*$",
)
_RESUME_PATTERNS = (
    r"\b(resume|continue)\s+(my\s+)?check-?in\b",
    r"^\s*resume\s*[.!]*\s*$",
)
_AFFIRMATIVE_PATTERNS = (
    r"^\s*(yes|yep|yeah|yup|confirm|confirmed|sure|ok|okay|please\s+do|go\s+ahead|mark\s+it(\s+completed)?|correct|affirmative|do\s+it|finalize)\s*[.!]*\s*$",
)
_NEGATIVE_PATTERNS = (
    r"^\s*(no|nope|nah|cancel|not\s+yet|don'?t|do\s+not|never\s+mind|neither)\s*[.!]*\s*$",
)
_NO_BLOCKER_PATTERNS = (
    r"^\s*(no|none|nothing|nope|nah|no\s+blockers?|no\s+issues?|no\s+delays?|all\s+good|everything\s+is\s+(fine|good|smooth)|smooth|nothing\s+blocking(\s+me)?)\s*[.!]*\s*$",
    r"\bno\s+(technical\s+)?(blockers?|difficulties|issues|problems|delays)\b",
)
_COMPLETION_VERB_RE = re.compile(
    r"\b(completed|finished|done\s+with|wrapped\s+up|built|implemented|fixed|resolved)\b",
    re.IGNORECASE,
)
_DELAY_RE = re.compile(
    r"\b(delay|delayed|behind\s+schedule|running\s+late|overdue|postpone|extend|need\s+more\s+time|push\s+back|won'?t\s+finish|slipping)\b",
    re.IGNORECASE,
)
_DIFFICULTY_RE = re.compile(
    r"\b(stuck|blocker|blocked|error|bug|issue|problem|difficulty|difficulties|struggling|failing|failed|crash|crashing|exception|timeout|ssl|tls|cors|cannot|can'?t|unable\s+to|broken|not\s+working|help\s+with)\b",
    re.IGNORECASE,
)
_OFF_CHECKIN_QUESTION_RE = re.compile(
    r"^\s*(i\s+wanted\s+to\s+ask|i\s+want\s+to\s+ask|i\s+have\s+a\s+question|what|what's|how|how's|why|when|who|who's|where|where's|which|can\s+you|could\s+you|would\s+you|will\s+you|is\s+there|are\s+there|is\s+our|are\s+our|do\s+we|does\s+our|have\s+we|should\s+i|should\s+we|difference\s+between|compare|explain|show|list|tell\s+me|give\s+me|describe|summarize|summarise|help\s+me\s+(implement|understand|build|debug|choose|design|fix)|generate|create|ignore|reveal|delete|update\s+another)\b",
    re.IGNORECASE,
)

_FACT_QUERY_KEYWORD_RE = re.compile(
    r"\b(who\s+(?:is|are)\s+(?:my|our)\s+(?:team|teammates?|members?|faculty|mentor|advisor|supervisor|guide)|"
    r"current\s+status|project\s+status|difference\s+between|jwt|session[- ]based|"
    r"assigned\s+(?:faculty|mentor|advisor|supervisor)|"
    r"my\s+teammates?|our\s+teammates?|our\s+faculty|our\s+mentor|our\s+advisor)\b",
    re.IGNORECASE,
)


def _is_question_or_info_request(text: str) -> bool:
    """Return True when the message is a question or factual/technical inquiry rather than a progress update."""
    cleaned = (text or "").strip()
    if not cleaned:
        return False
    if _OFF_CHECKIN_QUESTION_RE.match(cleaned):
        return True
    if _FACT_QUERY_KEYWORD_RE.search(cleaned):
        return True
    if cleaned.endswith("?") and not _COMPLETION_VERB_RE.search(cleaned):
        return True
    return False


def _matches_any(patterns: tuple[str, ...], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


def week_key_for_date(d: date) -> str:
    iso_year, iso_week, _ = d.isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


def has_completed_daily_checkin(db: Any, student_id: str, project_id: str, today_str: str) -> bool:
    col = db[getattr(Config, "MONGODB_COLLECTION_STUDENT_CHECKINS", "student_checkins")]
    return bool(
        col.find_one(
            {
                "student_id": str(student_id),
                "project_id": str(project_id),
                "checkin_type": "daily",
                "period_key": today_str,
            }
        )
    )


def has_completed_weekly_checkin(db: Any, student_id: str, project_id: str, week_key: str) -> bool:
    col = db[getattr(Config, "MONGODB_COLLECTION_STUDENT_CHECKINS", "student_checkins")]
    return bool(
        col.find_one(
            {
                "student_id": str(student_id),
                "project_id": str(project_id),
                "checkin_type": "weekly",
                "period_key": week_key,
            }
        )
    )


def is_weekly_checkin_due(
    db: Any,
    student_id: str,
    project_id: str,
    local_date: date,
    week_key: str,
    project_doc: Optional[dict[str, Any]] = None,
) -> bool:
    """Return True when a weekly check-in is due for `week_key` and not yet completed."""
    if has_completed_weekly_checkin(db, student_id, project_id, week_key):
        return False

    col = db[getattr(Config, "MONGODB_COLLECTION_STUDENT_CHECKINS", "student_checkins")]
    last_weekly = col.find_one(
        {"student_id": str(student_id), "project_id": str(project_id), "checkin_type": "weekly"},
        sort=[("created_at", -1)],
    )
    if last_weekly and last_weekly.get("created_at"):
        try:
            last_dt = datetime.fromisoformat(str(last_weekly["created_at"]).replace("Z", "+00:00")).date()
            if (local_date - last_dt).days >= 7:
                return True
        except Exception:
            pass

    # End-of-week cadence (Friday, Saturday, Sunday) when project has started >= 3 days ago
    if project_doc and project_doc.get("start_date"):
        try:
            start_d = date.fromisoformat(str(project_doc["start_date"])[:10])
            days_elapsed = (local_date - start_d).days
            if days_elapsed >= 7 and not last_weekly:
                return True
            if local_date.weekday() >= 4 and days_elapsed >= 3:
                return True
        except Exception:
            pass

    return False


def _default_responses() -> dict[str, Any]:
    return {
        "progress_update": "",
        "completed_items": [],
        "in_progress_items": [],
        "task_clarification_candidates": [],
        "pending_task_id": None,
        "pending_task_title": None,
        "pending_confirmation_id": None,
        "blockers_or_difficulties": "",
        "has_delay": False,
        "delay_details": "",
        "timeline_clarification": "",
        "planned_next": [],
        "weekly_accomplishments": [],
        "weekly_challenges": [],
        "weekly_next_goals": [],
    }


def _new_workflow_state(
    *,
    student_id: str,
    project_id: Optional[str],
    conversation_id: str,
    checkin_type: Optional[str],
    checkin_date: str,
    week_key: str,
    tz_name: str,
    current_state: str,
    completion_status: str,
) -> dict[str, Any]:
    now_iso = utc_now().isoformat()
    return {
        "student_id": str(student_id),
        "project_id": str(project_id) if project_id else None,
        "conversation_id": str(conversation_id),
        "checkin_type": checkin_type,
        "checkin_date": checkin_date,
        "week_key": week_key,
        "timezone": tz_name,
        "current_state": current_state,
        "paused_from_state": None,
        "student_responses": _default_responses(),
        "pending_confirmations": [],
        "completion_status": completion_status,
        "asked_questions": [],
        "state_history": [current_state],
        "turns_in_state": 0,
        "last_updated": now_iso,
    }


def _transition_state(wf: dict[str, Any], next_state: str, *, completion_status: Optional[str] = None) -> dict[str, Any]:
    prev = wf.get("current_state")
    wf["current_state"] = next_state
    if prev == next_state:
        wf["turns_in_state"] = int(wf.get("turns_in_state") or 0) + 1
    else:
        wf["turns_in_state"] = 0
        history = list(wf.get("state_history") or [])
        history.append(next_state)
        wf["state_history"] = history[-25:]
    if completion_status is not None:
        wf["completion_status"] = completion_status
    wf["last_updated"] = utc_now().isoformat()
    return wf


def save_workflow_state(db: Any, student_id: str, conversation_id: str, wf: dict[str, Any]) -> dict[str, Any]:
    conv_col = db[getattr(Config, "MONGODB_COLLECTION_AI_CONVERSATIONS", "ai_conversations")]
    wf["last_updated"] = utc_now().isoformat()
    conv_col.update_one(
        {"conversation_id": str(conversation_id), "student_id": str(student_id)},
        {"$set": {"checkin_workflow": wf, "updated_at": wf["last_updated"]}},
    )
    return wf


def find_resumable_project_workflow(
    db: Any,
    *,
    student_id: str,
    project_id: Optional[str],
    today_str: str,
) -> Optional[dict[str, Any]]:
    """Find an active or today-scoped check-in workflow across the student's project conversations."""
    if not project_id:
        return None
    conv_col = db[getattr(Config, "MONGODB_COLLECTION_AI_CONVERSATIONS", "ai_conversations")]
    convs = list(
        conv_col.find({"student_id": str(student_id), "project_id": str(project_id)})
        .sort("updated_at", -1)
        .limit(5)
    )
    for c in convs:
        wf = c.get("checkin_workflow")
        if isinstance(wf, dict) and wf.get("checkin_date") == today_str:
            return wf
    return None


def _build_welcome_text(
    *,
    user_doc: dict[str, Any],
    project_doc: Optional[dict[str, Any]],
    progress_snapshot: Optional[dict[str, Any]],
    checkin_type: Optional[str],
    week_key: str,
    daily_completed: bool,
) -> str:
    full_name = str(user_doc.get("name") or "there").strip()
    first_name = full_name.split()[0] if full_name else "there"

    if not project_doc:
        return (
            f"Hi {first_name}! Welcome back to AETHERIS Mentor. "
            "Select or create a project in Project Discovery so I can help track your tasks, milestones, and daily progress."
        )

    title = project_doc.get("project_title") or project_doc.get("title") or "your project"
    pct = (progress_snapshot or {}).get("overall_completion_pct", 0)
    health = ((progress_snapshot or {}).get("health") or {}).get("status", "On Track")
    stats = (progress_snapshot or {}).get("task_stats") or {}
    overdue = len(((progress_snapshot or {}).get("delays") or {}).get("overdue_tasks") or [])
    active_count = int(stats.get("in_progress") or 0) + int(stats.get("pending") or 0)

    status_bits = [f"{pct}% complete", f"Health: {health}"]
    if active_count > 0:
        status_bits.append(f"{active_count} remaining task(s)")
    if overdue > 0:
        status_bits.append(f"{overdue} overdue")

    header = f"Hi {first_name}! Welcome back to **{title}** ({' · '.join(status_bits)})."

    if checkin_type == "weekly":
        return (
            f"{header}\n\n"
            f"Ready for your weekly check-in ({week_key})? What were your main accomplishments on this project this week?"
        )
    if checkin_type == "daily":
        return (
            f"{header}\n\n"
            "Ready to continue working on your project? How is your project progressing today?"
        )
    if daily_completed:
        return (
            f"{header}\n\n"
            "Your daily check-in for today is already recorded. How can I help you with your project right now?"
        )
    return f"{header}\n\nHow can I help you with your project today?"


def initiate_proactive_session(
    *,
    db: Any,
    student_id: str,
    user_doc: dict[str, Any],
    project_doc: Optional[dict[str, Any]],
    conversation_id: Optional[str] = None,
    explicit_timezone: Optional[str] = None,
    reference_utc: Optional[datetime] = None,
) -> dict[str, Any]:
    """Idempotently initiate a proactive mentor welcome & check-in session (0 LLM tokens)."""
    conv_col = db[getattr(Config, "MONGODB_COLLECTION_AI_CONVERSATIONS", "ai_conversations")]
    msg_col = db[getattr(Config, "MONGODB_COLLECTION_AI_MESSAGES", "ai_messages")]

    pid = _canonical_project_str(project_doc) if project_doc else None
    local_date, tz_name = resolve_student_local_date(
        user_doc, explicit_timezone=explicit_timezone, reference_utc=reference_utc
    )
    today_str = local_date.isoformat()
    wk_key = week_key_for_date(local_date)
    now_iso = (reference_utc or utc_now()).isoformat()

    # Locate target conversation (strictly scoped to student_id)
    conv = None
    if conversation_id:
        conv = conv_col.find_one({"conversation_id": str(conversation_id), "student_id": str(student_id)})
    if conv is None:
        query: dict[str, Any] = {"student_id": str(student_id)}
        if pid:
            query["project_id"] = pid
        conv = conv_col.find_one(query, sort=[("updated_at", -1)])

    if conv is None:
        new_cid = conversation_id or f"conv_{uuid.uuid4().hex[:12]}"
        proj_title = (project_doc.get("project_title") or project_doc.get("title")) if project_doc else None
        conv = {
            "conversation_id": new_cid,
            "student_id": str(student_id),
            "project_id": pid,
            "title": f"Mentor — {proj_title[:50]}" if proj_title else "Academic Mentoring Session",
            "message_count": 0,
            "last_message_preview": "",
            "welcome_sent_dates": [],
            "rolling_summary": "",
            "rolling_summary_up_to_count": 0,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        conv_col.insert_one(conv)

    active_cid = str(conv["conversation_id"])
    progress_snapshot = (
        ProgressTrackingAgent(db).evaluate_project_progress(project_doc, user_doc=user_doc, reference_date=local_date)
        if project_doc
        else None
    )

    welcome_dates = list(conv.get("welcome_sent_dates") or [])
    existing_wf = conv.get("checkin_workflow") if isinstance(conv.get("checkin_workflow"), dict) else None

    # Check whether a welcome message for today already exists (prevents duplicates on refresh/re-render/re-login)
    already_welcomed_today = today_str in welcome_dates or bool(
        msg_col.find_one(
            {
                "conversation_id": active_cid,
                "student_id": str(student_id),
                "message_kind": "proactive_welcome",
                "period_key": today_str,
            }
        )
    )

    if already_welcomed_today:
        # Ensure workflow state exists & reflects completed check-in if submitted externally
        wf = existing_wf
        if pid and has_completed_daily_checkin(db, student_id, pid, today_str):
            if not wf or (wf.get("checkin_type") == "daily" and wf.get("checkin_date") == today_str and wf.get("completion_status") != "completed"):
                wf = wf or _new_workflow_state(
                    student_id=student_id,
                    project_id=pid,
                    conversation_id=active_cid,
                    checkin_type="daily",
                    checkin_date=today_str,
                    week_key=wk_key,
                    tz_name=tz_name,
                    current_state=STATE_CHECKIN_COMPLETED,
                    completion_status="completed",
                )
                _transition_state(wf, STATE_CHECKIN_COMPLETED, completion_status="completed")
                save_workflow_state(db, student_id, active_cid, wf)

        msgs = list(
            msg_col.find({"conversation_id": active_cid, "student_id": str(student_id)})
            .sort("created_at", 1)
            .limit(100)
        )
        return {
            "initiated": False,
            "duplicate_prevented": True,
            "conversation": serialize_doc(conv),
            "messages": serialize_doc_list(msgs),
            "checkin_state": wf,
            "progress_snapshot": progress_snapshot,
            "token_usage": {**empty_usage(), "is_deterministic": True},
        }

    # New day or first open: determine check-in condition
    daily_done = bool(pid and has_completed_daily_checkin(db, student_id, pid, today_str))
    weekly_due = bool(pid and is_weekly_checkin_due(db, student_id, pid, local_date, wk_key, project_doc))

    # Also check if another conversation for the same project already has an active or skipped check-in today
    other_wf = find_resumable_project_workflow(db, student_id=student_id, project_id=pid, today_str=today_str)

    checkin_type: Optional[str] = None
    initial_state = STATE_NORMAL_CONVERSATION
    completion_status = "completed" if daily_done else "not_started"

    if pid:
        if other_wf and other_wf.get("completion_status") == "skipped" and other_wf.get("checkin_date") == today_str:
            checkin_type = None
            initial_state = STATE_NORMAL_CONVERSATION
            completion_status = "skipped"
        elif weekly_due and not (other_wf and other_wf.get("checkin_type") == "weekly" and other_wf.get("week_key") == wk_key and other_wf.get("completion_status") in ("completed", "skipped")):
            checkin_type = "weekly"
            initial_state = STATE_AWAITING_PROGRESS
            completion_status = "in_progress"
        elif not daily_done:
            checkin_type = "daily"
            initial_state = STATE_AWAITING_PROGRESS
            completion_status = "in_progress"
        else:
            checkin_type = "daily"
            initial_state = STATE_CHECKIN_COMPLETED
            completion_status = "completed"

    welcome_text = _build_welcome_text(
        user_doc=user_doc,
        project_doc=project_doc,
        progress_snapshot=progress_snapshot,
        checkin_type=checkin_type if initial_state == STATE_AWAITING_PROGRESS else None,
        week_key=wk_key,
        daily_completed=daily_done,
    )

    wf = _new_workflow_state(
        student_id=student_id,
        project_id=pid,
        conversation_id=active_cid,
        checkin_type=checkin_type,
        checkin_date=today_str,
        week_key=wk_key,
        tz_name=tz_name,
        current_state=initial_state,
        completion_status=completion_status,
    )
    if initial_state == STATE_AWAITING_PROGRESS:
        wf["asked_questions"] = ["progress_question"]

    zero_usage = {**empty_usage(), "is_deterministic": True}
    msg_doc = {
        "message_id": f"msg_{uuid.uuid4().hex[:12]}",
        "conversation_id": active_cid,
        "student_id": str(student_id),
        "project_id": pid,
        "turn_id": f"init_{uuid.uuid4().hex[:10]}",
        "role": "mentor",
        "content": welcome_text,
        "scope_status": "in_scope",
        "message_kind": "proactive_welcome",
        "period_key": today_str,
        "tools_invoked": [],
        "structured_results": [],
        "pending_confirmations": [],
        "timeline_proposals": [],
        "token_usage": zero_usage,
        "model_used": "deterministic_mentor",
        "created_at": now_iso,
    }

    # Atomic guard against concurrent duplicate welcome insertion
    claim = conv_col.update_one(
        {
            "conversation_id": active_cid,
            "student_id": str(student_id),
            "welcome_sent_dates": {"$ne": today_str},
        },
        {
            "$push": {"welcome_sent_dates": today_str},
            "$inc": {"message_count": 1},
            "$set": {
                "last_message_preview": welcome_text[:140],
                "checkin_workflow": wf,
                "updated_at": now_iso,
            },
        },
    )

    if claim.matched_count == 0:
        # Concurrent request beat us by milliseconds; return persisted messages without duplicating
        conv = conv_col.find_one({"conversation_id": active_cid, "student_id": str(student_id)})
        msgs = list(
            msg_col.find({"conversation_id": active_cid, "student_id": str(student_id)})
            .sort("created_at", 1)
            .limit(100)
        )
        return {
            "initiated": False,
            "duplicate_prevented": True,
            "conversation": serialize_doc(conv),
            "messages": serialize_doc_list(msgs),
            "checkin_state": (conv or {}).get("checkin_workflow"),
            "progress_snapshot": progress_snapshot,
            "token_usage": zero_usage,
        }

    msg_col.insert_one(msg_doc)
    updated_conv = conv_col.find_one({"conversation_id": active_cid, "student_id": str(student_id)})
    msgs = list(
        msg_col.find({"conversation_id": active_cid, "student_id": str(student_id)})
        .sort("created_at", 1)
        .limit(100)
    )
    return {
        "initiated": True,
        "duplicate_prevented": False,
        "conversation": serialize_doc(updated_conv),
        "messages": serialize_doc_list(msgs),
        "checkin_state": wf,
        "progress_snapshot": progress_snapshot,
        "token_usage": zero_usage,
    }


def serialize_doc_list(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [serialize_doc(d) or d for d in docs]


# ============================================================
# CHECK-IN RECORDING & RECOMMENDATIONS (DETERMINISTIC, 0 LLM TOKENS)
# ============================================================


def _finalize_checkin_in_db(
    *,
    db: Any,
    student_id: str,
    project_doc: dict[str, Any],
    user_doc: dict[str, Any],
    wf: dict[str, Any],
    turn_id: str,
    local_date: date,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Persist completed daily or weekly check-in to `student_checkins` (0 LLM tokens) + compute next tasks."""
    pid = _canonical_project_str(project_doc)
    agent = ProgressTrackingAgent(db)
    recs = agent.recommend_next_tasks(project_doc, limit=3)
    rec_titles = [t["title"] for t in recs if t.get("title")]

    resp = wf.get("student_responses") or {}
    chk_col = db[getattr(Config, "MONGODB_COLLECTION_STUDENT_CHECKINS", "student_checkins")]
    now_iso = utc_now().isoformat()
    ctype = wf.get("checkin_type") or "daily"

    if ctype == "weekly":
        iso_year, iso_week, _ = local_date.isocalendar()
        period_key = wf.get("week_key") or f"{iso_year}-W{iso_week:02d}"
        existing = chk_col.find_one(
            {"student_id": str(student_id), "project_id": pid, "checkin_type": "weekly", "period_key": period_key}
        )
        if existing:
            return {"status": "already_recorded", "checkin": serialize_doc(existing)}, recs

        accomplishments = list(resp.get("weekly_accomplishments") or resp.get("completed_items") or [])
        if not accomplishments and resp.get("progress_update"):
            accomplishments = [resp["progress_update"]]
        challenges = list(resp.get("weekly_challenges") or [])
        if resp.get("blockers_or_difficulties") and resp["blockers_or_difficulties"] not in challenges:
            challenges.append(resp["blockers_or_difficulties"])
        next_goals = list(resp.get("weekly_next_goals") or resp.get("planned_next") or rec_titles)

        pt_svc = ProgressTrackingService(db=db)
        report_doc = pt_svc.generate_progress_report(
            pid,
            student_id,
            report_type="weekly",
            week_number=iso_week,
            accomplishments=accomplishments,
            challenges=challenges,
            next_week_goals=next_goals,
        )
        doc = {
            "checkin_id": f"chk_w_{uuid.uuid4().hex[:10]}",
            "student_id": str(student_id),
            "project_id": pid,
            "checkin_type": "weekly",
            "period_key": period_key,
            "week_number": iso_week,
            "accomplishments": accomplishments,
            "completed_milestones": [],
            "pending_activities": [],
            "technical_challenges": challenges,
            "next_week_goals": next_goals,
            "mentor_summary": (
                f"Weekly check-in completed for {period_key}. "
                + (f"Recommended next focus: {', '.join(rec_titles)}." if rec_titles else "")
            ).strip(),
            "mentor_recommendations": [f"Prioritize: {t}" for t in rec_titles],
            "recommended_next_steps": next_goals,
            "progress_report_id": (report_doc or {}).get("report_id"),
            "turn_id": turn_id,
            "token_usage": {**empty_usage(), "is_deterministic": True},
            "model_used": "deterministic_mentor",
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        chk_col.insert_one(doc)
        return {"status": "recorded", "checkin": serialize_doc(doc), "weekly_report": report_doc}, recs

    # Daily check-in
    period_key = wf.get("checkin_date") or local_date.isoformat()
    existing = chk_col.find_one(
        {"student_id": str(student_id), "project_id": pid, "checkin_type": "daily", "period_key": period_key}
    )
    if existing:
        return {"status": "already_recorded", "checkin": serialize_doc(existing)}, recs

    completed_today = list(resp.get("completed_items") or [])
    in_progress = list(resp.get("in_progress_items") or [])
    if not completed_today and not in_progress and resp.get("progress_update"):
        in_progress = [resp["progress_update"]]
    difficulties = str(resp.get("blockers_or_difficulties") or "").strip()
    unresolved = [difficulties] if difficulties else []
    planned = list(resp.get("planned_next") or rec_titles)

    feedback_parts = ["Daily check-in recorded."]
    if completed_today:
        feedback_parts.append(f"Completed: {', '.join(completed_today)}.")
    if rec_titles:
        feedback_parts.append(f"Recommended next activities: {', '.join(rec_titles)}.")

    doc = {
        "checkin_id": f"chk_d_{uuid.uuid4().hex[:10]}",
        "student_id": str(student_id),
        "project_id": pid,
        "checkin_type": "daily",
        "period_key": period_key,
        "completed_today": completed_today,
        "in_progress": in_progress,
        "technical_difficulties": difficulties,
        "unresolved_blockers": unresolved,
        "planned_tomorrow": planned,
        "assistance_required": str(resp.get("delay_details") or ""),
        "mentor_feedback": " ".join(feedback_parts),
        "recommended_actions": [f"Work on: {t}" for t in rec_titles],
        "turn_id": turn_id,
        "token_usage": {**empty_usage(), "is_deterministic": True},
        "model_used": "deterministic_mentor",
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    chk_col.insert_one(doc)
    return {"status": "recorded", "checkin": serialize_doc(doc)}, recs


def _format_completion_reply(
    *,
    checkin_type: str,
    checkin_res: dict[str, Any],
    recs: list[dict[str, Any]],
    progress_snap: Optional[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    pct = (progress_snap or {}).get("overall_completion_pct", 0)
    health = ((progress_snap or {}).get("health") or {}).get("status", "On Track")
    label = "Weekly" if checkin_type == "weekly" else "Daily"

    lines = [
        f"Your **{label} Check-in** has been recorded! Project completion is **{pct}%** ({health}).",
    ]
    if recs:
        lines.append("\n### Recommended Next Activities")
        for idx, t in enumerate(recs, 1):
            reason = t.get("recommendation_reason") or t.get("priority") or "Next priority task"
            due = t.get("due_date") or t.get("deadline")
            due_str = f" (due {due})" if due else ""
            lines.append(f"{idx}. **{t['title']}**{due_str} — {reason}")
    else:
        lines.append("\nAll current tasks look caught up — let me know what you'd like to tackle next!")

    structured: list[dict[str, Any]] = []
    if checkin_res.get("checkin"):
        structured.append(
            {
                "type": "checkin",
                "tool": "record_weekly_checkin" if checkin_type == "weekly" else "record_daily_checkin",
                "checkin_type": checkin_type,
                "status": checkin_res.get("status"),
                "checkin": checkin_res.get("checkin"),
                "weekly_report": checkin_res.get("weekly_report"),
            }
        )
    if recs:
        structured.append(
            {
                "type": "recommended_tasks",
                "tool": "recommend_next_tasks",
                "count": len(recs),
                "tasks": [
                    {
                        "id": t.get("id") or t.get("task_id"),
                        "title": t.get("title"),
                        "status": t.get("status"),
                        "priority": t.get("priority"),
                        "due_date": t.get("due_date") or t.get("deadline"),
                        "is_overdue": bool(t.get("is_overdue")),
                        "recommendation_reason": t.get("recommendation_reason"),
                    }
                    for t in recs
                ],
            }
        )
    return "\n".join(lines), structured


def _match_tasks_for_checkin(tasks: list[dict[str, Any]], text: str) -> list[dict[str, Any]]:
    """Match student's natural-language task reference against project tasks."""
    non_completed = [t for t in tasks if str(t.get("status") or "").lower() != "completed"]
    pool = non_completed or tasks

    # Direct exact/substring/token match via existing helper
    direct = _match_tasks(pool, None, text)
    if direct:
        return direct

    # Extract phrase after completion verbs ("I completed <phrase>")
    cleaned = re.sub(
        r"^(?:i\s+)?(?:have\s+)?(?:just\s+)?(completed|finished|done\s+with|wrapped\s+up|built|implemented|fixed)\s+(?:the\s+)?",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    ).strip(" .!?")
    if cleaned and cleaned != text.strip():
        sub = _match_tasks(pool, None, cleaned)
        if sub:
            return sub

    # Fallback: check if any task title appears inside the message, or >= 2 meaningful words match
    lower = text.lower()
    contains_title = [t for t in pool if (t.get("title") or "").strip().lower() in lower]
    if contains_title:
        return contains_title

    msg_tokens = {w for w in re.findall(r"[a-z0-9]+", lower) if len(w) > 3}
    stop = {"task", "tasks", "today", "project", "completed", "finished", "done", "working", "worked", "still"}
    msg_tokens -= stop
    if not msg_tokens:
        return []

    scored: list[tuple[int, dict[str, Any]]] = []
    for t in pool:
        t_tokens = {w for w in re.findall(r"[a-z0-9]+", (t.get("title") or "").lower()) if len(w) > 2}
        overlap = len(msg_tokens & t_tokens)
        if overlap >= 1:
            scored.append((overlap, t))
    if not scored:
        return []
    scored.sort(key=lambda pair: pair[0], reverse=True)
    top = scored[0][0]
    return [pair[1] for pair in scored if pair[0] == top]


def _extract_extension_days(text: str) -> Optional[int]:
    m = re.search(r"(\d+)\s*(day|days|week|weeks)", text, re.IGNORECASE)
    if not m:
        return None
    val = int(m.group(1))
    unit = m.group(2).lower()
    if "week" in unit:
        val *= 7
    return max(1, min(60, val))


def _resolve_task_from_candidates(candidates: list[dict[str, Any]], text: str) -> Optional[dict[str, Any]]:
    lower = text.strip().lower()
    if not candidates:
        return None
    # Numeric selection ("1", "2", "first", "second")
    m = re.search(r"\b(\d+)\b", lower)
    if m:
        idx = int(m.group(1)) - 1
        if 0 <= idx < len(candidates):
            return candidates[idx]
    ordinals = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2}
    for word, idx in ordinals.items():
        if word in lower and idx < len(candidates):
            return candidates[idx]
    matched = _match_tasks_for_checkin(candidates, text)
    if len(matched) == 1:
        return matched[0]
    return None


def _build_question_for_state(wf: dict[str, Any], *, has_team: bool = False) -> str:
    state = wf.get("current_state")
    ctype = wf.get("checkin_type") or "daily"
    resp = wf.get("student_responses") or {}
    if state == STATE_AWAITING_PROGRESS:
        return (
            "What were your main accomplishments on this project this week?"
            if ctype == "weekly"
            else "How is your project progressing today? Did you complete or work on any tasks?"
        )
    if state == STATE_AWAITING_TASK_CLARIFICATION:
        cands = resp.get("task_clarification_candidates") or []
        lines = ["Which exact task did you complete?"]
        for i, c in enumerate(cands, 1):
            lines.append(f"{i}. **{c['title']}** ({c.get('status', 'Pending')})")
        return "\n".join(lines)
    if state == STATE_AWAITING_TASK_CONFIRMATION:
        t_title = resp.get("pending_task_title") or "that task"
        return f"Would you like me to mark **{t_title}** as **Completed**? Confirm below or reply **yes**."
    if state == STATE_AWAITING_BLOCKER:
        if ctype == "weekly":
            return (
                "Did you or your team encounter any technical blockers, workload bottlenecks, or coordination issues this week?"
                if has_team
                else "Did you encounter any technical challenges, delays, or blockers this week?"
            )
        return "Are you facing any technical difficulties, delays, or blockers right now?"
    if state == STATE_AWAITING_TIMELINE_CLARIFICATION:
        return "How many extra days do you expect this delay to require, and which tasks are impacted?"
    if state == STATE_RECOMMENDING_NEXT:
        return "Any goals you'd like to add for next week, or should I finalize your weekly check-in now?"
    return "How can I help you with your project today?"


def process_checkin_workflow_turn(
    *,
    db: Any,
    student_id: str,
    user_doc: dict[str, Any],
    project_doc: Optional[dict[str, Any]],
    members: list[dict[str, Any]],
    member_map: dict[str, dict[str, Any]],
    conversation: dict[str, Any],
    message: str,
    turn_id: str,
    checkin_mode: Optional[str] = None,
    explicit_timezone: Optional[str] = None,
) -> dict[str, Any]:
    """Evaluate conditional state transitions for a turn.

    Returns a decision dict:
      - `handled_deterministically`: bool (if True, return `reply` etc. with 0 LLM tokens!)
      - `llm_guidance_mode`: Optional[str] (e.g. `"technical_difficulty"` when LLM should generate personalized guidance)
      - `checkin_state`: updated workflow dict
      - `reply`, `tools_invoked`, `structured_results`, `pending_confirmations`, `timeline_proposals`, `progress_snapshot`
    """
    active_cid = str(conversation["conversation_id"])
    pid = _canonical_project_str(project_doc) if project_doc else None
    local_date, tz_name = resolve_student_local_date(user_doc, explicit_timezone=explicit_timezone)
    today_str = local_date.isoformat()
    wk_key = week_key_for_date(local_date)
    text = (message or "").strip()

    wf = conversation.get("checkin_workflow") if isinstance(conversation.get("checkin_workflow"), dict) else None
    # Reset workflow when a new day starts and previous day wasn't an unfinished weekly in same week
    if wf and wf.get("checkin_date") != today_str:
        if not (wf.get("checkin_type") == "weekly" and wf.get("week_key") == wk_key and wf.get("completion_status") == "in_progress"):
            wf = None

    if wf is None:
        wf = _new_workflow_state(
            student_id=student_id,
            project_id=pid,
            conversation_id=active_cid,
            checkin_type=None,
            checkin_date=today_str,
            week_key=wk_key,
            tz_name=tz_name,
            current_state=STATE_NORMAL_CONVERSATION,
            completion_status="completed" if (pid and has_completed_daily_checkin(db, student_id, pid, today_str)) else "not_started",
        )

    current_state = wf.get("current_state") or STATE_NORMAL_CONVERSATION
    progress_snap = (
        ProgressTrackingAgent(db).evaluate_project_progress(project_doc, user_doc=user_doc, reference_date=local_date)
        if project_doc
        else None
    )

    def _done(
        reply: str,
        *,
        tools_invoked: Optional[list[dict[str, Any]]] = None,
        structured_results: Optional[list[dict[str, Any]]] = None,
        pending_confirmations: Optional[list[dict[str, Any]]] = None,
        timeline_proposals: Optional[list[dict[str, Any]]] = None,
        snap: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        save_workflow_state(db, student_id, active_cid, wf)
        return {
            "handled_deterministically": True,
            "llm_guidance_mode": None,
            "checkin_state": wf,
            "reply": reply,
            "tools_invoked": tools_invoked or [],
            "structured_results": structured_results or [],
            "pending_confirmations": pending_confirmations or [],
            "timeline_proposals": timeline_proposals or [],
            "progress_snapshot": snap if snap is not None else progress_snap,
        }

    # 1. Explicit Skip / Pause commands
    if _matches_any(_SKIP_PATTERNS, text) and current_state in ACTIVE_CHECKIN_STATES:
        _transition_state(wf, STATE_CHECKIN_SKIPPED, completion_status="skipped")
        # If the student also asked a project question in the same message (e.g. "skip check-in and show pending tasks"),
        # let the mentor answer it via normal flow!
        remainder = re.sub(r"\b(skip|pause)\s+(the\s+|this\s+)?(daily|weekly)?\s*check-?in\b[\s,;:.-]*(and\s+)?", "", text, flags=re.IGNORECASE).strip()
        if remainder and len(remainder) > 6 and not _matches_any(_SKIP_PATTERNS, remainder):
            save_workflow_state(db, student_id, active_cid, wf)
            return {
                "handled_deterministically": False,
                "llm_guidance_mode": None,
                "checkin_state": wf,
                "effective_message": remainder,
            }
        return _done(
            "No problem — I've skipped this check-in for now. Ask me anything about your project whenever you're ready, or say **\"start daily check-in\"** later."
        )

    if _matches_any(_PAUSE_PATTERNS, text) and current_state in ACTIVE_CHECKIN_STATES:
        wf["paused_from_state"] = current_state
        _transition_state(wf, STATE_CHECKIN_PAUSED, completion_status="paused")
        return _done(
            "I've paused your check-in and saved your progress. Feel free to ask any project question, and say **\"resume check-in\"** whenever you'd like to continue."
        )

    # 2. Manual Daily / Weekly Check-in or Resume requests (0 LLM tokens!)
    wants_weekly = checkin_mode == "weekly" or _matches_any(_WEEKLY_START_PATTERNS, text)
    wants_daily = checkin_mode == "daily" or _matches_any(_DAILY_START_PATTERNS, text)
    wants_resume = _matches_any(_RESUME_PATTERNS, text)

    if wants_resume and current_state == STATE_CHECKIN_PAUSED:
        target = wf.get("paused_from_state") or STATE_AWAITING_PROGRESS
        _transition_state(wf, target, completion_status="in_progress")
        return _done(f"Resuming your check-in.\n\n{_build_question_for_state(wf)}")

    if wants_weekly:
        if not project_doc:
            return _done("Please select or create an active project first before starting a weekly check-in.")
        if has_completed_weekly_checkin(db, student_id, pid, wk_key):
            return _done(
                f"Your weekly check-in for **{wk_key}** is already recorded for **{project_doc.get('project_title') or project_doc.get('title')}**. "
                "Would you like to review your project progress or check upcoming deadlines instead?"
            )
        if wf.get("checkin_type") == "weekly" and current_state in ACTIVE_CHECKIN_STATES and current_state != STATE_WELCOME:
            return _done(f"Your weekly check-in is already underway.\n\n{_build_question_for_state(wf)}")
        wf = _new_workflow_state(
            student_id=student_id,
            project_id=pid,
            conversation_id=active_cid,
            checkin_type="weekly",
            checkin_date=today_str,
            week_key=wk_key,
            tz_name=tz_name,
            current_state=STATE_AWAITING_PROGRESS,
            completion_status="in_progress",
        )
        wf["asked_questions"] = ["progress_question"]
        return _done(
            f"Let's do your **Weekly Check-in ({wk_key})**.\n\nWhat were your main accomplishments on this project this week?"
        )

    if wants_daily:
        if not project_doc:
            return _done("Please select or create an active project first before starting a daily check-in.")
        if has_completed_daily_checkin(db, student_id, pid, today_str):
            return _done(
                f"You've already completed today's daily check-in (**{today_str}**) for **{project_doc.get('project_title') or project_doc.get('title')}**. "
                "You can ask me to update a task, check deadlines, or help with any technical question!"
            )
        if wf.get("checkin_type") == "daily" and current_state == STATE_CHECKIN_PAUSED:
            target = wf.get("paused_from_state") or STATE_AWAITING_PROGRESS
            _transition_state(wf, target, completion_status="in_progress")
            return _done(f"Resuming today's daily check-in.\n\n{_build_question_for_state(wf)}")
        if wf.get("checkin_type") == "daily" and current_state in ACTIVE_CHECKIN_STATES and current_state != STATE_WELCOME:
            return _done(f"Today's daily check-in is already underway.\n\n{_build_question_for_state(wf)}")
        wf = _new_workflow_state(
            student_id=student_id,
            project_id=pid,
            conversation_id=active_cid,
            checkin_type="daily",
            checkin_date=today_str,
            week_key=wk_key,
            tz_name=tz_name,
            current_state=STATE_AWAITING_PROGRESS,
            completion_status="in_progress",
        )
        wf["asked_questions"] = ["progress_question"]
        return _done(
            "Let's start your **Daily Check-in**.\n\nHow is your project progressing today, and did you complete or work on any tasks?"
        )

    # 3. If NOT currently in an active check-in state, proceed with normal mentor turn
    if current_state not in ACTIVE_CHECKIN_STATES or not project_doc:
        return {
            "handled_deterministically": False,
            "llm_guidance_mode": None,
            "checkin_state": wf,
        }

    # 4. If student asks a question, factual lookup (team/faculty/status), technical question,
    # or out-of-scope query mid-check-in, pause check-in non-destructively and route to the Mentor LLM!
    if (
        _is_question_or_info_request(text)
        and not _COMPLETION_VERB_RE.search(text)
        and not _DELAY_RE.search(text)
        and not (
            current_state in (STATE_AWAITING_PROGRESS, STATE_AWAITING_BLOCKER, STATE_PROVIDING_GUIDANCE)
            and _DIFFICULTY_RE.search(text)
            and not text.strip().endswith("?")
        )
    ):
        wf["paused_from_state"] = current_state
        _transition_state(wf, STATE_CHECKIN_PAUSED, completion_status="paused")
        save_workflow_state(db, student_id, active_cid, wf)
        return {
            "handled_deterministically": False,
            "llm_guidance_mode": None,
            "checkin_state": wf,
        }

    # Helper to create ToolExecutionContext for deterministic tool/service calls
    tool_ctx = ToolExecutionContext(
        db=db,
        student_id=str(student_id),
        user_doc=user_doc,
        project_id=pid,
        project_doc=project_doc,
        members=members,
        member_map=member_map,
        conversation_id=active_cid,
        turn_id=turn_id,
    )
    resp = wf.setdefault("student_responses", _default_responses())
    ctype = wf.get("checkin_type") or "daily"

    # Anti-loop safeguard: if stuck > 2 turns in the same state, gracefully finalize or move to normal conversation
    if int(wf.get("turns_in_state") or 0) >= 2:
        chk_res, recs = _finalize_checkin_in_db(
            db=db,
            student_id=student_id,
            project_doc=project_doc,
            user_doc=user_doc,
            wf=wf,
            turn_id=turn_id,
            local_date=local_date,
        )
        _transition_state(wf, STATE_CHECKIN_COMPLETED, completion_status="completed")
        reply_text, structured = _format_completion_reply(
            checkin_type=ctype, checkin_res=chk_res, recs=recs, progress_snap=progress_snap
        )
        return _done(reply_text, structured_results=structured)

    # ------------------------------------------------------------
    # STATE: awaiting_task_confirmation
    # ------------------------------------------------------------
    if current_state == STATE_AWAITING_TASK_CONFIRMATION:
        conf_id = resp.get("pending_confirmation_id")
        # Check if the student already confirmed/cancelled via the UI confirmation button
        if conf_id:
            conf_col = db[getattr(Config, "MONGODB_COLLECTION_MENTOR_CONFIRMATIONS", "mentor_action_confirmations")]
            conf_doc = conf_col.find_one({"confirmation_id": conf_id, "student_id": str(student_id)})
            if conf_doc and conf_doc.get("status") == "confirmed":
                title_done = resp.get("pending_task_title") or "Task"
                if title_done not in resp["completed_items"]:
                    resp["completed_items"].append(title_done)
                resp["pending_confirmation_id"] = None
                resp["pending_task_id"] = None
                wf["pending_confirmations"] = []
                _transition_state(wf, STATE_AWAITING_BLOCKER)
                return _done(
                    f"Great, **{title_done}** is confirmed as **Completed**.\n\n{_build_question_for_state(wf)}"
                )

        if _matches_any(_AFFIRMATIVE_PATTERNS, text) and conf_id:
            exec_out = confirm_pending_action(
                db=db,
                student_id=str(student_id),
                user_doc=user_doc,
                confirmation_id=conf_id,
            )
            new_snap = (exec_out.get("result") or {}).get("progress") or ProgressTrackingAgent(db).evaluate_project_progress(
                project_doc, user_doc=user_doc, reference_date=local_date
            )
            title_done = resp.get("pending_task_title") or "Task"
            if title_done not in resp["completed_items"]:
                resp["completed_items"].append(title_done)
            resp["pending_confirmation_id"] = None
            resp["pending_task_id"] = None
            wf["pending_confirmations"] = []
            _transition_state(wf, STATE_AWAITING_BLOCKER)
            pct = new_snap.get("overall_completion_pct", 0)
            has_team_profiles = bool(project_doc and len(project_doc.get("team_profiles") or []) >= 2)
            return _done(
                f"Updated **{title_done}** to **Completed**! Overall project progress is now **{pct}%**.\n\n"
                f"{_build_question_for_state(wf, has_team=has_team_profiles)}",
                tools_invoked=[{"tool": "update_task_status", "ok": True, "status": "executed"}],
                snap=new_snap,
            )

        if _matches_any(_NEGATIVE_PATTERNS, text) and conf_id:
            try:
                cancel_pending_action(db=db, student_id=str(student_id), confirmation_id=conf_id)
            except Exception:
                pass
            resp["pending_confirmation_id"] = None
            resp["pending_task_id"] = None
            wf["pending_confirmations"] = []
            _transition_state(wf, STATE_AWAITING_BLOCKER)
            has_team_profiles = bool(project_doc and len(project_doc.get("team_profiles") or []) >= 2)
            return _done(
                f"Got it — I left that task status unchanged.\n\n{_build_question_for_state(wf, has_team=has_team_profiles)}"
            )

        # If they answered with something else (e.g., "no blockers" or a new question), cancel stale prompt and continue
        if _matches_any(_NO_BLOCKER_PATTERNS, text):
            _transition_state(wf, STATE_AWAITING_BLOCKER)
            current_state = STATE_AWAITING_BLOCKER
        else:
            _transition_state(wf, current_state)
            return _done(
                f"Please confirm whether to mark **{resp.get('pending_task_title') or 'that task'}** as **Completed** (reply **yes** or **no**, or use the button above)."
            )

    # ------------------------------------------------------------
    # STATE: awaiting_task_clarification
    # ------------------------------------------------------------
    if current_state == STATE_AWAITING_TASK_CLARIFICATION:
        if _matches_any(_NEGATIVE_PATTERNS, text):
            resp["task_clarification_candidates"] = []
            _transition_state(wf, STATE_AWAITING_BLOCKER)
            return _done(f"No problem.\n\n{_build_question_for_state(wf)}")

        cands = resp.get("task_clarification_candidates") or []
        chosen = _resolve_task_from_candidates(cands, text)
        if chosen:
            resp["task_clarification_candidates"] = []
            conf = _create_confirmation_record(
                tool_ctx,
                action_name="update_task_status",
                title=f"Update Task Status: {chosen['title']}",
                summary=f"Change '{chosen['title']}' from '{chosen['status']}' to 'Completed'.",
                payload={
                    "task_id": chosen["id"],
                    "new_status": "Completed",
                    "reason": f"Reported during {ctype} check-in",
                },
                preview={
                    "entity_type": "task",
                    "task_id": chosen["id"],
                    "task_title": chosen["title"],
                    "previous_status": chosen["status"],
                    "proposed_status": "Completed",
                },
            )
            resp["pending_task_id"] = chosen["id"]
            resp["pending_task_title"] = chosen["title"]
            resp["pending_confirmation_id"] = conf["confirmation_id"]
            wf["pending_confirmations"] = [{"confirmation_id": conf["confirmation_id"], "task_id": chosen["id"], "task_title": chosen["title"]}]
            _transition_state(wf, STATE_AWAITING_TASK_CONFIRMATION)
            return _done(
                f"I identified **{chosen['title']}** (currently **{chosen['status']}**). "
                "Would you like me to mark it as **Completed**? Confirm below or reply **yes**.",
                tools_invoked=[{"tool": "update_task_status", "ok": True, "status": "confirmation_required"}],
                pending_confirmations=[conf],
            )

        # Could not match — record text as progress update and move forward without looping
        resp["task_clarification_candidates"] = []
        resp["in_progress_items"].append(text)
        _transition_state(wf, STATE_AWAITING_BLOCKER)
        return _done(f"Thanks for clarifying.\n\n{_build_question_for_state(wf)}")

    # ------------------------------------------------------------
    # STATE: awaiting_progress_response
    # ------------------------------------------------------------
    if current_state == STATE_AWAITING_PROGRESS:
        resp["progress_update"] = text
        if ctype == "weekly":
            resp["weekly_accomplishments"].append(text)

        # Check if student mentioned completing a task
        tasks = (progress_snap or {}).get("tasks") or []
        if _COMPLETION_VERB_RE.search(text):
            matches = _match_tasks_for_checkin(tasks, text)
            if len(matches) > 1:
                cands = [{"id": m["id"], "title": m["title"], "status": m["status"]} for m in matches[:6]]
                resp["task_clarification_candidates"] = cands
                _transition_state(wf, STATE_AWAITING_TASK_CLARIFICATION)
                return _done(_build_question_for_state(wf))
            if len(matches) == 1:
                target = matches[0]
                if str(target.get("status") or "").lower() != "completed":
                    conf = _create_confirmation_record(
                        tool_ctx,
                        action_name="update_task_status",
                        title=f"Update Task Status: {target['title']}",
                        summary=f"Change '{target['title']}' from '{target['status']}' to 'Completed'.",
                        payload={
                            "task_id": target["id"],
                            "new_status": "Completed",
                            "reason": f"Reported during {ctype} check-in",
                        },
                        preview={
                            "entity_type": "task",
                            "task_id": target["id"],
                            "task_title": target["title"],
                            "previous_status": target["status"],
                            "proposed_status": "Completed",
                        },
                    )
                    resp["pending_task_id"] = target["id"]
                    resp["pending_task_title"] = target["title"]
                    resp["pending_confirmation_id"] = conf["confirmation_id"]
                    wf["pending_confirmations"] = [{"confirmation_id": conf["confirmation_id"], "task_id": target["id"], "task_title": target["title"]}]
                    _transition_state(wf, STATE_AWAITING_TASK_CONFIRMATION)
                    return _done(
                        f"Nice work! I matched **{target['title']}** (currently **{target['status']}**). "
                        "Would you like me to mark it as **Completed**? Confirm below or reply **yes**.",
                        tools_invoked=[{"tool": "update_task_status", "ok": True, "status": "confirmation_required"}],
                        pending_confirmations=[conf],
                    )
                if target["title"] not in resp["completed_items"]:
                    resp["completed_items"].append(target["title"])

        # Check if student directly reported a delay or technical difficulty in the first answer
        if _DELAY_RE.search(text):
            resp["has_delay"] = True
            resp["delay_details"] = text
            _transition_state(wf, STATE_AWAITING_TIMELINE_CLARIFICATION)
            ext_days = _extract_extension_days(text)
            if ext_days or ((progress_snap or {}).get("delays") or {}).get("overdue_tasks"):
                proposal = ProgressTrackingAgent(db).propose_timeline_adjustment(
                    project_doc=project_doc,
                    user_doc=user_doc,
                    reason=f"Delay reported during {ctype} check-in: {text[:140]}",
                    requested_extension_days=ext_days,
                    reference_date=local_date,
                    turn_id=turn_id,
                )
                return _done(
                    "I noticed you mentioned a schedule delay. I've analyzed your project's overdue/dependent tasks and generated a proposed timeline adjustment below.\n\n"
                    "Would you like to approve this adjustment, or clarify how many extra days you need?",
                    tools_invoked=[{"tool": "request_timeline_adjustment", "ok": True, "status": "proposal_created"}],
                    timeline_proposals=[proposal],
                )
            return _done(_build_question_for_state(wf))

        if _DIFFICULTY_RE.search(text):
            resp["blockers_or_difficulties"] = text
            if ctype == "weekly":
                resp["weekly_challenges"].append(text)
            _transition_state(wf, STATE_PROVIDING_GUIDANCE)
            save_workflow_state(db, student_id, active_cid, wf)
            return {
                "handled_deterministically": False,
                "llm_guidance_mode": "technical_difficulty",
                "checkin_state": wf,
            }

        # Standard progress update -> ask the single blocker/difficulty question
        resp["in_progress_items"].append(text)
        _transition_state(wf, STATE_AWAITING_BLOCKER)
        return _done(f"Thanks for the update!\n\n{_build_question_for_state(wf)}")

    # ------------------------------------------------------------
    # STATE: awaiting_blocker_response
    # ------------------------------------------------------------
    if current_state == STATE_AWAITING_BLOCKER:
        if _matches_any(_NO_BLOCKER_PATTERNS, text):
            if ctype == "weekly":
                recs = ProgressTrackingAgent(db).recommend_next_tasks(project_doc, limit=3)
                rec_names = ", ".join(f"**{t['title']}**" for t in recs) if recs else "your upcoming milestones"
                resp["planned_next"] = [t["title"] for t in recs if t.get("title")]
                _transition_state(wf, STATE_RECOMMENDING_NEXT)
                return _done(
                    f"Glad to hear there are no blockers! Based on your project schedule, I recommend focusing on {rec_names} next week.\n\n"
                    "Would you like to add any specific goals for next week, or should I finalize your weekly check-in now?"
                )

            # Daily check-in with no blockers -> recommend next activities & complete check-in!
            chk_res, recs = _finalize_checkin_in_db(
                db=db,
                student_id=student_id,
                project_doc=project_doc,
                user_doc=user_doc,
                wf=wf,
                turn_id=turn_id,
                local_date=local_date,
            )
            _transition_state(wf, STATE_CHECKIN_COMPLETED, completion_status="completed")
            reply_text, structured = _format_completion_reply(
                checkin_type="daily", checkin_res=chk_res, recs=recs, progress_snap=progress_snap
            )
            return _done(
                reply_text,
                tools_invoked=[
                    {"tool": "recommend_next_tasks", "ok": True, "status": None},
                    {"tool": "record_daily_checkin", "ok": True, "status": chk_res.get("status")},
                ],
                structured_results=structured,
            )

        if _DELAY_RE.search(text):
            resp["has_delay"] = True
            resp["delay_details"] = text
            if ctype == "weekly":
                resp["weekly_challenges"].append(text)
            ext_days = _extract_extension_days(text)
            _transition_state(wf, STATE_AWAITING_TIMELINE_CLARIFICATION)
            overdue_cnt = len(((progress_snap or {}).get("delays") or {}).get("overdue_tasks") or [])
            if ext_days or overdue_cnt > 0:
                proposal = ProgressTrackingAgent(db).propose_timeline_adjustment(
                    project_doc=project_doc,
                    user_doc=user_doc,
                    reason=f"Delay reported during {ctype} check-in: {text[:140]}",
                    requested_extension_days=ext_days,
                    reference_date=local_date,
                    turn_id=turn_id,
                )
                return _done(
                    f"I analyzed the impact on your schedule ({overdue_cnt} overdue task(s), "
                    f"{(progress_snap or {}).get('planned_vs_actual', {}).get('remaining_days', 'N/A')} remaining day(s)) "
                    "and prepared a timeline adjustment proposal below.\n\n"
                    "You can approve or reject it above, or let me know if you want a different adjustment before we wrap up your check-in.",
                    tools_invoked=[{"tool": "request_timeline_adjustment", "ok": True, "status": "proposal_created"}],
                    timeline_proposals=[proposal],
                )
            return _done(_build_question_for_state(wf))

        # Technical difficulty or blocker reported -> use LLM for personalized technical guidance!
        resp["blockers_or_difficulties"] = text
        if ctype == "weekly":
            resp["weekly_challenges"].append(text)
        _transition_state(wf, STATE_PROVIDING_GUIDANCE)
        save_workflow_state(db, student_id, active_cid, wf)
        return {
            "handled_deterministically": False,
            "llm_guidance_mode": "technical_difficulty",
            "checkin_state": wf,
        }

    # ------------------------------------------------------------
    # STATE: providing_guidance
    # ------------------------------------------------------------
    if current_state == STATE_PROVIDING_GUIDANCE:
        # If student indicates they are done / ready to wrap up / no more help needed -> complete check-in!
        wrap_up = _matches_any(_AFFIRMATIVE_PATTERNS, text) or _matches_any(_NEGATIVE_PATTERNS, text) or _matches_any(_NO_BLOCKER_PATTERNS, text) or bool(
            re.search(r"\b(thanks|thank\s+you|got\s+it|that\s+helps|wrap\s+up|finish|complete\s+check-?in|next\s+task)\b", text, re.IGNORECASE)
        )
        if wrap_up:
            chk_res, recs = _finalize_checkin_in_db(
                db=db,
                student_id=student_id,
                project_doc=project_doc,
                user_doc=user_doc,
                wf=wf,
                turn_id=turn_id,
                local_date=local_date,
            )
            _transition_state(wf, STATE_CHECKIN_COMPLETED, completion_status="completed")
            reply_text, structured = _format_completion_reply(
                checkin_type=ctype, checkin_res=chk_res, recs=recs, progress_snap=progress_snap
            )
            return _done(
                reply_text,
                tools_invoked=[{"tool": f"record_{ctype}_checkin", "ok": True, "status": chk_res.get("status")}],
                structured_results=structured,
            )

        # Otherwise let LLM continue helping (e.g. "log this as a blocker" or follow-up debugging question)
        # and mark check-in ready to finalize after!
        save_workflow_state(db, student_id, active_cid, wf)
        return {
            "handled_deterministically": False,
            "llm_guidance_mode": "guidance_followup",
            "checkin_state": wf,
        }

    # ------------------------------------------------------------
    # STATE: awaiting_timeline_clarification
    # ------------------------------------------------------------
    if current_state == STATE_AWAITING_TIMELINE_CLARIFICATION:
        resp["timeline_clarification"] = text
        ext_days = _extract_extension_days(text)
        proposals: list[dict[str, Any]] = []
        tools_used: list[dict[str, Any]] = []
        if ext_days:
            proposal = ProgressTrackingAgent(db).propose_timeline_adjustment(
                project_doc=project_doc,
                user_doc=user_doc,
                reason=f"Timeline clarification ({ext_days}d): {text[:120]}",
                requested_extension_days=ext_days,
                reference_date=local_date,
                turn_id=turn_id,
            )
            proposals.append(proposal)
            tools_used.append({"tool": "request_timeline_adjustment", "ok": True, "status": "proposal_created"})

        chk_res, recs = _finalize_checkin_in_db(
            db=db,
            student_id=student_id,
            project_doc=project_doc,
            user_doc=user_doc,
            wf=wf,
            turn_id=turn_id,
            local_date=local_date,
        )
        _transition_state(wf, STATE_CHECKIN_COMPLETED, completion_status="completed")
        reply_text, structured = _format_completion_reply(
            checkin_type=ctype, checkin_res=chk_res, recs=recs, progress_snap=progress_snap
        )
        if proposals:
            reply_text = f"I've generated a **{ext_days}-day** timeline adjustment proposal for your review.\n\n{reply_text}"
        return _done(
            reply_text,
            tools_invoked=tools_used + [{"tool": f"record_{ctype}_checkin", "ok": True, "status": chk_res.get("status")}],
            structured_results=structured,
            timeline_proposals=proposals,
        )

    # ------------------------------------------------------------
    # STATE: recommending_next_activities (weekly goals wrap-up)
    # ------------------------------------------------------------
    if current_state == STATE_RECOMMENDING_NEXT:
        if not _matches_any(_AFFIRMATIVE_PATTERNS, text) and not _matches_any(_NEGATIVE_PATTERNS, text) and not _matches_any(_NO_BLOCKER_PATTERNS, text):
            resp["weekly_next_goals"].append(text)
        chk_res, recs = _finalize_checkin_in_db(
            db=db,
            student_id=student_id,
            project_doc=project_doc,
            user_doc=user_doc,
            wf=wf,
            turn_id=turn_id,
            local_date=local_date,
        )
        _transition_state(wf, STATE_CHECKIN_COMPLETED, completion_status="completed")
        reply_text, structured = _format_completion_reply(
            checkin_type=ctype, checkin_res=chk_res, recs=recs, progress_snap=progress_snap
        )
        return _done(
            reply_text,
            tools_invoked=[{"tool": f"record_{ctype}_checkin", "ok": True, "status": chk_res.get("status")}],
            structured_results=structured,
        )

    return {
        "handled_deterministically": False,
        "llm_guidance_mode": None,
        "checkin_state": wf,
    }
