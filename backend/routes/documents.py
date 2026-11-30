"""
Document Routes for MongoDB Atlas.
Provides endpoints for student technical deliverables, automatic feasibility report artifacts,
and mentor annotation threads.
"""

import logging
from flask import Blueprint, request, jsonify, session
try:
    from repositories.document_repository import DocumentRepository
    from repositories.feasibility_repository import FeasibilityRepository
except ImportError:
    from backend.repositories.document_repository import DocumentRepository
    from backend.repositories.feasibility_repository import FeasibilityRepository

logger = logging.getLogger("Aetheris.DocumentsRoute")

documents_bp = Blueprint("documents", __name__, url_prefix="/api/documents")

@documents_bp.route("", methods=["GET"])
def get_documents():
    """Retrieve all deliverables for a project or student, including auto-surfaced feasibility reports."""
    project_id = request.args.get("project_id")
    student_id = request.args.get("student_id") or session.get("user_id")

    docs = []
    if project_id:
        docs = DocumentRepository.get_documents_by_project(project_id)
        
        # Automatically surface latest feasibility report if present
        try:
            feas_repo = FeasibilityRepository()
            latest_report = feas_repo.find_latest_by_project(project_id)
            if latest_report:
                report_id = latest_report.get("report_id", "latest")
                version = latest_report.get("report_version", 1)
                feas_doc = {
                    "id": f"feas_doc_{report_id}",
                    "project_id": project_id,
                    "student_id": latest_report.get("student_id", student_id or ""),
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
            logger.warning(f"Could not auto-surface feasibility report deliverable: {e}")

    elif student_id:
        docs = DocumentRepository.get_documents_by_student(student_id)

    return jsonify({
        "status": 200,
        "success": True,
        "data": docs,
        "count": len(docs)
    })

@documents_bp.route("", methods=["POST"])
def upload_document():
    """Upload or register a technical deliverable."""
    body = request.get_json() or {}
    name = body.get("name")
    if not name:
        return jsonify({"status": 400, "success": False, "error": "Document name is required"}), 400

    student_id = body.get("student_id") or session.get("user_id") or "student"
    body["student_id"] = student_id
    
    try:
        created = DocumentRepository.create_document(body)
        return jsonify({
            "status": 201,
            "success": True,
            "data": created
        }), 201
    except Exception as e:
        logger.error(f"Error creating document: {e}")
        return jsonify({"status": 500, "success": False, "error": str(e)}), 500

@documents_bp.route("/<doc_id>", methods=["DELETE"])
def delete_document(doc_id):
    """Delete a document by ID."""
    success = DocumentRepository.delete_document(doc_id)
    if success:
        return jsonify({"status": 200, "success": True, "message": f"Document {doc_id} deleted."})
    return jsonify({"status": 404, "success": False, "error": "Document not found"}), 404

@documents_bp.route("/<doc_id>/annotations", methods=["POST"])
def add_annotation(doc_id):
    """Add mentor/student annotation to a document."""
    body = request.get_json() or {}
    if not body.get("comment"):
        return jsonify({"status": 400, "success": False, "error": "Comment is required"}), 400

    success = DocumentRepository.add_annotation(doc_id, body)
    if success:
        return jsonify({"status": 200, "success": True, "message": "Annotation pinned."})
    return jsonify({"status": 404, "success": False, "error": "Document not found"}), 404

@documents_bp.route("/<doc_id>/annotations/<ann_id>/resolve", methods=["PATCH"])
def resolve_annotation(doc_id, ann_id):
    """Mark an annotation as resolved."""
    success = DocumentRepository.resolve_annotation(doc_id, ann_id)
    if success:
        return jsonify({"status": 200, "success": True, "message": "Annotation resolved."})
    return jsonify({"status": 404, "success": False, "error": "Document or annotation not found"}), 404
