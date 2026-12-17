"""
Document Library Routes for MongoDB Atlas & GridFS.
Supports both:
- Manually uploaded documents (multipart file upload -> MongoDB GridFS + metadata)
- Automatically generated reports (Feasibility, Scope, Synopsis, Methodology, Progress)
with strict student ownership enforcement, preview, PDF/binary download, search, and deletion.
"""

import io
import logging
import os
from flask import Blueprint, request, jsonify, session, send_file
from pymongo.errors import DuplicateKeyError
from werkzeug.utils import secure_filename

from config import Config
from repositories.document_repository import DocumentConflictError, DocumentRepository
from repositories.feasibility_repository import FeasibilityRepository
from repositories.scope_repository import ScopeRepository
from repositories.user_repository import UserRepository
from services.mongodb_service import MONGO_CONNECTIVITY_ERRORS, get_mongo_db

logger = logging.getLogger("Aetheris.DocumentsRoute")

documents_bp = Blueprint("documents", __name__, url_prefix="/api/documents")


def _get_auth_uid():
    uid = session.get("user_id")
    return str(uid) if uid else None


def _allowed_file(filename: str) -> bool:
    ext = os.path.splitext(filename or "")[1].lower()
    return ext in Config.ALLOWED_UPLOAD_EXTENSIONS


def _build_auto_generated_docs(project_id: str, student_id: str) -> list:
    """
    Surfaces generated reports from feasibility_reports, scope_reports,
    and generated_reports collections so they always appear in the Document Library.
    """
    auto_docs = []

    # 1. Feasibility reports
    try:
        feas_repo = FeasibilityRepository()
        reports = feas_repo.get_history_by_project(project_id, limit=5)
        for rep_doc in reports:
            if student_id and str(rep_doc.get("student_id")) != str(student_id):
                continue
            report_id = rep_doc.get("report_id", "")
            version = rep_doc.get("report_version", 1)
            feas_inner = rep_doc.get("feasibility_report") or {}
            auto_docs.append({
                "id": f"auto_feas_{report_id}",
                "project_id": project_id,
                "student_id": str(rep_doc.get("student_id") or student_id or ""),
                "name": f"Feasibility_Report_v{version}.pdf",
                "title": f"Feasibility Analysis Report (v{version})",
                "category": "Feasibility Report",
                "document_source": "generated",
                "report_type": "feasibility",
                "source_report_id": report_id,
                "size": "PDF (Dynamic)",
                "mime_type": "application/pdf",
                "version": f"v{version}.0",
                "author": "AETHERIS Feasibility Agent",
                "status": str(rep_doc.get("verdict") or "evaluated").replace("_", " ").title(),
                "summary": f"Score: {rep_doc.get('feasibility_score')}/10 | Verdict: {rep_doc.get('verdict')}",
                "contentPreview": (
                    f"FEASIBILITY ANALYSIS REPORT (v{version})\n"
                    f"Project: {rep_doc.get('project_title')}\n"
                    f"Verdict: {rep_doc.get('verdict')}\n"
                    f"Score: {rep_doc.get('feasibility_score')}/10\n\n"
                    f"Refined Problem Statement:\n{feas_inner.get('refined_problem_statement', '')}\n\n"
                    f"Strengths:\n- " + "\n- ".join(feas_inner.get("strengths") or [])
                ),
                "annotations": [],
                "created_at": rep_doc.get("created_at"),
                "updatedAt": rep_doc.get("created_at"),
            })
    except Exception as exc:
        logger.warning(f"Auto-surface feasibility docs note: {exc}")

    # 2. Scope reports
    try:
        scope_repo = ScopeRepository()
        scope_hist = scope_repo.get_history_by_project(project_id, student_id=student_id)
        for s_doc in scope_hist[:5]:
            s_id = s_doc.get("scope_report_id", "")
            version = s_doc.get("scope_version", 1)
            gen = s_doc.get("generated_scope") or {}
            auto_docs.append({
                "id": f"auto_scope_{s_id}",
                "project_id": project_id,
                "student_id": str(s_doc.get("student_id") or student_id or ""),
                "name": f"Scope_Definition_Report_v{version}.pdf",
                "title": f"Academic Scope Definition Report (v{version})",
                "category": "Scope Definition Report",
                "document_source": "generated",
                "report_type": "scope",
                "source_report_id": s_id,
                "size": "PDF (Dynamic)",
                "mime_type": "application/pdf",
                "version": f"v{version}.0",
                "author": "AETHERIS Scope Agent (Teammate Integrated)",
                "status": gen.get("scope_classification_status") or "Completed",
                "summary": (gen.get("project_overview") or "")[:200],
                "contentPreview": (
                    f"ACADEMIC SCOPE DEFINITION REPORT (v{version})\n"
                    f"Domain Classification: {gen.get('domain_classification', 'N/A')}\n"
                    f"Classification Status: {gen.get('scope_classification_status', 'WITHIN_SCOPE')}\n\n"
                    f"Overview:\n{gen.get('project_overview', '')}\n\n"
                    f"Required Concepts:\n- " + "\n- ".join(gen.get("required_concepts") or [])
                ),
                "annotations": [],
                "created_at": s_doc.get("created_at"),
                "updatedAt": s_doc.get("created_at"),
            })
    except Exception as exc:
        logger.warning(f"Auto-surface scope docs note: {exc}")

    # 3. Milestone Weekly Progress Reports
    try:
        db = get_mongo_db()
        if db is not None:
            from repositories.project_repository import ProjectRepository
            proj_doc = ProjectRepository().get_project_by_id(project_id, student_id=student_id)
            pid_candidates = [str(project_id)]
            if proj_doc and proj_doc.get("id"):
                pid_candidates.append(str(proj_doc["id"]))
            raw_proj = db[Config.MONGODB_COLLECTION_PROJECTS].find_one({"project_id": str(project_id)})
            if raw_proj and raw_proj.get("_id"):
                pid_candidates.append(raw_proj["_id"])
            weekly_docs = list(
                db[Config.MONGODB_COLLECTION_WEEKLY_REPORTS]
                .find({"project_id": {"$in": pid_candidates}})
                .sort("generated_at", -1)
                .limit(6)
            )
            for w_doc in weekly_docs:
                w_id = str(w_doc.get("_id"))
                wk_num = w_doc.get("week_number", 1)
                snap = w_doc.get("progress_snapshot") or {}
                auto_docs.append({
                    "id": f"auto_weekly_{w_id}",
                    "project_id": str(project_id),
                    "student_id": str(w_doc.get("student_id") or student_id or ""),
                    "name": f"Weekly_Milestone_Report_Week_{wk_num}.pdf",
                    "title": w_doc.get("title") or f"Weekly Milestone Progress Report (Week {wk_num})",
                    "category": "Weekly Milestone Report",
                    "document_source": "generated",
                    "report_type": "weekly",
                    "source_report_id": w_id,
                    "size": "PDF (Dynamic)",
                    "mime_type": "application/pdf",
                    "version": f"Week {wk_num}",
                    "author": "AETHERIS Milestone & Timeline Agent",
                    "status": "Generated",
                    "summary": w_doc.get("executive_summary") or f"Overall Progress: {snap.get('overall_progress_pct', 0)}%",
                    "contentPreview": (
                        f"{w_doc.get('title') or f'Weekly Milestone Report - Week {wk_num}'}\n"
                        f"Overall Progress: {snap.get('overall_progress_pct', 0)}%\n\n"
                        f"Summary:\n{w_doc.get('executive_summary', '')}"
                    ),
                    "annotations": [],
                    "created_at": str(w_doc.get("generated_at") or ""),
                    "updatedAt": str(w_doc.get("generated_at") or ""),
                })
    except Exception as exc:
        logger.warning(f"Auto-surface weekly docs note: {exc}")

    return auto_docs


@documents_bp.route("", methods=["GET"])
def get_documents():
    """Retrieve stored uploaded + automatically generated deliverables for a project."""
    uid = _get_auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    project_id = request.args.get("project_id")
    search = (request.args.get("q") or "").strip().lower()
    source_filter = (request.args.get("source") or "").strip().lower()  # all | uploaded | generated

    try:
        if project_id:
            stored_docs = DocumentRepository.get_documents_by_project(project_id, student_id=uid)
            auto_docs = _build_auto_generated_docs(project_id, student_id=uid)
            existing_sources = {d.get("source_report_id") for d in stored_docs if d.get("source_report_id")}
            docs = list(stored_docs)
            for ad in auto_docs:
                if ad.get("source_report_id") not in existing_sources:
                    docs.append(ad)
        else:
            docs = DocumentRepository.get_documents_by_student(uid)

        if source_filter in ("uploaded", "generated"):
            docs = [d for d in docs if (d.get("document_source") or "uploaded").lower() == source_filter]

        if search:
            docs = [
                d for d in docs
                if search in (d.get("name") or "").lower()
                or search in (d.get("title") or "").lower()
                or search in (d.get("category") or "").lower()
                or search in (d.get("summary") or "").lower()
            ]

        docs.sort(key=lambda d: str(d.get("created_at") or d.get("updatedAt") or ""), reverse=True)

        return jsonify({
            "status": 200,
            "success": True,
            "data": docs,
            "count": len(docs)
        }), 200
    except ConnectionError as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Error listing documents: {exc}")
        return jsonify({"success": False, "error": "Failed to retrieve documents."}), 500


@documents_bp.route("/upload", methods=["POST"])
def upload_multipart_document():
    """
    Uploads a real file into MongoDB GridFS + metadata into documents collection.
    Enforces file size limits, allowed extensions, and student ownership.
    Private uploaded files are NEVER sent to Gemini automatically.
    """
    uid = _get_auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    if "file" not in request.files:
        return jsonify({"success": False, "error": "No file part provided."}), 400

    file_obj = request.files["file"]
    if not file_obj or not file_obj.filename:
        return jsonify({"success": False, "error": "Please select a valid file."}), 400

    safe_name = secure_filename(file_obj.filename)
    if not safe_name or not _allowed_file(safe_name):
        return jsonify({
            "success": False,
            "error": f"Unsupported file type. Allowed types: {', '.join(sorted(Config.ALLOWED_UPLOAD_EXTENSIONS))}"
        }), 400

    file_bytes = file_obj.read()
    if not file_bytes:
        return jsonify({"success": False, "error": "Uploaded file is empty."}), 400

    if len(file_bytes) > Config.MAX_UPLOAD_SIZE_BYTES:
        max_mb = round(Config.MAX_UPLOAD_SIZE_BYTES / (1024 * 1024))
        return jsonify({"success": False, "error": f"File exceeds maximum size limit of {max_mb} MB."}), 413

    project_id = (request.form.get("project_id") or "").strip()
    if not project_id:
        return jsonify({"success": False, "error": "project_id is required to associate document."}), 400

    title = (request.form.get("title") or safe_name).strip()
    category = (request.form.get("category") or "Reference Document").strip()
    summary = (request.form.get("summary") or "").strip()
    version = (request.form.get("version") or "v1.0").strip()

    try:
        user_doc = UserRepository().find_by_id(uid)
        author_name = (user_doc or {}).get("name") or "Student"
        saved = DocumentRepository.store_uploaded_file(
            file_bytes=file_bytes,
            filename=safe_name,
            mime_type=file_obj.mimetype or "application/octet-stream",
            project_id=project_id,
            student_id=uid,
            title=title,
            category=category,
            summary=summary,
            author=author_name,
            version=version,
        )
        return jsonify({"status": 201, "success": True, "data": saved}), 201
    except PermissionError as perm_err:
        return jsonify({"success": False, "error": str(perm_err)}), 403
    except (DocumentConflictError, DuplicateKeyError):
        return jsonify({
            "success": False,
            "error": "Unable to save document due to a duplicate identifier conflict. Please try again.",
        }), 409
    except MONGO_CONNECTIVITY_ERRORS as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"GridFS upload error: {exc}", exc_info=True)
        return jsonify({"success": False, "error": "Failed to upload file."}), 500


@documents_bp.route("", methods=["POST"])
def upload_document_metadata():
    """Creates a document metadata entry strictly bound to the authenticated session user."""
    uid = _get_auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    body = request.get_json(silent=True) or {}
    name = body.get("name") or body.get("title")
    if not name:
        return jsonify({"status": 400, "success": False, "error": "Document name is required"}), 400

    body["student_id"] = uid  # Never trust client student_id
    try:
        created = DocumentRepository.create_document(body)
        return jsonify({"status": 201, "success": True, "data": created}), 201
    except PermissionError as perm_err:
        return jsonify({"success": False, "error": str(perm_err)}), 403
    except (DocumentConflictError, DuplicateKeyError):
        return jsonify({
            "status": 409,
            "success": False,
            "error": "Unable to save document due to a duplicate identifier conflict. Please try again.",
        }), 409
    except MONGO_CONNECTIVITY_ERRORS as db_err:
        return jsonify({"success": False, "error": str(db_err)}), 503
    except Exception as exc:
        logger.error(f"Error creating document: {exc}")
        return jsonify({"status": 500, "success": False, "error": "Failed to save document metadata."}), 500


@documents_bp.route("/<doc_id>/preview", methods=["GET"])
def preview_document(doc_id):
    """Returns document metadata & preview text with ownership check."""
    uid = _get_auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    doc = DocumentRepository.get_document_by_id(doc_id)
    if not doc:
        return jsonify({"success": False, "error": "Document not found."}), 404
    if str(doc.get("student_id")) != uid:
        return jsonify({"success": False, "error": "Unauthorized access."}), 403
    return jsonify({"success": True, "data": doc}), 200


@documents_bp.route("/<doc_id>/download", methods=["GET"])
def download_document(doc_id):
    """
    Streams the real uploaded binary file from MongoDB GridFS OR generates PDF
    for generated report deliverables, verifying student ownership.
    """
    uid = _get_auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    # 1. Check auto-surfaced feasibility/scope/weekly IDs
    if doc_id.startswith("auto_feas_") or doc_id.startswith("auto_scope_") or doc_id.startswith("auto_weekly_"):
        from services.pdf_service import build_report_pdf_by_type_and_id
        if doc_id.startswith("auto_feas_"):
            r_type = "feasibility"
            r_id = doc_id.replace("auto_feas_", "", 1)
        elif doc_id.startswith("auto_scope_"):
            r_type = "scope"
            r_id = doc_id.replace("auto_scope_", "", 1)
        else:
            r_type = "weekly"
            r_id = doc_id.replace("auto_weekly_", "", 1)
        try:
            pdf_bytes, filename = build_report_pdf_by_type_and_id(r_type, r_id, uid)
            return send_file(
                io.BytesIO(pdf_bytes),
                mimetype="application/pdf",
                as_attachment=True,
                download_name=filename,
            )
        except PermissionError:
            return jsonify({"success": False, "error": "Unauthorized access."}), 403
        except FileNotFoundError:
            return jsonify({"success": False, "error": "Report not found."}), 404

    # 2. Check stored document in MongoDB documents collection
    doc = DocumentRepository.get_document_by_id(doc_id)
    if not doc:
        return jsonify({"success": False, "error": "Document not found."}), 404
    if str(doc.get("student_id")) != uid:
        return jsonify({"success": False, "error": "Unauthorized access."}), 403

    # If it is a generated report linked to generated_reports/feasibility/scope
    if doc.get("document_source") == "generated" and doc.get("source_report_id") and doc.get("report_type"):
        from services.pdf_service import build_report_pdf_by_type_and_id
        try:
            pdf_bytes, filename = build_report_pdf_by_type_and_id(
                doc["report_type"], doc["source_report_id"], uid
            )
            return send_file(
                io.BytesIO(pdf_bytes),
                mimetype="application/pdf",
                as_attachment=True,
                download_name=filename,
            )
        except Exception as exc:
            logger.error(f"PDF download error for document {doc_id}: {exc}")

    # 2b. Generated Documentation Agent deliverable -> re-render cleanly if GridFS PDF predates Unicode TTFont
    if doc.get("document_source") == "generated" and doc.get("documentation_doc_id"):
        from services.documentation_service import DocumentationService
        try:
            pdf_bytes, filename = DocumentationService().export_pdf(
                str(doc["documentation_doc_id"]), uid
            )
            return send_file(
                io.BytesIO(pdf_bytes),
                mimetype="application/pdf",
                as_attachment=True,
                download_name=filename,
            )
        except PermissionError:
            return jsonify({"success": False, "error": "Unauthorized access."}), 403
        except Exception as exc:
            logger.error(f"Documentation PDF download error for document {doc_id}: {exc}")

    # 3. Serve binary from GridFS
    file_tuple = DocumentRepository.get_uploaded_file_bytes(doc_id)
    if file_tuple:
        raw_bytes, filename, mime_type = file_tuple
        return send_file(
            io.BytesIO(raw_bytes),
            mimetype=mime_type,
            as_attachment=True,
            download_name=filename,
        )

    # Fallback: text export if metadata-only legacy doc
    preview = doc.get("contentPreview") or doc.get("summary") or "Empty document."
    return send_file(
        io.BytesIO(preview.encode("utf-8")),
        mimetype="text/plain; charset=utf-8",
        as_attachment=True,
        download_name=f"{doc.get('name', doc_id)}.txt",
    )


@documents_bp.route("/<doc_id>", methods=["DELETE"])
def delete_document(doc_id):
    """Delete an uploaded/stored document by ID with strict ownership check."""
    uid = _get_auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    doc = DocumentRepository.get_document_by_id(doc_id)
    if not doc:
        return jsonify({"status": 404, "success": False, "error": "Document not found."}), 404
    if str(doc.get("student_id")) != uid:
        return jsonify({"status": 403, "success": False, "error": "Unauthorized."}), 403

    success = DocumentRepository.delete_document(doc_id, student_id=uid)
    if success:
        return jsonify({"status": 200, "success": True, "message": f"Document {doc_id} deleted."}), 200
    return jsonify({"status": 404, "success": False, "error": "Document not found."}), 404


@documents_bp.route("/<doc_id>/annotations", methods=["POST"])
def add_annotation(doc_id):
    """Add mentor/student annotation to a document."""
    uid = _get_auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    doc = DocumentRepository.get_document_by_id(doc_id)
    if not doc:
        return jsonify({"status": 404, "success": False, "error": "Document not found"}), 404
    if str(doc.get("student_id")) != uid and session.get("role") not in ("mentor", "admin"):
        return jsonify({"success": False, "error": "Unauthorized."}), 403

    body = request.get_json() or {}
    if not body.get("comment"):
        return jsonify({"status": 400, "success": False, "error": "Comment is required"}), 400

    success = DocumentRepository.add_annotation(doc_id, body)
    if success:
        return jsonify({"status": 200, "success": True, "message": "Annotation pinned."}), 200
    return jsonify({"status": 404, "success": False, "error": "Document not found"}), 404


@documents_bp.route("/<doc_id>/annotations/<ann_id>/resolve", methods=["PATCH"])
def resolve_annotation(doc_id, ann_id):
    """Mark an annotation as resolved."""
    uid = _get_auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    success = DocumentRepository.resolve_annotation(doc_id, ann_id)
    if success:
        return jsonify({"status": 200, "success": True, "message": "Annotation resolved."}), 200
    return jsonify({"status": 404, "success": False, "error": "Document or annotation not found"}), 404
