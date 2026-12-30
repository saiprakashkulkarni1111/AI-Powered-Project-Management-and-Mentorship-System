"""
Flask Blueprint for Mentor Connect (Human-to-Human Faculty–Student Communication).

Endpoints (all authenticated, MongoDB-backed, live assignment-verified):
- GET    /api/v1/mentor-connect/conversations
- POST   /api/v1/mentor-connect/conversations
- GET    /api/v1/mentor-connect/conversations/<conversation_id>/messages
- POST   /api/v1/mentor-connect/conversations/<conversation_id>/messages
- POST   /api/v1/mentor-connect/conversations/<conversation_id>/read
- POST   /api/v1/mentor-connect/conversations/<conversation_id>/attachments
- GET    /api/v1/mentor-connect/conversations/<conversation_id>/project-items
- GET    /api/v1/mentor-connect/documents/<document_id>
- GET    /api/v1/mentor-connect/documents/<document_id>/download
- GET    /api/v1/mentor-connect/documents/<document_id>/preview
- POST   /api/v1/mentor-connect/documents/<document_id>/review
- GET    /api/v1/mentor-connect/documents/<document_id>/reviews
- GET    /api/v1/mentor-connect/reminders
- POST   /api/v1/mentor-connect/conversations/<conversation_id>/reminders
- POST   /api/v1/mentor-connect/reminders/<reminder_id>/acknowledge
- GET    /api/v1/mentor-connect/notifications
- PATCH  /api/v1/mentor-connect/notifications/<notification_id>/read
"""

from __future__ import annotations

import io
import logging
from functools import wraps
from urllib.parse import quote

from flask import Blueprint, Response, jsonify, request, send_file, session

from services.mentor_connect_service import (
    SAFE_INLINE_PREVIEW_EXTS,
    MentorConnectService,
)
from services.milestone_service import (
    AuthError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from services.mongodb_service import MONGO_CONNECTIVITY_ERRORS

logger = logging.getLogger("Aetheris.MentorConnectRoute")

mentor_connect_bp = Blueprint("mentor_connect", __name__)


def _auth_uid() -> str | None:
    uid = session.get("user_id")
    return str(uid) if uid else None


def _session_email() -> str | None:
    em = session.get("email") or session.get("user_email")
    return str(em) if em else None


def _handle_mc_errors(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except AuthError as e:
            return jsonify({"success": False, "error": e.message}), 401
        except (ForbiddenError, PermissionError) as e:
            msg = getattr(e, "message", str(e))
            return jsonify({"success": False, "error": msg}), 403
        except NotFoundError as e:
            return jsonify({"success": False, "error": e.message}), 404
        except ValidationError as e:
            return jsonify({"success": False, "error": e.message}), 400
        except MONGO_CONNECTIVITY_ERRORS as e:
            return jsonify({"success": False, "error": str(e)}), 503
        except ConnectionError as e:
            return jsonify({"success": False, "error": str(e)}), 503
        except Exception as exc:
            logger.error("Mentor Connect error: %s", exc, exc_info=True)
            return jsonify({"success": False, "error": "Mentor Connect service encountered an error."}), 500

    return wrapper


def _require_session() -> tuple[str | None, str | None] | Response:
    uid = _auth_uid()
    em = _session_email()
    if not uid and not em:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    return uid, em


@mentor_connect_bp.route("/api/v1/mentor-connect/conversations", methods=["GET"])
@_handle_mc_errors
def list_mc_conversations():
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    search = (request.args.get("search") or "").strip() or None
    data = MentorConnectService().list_conversations(uid, search=search, session_email=em)
    return jsonify({"success": True, "data": data}), 200


@mentor_connect_bp.route("/api/v1/mentor-connect/conversations", methods=["POST"])
@_handle_mc_errors
def create_or_get_mc_conversation():
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    body = request.get_json(silent=True) or {}
    project_id = str(body.get("project_id") or "").strip()
    if not project_id:
        return jsonify({"success": False, "error": "project_id is required."}), 400
    data = MentorConnectService().get_or_create_conversation(
        uid,
        project_id=project_id,
        student_id=body.get("student_id"),
        faculty_id=body.get("faculty_id"),
        session_email=em,
    )
    return jsonify({"success": True, "data": data}), 200


@mentor_connect_bp.route("/api/v1/mentor-connect/conversations/<conversation_id>/messages", methods=["GET"])
@_handle_mc_errors
def get_mc_messages(conversation_id: str):
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    after_seq_raw = request.args.get("after_seq")
    before_seq_raw = request.args.get("before_seq")
    limit_raw = request.args.get("limit") or "50"
    try:
        after_seq = int(after_seq_raw) if after_seq_raw not in (None, "") else None
        before_seq = int(before_seq_raw) if before_seq_raw not in (None, "") else None
        limit = int(limit_raw)
    except ValueError:
        return jsonify({"success": False, "error": "Pagination parameters must be integers."}), 400

    data = MentorConnectService().get_messages(
        uid,
        conversation_id,
        after_seq=after_seq,
        before_seq=before_seq,
        limit=limit,
        session_email=em,
    )
    return jsonify({"success": True, "data": data}), 200


@mentor_connect_bp.route("/api/v1/mentor-connect/conversations/<conversation_id>/messages", methods=["POST"])
@_handle_mc_errors
def send_mc_message(conversation_id: str):
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    body = request.get_json(silent=True) or {}
    msg, deduped = MentorConnectService().send_message(
        uid,
        conversation_id,
        body=str(body.get("body") or body.get("message") or ""),
        client_message_id=body.get("client_message_id"),
        session_email=em,
    )
    return (
        jsonify({"success": True, "data": {"message": msg, "deduplicated": deduped}}),
        200 if deduped else 201,
    )


@mentor_connect_bp.route("/api/v1/mentor-connect/conversations/<conversation_id>/read", methods=["POST"])
@_handle_mc_errors
def mark_mc_read(conversation_id: str):
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    body = request.get_json(silent=True) or {}
    up_to_raw = body.get("up_to_seq")
    up_to_seq = int(up_to_raw) if up_to_raw not in (None, "") else None
    data = MentorConnectService().mark_conversation_read(
        uid, conversation_id, up_to_seq=up_to_seq, session_email=em
    )
    return jsonify({"success": True, "data": data}), 200


@mentor_connect_bp.route("/api/v1/mentor-connect/conversations/<conversation_id>/attachments", methods=["POST"])
@_handle_mc_errors
def upload_mc_attachments(conversation_id: str):
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess

    uploaded = request.files.getlist("files") or request.files.getlist("file")
    if not uploaded:
        return jsonify({"success": False, "error": "No files were uploaded."}), 400

    file_tuples: list[tuple[str, str | None, bytes]] = []
    for f in uploaded:
        if not f or not f.filename:
            continue
        file_tuples.append((f.filename, f.mimetype, f.read()))

    body_text = request.form.get("body") or request.form.get("message") or ""
    client_message_id = request.form.get("client_message_id") or None
    revises_document_id = request.form.get("revises_document_id") or None

    data = MentorConnectService().upload_attachments_and_send(
        uid,
        conversation_id,
        files=file_tuples,
        body=body_text,
        client_message_id=client_message_id,
        revises_document_id=revises_document_id,
        session_email=em,
    )
    return jsonify({"success": True, "data": data}), 201


@mentor_connect_bp.route("/api/v1/mentor-connect/conversations/<conversation_id>/project-items", methods=["GET"])
@_handle_mc_errors
def get_mc_project_items(conversation_id: str):
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    data = MentorConnectService().list_project_milestones_and_tasks(
        uid, conversation_id, session_email=em
    )
    return jsonify({"success": True, "data": data}), 200


@mentor_connect_bp.route("/api/v1/mentor-connect/documents/<document_id>", methods=["GET"])
@_handle_mc_errors
def get_mc_document_meta(document_id: str):
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    data = MentorConnectService().get_document_metadata(uid, document_id, session_email=em)
    return jsonify({"success": True, "data": data}), 200


def _serve_mc_file(document_id: str, *, inline: bool):
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    doc, raw_bytes = MentorConnectService().get_document_stream(uid, document_id, session_email=em)
    ext = str(doc.get("extension") or "").lower()
    use_inline = inline and ext in SAFE_INLINE_PREVIEW_EXTS
    mime_type = str(doc.get("mime_type") or "application/octet-stream")
    safe_dl_name = str(doc.get("safe_filename") or "attachment")
    display_name = str(doc.get("original_filename") or safe_dl_name)

    resp = send_file(
        io.BytesIO(raw_bytes),
        mimetype=mime_type.split(";")[0].strip(),
        as_attachment=not use_inline,
        download_name=safe_dl_name,
    )
    disposition = "inline" if use_inline else "attachment"
    resp.headers["Content-Disposition"] = (
        f'{disposition}; filename="{safe_dl_name}"; filename*=UTF-8\'\'{quote(display_name)}'
    )
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Cache-Control"] = "private, no-store"
    if use_inline and ext == ".pdf":
        # Chrome's built-in PDF viewer is blocked when CSP includes `sandbox`.
        # Keep strict framing/origin/type protections without blocking PDF rendering.
        resp.headers["X-Frame-Options"] = "SAMEORIGIN"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'none'; object-src 'self'; frame-ancestors 'self'"
        )
    else:
        resp.headers["Content-Security-Policy"] = (
            "sandbox; default-src 'none'; img-src 'self' data: blob:; style-src 'none'; script-src 'none'"
        )
    return resp


@mentor_connect_bp.route("/api/v1/mentor-connect/documents/<document_id>/download", methods=["GET"])
@_handle_mc_errors
def download_mc_document(document_id: str):
    return _serve_mc_file(document_id, inline=False)


@mentor_connect_bp.route("/api/v1/mentor-connect/documents/<document_id>/preview", methods=["GET"])
@_handle_mc_errors
def preview_mc_document(document_id: str):
    return _serve_mc_file(document_id, inline=True)


@mentor_connect_bp.route("/api/v1/mentor-connect/documents/<document_id>/review", methods=["POST"])
@_handle_mc_errors
def review_mc_document(document_id: str):
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    body = request.get_json(silent=True) or {}
    data = MentorConnectService().submit_document_review(
        uid,
        document_id,
        status=str(body.get("status") or ""),
        comments=str(body.get("comments") or ""),
        session_email=em,
    )
    return jsonify({"success": True, "data": data}), 200


@mentor_connect_bp.route("/api/v1/mentor-connect/documents/<document_id>/reviews", methods=["GET"])
@_handle_mc_errors
def get_mc_document_reviews(document_id: str):
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    items = MentorConnectService().get_document_review_history(uid, document_id, session_email=em)
    return jsonify({"success": True, "data": {"reviews": items}}), 200


@mentor_connect_bp.route("/api/v1/mentor-connect/reminders", methods=["GET"])
@_handle_mc_errors
def list_mc_reminders():
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    conv_id = (request.args.get("conversation_id") or "").strip() or None
    items = MentorConnectService().list_reminders(uid, conversation_id=conv_id, session_email=em)
    return jsonify({"success": True, "data": {"reminders": items}}), 200


@mentor_connect_bp.route("/api/v1/mentor-connect/conversations/<conversation_id>/reminders", methods=["POST"])
@_handle_mc_errors
def create_mc_reminder(conversation_id: str):
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    body = request.get_json(silent=True) or {}
    rem, deduped = MentorConnectService().create_reminder(
        uid,
        conversation_id,
        title=str(body.get("title") or ""),
        description=str(body.get("description") or ""),
        reminder_type=str(body.get("reminder_type") or "general"),
        due_date=body.get("due_date"),
        milestone_id=body.get("milestone_id"),
        task_id=body.get("task_id"),
        dedup_key=body.get("dedup_key"),
        session_email=em,
    )
    return (
        jsonify({"success": True, "data": {"reminder": rem, "deduplicated": deduped}}),
        200 if deduped else 201,
    )


@mentor_connect_bp.route("/api/v1/mentor-connect/reminders/<reminder_id>/acknowledge", methods=["POST"])
@_handle_mc_errors
def acknowledge_mc_reminder(reminder_id: str):
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    rem = MentorConnectService().acknowledge_reminder(uid, reminder_id, session_email=em)
    return jsonify({"success": True, "data": {"reminder": rem}}), 200


@mentor_connect_bp.route("/api/v1/mentor-connect/notifications", methods=["GET"])
@_handle_mc_errors
def list_mc_notifications():
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    unread_only = str(request.args.get("unread_only") or "").lower() in ("true", "1", "yes")
    data = MentorConnectService().list_notifications(uid, unread_only=unread_only, session_email=em)
    return jsonify({"success": True, "data": data}), 200


@mentor_connect_bp.route("/api/v1/mentor-connect/notifications/<notification_id>/read", methods=["PATCH"])
@_handle_mc_errors
def read_mc_notification(notification_id: str):
    sess = _require_session()
    if not isinstance(sess, tuple):
        return sess, 401
    uid, em = sess
    data = MentorConnectService().mark_notification_read(uid, notification_id, session_email=em)
    return jsonify({"success": True, "data": data}), 200
