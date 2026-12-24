"""
Flask Blueprint for Faculty Automated Mentor Summaries.

Endpoints:
- GET  /api/v1/faculty/mentor-summaries
- GET  /api/v1/faculty/mentor-summaries/<student_id>
- GET  /api/v1/faculty/mentor-summaries/team/<team_id>
- POST /api/v1/faculty/mentor-summaries/generate
"""

from __future__ import annotations

from functools import wraps
import logging

from flask import Blueprint, jsonify, request, session

from services.faculty_mentor_service import FacultyMentorService
from services.groq_service import (
    GroqAuthError,
    GroqPayloadTooLargeError,
    GroqRateLimitError,
    GroqServiceError,
    GroqTimeoutError,
    GroqUnavailableError,
)
from services.milestone_service import AuthError, ForbiddenError, NotFoundError, ServiceError, ValidationError
from services.mongodb_service import MONGO_CONNECTIVITY_ERRORS

logger = logging.getLogger("Aetheris.FacultyMentorRoute")

faculty_mentor_bp = Blueprint("faculty_mentor", __name__)


def _auth_uid() -> str | None:
    uid = session.get("user_id")
    return str(uid) if uid else None


def _session_email() -> str | None:
    em = session.get("email") or session.get("user_email")
    return str(em) if em else None


def _handle_faculty_errors(fn):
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
        except GroqRateLimitError as e:
            return jsonify({"success": False, "error": e.message, "code": "AI_RATE_LIMIT"}), 429
        except GroqTimeoutError as e:
            return jsonify({"success": False, "error": e.message, "code": "AI_TIMEOUT"}), 504
        except GroqAuthError as e:
            return jsonify({"success": False, "error": e.message, "code": "AI_AUTH_ERROR"}), 401
        except GroqPayloadTooLargeError as e:
            return jsonify({"success": False, "error": e.message, "code": "AI_PAYLOAD_TOO_LARGE"}), 413
        except GroqUnavailableError as e:
            return jsonify({"success": False, "error": e.message, "code": "AI_UNAVAILABLE"}), 503
        except GroqServiceError as e:
            return jsonify({"success": False, "error": e.message, "code": "AI_SERVICE_ERROR"}), e.status_code
        except MONGO_CONNECTIVITY_ERRORS as e:
            return jsonify({"success": False, "error": str(e)}), 503
        except ConnectionError as e:
            return jsonify({"success": False, "error": str(e)}), 503
        except Exception as exc:
            logger.error("Faculty mentor summary error: %s", exc, exc_info=True)
            return jsonify({"success": False, "error": "Faculty mentor summary service failed."}), 500

    return wrapper


@faculty_mentor_bp.route("/api/v1/faculty/mentor-summaries", methods=["GET"])
@_handle_faculty_errors
def get_faculty_mentor_summaries():
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    priority = (request.args.get("priority") or "").strip().lower() or None
    if priority and priority not in ("high", "medium", "low"):
        return jsonify({"success": False, "error": "priority filter must be high, medium, or low."}), 400

    search = (request.args.get("search") or "").strip() or None
    consultation_only = str(request.args.get("needs_consultation") or "").lower() in ("true", "1", "yes")
    on_track_only = str(request.args.get("on_track") or "").lower() in ("true", "1", "yes")

    data = FacultyMentorService().get_faculty_overview(
        uid,
        session_email=_session_email(),
        priority_filter=priority,
        search=search,
        consultation_only=consultation_only,
        on_track_only=on_track_only,
    )
    return jsonify({"success": True, "data": data}), 200


@faculty_mentor_bp.route("/api/v1/faculty/mentor-summaries/team/<team_id>", methods=["GET"])
@_handle_faculty_errors
def get_faculty_team_summary_detail(team_id: str):
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    data = FacultyMentorService().get_team_detail(
        uid, team_id, session_email=_session_email()
    )
    return jsonify({"success": True, "data": data}), 200


@faculty_mentor_bp.route("/api/v1/faculty/mentor-summaries/<student_id>", methods=["GET"])
@_handle_faculty_errors
def get_faculty_student_summary_detail(student_id: str):
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    data = FacultyMentorService().get_student_detail(
        uid, student_id, session_email=_session_email()
    )
    return jsonify({"success": True, "data": data}), 200


@faculty_mentor_bp.route("/api/v1/faculty/mentor-summaries/generate", methods=["POST"])
@_handle_faculty_errors
def generate_faculty_mentor_summaries():
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    project_id = (body.get("project_id") or "").strip() or None
    team_id = (body.get("team_id") or "").strip() or None
    student_id = (body.get("student_id") or "").strip() or None
    force = bool(body.get("force", False))
    attention_only = bool(body.get("attention_only", False))

    result = FacultyMentorService().generate_summaries(
        uid,
        session_email=_session_email(),
        project_id=project_id,
        team_id=team_id,
        student_id=student_id,
        force=force,
        attention_only=attention_only,
    )
    return jsonify({"success": True, "data": result}), 200


@faculty_mentor_bp.route("/api/v1/faculty/mentors", methods=["GET"])
@_handle_faculty_errors
def list_faculty_mentors():
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    svc = FacultyMentorService()
    svc._require_faculty_user(uid, session_email=_session_email())
    mentors = svc.list_faculty_mentors(uid, session_email=_session_email())
    return jsonify({"success": True, "data": mentors}), 200


@faculty_mentor_bp.route("/api/v1/projects/advisors", methods=["GET"])
@_handle_faculty_errors
def list_project_advisors():
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    mentors = FacultyMentorService().list_faculty_mentors(uid, session_email=_session_email())
    return jsonify({"success": True, "data": mentors}), 200


@faculty_mentor_bp.route("/api/v1/projects/<project_id>/advisor", methods=["PUT"])
@_handle_faculty_errors
def assign_project_advisor(project_id: str):
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    mentor_id = body.get("mentor_id") if "mentor_id" in body else body.get("faculty_id")
    res = FacultyMentorService().assign_project_advisor(
        uid, project_id, mentor_id, session_email=_session_email()
    )
    return jsonify({"success": True, "data": res}), 200


@faculty_mentor_bp.route("/api/v1/faculty/my-assignments", methods=["GET"])
@_handle_faculty_errors
def get_own_faculty_assignments():
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    data = FacultyMentorService().get_own_faculty_assignments(uid, session_email=_session_email())
    return jsonify({"success": True, "data": data}), 200


@faculty_mentor_bp.route("/api/v1/admin/faculty-members", methods=["GET"])
@_handle_faculty_errors
def list_admin_faculty_members():
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    data = FacultyMentorService().list_admin_faculty_members(uid, session_email=_session_email())
    return jsonify({"success": True, "data": data}), 200


@faculty_mentor_bp.route("/api/v1/admin/students", methods=["GET"])
@_handle_faculty_errors
def list_admin_students():
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    data = FacultyMentorService().list_admin_students(uid, session_email=_session_email())
    return jsonify({"success": True, "data": data}), 200


@faculty_mentor_bp.route("/api/v1/admin/teams-projects", methods=["GET"])
@_handle_faculty_errors
def list_admin_teams_and_projects():
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    data = FacultyMentorService().list_admin_teams_and_projects(uid, session_email=_session_email())
    return jsonify({"success": True, "data": data}), 200


@faculty_mentor_bp.route("/api/v1/admin/faculty-assignments", methods=["GET"])
@faculty_mentor_bp.route("/api/v1/faculty/assignments", methods=["GET"])
@_handle_faculty_errors
def get_faculty_assignments_directory():
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    data = FacultyMentorService().get_assignment_directory(uid, session_email=_session_email())
    return jsonify({"success": True, "data": data}), 200


@faculty_mentor_bp.route("/api/v1/admin/faculty-assignments/<faculty_id>", methods=["GET"])
@_handle_faculty_errors
def get_specific_faculty_assignment(faculty_id: str):
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    data = FacultyMentorService().get_faculty_assignment(
        uid, faculty_id, session_email=_session_email()
    )
    return jsonify({"success": True, "data": data}), 200


@faculty_mentor_bp.route("/api/v1/admin/faculty-assignments", methods=["POST"])
@faculty_mentor_bp.route("/api/v1/faculty/assignments", methods=["POST"])
@_handle_faculty_errors
def create_faculty_assignment():
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    faculty_id = body.get("faculty_id") or body.get("mentor_id") or ""
    project_ids = list(body.get("project_ids") or [])
    if body.get("project_id"):
        project_ids.append(body["project_id"])
    mode = str(body.get("mode") or "merge").strip().lower()
    if mode not in ("merge", "replace"):
        mode = "merge"

    if mode == "merge" and not project_ids:
        return jsonify({"success": False, "error": "Provide at least one project_id."}), 400

    data = FacultyMentorService().save_faculty_assignment(
        uid,
        faculty_id=faculty_id,
        project_ids=project_ids,
        mode=mode,
        session_email=_session_email(),
    )
    return jsonify({"success": True, "data": data}), 200


@faculty_mentor_bp.route("/api/v1/admin/faculty-assignments/<faculty_id>", methods=["PUT"])
@_handle_faculty_errors
def update_faculty_assignment(faculty_id: str):
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    project_ids = list(body.get("project_ids") or [])
    if body.get("project_id"):
        project_ids.append(body["project_id"])
    data = FacultyMentorService().save_faculty_assignment(
        uid,
        faculty_id=faculty_id,
        project_ids=project_ids,
        mode="replace",
        session_email=_session_email(),
    )
    return jsonify({"success": True, "data": data}), 200


@faculty_mentor_bp.route("/api/v1/admin/faculty-assignments/<faculty_id>", methods=["DELETE"])
@faculty_mentor_bp.route("/api/v1/admin/faculty-assignments", methods=["DELETE"])
@faculty_mentor_bp.route("/api/v1/faculty/assignments", methods=["DELETE"])
@_handle_faculty_errors
def remove_faculty_assignment(faculty_id: str | None = None):
    uid = _auth_uid()
    if not uid and not _session_email():
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    target_fid = faculty_id or body.get("faculty_id") or body.get("mentor_id") or ""
    project_ids = list(body.get("project_ids") or [])
    if body.get("project_id"):
        project_ids.append(body["project_id"])

    data = FacultyMentorService().delete_faculty_assignment(
        uid,
        faculty_id=target_fid,
        project_ids=project_ids or None,
        session_email=_session_email(),
    )
    return jsonify({"success": True, "data": data}), 200
