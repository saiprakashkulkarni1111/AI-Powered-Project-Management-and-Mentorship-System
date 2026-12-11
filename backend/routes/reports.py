"""
Flask Blueprint for Academic Reports (Synopsis, Methodology, Progress),
ReportLab PDF Downloads, and Conversational Project Mentor Q&A.
"""

import io
import json
import logging
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, session, send_file

from config import Config
from repositories.report_repository import ReportRepository
from repositories.project_repository import ProjectRepository
from repositories.feasibility_repository import FeasibilityRepository
from repositories.scope_repository import ScopeRepository
from services.report_generator_service import ReportGeneratorService
from services.pdf_service import build_report_pdf_by_type_and_id
from services.groq_service import (
    generate_structured_completion,
    get_groq_model_name,
    GroqTimeoutError,
    GroqRateLimitError,
    GroqUnavailableError,
    GroqServiceError,
)
from services.mongodb_service import get_mongo_db, serialize_mongo_doc
from services.token_usage_service import track_agent_tokens

logger = logging.getLogger("Aetheris.ReportsRoute")

reports_bp = Blueprint("reports", __name__)


def _auth_uid():
    uid = session.get("user_id")
    return str(uid) if uid else None


@reports_bp.route("/api/v1/reports/generate", methods=["POST"])
@reports_bp.route("/api/reports/generate", methods=["POST"])
def generate_project_report_endpoint():
    """Generates and stores Synopsis, Methodology, or Progress Report in MongoDB Atlas."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    project_id = body.get("project_id")
    report_type = body.get("report_type") or body.get("type")

    if not project_id or not report_type:
        return jsonify({"success": False, "error": "project_id and report_type are required."}), 400

    try:
        svc = ReportGeneratorService()
        doc = svc.generate_report(project_id=str(project_id), student_id=uid, report_type=str(report_type))
        return jsonify({"success": True, "data": doc}), 201
    except PermissionError as perm_err:
        return jsonify({"success": False, "error": str(perm_err)}), 403
    except ValueError as val_err:
        return jsonify({"success": False, "error": str(val_err)}), 400
    except GroqTimeoutError as t_err:
        return jsonify({"success": False, "error": str(t_err)}), 504
    except GroqRateLimitError as r_err:
        return jsonify({"success": False, "error": str(r_err)}), 429
    except GroqUnavailableError as u_err:
        return jsonify({"success": False, "error": str(u_err)}), 503
    except GroqServiceError as g_err:
        return jsonify({"success": False, "error": str(g_err)}), g_err.status_code
    except ConnectionError as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Report generation error: {exc}", exc_info=True)
        return jsonify({"success": False, "error": f"Failed to generate report: {exc}"}), 500


@reports_bp.route("/api/v1/projects/<project_id>/reports", methods=["GET"])
@reports_bp.route("/api/projects/<project_id>/reports", methods=["GET"])
def list_project_generated_reports(project_id: str):
    """Retrieves all generated Synopsis, Methodology, and Progress reports for a project."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    try:
        items = ReportRepository().get_reports_by_project(project_id, student_id=uid)
        return jsonify({"success": True, "count": len(items), "data": items}), 200
    except ConnectionError as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503


@reports_bp.route("/api/v1/reports/<report_id>", methods=["GET"])
@reports_bp.route("/api/reports/<report_id>", methods=["GET"])
def get_single_generated_report(report_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    doc = ReportRepository().get_report_by_id(report_id)
    if not doc:
        return jsonify({"success": False, "error": "Report not found."}), 404
    if str(doc.get("student_id")) != uid:
        return jsonify({"success": False, "error": "Unauthorized."}), 403
    return jsonify({"success": True, "data": doc}), 200


@reports_bp.route("/api/v1/reports/pdf/<report_type>/<report_id>", methods=["GET"])
@reports_bp.route("/api/reports/pdf/<report_type>/<report_id>", methods=["GET"])
def download_any_report_pdf(report_type: str, report_id: str):
    """Generates and streams a ReportLab PDF from saved MongoDB report data without calling Gemini."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    try:
        pdf_bytes, filename = build_report_pdf_by_type_and_id(report_type, report_id, uid)
        return send_file(
            io.BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )
    except PermissionError:
        return jsonify({"success": False, "error": "Unauthorized: access denied."}), 403
    except FileNotFoundError:
        return jsonify({"success": False, "error": "Report not found."}), 404
    except ConnectionError as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"PDF download failure ({report_type}/{report_id}): {exc}", exc_info=True)
        return jsonify({"success": False, "error": "Failed to generate PDF."}), 500


@reports_bp.route("/api/v1/feasibility/reports/<report_id>/pdf", methods=["GET"])
@reports_bp.route("/api/feasibility/reports/<report_id>/pdf", methods=["GET"])
def download_feasibility_pdf(report_id: str):
    return download_any_report_pdf("feasibility", report_id)


@reports_bp.route("/api/v1/scope/reports/<report_id>/pdf", methods=["GET"])
@reports_bp.route("/api/scope/reports/<report_id>/pdf", methods=["GET"])
def download_scope_pdf(report_id: str):
    return download_any_report_pdf("scope", report_id)


@reports_bp.route("/api/v1/mentor/ask", methods=["POST"])
@reports_bp.route("/api/mentor/ask", methods=["POST"])
def ask_project_mentor():
    """
    Real Gemini-backed Conversational Project Mentor endpoint grounded in
    saved Feasibility & Scope reports, persisted to MongoDB Atlas 'chat_messages'.
    """
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    project_id = body.get("project_id")
    message = (body.get("message") or "").strip()
    if not message:
        return jsonify({"success": False, "error": "Message is required."}), 400

    db = get_mongo_db()
    if db is None:
        return jsonify({"success": False, "error": "MongoDB Atlas unavailable."}), 503

    proj = ProjectRepository(db=db).get_project_by_id(project_id, student_id=uid) if project_id else None
    feas = FeasibilityRepository(db=db).get_latest_by_project(project_id) if project_id else None
    scope = ScopeRepository(db=db).get_latest_by_project(project_id, student_id=uid) if project_id else None

    context_obj = {
        "project_title": (proj or {}).get("project_title", "Student Project"),
        "problem_statement": (proj or {}).get("problem_statement", ""),
        "feasibility_verdict": (feas or {}).get("verdict"),
        "feasibility_score": (feas or {}).get("feasibility_score"),
        "concerns": ((feas or {}).get("feasibility_report") or {}).get("concerns", []),
        "scope_overview": ((scope or {}).get("generated_scope") or {}).get("project_overview"),
    }

    sys_inst = (
        "You are an Academic Capstone Mentor in AETHERIS. Answer the student's question concisely and helpfully "
        "grounded strictly in their saved project, feasibility, and scope context. Return strict JSON: "
        '{"answer": "your clear guidance"}'
    )
    with track_agent_tokens(
        db,
        agent="mentor_chat",
        operation="mentor_ask",
        user_id=uid,
        project_id=str(project_id) if project_id else None,
    ) as token_tracker:
        raw = generate_structured_completion(
            system_instruction=sys_inst,
            user_content=f"Context:\n{json.dumps(context_obj, indent=2)}\n\nStudent Question: {message}",
            model_name=get_groq_model_name(),
        )
    answer = json.loads(raw).get("answer", "Please review your feasibility and scope recommendations.")
    now_iso = datetime.now(timezone.utc).isoformat()

    if project_id:
        col = db[Config.MONGODB_COLLECTION_CHAT_MESSAGES]
        col.insert_many([
            {
                "session_id": f"mentor_{project_id}",
                "agent_id": "aetheris_mentor",
                "project_id": str(project_id),
                "student_id": uid,
                "role": "student",
                "content": message,
                "created_at": now_iso,
            },
            {
                "session_id": f"mentor_{project_id}",
                "agent_id": "aetheris_mentor",
                "project_id": str(project_id),
                "student_id": uid,
                "role": "mentor",
                "content": answer,
                "created_at": now_iso,
            },
        ])

    return jsonify({
        "success": True,
        "data": {
            "message": answer,
            "token_usage": token_tracker.usage if token_tracker.usage.get("calls") else None,
        },
    }), 200


@reports_bp.route("/api/v1/projects/<project_id>/mentor/history", methods=["GET"])
def get_mentor_history(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    db = get_mongo_db()
    if db is None:
        return jsonify({"success": False, "error": "MongoDB Atlas unavailable."}), 503
    docs = list(
        db[Config.MONGODB_COLLECTION_CHAT_MESSAGES]
        .find({"project_id": str(project_id), "student_id": uid, "agent_id": "aetheris_mentor"})
        .sort("created_at", 1)
        .limit(50)
    )
    return jsonify({"success": True, "data": [serialize_mongo_doc(d) for d in docs]}), 200
