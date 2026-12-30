"""
Flask Blueprint for Conversational Mentor Agent, Check-ins, Confirmations,
Summaries, Notifications, and Serverless Scheduled Reminders.
"""

from __future__ import annotations

import logging
from functools import wraps

from flask import Blueprint, jsonify, request, session

from config import Config
from repositories.user_repository import UserRepository
from services.groq_service import (
    AudioValidationError,
    GroqAuthError,
    GroqPayloadTooLargeError,
    GroqRateLimitError,
    GroqServiceError,
    GroqTimeoutError,
    GroqToolCallingUnsupportedError,
    GroqUnavailableError,
    get_groq_whisper_max_audio_bytes,
    transcribe_audio_with_groq,
)
from services.mentor_service import MentorService
from services.milestone_service import AuthError, ForbiddenError, NotFoundError, ServiceError, ValidationError

logger = logging.getLogger("Aetheris.MentorRoute")

mentor_bp = Blueprint("mentor", __name__)


def _auth_uid() -> str | None:
    uid = session.get("user_id")
    return str(uid) if uid else None


def _handle_mentor_errors(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except AuthError as e:
            return jsonify({"success": False, "error": e.message}), 401
        except (ForbiddenError, PermissionError) as e:
            msg = e.message if isinstance(e, ServiceError) else str(e)
            return jsonify({"success": False, "error": msg}), 403
        except NotFoundError as e:
            return jsonify({"success": False, "error": e.message}), 404
        except ValidationError as e:
            return jsonify({"success": False, "error": e.message}), 400
        except GroqToolCallingUnsupportedError as e:
            return jsonify({"success": False, "error": e.message, "code": "TOOL_CALLING_UNSUPPORTED"}), 422
        except AudioValidationError as e:
            return jsonify({"success": False, "error": e.message, "code": "INVALID_AUDIO"}), e.status_code
        except GroqTimeoutError as e:
            return jsonify({"success": False, "error": e.message}), 504
        except GroqRateLimitError as e:
            return jsonify({"success": False, "error": e.message}), 429
        except GroqPayloadTooLargeError as e:
            return jsonify({"success": False, "error": e.message, "code": "PAYLOAD_TOO_LARGE"}), 413
        except GroqUnavailableError as e:
            return jsonify({"success": False, "error": e.message}), 503
        except GroqAuthError as e:
            return jsonify({"success": False, "error": e.message}), 401
        except GroqServiceError as e:
            return jsonify({"success": False, "error": e.message}), e.status_code
        except ConnectionError as e:
            return jsonify({"success": False, "error": str(e)}), 503
        except Exception as exc:
            logger.error("Mentor route error: %s", exc, exc_info=True)
            return jsonify({"success": False, "error": "Mentor service encountered an internal error."}), 500

    return wrapper


@mentor_bp.route("/api/v1/mentor/conversations", methods=["GET"])
@mentor_bp.route("/api/mentor/conversations", methods=["GET"])
@_handle_mentor_errors
def list_conversations():
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    project_id = (request.args.get("project_id") or "").strip() or None
    items = MentorService().list_conversations(uid, project_id=project_id)
    return jsonify({"success": True, "conversations": items, "count": len(items)}), 200


@mentor_bp.route("/api/v1/mentor/conversations", methods=["POST"])
@mentor_bp.route("/api/mentor/conversations", methods=["POST"])
@_handle_mentor_errors
def create_conversation():
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    conv = MentorService().create_conversation(
        student_id=uid,
        project_id=body.get("project_id"),
        title=body.get("title") or "New Mentoring Session",
    )
    return jsonify({"success": True, "conversation": conv}), 201


@mentor_bp.route("/api/v1/mentor/conversations/<conversation_id>/messages", methods=["GET"])
@mentor_bp.route("/api/mentor/conversations/<conversation_id>/messages", methods=["GET"])
@_handle_mentor_errors
def get_conversation_messages(conversation_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    data = MentorService().get_conversation_messages(uid, conversation_id)
    return jsonify({"success": True, **data}), 200


@mentor_bp.route("/api/v1/mentor/initiate", methods=["POST"])
@mentor_bp.route("/api/mentor/initiate", methods=["POST"])
@_handle_mentor_errors
def mentor_initiate():
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    res = MentorService().initiate_session(
        student_id=uid,
        project_id=body.get("project_id"),
        conversation_id=body.get("conversation_id"),
        timezone=body.get("timezone"),
    )
    return jsonify({"success": True, "data": res}), 200


@mentor_bp.route("/api/v1/mentor/chat", methods=["POST"])
@mentor_bp.route("/api/mentor/chat", methods=["POST"])
@_handle_mentor_errors
def mentor_chat():
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    message = (body.get("message") or "").strip()
    if not message:
        return jsonify({"success": False, "error": "Message is required."}), 400

    raw_input_mode = str(body.get("input_mode") or "text").strip().lower()
    input_mode = raw_input_mode if raw_input_mode in ("text", "voice") else "text"

    res = MentorService().send_message(
        student_id=uid,
        message=message,
        project_id=body.get("project_id"),
        conversation_id=body.get("conversation_id"),
        checkin_mode=body.get("checkin_mode"),
        timezone=body.get("timezone"),
        input_mode=input_mode,
    )
    return jsonify({"success": True, "data": res}), 200


@mentor_bp.route("/api/v1/mentor/transcribe", methods=["POST"])
@mentor_bp.route("/api/mentor/transcribe", methods=["POST"])
@_handle_mentor_errors
def mentor_transcribe():
    """Transcribe student voice input via Groq Whisper without persisting raw audio or counting LLM tokens."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    user = UserRepository().find_by_id(uid)
    if not user:
        session.clear()
        return jsonify({"success": False, "error": "Authenticated user account was not found."}), 401

    role = str(user.get("role") or "student").strip().lower()
    if role != "student":
        return jsonify({"success": False, "error": "Access denied: Mentor Studio voice transcription is restricted to student accounts."}), 403

    max_audio_bytes = get_groq_whisper_max_audio_bytes()
    content_length = request.content_length
    if content_length is not None and content_length > max_audio_bytes + (512 * 1024):
        limit_mb = round(max_audio_bytes / (1024 * 1024), 1)
        return (
            jsonify({
                "success": False,
                "error": f"Audio recording exceeds the maximum allowed size of {limit_mb} MB.",
                "code": "PAYLOAD_TOO_LARGE",
            }),
            413,
        )

    audio_file = request.files.get("audio") or request.files.get("file")
    if not audio_file:
        return jsonify({"success": False, "error": "Audio file is required.", "code": "INVALID_AUDIO"}), 400

    # Read bounded bytes in memory so spoofed Content-Length headers cannot exhaust RAM
    audio_bytes = b""
    try:
        audio_bytes = audio_file.stream.read(max_audio_bytes + 1)
        if not audio_bytes:
            return jsonify({"success": False, "error": "Audio recording is empty.", "code": "INVALID_AUDIO"}), 400
        if len(audio_bytes) > max_audio_bytes:
            limit_mb = round(max_audio_bytes / (1024 * 1024), 1)
            return (
                jsonify({
                    "success": False,
                    "error": f"Audio recording exceeds the maximum allowed size of {limit_mb} MB.",
                    "code": "PAYLOAD_TOO_LARGE",
                }),
                413,
            )

        language = (request.form.get("language") or "").strip() or None
        result = transcribe_audio_with_groq(
            audio_bytes=audio_bytes,
            filename=audio_file.filename,
            content_type=audio_file.mimetype,
            language=language,
        )
        return jsonify({"success": True, "data": result}), 200
    finally:
        # Release temporary audio bytes and close upload stream immediately (never persisted)
        audio_bytes = b""
        try:
            audio_file.close()
        except Exception:
            pass


@mentor_bp.route("/api/v1/mentor/confirmations", methods=["GET"])
@mentor_bp.route("/api/mentor/confirmations", methods=["GET"])
@_handle_mentor_errors
def list_confirmations():
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    project_id = (request.args.get("project_id") or "").strip() or None
    items = MentorService().list_pending_confirmations(uid, project_id=project_id)
    return jsonify({"success": True, "confirmations": items}), 200


@mentor_bp.route("/api/v1/mentor/confirmations/<confirmation_id>/confirm", methods=["POST"])
@mentor_bp.route("/api/mentor/confirmations/<confirmation_id>/confirm", methods=["POST"])
@_handle_mentor_errors
def confirm_action(confirmation_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    res = MentorService().confirm_action(
        student_id=uid,
        confirmation_id=confirmation_id,
        idempotency_key=body.get("idempotency_key"),
    )
    return jsonify({"success": True, **res}), 200


@mentor_bp.route("/api/v1/mentor/confirmations/<confirmation_id>/cancel", methods=["POST"])
@mentor_bp.route("/api/mentor/confirmations/<confirmation_id>/cancel", methods=["POST"])
@_handle_mentor_errors
def cancel_action(confirmation_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    conf = MentorService().cancel_action(student_id=uid, confirmation_id=confirmation_id)
    return jsonify({"success": True, "confirmation": conf}), 200


@mentor_bp.route("/api/v1/mentor/checkins/daily", methods=["GET"])
@mentor_bp.route("/api/mentor/checkins/daily", methods=["GET"])
@_handle_mentor_errors
def get_daily_checkins():
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    project_id = (request.args.get("project_id") or "").strip()
    if not project_id:
        return jsonify({"success": False, "error": "project_id is required."}), 400
    items = MentorService().list_checkins(uid, project_id, checkin_type="daily")
    return jsonify({"success": True, "checkins": items, "count": len(items)}), 200


@mentor_bp.route("/api/v1/mentor/checkins/daily", methods=["POST"])
@mentor_bp.route("/api/mentor/checkins/daily", methods=["POST"])
@_handle_mentor_errors
def post_daily_checkin():
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    project_id = (body.get("project_id") or "").strip()
    if not project_id:
        return jsonify({"success": False, "error": "project_id is required."}), 400
    res = MentorService().submit_daily_checkin(student_id=uid, project_id=project_id, payload=body)
    return jsonify({"success": True, **res}), 201


@mentor_bp.route("/api/v1/mentor/checkins/weekly", methods=["GET"])
@mentor_bp.route("/api/mentor/checkins/weekly", methods=["GET"])
@_handle_mentor_errors
def get_weekly_checkins():
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    project_id = (request.args.get("project_id") or "").strip()
    if not project_id:
        return jsonify({"success": False, "error": "project_id is required."}), 400
    items = MentorService().list_checkins(uid, project_id, checkin_type="weekly")
    return jsonify({"success": True, "checkins": items, "count": len(items)}), 200


@mentor_bp.route("/api/v1/mentor/checkins/weekly", methods=["POST"])
@mentor_bp.route("/api/mentor/checkins/weekly", methods=["POST"])
@_handle_mentor_errors
def post_weekly_checkin():
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    project_id = (body.get("project_id") or "").strip()
    if not project_id:
        return jsonify({"success": False, "error": "project_id is required."}), 400
    res = MentorService().submit_weekly_checkin(student_id=uid, project_id=project_id, payload=body)
    return jsonify({"success": True, **res}), 201


@mentor_bp.route("/api/v1/mentor/summaries", methods=["GET"])
@mentor_bp.route("/api/mentor/summaries", methods=["GET"])
@_handle_mentor_errors
def list_summaries():
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    project_id = (request.args.get("project_id") or "").strip()
    if not project_id:
        return jsonify({"success": False, "error": "project_id is required."}), 400
    items = MentorService().list_summaries(uid, project_id)
    return jsonify({"success": True, "summaries": items, "count": len(items)}), 200


@mentor_bp.route("/api/v1/mentor/summaries", methods=["POST"])
@mentor_bp.route("/api/mentor/summaries", methods=["POST"])
@_handle_mentor_errors
def create_summary():
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    project_id = (body.get("project_id") or "").strip()
    if not project_id:
        return jsonify({"success": False, "error": "project_id is required."}), 400
    summary = MentorService().generate_summary(
        student_id=uid,
        project_id=project_id,
        summary_type=body.get("summary_type") or "progress",
        conversation_id=body.get("conversation_id"),
    )
    return jsonify({"success": True, "summary": summary}), 201


@mentor_bp.route("/api/v1/mentor/notifications", methods=["GET"])
@mentor_bp.route("/api/mentor/notifications", methods=["GET"])
@_handle_mentor_errors
def get_notifications():
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    items = MentorService().list_notifications(uid)
    return jsonify({"success": True, "notifications": items, "count": len(items)}), 200


@mentor_bp.route("/api/v1/mentor/notifications/<notification_id>/read", methods=["PATCH"])
@mentor_bp.route("/api/mentor/notifications/<notification_id>/read", methods=["PATCH"])
@_handle_mentor_errors
def read_notification(notification_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    ok = MentorService().mark_notification_read(uid, notification_id)
    if not ok:
        return jsonify({"success": False, "error": "Notification not found."}), 404
    return jsonify({"success": True}), 200


@mentor_bp.route("/api/v1/mentor/notifications/read-all", methods=["PATCH"])
@mentor_bp.route("/api/mentor/notifications/read-all", methods=["PATCH"])
@_handle_mentor_errors
def read_all_notifications():
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    modified = MentorService().mark_all_notifications_read(uid)
    return jsonify({"success": True, "modified_count": modified}), 200


@mentor_bp.route("/api/v1/cron/reminders", methods=["GET", "POST"])
@_handle_mentor_errors
def cron_reminders_endpoint():
    """Vercel Cron-compatible reminder dispatcher.

    Authorizes either via `Authorization: Bearer <CRON_SECRET>` (for deployment cron)
    or an authenticated student session (scoped strictly to that student).
    """
    cron_secret = (getattr(Config, "CRON_SECRET", "") or "").strip()
    auth_header = (request.headers.get("Authorization") or "").strip()
    uid = _auth_uid()

    is_cron_authorized = bool(cron_secret and auth_header == f"Bearer {cron_secret}")
    if not is_cron_authorized and not uid:
        return jsonify({"success": False, "error": "Authentication or valid CRON_SECRET required."}), 401

    body = request.get_json(silent=True) or {}
    reminder_kind = (request.args.get("kind") or body.get("kind") or "all").strip().lower()
    project_id = (request.args.get("project_id") or body.get("project_id") or "").strip() or None

    result = MentorService().run_scheduled_reminders(
        student_id=None if is_cron_authorized else uid,
        project_id=project_id,
        reminder_kind=reminder_kind,
    )
    return jsonify({"success": True, **result}), 200
