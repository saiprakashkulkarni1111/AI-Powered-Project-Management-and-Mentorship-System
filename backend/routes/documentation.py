"""
Flask Blueprint for the AETHERIS Documentation Generation Agent.

Endpoints (Phase 2):
- GET  /api/v1/documentation/health
- GET  /api/v1/documentation/projects/<project_id>/context
- POST /api/v1/documentation/generate
- GET  /api/v1/documentation/projects/<project_id>
- GET  /api/v1/documentation/<doc_id>
- GET  /api/v1/documentation/token-usage

All endpoints require an authenticated session and enforce strict student ownership.
Uses the dedicated Documentation Gemini configuration and isolated `documentation_token_usage`
and `documentation_reports` MongoDB collections.
"""

from functools import wraps
import io
import logging
from flask import Blueprint, jsonify, request, send_file, session
from pydantic import ValidationError

from schemas.documentation_schema import (
    DocumentationGenerateRequest,
    DocumentationUpdateRequest,
    SectionRegenerateRequest,
)
from services.documentation_gemini_service import (
    DocumentationGeminiAuthError,
    DocumentationGeminiConfigError,
    DocumentationGeminiError,
    DocumentationGeminiRateLimitError,
    DocumentationGeminiTimeoutError,
    DocumentationGeminiUnavailableError,
    get_documentation_gemini_api_key,
    get_documentation_gemini_model,
)
from services.documentation_service import DocumentationService
from services.mongodb_service import get_mongo_db

logger = logging.getLogger("Aetheris.DocumentationRoute")

documentation_bp = Blueprint(
    "documentation",
    __name__,
    url_prefix="/api/v1/documentation",
)


def _auth_uid() -> str | None:
    uid = session.get("user_id")
    return str(uid) if uid else None


def _handle_documentation_errors(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except PermissionError as perm_err:
            return jsonify({"success": False, "error": str(perm_err), "code": "FORBIDDEN"}), 403
        except FileNotFoundError as nf_err:
            return jsonify({"success": False, "error": str(nf_err), "code": "NOT_FOUND"}), 404
        except ValidationError as val_err:
            return jsonify({
                "success": False,
                "error": "Invalid documentation request payload.",
                "code": "VALIDATION_ERROR",
                "details": val_err.errors(),
            }), 400
        except ValueError as val_err:
            return jsonify({"success": False, "error": str(val_err), "code": "INVALID_INPUT"}), 400
        except DocumentationGeminiConfigError as cfg_err:
            logger.error("Documentation Gemini configuration error: %s", cfg_err)
            return jsonify({
                "success": False,
                "error": str(cfg_err),
                "code": "DOCUMENTATION_GEMINI_NOT_CONFIGURED",
            }), 503
        except DocumentationGeminiAuthError as auth_err:
            logger.error("Documentation Gemini auth error: %s", auth_err)
            return jsonify({
                "success": False,
                "error": str(auth_err),
                "code": "DOCUMENTATION_GEMINI_AUTH_ERROR",
            }), 401
        except DocumentationGeminiRateLimitError as rate_err:
            logger.warning("Documentation Gemini rate limit: %s", rate_err)
            return jsonify({
                "success": False,
                "error": str(rate_err),
                "code": "DOCUMENTATION_GEMINI_RATE_LIMIT",
            }), 429
        except DocumentationGeminiTimeoutError as t_err:
            logger.error("Documentation Gemini timeout: %s", t_err)
            return jsonify({
                "success": False,
                "error": str(t_err),
                "code": "DOCUMENTATION_GEMINI_TIMEOUT",
            }), 504
        except DocumentationGeminiUnavailableError as unavail_err:
            logger.error("Documentation Gemini unavailable: %s", unavail_err)
            return jsonify({
                "success": False,
                "error": str(unavail_err),
                "code": "DOCUMENTATION_GEMINI_UNAVAILABLE",
            }), 503
        except DocumentationGeminiError as gem_err:
            logger.error("Documentation Gemini error: %s", gem_err)
            return jsonify({
                "success": False,
                "error": str(gem_err),
                "code": "DOCUMENTATION_GEMINI_ERROR",
            }), gem_err.status_code
        except ConnectionError as db_err:
            return jsonify({"success": False, "error": str(db_err), "code": "DATABASE_UNAVAILABLE"}), 503
        except Exception as exc:
            logger.error("Unexpected documentation endpoint error: %s", exc, exc_info=True)
            return jsonify({"success": False, "error": f"Documentation operation failed: {exc}"}), 500

    return wrapper


@documentation_bp.route("/health", methods=["GET"])
def documentation_health():
    """Health check for dedicated Documentation Gemini config and MongoDB connectivity."""
    gemini_configured = False
    config_error = None
    try:
        get_documentation_gemini_api_key()
        gemini_configured = True
    except DocumentationGeminiConfigError as err:
        config_error = str(err)

    db_available = get_mongo_db() is not None
    status_code = 200 if db_available else 503
    return jsonify({
        "success": db_available,
        "agent": "Documentation Generation Agent",
        "capabilities": ["synopsis", "methodology", "progress"],
        "provider": "google_gemini",
        "model": get_documentation_gemini_model(),
        "gemini_configured": gemini_configured,
        "config_error": config_error,
        "mongodb_available": db_available,
    }), status_code


@documentation_bp.route("/projects/<project_id>/context", methods=["GET"])
@_handle_documentation_errors
def get_project_documentation_context(project_id: str):
    """Returns grounded MongoDB project context & verified progress metrics for form hydration."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    ctx_summary = DocumentationService().get_project_context_summary(project_id=project_id, student_id=uid)
    return jsonify({"success": True, "data": ctx_summary}), 200


@documentation_bp.route("/generate", methods=["POST"])
@_handle_documentation_errors
def generate_documentation_endpoint():
    """
    Runs the unified Documentation Generation Agent for one of three capabilities:
    - synopsis
    - methodology
    - progress
    """
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    project_id = body.get("project_id")
    capability = body.get("capability") or body.get("report_type") or body.get("type")
    if not project_id or not capability:
        return jsonify({
            "success": False,
            "error": "project_id and capability ('synopsis', 'methodology', or 'progress') are required.",
            "code": "INVALID_INPUT",
        }), 400

    # Support either nested `inputs` object or top-level override fields
    reserved_keys = {"project_id", "capability", "report_type", "type", "inputs"}
    top_level_inputs = {k: v for k, v in body.items() if k not in reserved_keys}
    nested_inputs = body.get("inputs") if isinstance(body.get("inputs"), dict) else {}
    merged_inputs = {**top_level_inputs, **nested_inputs, "project_id": str(project_id)}

    req_model = DocumentationGenerateRequest(
        project_id=str(project_id),
        capability=str(capability).strip().lower(),
        inputs=merged_inputs,
    )

    doc = DocumentationService().generate_document(
        project_id=req_model.project_id,
        student_id=uid,
        capability=req_model.capability.value,
        user_inputs=req_model.inputs,
    )
    return jsonify({"success": True, "data": doc}), 201


@documentation_bp.route("/projects/<project_id>", methods=["GET"])
@_handle_documentation_errors
def list_project_documentation(project_id: str):
    """Lists generated documentation versions for a project owned by the student."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    capability = request.args.get("capability")
    items = DocumentationService().list_project_documents(
        project_id=project_id,
        student_id=uid,
        capability=capability,
    )
    return jsonify({"success": True, "count": len(items), "data": items}), 200


@documentation_bp.route("/projects/<project_id>/latest", methods=["GET"])
@_handle_documentation_errors
def get_latest_project_documentation(project_id: str):
    """Returns the latest version per capability (or for a specific ?capability=)."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    capability = request.args.get("capability")
    latest = DocumentationService().get_latest_project_documents(
        project_id=project_id,
        student_id=uid,
        capability=capability,
    )
    return jsonify({"success": True, "data": latest}), 200


@documentation_bp.route("/<doc_id>", methods=["GET"])
@_handle_documentation_errors
def get_documentation_by_id(doc_id: str):
    """Retrieves a single documentation record by doc_id with ownership enforcement."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    doc = DocumentationService().get_document(doc_id=doc_id, student_id=uid)
    return jsonify({"success": True, "data": doc}), 200


@documentation_bp.route("/<doc_id>", methods=["PATCH"])
@_handle_documentation_errors
def update_documentation_by_id(doc_id: str):
    """
    Saves user-edited sections/title as a new version in `documentation_reports`
    while preserving all previous versions, and updates Document Library / GridFS.
    """
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    req_model = DocumentationUpdateRequest(**body)
    updated_doc = DocumentationService().update_document(
        doc_id=doc_id,
        student_id=uid,
        sections=req_model.sections,
        title=req_model.title,
        status=req_model.status,
    )
    return jsonify({"success": True, "data": updated_doc}), 200


@documentation_bp.route("/<doc_id>/regenerate-section", methods=["POST"])
@_handle_documentation_errors
def regenerate_documentation_section(doc_id: str):
    """
    Regenerates a single section using the dedicated Documentation Gemini client,
    preserving all other sections, storing a new version, and recording token usage.
    """
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    req_model = SectionRegenerateRequest(**body)
    new_doc = DocumentationService().regenerate_section(
        doc_id=doc_id,
        student_id=uid,
        section_key=req_model.section_key,
        instruction=req_model.instruction or "",
    )
    return jsonify({"success": True, "data": new_doc}), 201


@documentation_bp.route("/<doc_id>/pdf", methods=["GET"])
@_handle_documentation_errors
def download_documentation_pdf(doc_id: str):
    """Downloads a formatted ReportLab PDF for a persisted documentation record."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    pdf_bytes, filename = DocumentationService().export_pdf(doc_id=doc_id, student_id=uid)
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )


@documentation_bp.route("/token-usage", methods=["GET"])
@_handle_documentation_errors
def get_documentation_token_usage():
    """Returns Gemini token usage records and summary from `documentation_token_usage`."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    project_id = request.args.get("project_id")
    capability = request.args.get("capability")
    usage = DocumentationService().get_token_usage(
        student_id=uid,
        project_id=project_id,
        capability=capability,
    )
    return jsonify({"success": True, "data": usage}), 200
