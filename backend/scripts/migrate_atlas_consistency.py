"""
Non-Destructive MongoDB Atlas Data Consistency Migration & Audit Script.
Inspects existing Atlas collections (users, projects, feasibility_reports, scope_reports,
agent_workflows, documents, tasks, milestones) and legacy SQLite auth.db for:
1. Unmigrated users in auth.db -> safely copies into Atlas users collection with stable string IDs.
2. Mixed int/str student_id values -> normalizes to consistent string student_id matching user["id"].
3. Missing project/report ownership fields -> reconciles via matching email or project_id.

Supports --dry-run (default True when imported) so no records are deleted or blindly modified.
"""

import argparse
import os
import sqlite3
from datetime import datetime, timezone
from typing import Dict, Any

import sys
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from config import Config
from repositories.document_repository import DocumentRepository
from services.mongodb_service import get_mongo_db, verify_mongo_connection


def audit_documents_consistency(target_db, dry_run: bool = True) -> Dict[str, Any]:
    """
    Non-destructive audit for `documents` and `documentation_reports` consistency.
    Detects:
      - missing / null / invalid `document_id` or `id` values in `documents`
      - `documentation_reports` entries missing `library_document_id` or pointing to missing library records
      - broken `source_report_id` / `documentation_doc_id` links
    When `dry_run=False`, safely backfills missing/null `document_id` on `documents` without deleting rows.
    """
    doc_col = target_db[Config.MONGODB_COLLECTION_DOCUMENTS]
    docrep_col = target_db[Config.MONGODB_COLLECTION_DOCUMENTATION_REPORTS]
    genrep_col = target_db[Config.MONGODB_COLLECTION_GENERATED_REPORTS]

    missing_document_id = []
    missing_id = []
    repaired_documents = 0
    broken_report_links = []
    unregistered_documentation_reports = []

    for doc in doc_col.find({}):
        oid_str = str(doc.get("_id"))
        valid_id = DocumentRepository._normalize_doc_id(doc.get("id"))
        valid_doc_id = DocumentRepository._normalize_doc_id(doc.get("document_id"))
        updates: Dict[str, Any] = {}

        if not valid_id:
            missing_id.append(oid_str)
            updates["id"] = valid_doc_id or f"doc_mig_{oid_str}"
        if not valid_doc_id:
            missing_document_id.append(oid_str)
            updates["document_id"] = valid_id or updates.get("id") or f"doc_mig_{oid_str}"

        src_rep_id = doc.get("source_report_id")
        if src_rep_id and not genrep_col.find_one({"report_id": str(src_rep_id)}):
            broken_report_links.append({"library_doc": valid_id or oid_str, "source_report_id": str(src_rep_id)})

        docgen_id = doc.get("documentation_doc_id")
        if docgen_id and not docrep_col.find_one({"doc_id": str(docgen_id)}):
            broken_report_links.append({"library_doc": valid_id or oid_str, "documentation_doc_id": str(docgen_id)})

        if updates and not dry_run:
            doc_col.update_one({"_id": doc["_id"]}, {"$set": updates})
            repaired_documents += 1

    for rep in docrep_col.find({}):
        rep_id = str(rep.get("doc_id") or "")
        lib_id = DocumentRepository._normalize_doc_id(rep.get("library_document_id"))
        lib_match = None
        if lib_id:
            lib_match = doc_col.find_one({"$or": [{"id": lib_id}, {"document_id": lib_id}]})
        if not lib_match and rep_id:
            lib_match = doc_col.find_one({"documentation_doc_id": rep_id})
        if not lib_match:
            unregistered_documentation_reports.append({
                "doc_id": rep_id or str(rep.get("_id")),
                "project_id": rep.get("project_id"),
                "capability": rep.get("capability"),
                "library_document_id": lib_id,
            })

    return {
        "documents_missing_or_null_document_id_count": len(missing_document_id),
        "documents_missing_or_null_id_count": len(missing_id),
        "documents_repaired_count": repaired_documents,
        "broken_report_links_count": len(broken_report_links),
        "unregistered_documentation_reports_count": len(unregistered_documentation_reports),
        "sample_missing_document_id_oids": missing_document_id[:10],
        "sample_broken_report_links": broken_report_links[:10],
        "sample_unregistered_reports": unregistered_documentation_reports[:10],
    }


def run_migration(dry_run: bool = True, db=None) -> Dict[str, Any]:
    summary: Dict[str, Any] = {
        "dry_run": dry_run,
        "database": Config.MONGODB_DATABASE if db is None else getattr(db, "name", "custom"),
        "sqlite_users_checked": 0,
        "sqlite_users_to_migrate": [],
        "users_id_normalized": 0,
        "collections_normalized": {},
        "document_audit": {},
        "errors": [],
    }

    target_db = db if db is not None else get_mongo_db()
    if target_db is None:
        summary["errors"].append("MongoDB Atlas connection unavailable.")
        return summary

    users_col = target_db[Config.MONGODB_COLLECTION_USERS]

    # 1. Inspect legacy auth.db non-destructively
    sqlite_path = os.path.join(backend_dir, "data", "auth.db")
    if os.path.exists(sqlite_path):
        try:
            conn = sqlite3.connect(sqlite_path)
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT id, name, email, password_hash, role, created_at FROM users").fetchall()
            conn.close()
            summary["sqlite_users_checked"] = len(rows)

            for r in rows:
                clean_email = str(r["email"]).strip().lower()
                existing = users_col.find_one({"email": clean_email})
                if not existing:
                    # Preserve legacy numeric string ID only if unused, else generate stable ID
                    candidate_id = str(r["id"])
                    if users_col.find_one({"$or": [{"id": candidate_id}, {"id": int(candidate_id)} if candidate_id.isdigit() else {"id": candidate_id}]}):
                        candidate_id = f"stu_mig_{r['id']}"

                    user_doc = {
                        "id": candidate_id,
                        "student_id": candidate_id,
                        "name": str(r["name"]).strip(),
                        "email": clean_email,
                        "password_hash": str(r["password_hash"]),
                        "role": str(r["role"] or "student"),
                        "skills": [],
                        "academic_level": "Undergraduate",
                        "interests": "",
                        "last_selected_project_id": None,
                        "migrated_from_sqlite": True,
                        "created_at": str(r["created_at"] or datetime.now(timezone.utc).isoformat()),
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    }
                    summary["sqlite_users_to_migrate"].append({"email": clean_email, "assigned_id": candidate_id})
                    if not dry_run:
                        users_col.insert_one(user_doc)
        except Exception as exc:
            summary["errors"].append(f"SQLite check error: {exc}")

    # 2. Normalize existing Atlas user documents (ensure id/student_id strings and lowercase email)
    for u in users_col.find({}):
        updates = {}
        uid_str = str(u.get("student_id") or u.get("id") or "")
        if uid_str and (u.get("id") != uid_str or u.get("student_id") != uid_str):
            updates["id"] = uid_str
            updates["student_id"] = uid_str
        clean_email = str(u.get("email") or "").strip().lower()
        if clean_email and u.get("email") != clean_email:
            updates["email"] = clean_email
        if updates:
            summary["users_id_normalized"] += 1
            if not dry_run:
                users_col.update_one({"_id": u["_id"]}, {"$set": updates})

    # 3. Normalize student_id and project_id types across all owned collections
    owned_collections = [
        Config.MONGODB_COLLECTION_PROJECTS,
        Config.MONGODB_COLLECTION_FEASIBILITY,
        Config.MONGODB_COLLECTION_SCOPE,
        Config.MONGODB_COLLECTION_WORKFLOWS,
        Config.MONGODB_COLLECTION_EXECUTIONS,
        Config.MONGODB_COLLECTION_DOCUMENTS,
        Config.MONGODB_COLLECTION_GENERATED_REPORTS,
        Config.MONGODB_COLLECTION_MILESTONES,
        Config.MONGODB_COLLECTION_TASKS,
        Config.MONGODB_COLLECTION_TASK_ACTIVITY,
    ]

    for col_name in owned_collections:
        col = target_db[col_name]
        fixed_count = 0
        for doc in col.find({}):
            doc_updates = {}
            if "student_id" in doc and not isinstance(doc["student_id"], str):
                doc_updates["student_id"] = str(doc["student_id"]).strip()
            if "project_id" in doc and not isinstance(doc["project_id"], str):
                doc_updates["project_id"] = str(doc["project_id"]).strip()
            if col_name == Config.MONGODB_COLLECTION_TASKS:
                canonical_tid = str(doc.get("id") or doc.get("task_id") or doc["_id"]).strip()
                if not doc.get("task_id"):
                    doc_updates["task_id"] = canonical_tid
                if not doc.get("id"):
                    doc_updates["id"] = canonical_tid
            if doc_updates:
                fixed_count += 1
                if not dry_run:
                    col.update_one({"_id": doc["_id"]}, {"$set": doc_updates})
        summary["collections_normalized"][col_name] = fixed_count

    summary["document_audit"] = audit_documents_consistency(target_db, dry_run=dry_run)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Non-destructive Atlas consistency migration")
    parser.add_argument("--apply", action="store_true", help="Apply fixes instead of dry-run")
    args = parser.parse_args()

    conn = verify_mongo_connection()
    print("Atlas connection check:", conn)
    if conn.get("connected"):
        result = run_migration(dry_run=not args.apply)
        print("Migration summary:", result)
    else:
        print("Aborted: MongoDB Atlas unavailable.")
