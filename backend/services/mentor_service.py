"""
Conversational Mentor Service Layer.

Manages persistent conversations, turn execution, action confirmations,
daily/weekly check-ins with personalized AI feedback, conversation summaries,
notifications, and Vercel Cron-compatible reminder dispatch.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
import logging
from typing import Any, Optional
import uuid

from config import Config
from agents.conversational_mentor_agent import ConversationalMentorAgent
from agents.progress_tracking_agent import ProgressTrackingAgent
from db.mongo import serialize_doc, serialize_docs
from services.groq_service import (
    generate_structured_completion_with_usage as _default_mentor_svc_generate_structured,
    get_groq_model_name,
)

generate_structured_completion_with_usage = _default_mentor_svc_generate_structured
from services.mentor_checkin_workflow import (
    STATE_AWAITING_BLOCKER,
    STATE_AWAITING_TASK_CONFIRMATION,
    STATE_CHECKIN_COMPLETED,
    initiate_proactive_session,
    save_workflow_state,
)
from services.mentor_tool_registry import (
    cancel_pending_action,
    confirm_pending_action,
)
from services.milestone_service import (
    ValidationError,
    get_authenticated_user,
    get_project_context,
    resolve_student_local_date,
    today_utc,
    utc_now,
    _canonical_project_str,
)
from services.mongodb_service import get_mongo_db
from services.progress_tracking_service import ProgressTrackingService
from services.token_usage_service import empty_usage, track_agent_tokens

logger = logging.getLogger("Aetheris.MentorService")


class MentorService:
    def __init__(self, db: Any = None):
        self._db = db

    @property
    def db(self):
        database = self._db if self._db is not None else get_mongo_db()
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable.")
        return database

    def _resolve_user_and_project(self, student_id: str, project_id: Optional[str] = None):
        database = self.db
        user_doc = get_authenticated_user(database, student_id)
        project_doc = None
        members: list[dict[str, Any]] = []
        member_map: dict[str, dict[str, Any]] = {}
        if project_id:
            project_doc, members, member_map = get_project_context(database, str(project_id), user_doc)
        return database, user_doc, project_doc, members, member_map

    # ============================================================
    # CONVERSATIONS & MESSAGES
    # ============================================================

    def list_conversations(self, student_id: str, project_id: Optional[str] = None, limit: int = 30) -> list[dict[str, Any]]:
        database = self.db
        conv_col = database[getattr(Config, "MONGODB_COLLECTION_AI_CONVERSATIONS", "ai_conversations")]
        query: dict[str, Any] = {"student_id": str(student_id)}
        if project_id:
            query["project_id"] = str(project_id)
        docs = list(conv_col.find(query).sort("updated_at", -1).limit(limit))
        return serialize_docs(docs)

    def create_conversation(
        self,
        student_id: str,
        project_id: Optional[str] = None,
        title: str = "New Mentoring Session",
    ) -> dict[str, Any]:
        database, _user_doc, project_doc, _members, _member_map = self._resolve_user_and_project(
            student_id, project_id
        )
        conv_col = database[getattr(Config, "MONGODB_COLLECTION_AI_CONVERSATIONS", "ai_conversations")]
        now_iso = utc_now().isoformat()
        pid = _canonical_project_str(project_doc) if project_doc else None
        doc = {
            "conversation_id": f"conv_{uuid.uuid4().hex[:12]}",
            "student_id": str(student_id),
            "project_id": pid,
            "title": (title or "New Mentoring Session").strip()[:80],
            "message_count": 0,
            "last_message_preview": "",
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        conv_col.insert_one(doc)
        return serialize_doc(doc) or doc

    def get_conversation_messages(
        self,
        student_id: str,
        conversation_id: str,
        limit: int = 100,
    ) -> dict[str, Any]:
        database = self.db
        conv_col = database[getattr(Config, "MONGODB_COLLECTION_AI_CONVERSATIONS", "ai_conversations")]
        msg_col = database[getattr(Config, "MONGODB_COLLECTION_AI_MESSAGES", "ai_messages")]

        conv = conv_col.find_one({"conversation_id": str(conversation_id)})
        if not conv:
            raise ValidationError("Conversation not found.")
        if str(conv.get("student_id")) != str(student_id):
            raise PermissionError("Unauthorized: cannot access another student's conversation.")

        docs = list(
            msg_col.find({"conversation_id": str(conversation_id), "student_id": str(student_id)})
            .sort("created_at", 1)
            .limit(limit)
        )
        return {
            "conversation": serialize_doc(conv),
            "messages": serialize_docs(docs),
            "checkin_state": conv.get("checkin_workflow"),
        }

    def get_legacy_project_history(self, student_id: str, project_id: str, limit: int = 50) -> list[dict[str, Any]]:
        database, _u, project_doc, _m, _mm = self._resolve_user_and_project(student_id, project_id)
        pid = _canonical_project_str(project_doc)
        msg_col = database[getattr(Config, "MONGODB_COLLECTION_AI_MESSAGES", "ai_messages")]
        docs = list(
            msg_col.find({"project_id": pid, "student_id": str(student_id)})
            .sort("created_at", 1)
            .limit(limit)
        )
        if docs:
            return serialize_docs(docs)
        legacy_col = database[Config.MONGODB_COLLECTION_CHAT_MESSAGES]
        legacy_docs = list(
            legacy_col.find({"project_id": pid, "student_id": str(student_id), "agent_id": "aetheris_mentor"})
            .sort("created_at", 1)
            .limit(limit)
        )
        return serialize_docs(legacy_docs)

    def initiate_session(
        self,
        *,
        student_id: str,
        project_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        timezone: Optional[str] = None,
        reference_utc: Optional[datetime] = None,
    ) -> dict[str, Any]:
        database, user_doc, project_doc, _members, _member_map = self._resolve_user_and_project(
            student_id, project_id
        )
        # Persist browser timezone only if the user has not explicitly configured one yet
        if timezone and (not user_doc.get("timezone") or user_doc.get("timezone") == "UTC"):
            try:
                from repositories.user_repository import UserRepository

                UserRepository(db=database).update_profile(str(student_id), {"timezone": str(timezone).strip()})
                user_doc["timezone"] = str(timezone).strip()
            except Exception:
                pass

        res = initiate_proactive_session(
            db=database,
            student_id=str(student_id),
            user_doc=user_doc,
            project_doc=project_doc,
            conversation_id=conversation_id,
            explicit_timezone=timezone,
            reference_utc=reference_utc,
        )
        if res.get("initiated"):
            pid = _canonical_project_str(project_doc) if project_doc else None
            cid = (res.get("conversation") or {}).get("conversation_id")
            msgs_list = res.get("messages") or []
            welcome_msg = msgs_list[-1] if msgs_list else {}
            welcome_turn_id = welcome_msg.get("turn_id")
            welcome_msg_id = welcome_msg.get("message_id")
            with track_agent_tokens(
                database,
                agent="conversational_mentor",
                operation="proactive_welcome",
                user_id=student_id,
                project_id=pid,
                metadata={
                    "turn_id": welcome_turn_id,
                    "conversation_id": cid,
                    "assistant_message_id": welcome_msg_id,
                    "is_deterministic": True,
                    "execution_status": "deterministic_welcome",
                    "checkin_state": (res.get("checkin_state") or {}).get("current_state"),
                },
            ) as tracker:
                tracker.flush(force=True)
        return res

    def send_message(
        self,
        *,
        student_id: str,
        message: str,
        project_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        checkin_mode: Optional[str] = None,
        timezone: Optional[str] = None,
        input_mode: str = "text",
    ) -> dict[str, Any]:
        if not (message or "").strip():
            raise ValidationError("Message is required.")

        norm_input_mode = str(input_mode or "text").strip().lower()
        if norm_input_mode not in ("text", "voice"):
            norm_input_mode = "text"

        database, user_doc, project_doc, members, member_map = self._resolve_user_and_project(
            student_id, project_id
        )
        agent = ConversationalMentorAgent(database)
        return agent.process_turn(
            student_id=str(student_id),
            user_doc=user_doc,
            project_doc=project_doc,
            members=members,
            member_map=member_map,
            message=message,
            conversation_id=conversation_id,
            checkin_mode=checkin_mode,
            explicit_timezone=timezone,
            input_mode=norm_input_mode,
        )

    # ============================================================
    # CONFIRMATIONS & CANCELLATIONS
    # ============================================================

    def _advance_checkin_after_confirmation(
        self,
        *,
        database: Any,
        student_id: str,
        confirmation: Optional[dict[str, Any]],
        confirmed: bool,
        turn_id: Optional[str] = None,
        followup_message_id: Optional[str] = None,
        token_usage: Optional[dict[str, Any]] = None,
        model_used: Optional[str] = None,
    ) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
        if not confirmation:
            return None, None
        cid = confirmation.get("conversation_id")
        if not cid:
            return None, None
        conv_col = database[getattr(Config, "MONGODB_COLLECTION_AI_CONVERSATIONS", "ai_conversations")]
        conv = conv_col.find_one({"conversation_id": str(cid), "student_id": str(student_id)})
        if not conv or not isinstance(conv.get("checkin_workflow"), dict):
            return None, None
        wf = conv["checkin_workflow"]
        if wf.get("current_state") != STATE_AWAITING_TASK_CONFIRMATION:
            return wf, None

        resp = wf.setdefault("student_responses", {})
        task_title = resp.get("pending_task_title") or (confirmation.get("preview") or {}).get("task_title") or "Task"
        if confirmed and task_title not in resp.setdefault("completed_items", []):
            resp["completed_items"].append(task_title)
        resp["pending_confirmation_id"] = None
        resp["pending_task_id"] = None
        wf["pending_confirmations"] = []
        wf["current_state"] = STATE_AWAITING_BLOCKER
        wf["turns_in_state"] = 0
        history = list(wf.get("state_history") or [])
        history.append(STATE_AWAITING_BLOCKER)
        wf["state_history"] = history[-25:]
        save_workflow_state(database, student_id, cid, wf)

        ctype = wf.get("checkin_type") or "daily"
        q_text = (
            "Did you encounter any technical challenges, delays, or blockers this week?"
            if ctype == "weekly"
            else "Are you facing any technical difficulties, delays, or blockers right now?"
        )
        prefix = (
            f"Confirmed and updated **{task_title}** to **Completed**."
            if confirmed
            else f"Cancelled updating **{task_title}**."
        )
        followup_text = f"{prefix}\n\n{q_text}"
        now_iso = utc_now().isoformat()
        usage_payload = dict(token_usage) if isinstance(token_usage, dict) else {**empty_usage(), "is_deterministic": True}
        is_det = bool(usage_payload.get("calls", 0) == 0)
        usage_payload.setdefault("is_deterministic", is_det)
        msg_doc = {
            "message_id": followup_message_id or f"msg_{uuid.uuid4().hex[:12]}",
            "conversation_id": str(cid),
            "student_id": str(student_id),
            "project_id": wf.get("project_id"),
            "turn_id": turn_id or f"conf_{uuid.uuid4().hex[:10]}",
            "role": "mentor",
            "content": followup_text,
            "scope_status": "in_scope",
            "tools_invoked": [],
            "structured_results": [],
            "pending_confirmations": [],
            "timeline_proposals": [],
            "token_usage": usage_payload,
            "model_used": model_used or ("deterministic_mentor" if is_det else get_groq_model_name()),
            "created_at": now_iso,
        }
        database[getattr(Config, "MONGODB_COLLECTION_AI_MESSAGES", "ai_messages")].insert_one(msg_doc)
        conv_col.update_one(
            {"conversation_id": str(cid), "student_id": str(student_id)},
            {"$inc": {"message_count": 1}, "$set": {"last_message_preview": followup_text[:140], "updated_at": now_iso}},
        )
        return wf, serialize_doc(msg_doc) or msg_doc

    def confirm_action(
        self,
        *,
        student_id: str,
        confirmation_id: str,
        idempotency_key: Optional[str] = None,
    ) -> dict[str, Any]:
        database = self.db
        user_doc = get_authenticated_user(database, student_id)
        col_name = getattr(Config, "MONGODB_COLLECTION_MENTOR_CONFIRMATIONS", "mentor_action_confirmations")
        pre_conf = database[col_name].find_one({"confirmation_id": str(confirmation_id)}) or {}
        conf_turn_id = f"conf_{uuid.uuid4().hex[:10]}"
        followup_msg_id = f"msg_{uuid.uuid4().hex[:12]}"

        with track_agent_tokens(
            database,
            agent="conversational_mentor",
            operation="confirm_action",
            user_id=student_id,
            project_id=pre_conf.get("project_id"),
            metadata={
                "turn_id": conf_turn_id,
                "conversation_id": pre_conf.get("conversation_id"),
                "assistant_message_id": followup_msg_id,
                "confirmation_id": confirmation_id,
                "is_deterministic": True,
                "execution_status": "deterministic_confirmation",
            },
            auto_flush=False,
        ) as conf_tracker:
            res = confirm_pending_action(
                db=database,
                student_id=str(student_id),
                user_doc=user_doc,
                confirmation_id=confirmation_id,
                idempotency_key=idempotency_key,
            )
            has_llm = conf_tracker.usage.get("calls", 0) > 0
            conf_tracker.metadata["is_deterministic"] = not has_llm
            conf_tracker.metadata["execution_status"] = (
                "confirmed_with_llm" if has_llm else "deterministic_confirmation"
            )
            if not res.get("already_executed"):
                conf_tracker.flush(force=True)

        conf_usage = {
            **dict(conf_tracker.usage),
            "is_deterministic": conf_tracker.usage.get("calls", 0) == 0,
        }
        conf_model = conf_tracker.last_model or ("deterministic_mentor" if conf_usage["is_deterministic"] else get_groq_model_name())
        res["token_usage"] = conf_usage
        res["model_used"] = conf_model

        if not res.get("already_executed"):
            wf, followup_msg = self._advance_checkin_after_confirmation(
                database=database,
                student_id=str(student_id),
                confirmation=res.get("confirmation"),
                confirmed=True,
                turn_id=conf_turn_id,
                followup_message_id=followup_msg_id,
                token_usage=conf_usage,
                model_used=conf_model,
            )
            if wf:
                res["checkin_state"] = wf
            if followup_msg:
                res["followup_message"] = followup_msg
        return res

    def cancel_action(self, *, student_id: str, confirmation_id: str) -> dict[str, Any]:
        database = self.db
        get_authenticated_user(database, student_id)
        conf = cancel_pending_action(
            db=database,
            student_id=str(student_id),
            confirmation_id=confirmation_id,
        )
        wf, followup_msg = self._advance_checkin_after_confirmation(
            database=database,
            student_id=str(student_id),
            confirmation=conf,
            confirmed=False,
        )
        return {"confirmation": conf, **({"checkin_state": wf} if wf else {}), **({"followup_message": followup_msg} if followup_msg else {})}

    def list_pending_confirmations(self, student_id: str, project_id: Optional[str] = None) -> list[dict[str, Any]]:
        database = self.db
        col_name = getattr(Config, "MONGODB_COLLECTION_MENTOR_CONFIRMATIONS", "mentor_action_confirmations")
        query: dict[str, Any] = {"student_id": str(student_id), "status": "pending"}
        if project_id:
            query["project_id"] = str(project_id)
        return serialize_docs(list(database[col_name].find(query).sort("created_at", -1).limit(20)))

    # ============================================================
    # DAILY & WEEKLY CHECK-INS
    # ============================================================

    def list_checkins(
        self,
        student_id: str,
        project_id: str,
        checkin_type: Optional[str] = None,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        database, _u, project_doc, _m, _mm = self._resolve_user_and_project(student_id, project_id)
        pid = _canonical_project_str(project_doc)
        col_name = getattr(Config, "MONGODB_COLLECTION_STUDENT_CHECKINS", "student_checkins")
        query: dict[str, Any] = {"student_id": str(student_id), "project_id": pid}
        if checkin_type:
            query["checkin_type"] = checkin_type
        return serialize_docs(list(database[col_name].find(query).sort("created_at", -1).limit(limit)))

    def submit_daily_checkin(
        self,
        *,
        student_id: str,
        project_id: str,
        payload: dict[str, Any],
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        database, user_doc, project_doc, _m, _mm = self._resolve_user_and_project(student_id, project_id)
        pid = _canonical_project_str(project_doc)
        local_date, _tz = resolve_student_local_date(user_doc)
        today_str = (reference_date or local_date).isoformat()
        col_name = getattr(Config, "MONGODB_COLLECTION_STUDENT_CHECKINS", "student_checkins")

        existing = database[col_name].find_one(
            {
                "student_id": str(student_id),
                "project_id": pid,
                "checkin_type": "daily",
                "period_key": today_str,
            }
        )
        if existing:
            raise ValidationError(
                f"A daily check-in for {today_str} has already been submitted for this project."
            )

        completed_today = _clean_list(payload.get("completed_today"))
        in_progress = _clean_list(payload.get("in_progress"))
        technical_difficulties = str(payload.get("technical_difficulties") or "").strip()
        unresolved_blockers = _clean_list(payload.get("unresolved_blockers"))
        planned_tomorrow = _clean_list(payload.get("planned_tomorrow"))
        assistance_required = str(payload.get("assistance_required") or "").strip()

        if not any([completed_today, in_progress, technical_difficulties, unresolved_blockers, planned_tomorrow, assistance_required]):
            raise ValidationError("Please provide at least one daily check-in update.")

        turn_id = f"turn_{uuid.uuid4().hex[:12]}"
        execution_id = f"chk_exec_{uuid.uuid4().hex[:10]}"
        progress_snap = ProgressTrackingAgent(database).evaluate_project_progress(project_doc, user_doc=user_doc)

        mentor_feedback = ""
        recommended_actions: list[str] = []
        model_used = get_groq_model_name()
        usage_out = {}

        with track_agent_tokens(
            database,
            agent="conversational_mentor",
            operation="daily_checkin_feedback",
            user_id=student_id,
            project_id=pid,
            metadata={"turn_id": turn_id, "execution_id": execution_id},
        ) as tracker:
            sys_inst = (
                "You are the AETHERIS Academic Project Mentor. Review the student's daily check-in "
                "and current project progress, then provide concise, personalized, actionable mentoring feedback. "
                "Return strict JSON: {\"feedback\": \"...\", \"recommended_actions\": [\"...\"]}"
            )
            user_prompt = json.dumps(
                {
                    "project_title": project_doc.get("project_title") or project_doc.get("title"),
                    "student_skills": user_doc.get("skills") or [],
                    "overall_completion_pct": progress_snap["overall_completion_pct"],
                    "health": progress_snap["health"]["status"],
                    "daily_checkin": {
                        "completed_today": completed_today,
                        "in_progress": in_progress,
                        "technical_difficulties": technical_difficulties,
                        "unresolved_blockers": unresolved_blockers,
                        "planned_tomorrow": planned_tomorrow,
                        "assistance_required": assistance_required,
                    },
                },
                indent=2,
            )
            if generate_structured_completion_with_usage is not _default_mentor_svc_generate_structured:
                raw, _u, model_used = generate_structured_completion_with_usage(
                    system_instruction=sys_inst,
                    user_content=user_prompt,
                    model_name=model_used,
                )
            else:
                from services.llm_provider_router import call_routed_structured_legacy
                raw, _u, model_used = call_routed_structured_legacy(
                    agent="conversational_mentor",
                    system_instruction=sys_inst,
                    user_content=user_prompt,
                    model_name=model_used,
                    reasoning_effort="low",
                    notify_active_tracker=True,
                )
            parsed = json.loads(raw)
            mentor_feedback = str(parsed.get("feedback") or "Daily check-in recorded. Keep up the steady momentum.").strip()
            recommended_actions = [str(a).strip() for a in (parsed.get("recommended_actions") or []) if str(a).strip()]

        usage_out = dict(tracker.usage)
        now_iso = utc_now().isoformat()
        doc = {
            "checkin_id": f"chk_d_{uuid.uuid4().hex[:10]}",
            "student_id": str(student_id),
            "project_id": pid,
            "checkin_type": "daily",
            "period_key": today_str,
            "completed_today": completed_today,
            "in_progress": in_progress,
            "technical_difficulties": technical_difficulties,
            "unresolved_blockers": unresolved_blockers,
            "planned_tomorrow": planned_tomorrow,
            "assistance_required": assistance_required,
            "mentor_feedback": mentor_feedback,
            "recommended_actions": recommended_actions,
            "turn_id": turn_id,
            "execution_id": execution_id,
            "token_usage": usage_out,
            "model_used": model_used,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        database[col_name].insert_one(doc)
        return {
            "checkin": serialize_doc(doc),
            "token_usage": usage_out,
            "progress": progress_snap,
        }

    def submit_weekly_checkin(
        self,
        *,
        student_id: str,
        project_id: str,
        payload: dict[str, Any],
        reference_date: Optional[date] = None,
    ) -> dict[str, Any]:
        database, user_doc, project_doc, _m, _mm = self._resolve_user_and_project(student_id, project_id)
        pid = _canonical_project_str(project_doc)
        local_date, _tz = resolve_student_local_date(user_doc)
        today = reference_date or local_date
        iso_year, iso_week, _ = today.isocalendar()
        week_num = int(payload.get("week_number") or iso_week)
        period_key = f"{iso_year}-W{week_num:02d}"
        col_name = getattr(Config, "MONGODB_COLLECTION_STUDENT_CHECKINS", "student_checkins")

        existing = database[col_name].find_one(
            {
                "student_id": str(student_id),
                "project_id": pid,
                "checkin_type": "weekly",
                "period_key": period_key,
            }
        )
        if existing:
            raise ValidationError(f"A weekly check-in for {period_key} has already been submitted for this project.")

        accomplishments = _clean_list(payload.get("accomplishments"))
        completed_milestones = _clean_list(payload.get("completed_milestones"))
        pending_activities = _clean_list(payload.get("pending_activities"))
        technical_challenges = _clean_list(payload.get("technical_challenges"))
        next_week_goals = _clean_list(payload.get("next_week_goals"))

        turn_id = f"turn_{uuid.uuid4().hex[:12]}"
        execution_id = f"wkchk_exec_{uuid.uuid4().hex[:10]}"

        pt_svc = ProgressTrackingService(db=database)
        report_doc = pt_svc.generate_progress_report(
            pid,
            student_id,
            report_type="weekly",
            week_number=week_num,
            accomplishments=accomplishments,
            challenges=technical_challenges,
            next_week_goals=next_week_goals,
        )

        model_used = get_groq_model_name()
        with track_agent_tokens(
            database,
            agent="conversational_mentor",
            operation="weekly_checkin_summary",
            user_id=student_id,
            project_id=pid,
            metadata={"turn_id": turn_id, "execution_id": execution_id},
        ) as tracker:
            sys_inst = (
                "You are the AETHERIS Academic Project Mentor. Analyze the student's weekly check-in "
                "and actual MongoDB progress metrics (planned vs actual, delayed tasks, blockers, upcoming deadlines). "
                "Generate concise, constructive mentor recommendations and next steps. "
                "Return strict JSON: {\"summary\": \"...\", \"mentor_recommendations\": [\"...\"], \"recommended_next_steps\": [\"...\"]}"
            )
            user_prompt = json.dumps(
                {
                    "project_title": project_doc.get("project_title") or project_doc.get("title"),
                    "weekly_checkin": {
                        "week_number": week_num,
                        "accomplishments": accomplishments,
                        "completed_milestones": completed_milestones,
                        "pending_activities": pending_activities,
                        "technical_challenges": technical_challenges,
                        "next_week_goals": next_week_goals,
                    },
                    "progress_report": report_doc,
                },
                indent=2,
            )
            if generate_structured_completion_with_usage is not _default_mentor_svc_generate_structured:
                raw, _u, model_used = generate_structured_completion_with_usage(
                    system_instruction=sys_inst,
                    user_content=user_prompt,
                    model_name=model_used,
                )
            else:
                from services.llm_provider_router import call_routed_structured_legacy
                raw, _u, model_used = call_routed_structured_legacy(
                    agent="conversational_mentor",
                    system_instruction=sys_inst,
                    user_content=user_prompt,
                    model_name=model_used,
                    reasoning_effort="low",
                    notify_active_tracker=True,
                )
            parsed = json.loads(raw)
            ai_summary = str(parsed.get("summary") or "").strip()
            ai_recs = _clean_list(parsed.get("mentor_recommendations"))
            ai_steps = _clean_list(parsed.get("recommended_next_steps"))

        usage_out = dict(tracker.usage)

        # Enrich stored progress report with mentor recommendations
        pr_col = getattr(Config, "MONGODB_COLLECTION_PROGRESS_REPORTS", "progress_reports")
        if report_doc and report_doc.get("report_id"):
            database[pr_col].update_one(
                {"report_id": report_doc["report_id"]},
                {
                    "$set": {
                        "mentor_summary": ai_summary,
                        "mentor_recommendations": ai_recs or report_doc.get("mentor_recommendations", []),
                        "recommended_next_steps": ai_steps or report_doc.get("recommended_next_steps", []),
                    }
                },
            )
            report_doc = serialize_doc(database[pr_col].find_one({"report_id": report_doc["report_id"]}))

        now_iso = utc_now().isoformat()
        chk_doc = {
            "checkin_id": f"chk_w_{uuid.uuid4().hex[:10]}",
            "student_id": str(student_id),
            "project_id": pid,
            "checkin_type": "weekly",
            "period_key": period_key,
            "week_number": week_num,
            "accomplishments": accomplishments,
            "completed_milestones": completed_milestones,
            "pending_activities": pending_activities,
            "technical_challenges": technical_challenges,
            "next_week_goals": next_week_goals,
            "mentor_summary": ai_summary,
            "mentor_recommendations": ai_recs,
            "recommended_next_steps": ai_steps,
            "progress_report_id": (report_doc or {}).get("report_id"),
            "turn_id": turn_id,
            "execution_id": execution_id,
            "token_usage": usage_out,
            "model_used": model_used,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        database[col_name].insert_one(chk_doc)
        return {
            "checkin": serialize_doc(chk_doc),
            "weekly_report": report_doc,
            "token_usage": usage_out,
        }

    # ============================================================
    # CONVERSATION & PROJECT SUMMARIES
    # ============================================================

    def generate_summary(
        self,
        *,
        student_id: str,
        project_id: str,
        summary_type: str = "progress",
        conversation_id: Optional[str] = None,
    ) -> dict[str, Any]:
        valid_types = ("daily", "weekly", "progress", "technical_issue", "next_steps")
        s_type = str(summary_type or "progress").strip().lower()
        if s_type not in valid_types:
            raise ValidationError(f"summary_type must be one of: {', '.join(valid_types)}.")

        database, user_doc, project_doc, _m, _mm = self._resolve_user_and_project(student_id, project_id)
        pid = _canonical_project_str(project_doc)

        # Load grounded records
        snapshot = ProgressTrackingAgent(database).evaluate_project_progress(project_doc, user_doc=user_doc)
        msg_col = database[getattr(Config, "MONGODB_COLLECTION_AI_MESSAGES", "ai_messages")]
        msg_query: dict[str, Any] = {"student_id": str(student_id), "project_id": pid}
        if conversation_id:
            msg_query["conversation_id"] = str(conversation_id)
        recent_msgs = list(msg_col.find(msg_query).sort("created_at", -1).limit(20))
        recent_msgs.reverse()

        turn_id = f"turn_{uuid.uuid4().hex[:12]}"
        model_used = get_groq_model_name()

        with track_agent_tokens(
            database,
            agent="conversational_mentor",
            operation=f"summary_{s_type}",
            user_id=student_id,
            project_id=pid,
            metadata={"turn_id": turn_id, "summary_type": s_type, "conversation_id": conversation_id},
        ) as tracker:
            sys_inst = (
                "You are the AETHERIS Academic Mentor Summarizer. Generate a factual, structured summary "
                "strictly from the provided project records, tasks, blockers, and conversation messages. "
                "Do not invent facts. Return strict JSON: "
                '{"title": "...", "summary_text": "...", "highlights": ["..."], "action_items": ["..."]}'
            )
            user_prompt = json.dumps(
                {
                    "summary_type": s_type,
                    "project_title": snapshot["project_title"],
                    "overall_completion_pct": snapshot["overall_completion_pct"],
                    "health": snapshot["health"],
                    "task_stats": snapshot["task_stats"],
                    "blockers": snapshot["blockers"],
                    "overdue_tasks": snapshot["delays"]["overdue_tasks"],
                    "recent_messages": [
                        {"role": m.get("role"), "content": str(m.get("content") or "")[:300]}
                        for m in recent_msgs
                    ],
                },
                indent=2,
            )
            if generate_structured_completion_with_usage is not _default_mentor_svc_generate_structured:
                raw, _u, model_used = generate_structured_completion_with_usage(
                    system_instruction=sys_inst,
                    user_content=user_prompt,
                    model_name=model_used,
                )
            else:
                from services.llm_provider_router import call_routed_structured_legacy
                raw, _u, model_used = call_routed_structured_legacy(
                    agent="conversational_mentor",
                    system_instruction=sys_inst,
                    user_content=user_prompt,
                    model_name=model_used,
                    reasoning_effort="low",
                    notify_active_tracker=True,
                )
            parsed = json.loads(raw)

        summary_id = f"sum_{uuid.uuid4().hex[:12]}"
        now_iso = utc_now().isoformat()
        sum_doc = {
            "summary_id": summary_id,
            "student_id": str(student_id),
            "project_id": pid,
            "conversation_id": conversation_id,
            "summary_type": s_type,
            "title": str(parsed.get("title") or f"{s_type.replace('_', ' ').title()} Summary").strip(),
            "summary_text": str(parsed.get("summary_text") or "").strip(),
            "highlights": _clean_list(parsed.get("highlights")),
            "action_items": _clean_list(parsed.get("action_items")),
            "turn_id": turn_id,
            "token_usage": dict(tracker.usage),
            "model_used": model_used,
            "created_at": now_iso,
        }
        sum_col = database[getattr(Config, "MONGODB_COLLECTION_CONVERSATION_SUMMARIES", "conversation_summaries")]
        sum_col.insert_one(sum_doc)
        return serialize_doc(sum_doc) or sum_doc

    def list_summaries(self, student_id: str, project_id: str, limit: int = 20) -> list[dict[str, Any]]:
        database, _u, project_doc, _m, _mm = self._resolve_user_and_project(student_id, project_id)
        pid = _canonical_project_str(project_doc)
        sum_col = database[getattr(Config, "MONGODB_COLLECTION_CONVERSATION_SUMMARIES", "conversation_summaries")]
        docs = list(sum_col.find({"student_id": str(student_id), "project_id": pid}).sort("created_at", -1).limit(limit))
        return serialize_docs(docs)

    # ============================================================
    # NOTIFICATIONS & SERVERLESS SCHEDULED REMINDERS (VERCEL CRON)
    # ============================================================

    def list_notifications(self, student_id: str, limit: int = 25) -> list[dict[str, Any]]:
        database = self.db
        col = database[getattr(Config, "MONGODB_COLLECTION_NOTIFICATIONS", "notifications")]
        uid = str(student_id)
        docs = list(
            col.find({"$or": [{"user_id": uid}, {"student_id": uid}]})
            .sort("created_at", -1)
            .limit(limit)
        )
        normalized: list[dict[str, Any]] = []
        for d in serialize_docs(docs):
            if "unread" not in d:
                d["unread"] = not bool(d.get("read") or d.get("is_read"))
            normalized.append(d)
        return normalized

    def mark_notification_read(self, student_id: str, notification_id: str) -> bool:
        database = self.db
        col = database[getattr(Config, "MONGODB_COLLECTION_NOTIFICATIONS", "notifications")]
        uid = str(student_id)
        res = col.update_one(
            {
                "notification_id": str(notification_id),
                "$or": [{"user_id": uid}, {"student_id": uid}],
            },
            {"$set": {"unread": False, "read": True, "is_read": True, "read_at": utc_now().isoformat()}},
        )
        return res.matched_count > 0

    def mark_all_notifications_read(self, student_id: str) -> int:
        database = self.db
        col = database[getattr(Config, "MONGODB_COLLECTION_NOTIFICATIONS", "notifications")]
        uid = str(student_id)
        res = col.update_many(
            {
                "$and": [
                    {"$or": [{"user_id": uid}, {"student_id": uid}]},
                    {"$or": [{"unread": True}, {"read": False}, {"is_read": False}]},
                ]
            },
            {"$set": {"unread": False, "read": True, "is_read": True, "read_at": utc_now().isoformat()}},
        )
        return int(res.modified_count)

    def run_scheduled_reminders(
        self,
        *,
        student_id: Optional[str] = None,
        project_id: Optional[str] = None,
        reminder_kind: str = "all",
    ) -> dict[str, Any]:
        """Serverless-compatible reminder sweep (invoked by Vercel Cron or authenticated user)."""
        database = self.db
        execution_id = f"cron_{uuid.uuid4().hex[:12]}"
        today = today_utc()
        today_str = today.isoformat()
        iso_year, iso_week, _ = today.isocalendar()
        week_key = f"{iso_year}-W{iso_week:02d}"

        proj_query: dict[str, Any] = {}
        if student_id:
            proj_query["student_id"] = str(student_id)
        if project_id:
            proj_query["project_id"] = str(project_id)

        projects = list(database["projects"].find(proj_query).limit(100))
        notif_col = database[getattr(Config, "MONGODB_COLLECTION_NOTIFICATIONS", "notifications")]
        chk_col = database[getattr(Config, "MONGODB_COLLECTION_STUDENT_CHECKINS", "student_checkins")]
        created_notifications: list[dict[str, Any]] = []
        now_iso = utc_now().isoformat()

        for proj in projects:
            pid = _canonical_project_str(proj)
            sid = str(proj.get("student_id") or "")
            if not sid:
                continue
            title = proj.get("project_title") or proj.get("title") or "Your Project"
            agent = ProgressTrackingAgent(database)
            snap = agent.evaluate_project_progress(proj)

            # 1. Daily check-in reminder
            if reminder_kind in ("all", "daily"):
                has_daily = chk_col.find_one(
                    {"student_id": sid, "project_id": pid, "checkin_type": "daily", "period_key": today_str}
                )
                if not has_daily:
                    dedupe_key = f"daily_checkin:{sid}:{pid}:{today_str}"
                    if not notif_col.find_one({"dedupe_key": dedupe_key}):
                        doc = {
                            "notification_id": f"notif_{uuid.uuid4().hex[:12]}",
                            "dedupe_key": dedupe_key,
                            "student_id": sid,
                            "project_id": pid,
                            "type": "feedback",
                            "title": f"Daily Check-in Reminder — {title}",
                            "message": "Share what you completed today, any blockers, and your plan for tomorrow with your AI Mentor.",
                            "unread": True,
                            "execution_id": execution_id,
                            "created_at": now_iso,
                        }
                        notif_col.insert_one(doc)
                        created_notifications.append(serialize_doc(doc) or doc)

            # 2. Weekly check-in reminder
            if reminder_kind in ("all", "weekly"):
                has_weekly = chk_col.find_one(
                    {"student_id": sid, "project_id": pid, "checkin_type": "weekly", "period_key": week_key}
                )
                if not has_weekly:
                    dedupe_key = f"weekly_checkin:{sid}:{pid}:{week_key}"
                    if not notif_col.find_one({"dedupe_key": dedupe_key}):
                        doc = {
                            "notification_id": f"notif_{uuid.uuid4().hex[:12]}",
                            "dedupe_key": dedupe_key,
                            "student_id": sid,
                            "project_id": pid,
                            "type": "milestone",
                            "title": f"Weekly Review Due ({week_key}) — {title}",
                            "message": f"Current progress: {snap['overall_completion_pct']}%. Complete your weekly check-in to generate a structured summary.",
                            "unread": True,
                            "execution_id": execution_id,
                            "created_at": now_iso,
                        }
                        notif_col.insert_one(doc)
                        created_notifications.append(serialize_doc(doc) or doc)

            # 3. Overdue / upcoming deadline alert notification
            overdue_cnt = len(snap["delays"]["overdue_tasks"])
            if overdue_cnt > 0:
                dedupe_key = f"overdue_tasks:{sid}:{pid}:{today_str}"
                if not notif_col.find_one({"dedupe_key": dedupe_key}):
                    doc = {
                        "notification_id": f"notif_{uuid.uuid4().hex[:12]}",
                        "dedupe_key": dedupe_key,
                        "student_id": sid,
                        "project_id": pid,
                        "type": "risk",
                        "title": f"{overdue_cnt} Overdue Task(s) — {title}",
                        "message": "You have overdue tasks affecting your schedule health. Open Progress Tracker or ask your Mentor for timeline adjustments.",
                        "unread": True,
                        "execution_id": execution_id,
                        "created_at": now_iso,
                    }
                    notif_col.insert_one(doc)
                    created_notifications.append(serialize_doc(doc) or doc)

        return {
            "execution_id": execution_id,
            "projects_checked": len(projects),
            "notifications_created": len(created_notifications),
            "notifications": created_notifications,
        }


def _clean_list(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    if isinstance(raw, str):
        return [line.strip("- •\t ") for line in raw.replace(",", "\n").splitlines() if line.strip("- •\t ")]
    return []
