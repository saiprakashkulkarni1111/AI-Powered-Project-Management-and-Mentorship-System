"""
Document Routes for MongoDB Atlas.
Provides endpoints for student technical deliverables, automatic feasibility report artifacts,
and mentor annotation threads with strict authenticated session isolation.
"""

import logging
from flask import Blueprint, request, jsonify, session
try:
    from repositories.document_repository import DocumentRepository
    from repositories.feasibility_repository import FeasibilityRepository
    from repositories.project_repository import ProjectRepository
    from config import sanitize_sensitive_text
except ImportError:
    from backend.repositories.document_repository import DocumentRepository
    from backend.repositories.feasibility_repository import FeasibilityRepository
    from backend.repositories.project_repository import ProjectRepository
    from backend.config import sanitize_sensitive_text

logger = logging.getLogger("Aetheris.DocumentsRoute")

documents_bp = Blueprint("documents", __name__, url_prefix="/api/documents")


def _get_authenticated_user_id():
    uid = session.get("user_id")
    return str(uid) if uid else None


@documents_bp.route("", methods=["GET"])
def get_documents():
    """Retrieve deliverables for the authenticated student/project, auto-surfacing feasibility reports."""
    uid = _get_authenticated_user_id()
    if not uid:
        return jsonify({"status": 401, "success": False, "error": "Authentication required."}), 401

    project_id = request.args.get("project_id")

    docs = []
    if project_id:
        # Verify project ownership if project exists in projects collection
        try:
            proj = ProjectRepository().get_project_by_id(project_id)
            if proj and str(proj.get("student_id")) != uid:
                return jsonify({
                    "status": 403,
                    "success": False,
                    "error": "Unauthorized: You do not have permission to view documents for this project."
                }), 403
        except Exception as e:
            logger.debug("Project ownership check skipped: %s", sanitize_sensitive_text(str(e)))

        docs = DocumentRepository.get_documents_by_project(project_id, student_id=uid)

        # Automatically surface latest feasibility report if present and owned by student
        try:
            feas_repo = FeasibilityRepository()
            latest_report = feas_repo.get_latest_by_project(project_id)
            if latest_report:
                if str(latest_report.get("student_id")) != uid:
                    return jsonify({
                        "status": 403,
                        "success": False,
                        "error": "Unauthorized: You do not have permission to view this project's reports."
                    }), 403

                report_id = latest_report.get("report_id", "latest")
                version = latest_report.get("report_version", 1)
                feas_doc = {
                    "id": f"feas_doc_{report_id}",
                    "project_id": project_id,
                    "student_id": uid,
                    "name": f"AI_Feasibility_Report_v{version}.pdf",
                    "category": "Feasibility report",
                    "size": "420 KB",
                    "version": f"v{version}.0",
                    "author": "Aetheris AI Feasibility Agent",
                    "status": "Approved" if latest_report.get("verdict") == "feasible" else "Pending Review",
                    "summary": f"Feasibility Score: {latest_report.get('feasibility_score')}/10. Verdict: {latest_report.get('verdict')}. Evaluated by Gemini 3.1 Flash-Lite.",
                    "contentPreview": (
                        f"PROJECT FEASIBILITY EVALUATION REPORT\n"
                        f"Project: {latest_report.get('project_title')}\n"
                        f"Verdict: {latest_report.get('verdict', '').upper()}\n"
                        f"Score: {latest_report.get('feasibility_score')}/10\n"
                        f"Model: {latest_report.get('gemini_model_name', 'gemini-3.1-flash-lite')}\n"
                        f"Execution Mode: {latest_report.get('execution_mode', 'live')}\n"
                        f"Date: {latest_report.get('created_at')}\n\n"
                        f"Executive Summary:\n"
                        f"{latest_report.get('feasibility_report', {}).get('refined_problem_statement', 'No statement recorded.')}"
                    ),
                    "annotations": [],
                    "updatedAt": latest_report.get("created_at")
                }

                # Prepend if not already saved explicitly
                if not any(d.get("id") == feas_doc["id"] for d in docs):
                    docs.insert(0, feas_doc)
        except Exception as e:
            logger.warning(f"Could not auto-surface feasibility report deliverable: {sanitize_sensitive_text(str(e))}")
    else:
        docs = DocumentRepository.get_documents_by_student(uid)

    return jsonify({
        "status": 200,
        "success": True,
        "data": docs,
        "count": len(docs)
    })


@documents_bp.route("", methods=["POST"])
def upload_document():
    """Upload or register a technical deliverable for the authenticated student."""
    uid = _get_authenticated_user_id()
    if not uid:
        return jsonify({"status": 401, "success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    name = body.get("name")
    if not name:
        return jsonify({"status": 400, "success": False, "error": "Document name is required"}), 400

    project_id = body.get("project_id")
    if project_id:
        try:
            proj = ProjectRepository().get_project_by_id(project_id)
            if proj and str(proj.get("student_id")) != uid:
                return jsonify({
                    "status": 403,
                    "success": False,
                    "error": "Unauthorized: Cannot attach deliverable to another student's project."
                }), 403
        except Exception as e:
            logger.debug("Project ownership check skipped: %s", sanitize_sensitive_text(str(e)))

    body["student_id"] = uid

    try:
        created = DocumentRepository.create_document(body)
        return jsonify({
            "status": 201,
            "success": True,
            "data": created
        }), 201
    except Exception as e:
        logger.error(f"Error creating document: {sanitize_sensitive_text(str(e))}")
        return jsonify({"status": 500, "success": False, "error": "Failed to save document."}), 500


@documents_bp.route("/<doc_id>", methods=["DELETE"])
def delete_document(doc_id):
    """Delete a document owned by the authenticated student."""
    uid = _get_authenticated_user_id()
    if not uid:
        return jsonify({"status": 401, "success": False, "error": "Authentication required."}), 401

    doc = DocumentRepository.get_document_by_id(doc_id)
    if not doc:
        return jsonify({"status": 404, "success": False, "error": "Document not found"}), 404
    if str(doc.get("student_id")) != uid:
        return jsonify({"status": 403, "success": False, "error": "Unauthorized: Cannot delete another student's document."}), 403

    success = DocumentRepository.delete_document(doc_id)
    if success:
        return jsonify({"status": 200, "success": True, "message": f"Document {doc_id} deleted."})
    return jsonify({"status": 404, "success": False, "error": "Document not found"}), 404


@documents_bp.route("/<doc_id>/annotations", methods=["POST"])
def add_annotation(doc_id):
    """Add annotation to a document owned by the authenticated user."""
    uid = _get_authenticated_user_id()
    if not uid:
        return jsonify({"status": 401, "success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    if not body.get("comment"):
        return jsonify({"status": 400, "success": False, "error": "Comment is required"}), 400

    doc = DocumentRepository.get_document_by_id(doc_id)
    if not doc:
        return jsonify({"status": 404, "success": False, "error": "Document not found"}), 404
    if str(doc.get("student_id")) != uid:
        return jsonify({"status": 403, "success": False, "error": "Unauthorized: Cannot annotate another student's document."}), 403

    success = DocumentRepository.add_annotation(doc_id, body)
    if success:
        return jsonify({"status": 200, "success": True, "message": "Annotation pinned."})
    return jsonify({"status": 404, "success": False, "error": "Document not found"}), 404


@documents_bp.route("/<doc_id>/annotations/<ann_id>/resolve", methods=["PATCH"])
def resolve_annotation(doc_id, ann_id):
    """Mark an annotation as resolved on a document owned by the authenticated user."""
    uid = _get_authenticated_user_id()
    if not uid:
        return jsonify({"status": 401, "success": False, "error": "Authentication required."}), 401

    doc = DocumentRepository.get_document_by_id(doc_id)
    if not doc:
        return jsonify({"status": 404, "success": False, "error": "Document not found"}), 404
    if str(doc.get("student_id")) != uid:
        return jsonify({"status": 403, "success": False, "error": "Unauthorized: Cannot modify another student's document."}), 403

    success = DocumentRepository.resolve_annotation(doc_id, ann_id)
    if success:
        return jsonify({"status": 200, "success": True, "message": "Annotation resolved."})
    return jsonify({"status": 404, "success": False, "error": "Document or annotation not found"}), 404
