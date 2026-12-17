"""
Flask Blueprint for the AETHERIS Documentation Generation Agent.

Endpoints:
- GET  /api/v1/documentation/health
- GET  /api/v1/documentation/projects/<project_id>/context
- POST /api/v1/documentation/generate
- GET  /api/v1/documentation/projects/<project_id>
- GET  /api/v1/documentation/projects/<project_id>/latest
- GET  /api/v1/documentation/<doc_id>
- PATCH /api/v1/documentation/<doc_id>
- POST /api/v1/documentation/<doc_id>/regenerate-section
- POST /api/v1/documentation/<doc_id>/retry-incomplete
- GET  /api/v1/documentation/<doc_id>/pdf
- GET  /api/v1/documentation/token-usage

All endpoints require an authenticated session and enforce strict student ownership.
Uses shared Groq configuration + token budgeting without double-counting.
"""

from functools import wraps
import io
import logging
from flask import Blueprint, jsonify, request, send_file, session
from pydantic import ValidationError
from pymongo.errors import DuplicateKeyError

from repositories.document_repository import DocumentConflictError
from schemas.documentation_schema import (
    DocumentationGenerateRequest,
    DocumentationUpdateRequest,
    SectionRegenerateRequest,
)
from services.documentation_llm_service import (
    DocumentationLLMAuthError,
    DocumentationLLMConfigError,
    DocumentationLLMError,
    DocumentationLLMPayloadError,
    DocumentationLLMRateLimitError,
    DocumentationLLMTimeoutError,
    DocumentationLLMUnavailableError,
    get_documentation_llm_api_key,
    get_documentation_llm_model,
)
from services.documentation_service import DocumentationService
from services.mongodb_service import MONGO_CONNECTIVITY_ERRORS, get_mongo_db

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
        except (DocumentConflictError, DuplicateKeyError):
            return jsonify({
                "success": False,
                "error": "Unable to save document due to a duplicate identifier conflict. Please try again.",
                "code": "DOCUMENT_CONFLICT",
            }), 409
        except ValidationError as val_err:
            return jsonify({
                "success": False,
                "error": "Invalid documentation request payload.",
                "code": "VALIDATION_ERROR",
                "details": val_err.errors(),
            }), 400
        except ValueError as val_err:
            return jsonify({"success": False, "error": str(val_err), "code": "INVALID_INPUT"}), 400
        except DocumentationLLMConfigError as cfg_err:
            logger.error("Documentation Groq configuration error: %s", cfg_err)
            return jsonify({
                "success": False,
                "error": str(cfg_err),
                "code": "DOCUMENTATION_LLM_NOT_CONFIGURED",
            }), 503
        except DocumentationLLMAuthError as auth_err:
            logger.error("Documentation Groq auth error: %s", auth_err)
            return jsonify({
                "success": False,
                "error": str(auth_err),
                "code": "DOCUMENTATION_LLM_AUTH_ERROR",
            }), 401
        except DocumentationLLMPayloadError as pay_err:
            logger.warning("Documentation Groq payload limit: %s", pay_err)
            return jsonify({
                "success": False,
                "error": str(pay_err),
                "code": "DOCUMENTATION_LLM_PAYLOAD_TOO_LARGE",
            }), 413
        except DocumentationLLMRateLimitError as rate_err:
            logger.warning("Documentation Groq rate limit: %s", rate_err)
            return jsonify({
                "success": False,
                "error": str(rate_err),
                "code": "DOCUMENTATION_LLM_RATE_LIMIT",
            }), 429
        except DocumentationLLMTimeoutError as t_err:
            logger.error("Documentation Groq timeout: %s", t_err)
            return jsonify({
                "success": False,
                "error": str(t_err),
                "code": "DOCUMENTATION_LLM_TIMEOUT",
            }), 504
        except DocumentationLLMUnavailableError as unavail_err:
            logger.error("Documentation Groq unavailable: %s", unavail_err)
            return jsonify({
                "success": False,
                "error": str(unavail_err),
                "code": "DOCUMENTATION_LLM_UNAVAILABLE",
            }), 503
        except DocumentationLLMError as llm_err:
            logger.error("Documentation Groq error: %s", llm_err)
            return jsonify({
                "success": False,
                "error": str(llm_err),
                "code": llm_err.code,
            }), llm_err.status_code
        except MONGO_CONNECTIVITY_ERRORS as db_err:
            return jsonify({"success": False, "error": str(db_err), "code": "DATABASE_UNAVAILABLE"}), 503
        except Exception as exc:
            logger.error("Unexpected documentation endpoint error: %s", exc, exc_info=True)
            return jsonify({"success": False, "error": f"Documentation operation failed: {exc}"}), 500

    return wrapper


@documentation_bp.route("/health", methods=["GET"])
def documentation_health():
    """Health check for Documentation Agent Groq config and MongoDB connectivity."""
    groq_configured = False
    config_error = None
    try:
        get_documentation_llm_api_key()
        groq_configured = True
    except DocumentationLLMConfigError as err:
        config_error = str(err)

    db_available = get_mongo_db() is not None
    status_code = 200 if db_available else 503
    return jsonify({
        "success": db_available,
        "agent": "Documentation Generation Agent",
        "capabilities": ["synopsis", "methodology", "progress"],
        "provider": "groq",
        "model": get_documentation_llm_model(),
        "groq_configured": groq_configured,
        "llm_configured": groq_configured,
        "config_error": config_error,
        "mongodb_available": db_available,
    }), status_code


@documentation_bp.route("/projects/<project_id>/context", methods=["GET"])
@_handle_documentation_errors
def get_project_documentation_context(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    ctx_summary = DocumentationService().get_project_context_summary(project_id=project_id, student_id=uid)
    return jsonify({"success": True, "data": ctx_summary}), 200


@documentation_bp.route("/generate", methods=["POST"])
@_handle_documentation_errors
def generate_documentation_endpoint():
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
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    doc = DocumentationService().get_document(doc_id=doc_id, student_id=uid)
    return jsonify({"success": True, "data": doc}), 200


@documentation_bp.route("/<doc_id>", methods=["PATCH"])
@_handle_documentation_errors
def update_documentation_by_id(doc_id: str):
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


@documentation_bp.route("/<doc_id>/retry-incomplete", methods=["POST"])
@_handle_documentation_errors
def retry_incomplete_documentation_sections(doc_id: str):
    """Retries only failed sections of an incomplete documentation record."""
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    new_doc = DocumentationService().retry_incomplete_sections(doc_id=doc_id, student_id=uid)
    return jsonify({"success": True, "data": new_doc}), 200


@documentation_bp.route("/<doc_id>/pdf", methods=["GET"])
@_handle_documentation_errors
def download_documentation_pdf(doc_id: str):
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
