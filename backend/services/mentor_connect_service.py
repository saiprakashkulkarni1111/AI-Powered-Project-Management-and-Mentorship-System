"""
Mentor Connect Backend Service for AETHERIS.

Human-to-human academic mentorship communication between students and their
currently assigned faculty advisor — strictly separated from the AI Mentor.

Capabilities:
- Project-specific conversations uniquely keyed by (project_id, student_id, faculty_id)
- Live backend RBAC & assignment validation on EVERY read, write, upload, download, review, and reminder
- Faculty reassignment enforcement:
  * Reassigned-away faculty immediately lose access to conversations, attachments, reviews, and reminders
  * Newly assigned faculty get a separate conversation and never see previous advisor's private messages/files
  * Students retain read access to their own historical conversations
  * Historical messages, documents, and reviews are preserved (never deleted)
  * Administrators do NOT automatically receive access to private conversations
- Idempotent messaging with monotonic sequence numbers for efficient incremental polling
- MongoDB GridFS local file sharing (10 MB default, magic-byte & MIME validation, SHA-256 checksum, orphan cleanup)
- Faculty document review & append-only review history (does NOT auto-complete milestones)
- Faculty deadline reminders with student acknowledgment & duplicate prevention
- In-app notifications reused via the existing `notifications` collection
- ZERO LLM calls and ZERO token usage tracking for Mentor Connect operations
"""

from __future__ import annotations

import hashlib
import io
import logging
import os
import re
import uuid
import zipfile
from datetime import datetime, timezone
from typing import Any, Optional

import gridfs
from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from werkzeug.utils import secure_filename

from config import Config
from db.mongo import id_match_candidates, serialize_doc, serialize_docs
from services.milestone_service import (
    AuthError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
    _canonical_project_str,
)
from services.mongodb_service import get_mongo_db

logger = logging.getLogger("Aetheris.MentorConnect")

FACULTY_ROLES = {"faculty", "mentor"}
REVIEW_STATUSES = {"submitted", "under_review", "approved", "changes_requested", "rejected"}
REMINDER_TYPES = {
    "upcoming_milestone",
    "overdue_task",
    "pending_submission",
    "review_meeting",
    "document_correction",
    "general",
}

ALLOWED_EXTENSION_MIMES: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
    ".pptx": {
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/zip",
        "application/octet-stream",
    },
    ".xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/zip",
        "application/octet-stream",
    },
    ".txt": {"text/plain", "application/octet-stream"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg", "image/jpg"},
    ".jpeg": {"image/jpeg", "image/jpg"},
}

CANONICAL_MIME_BY_EXT: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".txt": "text/plain; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

SAFE_INLINE_PREVIEW_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".txt"}


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sanitize_display_filename(raw_name: str) -> str:
    base = os.path.basename(str(raw_name or "").replace("\\", "/"))
    base = re.sub(r"[\x00-\x1f\x7f<>:\"|?*]", "_", base).strip()
    if not base or base in (".", ".."):
        return "attachment"
    return base[:180]


def _validate_file_content(ext: str, content: bytes, declared_mime: Optional[str]) -> str:
    """Validate actual file bytes and MIME type to block executables, scripts, and disguised payloads.

    Returns canonical MIME type on success, raises ValidationError otherwise.
    """
    if ext not in Config.MENTOR_CONNECT_ALLOWED_EXTENSIONS:
        raise ValidationError(
            f"Unsupported file type '{ext or 'unknown'}'. Allowed types: PDF, DOCX, PPTX, XLSX, TXT, PNG, JPG/JPEG."
        )
    if not content:
        raise ValidationError("Uploaded file is empty.")
    max_bytes = int(getattr(Config, "MENTOR_CONNECT_MAX_FILE_BYTES", 10 * 1024 * 1024))
    if len(content) > max_bytes:
        mb = max_bytes / (1024 * 1024)
        raise ValidationError(f"File exceeds the maximum allowed size of {mb:.1f} MB.")

    # Reject executable/script headers regardless of extension
    head = content[:16]
    if head.startswith(b"MZ") or head.startswith(b"\x7fELF") or head.startswith(b"#!") or head.startswith(b"\xfe\xed\xfa"):
        raise ValidationError("Executable files are not permitted.")

    clean_mime = str(declared_mime or "").split(";")[0].strip().lower()
    allowed_mimes = ALLOWED_EXTENSION_MIMES.get(ext, set())
    if clean_mime and clean_mime not in allowed_mimes:
        raise ValidationError(f"MIME type '{clean_mime}' does not match file extension '{ext}'.")

    if ext == ".pdf":
        if not content[:1024].lstrip().startswith(b"%PDF-"):
            raise ValidationError("File content is not a valid PDF document.")
    elif ext == ".png":
        if not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValidationError("File content is not a valid PNG image.")
    elif ext in (".jpg", ".jpeg"):
        if not content.startswith(b"\xff\xd8\xff"):
            raise ValidationError("File content is not a valid JPEG image.")
    elif ext in (".docx", ".pptx", ".xlsx"):
        if not content.startswith(b"PK\x03\x04"):
            raise ValidationError(f"File content is not a valid {ext.upper().lstrip('.')} Office document.")
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                names = set(zf.namelist())
                if "[Content_Types].xml" not in names:
                    raise ValidationError(f"Malformed {ext.upper().lstrip('.')} archive (missing Content_Types).")
                expected_prefix = {
                    ".docx": "word/",
                    ".pptx": "ppt/",
                    ".xlsx": "xl/",
                }[ext]
                if not any(n.startswith(expected_prefix) for n in names):
                    raise ValidationError(f"Archive structure does not match {ext.upper().lstrip('.')} format.")
        except zipfile.BadZipFile as exc:
            raise ValidationError(f"Corrupted {ext.upper().lstrip('.')} file.") from exc
    elif ext == ".txt":
        if b"\x00" in content[:4096]:
            raise ValidationError("Binary content is not allowed in .txt files.")
        try:
            content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                content.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise ValidationError("Text file encoding is not supported.") from exc
        snippet = content[:1024].decode("utf-8", errors="ignore").lower()
        if "<script" in snippet or "<!doctype html" in snippet:
            raise ValidationError("Active HTML/script content is not allowed inside .txt uploads.")

    return CANONICAL_MIME_BY_EXT[ext]


def _collect_user_ids(user_doc: dict[str, Any]) -> set[str]:
    out: set[str] = set()
    for key in ("id", "student_id", "_id"):
        val = user_doc.get(key)
        if val is not None and str(val).strip():
            out.add(str(val).strip())
    return out


class MentorConnectService:
    """Backend service backing Mentor Connect messaging, files, reviews, reminders, and notifications."""

    def __init__(self, db: Any = None):
        self._db = db

    @property
    def db(self):
        database = self._db if self._db is not None else get_mongo_db()
        if database is None:
            raise ConnectionError("MongoDB Atlas database is unavailable.")
        return database

    def _get_fs(self, database: Any) -> gridfs.GridFS:
        bucket = getattr(Config, "MONGODB_GRIDFS_MC_BUCKET", "mentor_connect_files")
        return gridfs.GridFS(database, collection=bucket)

    def _find_user(self, database: Any, uid: Any) -> Optional[dict[str, Any]]:
        if uid is None or not str(uid).strip():
            return None
        cands = id_match_candidates(uid)
        clauses: list[dict[str, Any]] = []
        if cands:
            clauses.extend([{"_id": {"$in": cands}}, {"id": {"$in": cands}}, {"student_id": {"$in": cands}}])
        if not clauses:
            return None
        doc = database[Config.MONGODB_COLLECTION_USERS].find_one({"$or": clauses})
        if doc is None:
            return None
        res = serialize_doc(doc)
        res["id"] = str(res.get("student_id") or res.get("id") or res.get("_id") or "")
        res["role"] = str(res.get("role") or "student").strip().lower()
        return res

    def _resolve_auth_user(self, auth_uid: Optional[str], session_email: Optional[str] = None) -> dict[str, Any]:
        database = self.db
        user = self._find_user(database, auth_uid) if auth_uid else None
        if user is None and session_email:
            doc = database[Config.MONGODB_COLLECTION_USERS].find_one(
                {"email": str(session_email).strip().lower()}
            )
            if doc is not None:
                user = serialize_doc(doc)
                user["id"] = str(user.get("student_id") or user.get("id") or user.get("_id") or "")
                user["role"] = str(user.get("role") or "student").strip().lower()
        if user is None:
            raise AuthError("Authenticated user account was not found.")
        return user

    def _reject_admin_private_access(self, user_doc: dict[str, Any]) -> None:
        if user_doc.get("role") == "admin":
            raise ForbiddenError(
                "Administrators do not have automatic access to private faculty–student conversations."
            )

    def _find_project(self, database: Any, project_id: Any) -> Optional[dict[str, Any]]:
        if isinstance(project_id, dict):
            pid_str = _canonical_project_str(project_id)
        else:
            pid_str = str(project_id or "").strip()
        if not pid_str:
            return None
        cands = id_match_candidates(pid_str)
        clauses = [{"project_id": pid_str}, {"id": pid_str}]
        if cands:
            clauses.extend([{"_id": {"$in": cands}}, {"project_id": {"$in": cands}}, {"id": {"$in": cands}}])
        doc = database[Config.MONGODB_COLLECTION_PROJECTS].find_one({"$or": clauses})
        if doc is None:
            return None
        res = serialize_doc(doc)
        res["project_id"] = str(res.get("project_id") or res.get("id") or res.get("_id") or "")
        return res

    def _project_student_ids(self, project_doc: dict[str, Any]) -> set[str]:
        sids: set[str] = set()
        for key in ("student_id", "owner_id", "user_id"):
            val = project_doc.get(key)
            if val is not None and str(val).strip():
                sids.add(str(val).strip())
        for field in ("team_member_ids", "student_ids"):
            raw = project_doc.get(field)
            if isinstance(raw, list):
                for item in raw:
                    if item is not None and str(item).strip():
                        sids.add(str(item).strip())
        for profile in (project_doc.get("team_profiles") or []):
            if isinstance(profile, dict):
                pid = profile.get("id") or profile.get("student_id") or profile.get("user_id")
                if pid is not None and str(pid).strip():
                    sids.add(str(pid).strip())
        return sids

    def _resolve_current_faculty_for_project(
        self, database: Any, project_doc: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """Resolve currently assigned faculty member(s) from `faculty_assignments` and project fields.

        Authoritative source is `faculty_assignments.project_ids`, falling back to `project.faculty_id`
        / `project.mentor_id` when no assignment record exists yet for this project.
        """
        pid = str(project_doc.get("project_id") or project_doc.get("id") or "").strip()
        if not pid:
            return []
        pid_cands = list({pid, *(str(c) for c in id_match_candidates(pid))})

        fa_col_name = getattr(Config, "MONGODB_COLLECTION_FACULTY_ASSIGNMENTS", "faculty_assignments")
        fa_docs = list(database[fa_col_name].find({"project_ids": {"$in": pid_cands}}))
        faculty_ids: list[str] = []
        seen: set[str] = set()

        for fa in fa_docs:
            fid = str(fa.get("faculty_id") or "").strip()
            if fid and fid not in seen:
                seen.add(fid)
                faculty_ids.append(fid)

        # Fallback to explicit project advisor links only if not overridden by faculty_assignments
        if not faculty_ids:
            for field in ("faculty_id", "mentor_id"):
                raw = project_doc.get(field)
                if raw is not None and str(raw).strip():
                    fid = str(raw).strip()
                    if fid not in seen:
                        seen.add(fid)
                        faculty_ids.append(fid)

        resolved: list[dict[str, Any]] = []
        for fid in faculty_ids:
            fdoc = self._find_user(database, fid)
            if fdoc is not None and fdoc.get("role") in FACULTY_ROLES:
                resolved.append(fdoc)
        return resolved

    def _is_faculty_currently_assigned(
        self, database: Any, project_doc: dict[str, Any], faculty_user: dict[str, Any]
    ) -> bool:
        assigned = self._resolve_current_faculty_for_project(database, project_doc)
        caller_ids = _collect_user_ids(faculty_user)
        for fdoc in assigned:
            if caller_ids.intersection(_collect_user_ids(fdoc)):
                return True
        return False

    def _is_student_in_project(self, project_doc: dict[str, Any], student_user: dict[str, Any]) -> bool:
        return bool(_collect_user_ids(student_user).intersection(self._project_student_ids(project_doc)))

    def _primary_student_id_for_project(self, project_doc: dict[str, Any]) -> str:
        for key in ("student_id", "owner_id", "user_id"):
            val = project_doc.get(key)
            if val is not None and str(val).strip():
                return str(val).strip()
        sids = sorted(self._project_student_ids(project_doc))
        return sids[0] if sids else ""

    def _authorize_conversation(
        self,
        database: Any,
        user_doc: dict[str, Any],
        conversation_id: str,
        *,
        require_active_assignment: bool = False,
        require_faculty: bool = False,
        require_student: bool = False,
    ) -> tuple[dict[str, Any], dict[str, Any], bool]:
        """Authorize access to a conversation and enforce faculty reassignment rules.

        Returns `(conversation_doc, project_doc, is_active_assignment)`.
        """
        self._reject_admin_private_access(user_doc)
        conv = database[Config.MONGODB_COLLECTION_MC_CONVERSATIONS].find_one(
            {"conversation_id": str(conversation_id).strip()}
        )
        if conv is None:
            raise NotFoundError("Conversation not found.")
        conv_doc = serialize_doc(conv)
        project_doc = self._find_project(database, conv_doc.get("project_id"))
        if project_doc is None:
            raise NotFoundError("Associated project not found.")

        role = user_doc.get("role")
        caller_ids = _collect_user_ids(user_doc)
        conv_student_ids = {str(conv_doc.get("student_id") or "").strip()}
        conv_faculty_ids = {str(conv_doc.get("faculty_id") or "").strip()}

        current_faculty = self._resolve_current_faculty_for_project(database, project_doc)
        current_faculty_id_set: set[str] = set()
        for f in current_faculty:
            current_faculty_id_set.update(_collect_user_ids(f))
        is_active = bool(conv_faculty_ids.intersection(current_faculty_id_set))

        if role in FACULTY_ROLES:
            if require_student:
                raise ForbiddenError("Only the student participant can perform this action.")
            # Faculty MUST be both the conversation's faculty AND currently assigned to the project
            if not caller_ids.intersection(conv_faculty_ids):
                raise ForbiddenError("Access denied: you cannot access another faculty member's conversation.")
            if not is_active:
                raise ForbiddenError(
                    "Access denied: this project has been reassigned and you are no longer its assigned faculty advisor."
                )
            return conv_doc, project_doc, True

        if role == "student":
            if require_faculty:
                raise ForbiddenError("Only the currently assigned faculty member can perform this action.")
            if not caller_ids.intersection(conv_student_ids) and not self._is_student_in_project(project_doc, user_doc):
                raise ForbiddenError("Access denied: you do not have permission to access this conversation.")
            # Students cannot view another student's private thread within a team unless directly matched
            if not caller_ids.intersection(conv_student_ids):
                raise ForbiddenError("Access denied: this private conversation belongs to another student.")
            if require_active_assignment and not is_active:
                raise ForbiddenError(
                    "This conversation is archived because your project has been reassigned to a new faculty advisor."
                )
            return conv_doc, project_doc, is_active

        raise ForbiddenError("Your role does not have access to Mentor Connect.")

    def _create_notification(
        self,
        database: Any,
        *,
        recipient_id: str,
        notif_type: str,
        title: str,
        message: str,
        project_id: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
        dedup_key: Optional[str] = None,
    ) -> None:
        if not recipient_id:
            return
        notif_col = database[Config.MONGODB_COLLECTION_NOTIFICATIONS]
        if dedup_key:
            existing = notif_col.find_one({"dedup_key": dedup_key})
            if existing is not None:
                return
        now_iso = _utc_iso()
        doc: dict[str, Any] = {
            "notification_id": f"mc_notif_{uuid.uuid4().hex[:12]}",
            "user_id": str(recipient_id),
            "student_id": str(recipient_id),
            "project_id": str(project_id) if project_id else None,
            "type": notif_type,
            "title": str(title)[:180],
            "message": str(message)[:600],
            "source": "mentor_connect",
            "unread": True,
            "read": False,
            "is_read": False,
            "metadata": metadata or {},
            "created_at": now_iso,
        }
        if dedup_key:
            doc["dedup_key"] = dedup_key
        try:
            notif_col.insert_one(doc)
        except DuplicateKeyError:
            pass

    def _append_message(
        self,
        database: Any,
        conv_doc: dict[str, Any],
        *,
        sender_id: str,
        sender_name: str,
        sender_role: str,
        recipient_id: str,
        body: str,
        message_type: str = "text",
        client_message_id: Optional[str] = None,
        attachments: Optional[list[dict[str, Any]]] = None,
        reminder_id: Optional[str] = None,
        reminder_snapshot: Optional[dict[str, Any]] = None,
        review_snapshot: Optional[dict[str, Any]] = None,
    ) -> tuple[dict[str, Any], bool]:
        """Atomically persist a message with monotonic `seq` and idempotent `client_message_id`."""
        conv_id = str(conv_doc["conversation_id"])
        msg_col = database[Config.MONGODB_COLLECTION_MC_MESSAGES]
        conv_col = database[Config.MONGODB_COLLECTION_MC_CONVERSATIONS]

        clean_client_id = str(client_message_id or "").strip()[:120] or None
        if clean_client_id:
            existing = msg_col.find_one(
                {
                    "conversation_id": conv_id,
                    "sender_id": str(sender_id),
                    "client_message_id": clean_client_id,
                }
            )
            if existing is not None:
                return serialize_doc(existing), True

        updated_conv = conv_col.find_one_and_update(
            {"conversation_id": conv_id},
            {"$inc": {"last_seq": 1}},
            return_document=True,
        )
        next_seq = int((updated_conv or {}).get("last_seq") or 1)
        now_iso = _utc_iso()
        preview = (body or "").strip()
        if not preview and attachments:
            names = [a.get("original_filename", "file") for a in attachments]
            preview = f"Shared {len(names)} attachment(s): {', '.join(names[:2])}"
        elif not preview and reminder_snapshot:
            preview = f"Reminder: {reminder_snapshot.get('title', 'Project Reminder')}"
        elif not preview and review_snapshot:
            preview = f"Document {review_snapshot.get('new_status', 'updated').replace('_', ' ')}"

        msg_doc: dict[str, Any] = {
            "message_id": f"mc_msg_{uuid.uuid4().hex[:12]}",
            "conversation_id": conv_id,
            "project_id": str(conv_doc["project_id"]),
            "seq": next_seq,
            "sender_id": str(sender_id),
            "sender_name": str(sender_name or "User"),
            "sender_role": "faculty" if sender_role in FACULTY_ROLES else "student",
            "recipient_id": str(recipient_id),
            "message_type": message_type,
            "body": str(body or "").strip()[:4000],
            "attachments": attachments or [],
            "reminder_id": reminder_id,
            "reminder_snapshot": reminder_snapshot,
            "review_snapshot": review_snapshot,
            "read_at": None,
            "created_at": now_iso,
        }
        if clean_client_id:
            msg_doc["client_message_id"] = clean_client_id

        try:
            msg_col.insert_one(msg_doc)
        except DuplicateKeyError:
            if clean_client_id:
                existing = msg_col.find_one(
                    {
                        "conversation_id": conv_id,
                        "sender_id": str(sender_id),
                        "client_message_id": clean_client_id,
                    }
                )
                if existing is not None:
                    return serialize_doc(existing), True
            raise

        unread_field = "unread_faculty" if sender_role == "student" else "unread_student"
        conv_col.update_one(
            {"conversation_id": conv_id},
            {
                "$set": {
                    "last_message_preview": preview[:180],
                    "last_message_at": now_iso,
                    "last_message_sender_id": str(sender_id),
                    "updated_at": now_iso,
                },
                "$inc": {unread_field: 1},
            },
        )
        return serialize_doc(msg_doc), False

    def get_or_create_conversation(
        self,
        auth_uid: Optional[str],
        *,
        project_id: str,
        student_id: Optional[str] = None,
        faculty_id: Optional[str] = None,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """Create or retrieve the active authorized project conversation between student & assigned faculty."""
        database = self.db
        user_doc = self._resolve_auth_user(auth_uid, session_email=session_email)
        self._reject_admin_private_access(user_doc)

        project_doc = self._find_project(database, project_id)
        if project_doc is None:
            raise NotFoundError("Project not found.")
        pid = str(project_doc["project_id"])
        current_faculty = self._resolve_current_faculty_for_project(database, project_doc)
        if not current_faculty:
            raise ValidationError("No faculty advisor is currently assigned to this project.")

        role = user_doc["role"]
        if role == "student":
            if not self._is_student_in_project(project_doc, user_doc):
                raise ForbiddenError("Access denied: you are not assigned to this project.")
            target_student_doc = user_doc
            target_faculty_doc = None
            if faculty_id:
                for f in current_faculty:
                    if str(faculty_id).strip() in _collect_user_ids(f):
                        target_faculty_doc = f
                        break
                if target_faculty_doc is None:
                    raise ForbiddenError("Selected faculty member is not currently assigned to your project.")
            else:
                target_faculty_doc = current_faculty[0]
        elif role in FACULTY_ROLES:
            if not self._is_faculty_currently_assigned(database, project_doc, user_doc):
                raise ForbiddenError("Access denied: you are not currently assigned to this project.")
            target_faculty_doc = user_doc
            sid = str(student_id or self._primary_student_id_for_project(project_doc)).strip()
            if not sid or sid not in self._project_student_ids(project_doc):
                raise ForbiddenError("Target student does not belong to this assigned project.")
            target_student_doc = self._find_user(database, sid) or {
                "id": sid,
                "name": sid,
                "email": "",
                "role": "student",
            }
        else:
            raise ForbiddenError("Your role does not have access to Mentor Connect.")

        canon_sid = str(target_student_doc["id"])
        canon_fid = str(target_faculty_doc["id"])
        conv_col = database[Config.MONGODB_COLLECTION_MC_CONVERSATIONS]
        existing = conv_col.find_one({"project_id": pid, "student_id": canon_sid, "faculty_id": canon_fid})
        if existing is not None:
            conv = serialize_doc(existing)
            conv["is_active_assignment"] = True
            return conv

        now_iso = _utc_iso()
        conv_doc = {
            "conversation_id": f"mc_conv_{uuid.uuid4().hex[:12]}",
            "project_id": pid,
            "project_title": str(project_doc.get("project_title") or project_doc.get("title") or "Untitled Project"),
            "student_id": canon_sid,
            "student_name": str(target_student_doc.get("name") or canon_sid),
            "student_email": str(target_student_doc.get("email") or ""),
            "faculty_id": canon_fid,
            "faculty_name": str(target_faculty_doc.get("name") or canon_fid),
            "faculty_email": str(target_faculty_doc.get("email") or ""),
            "last_seq": 0,
            "unread_student": 0,
            "unread_faculty": 0,
            "last_message_preview": "",
            "last_message_at": None,
            "last_message_sender_id": None,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        try:
            conv_col.insert_one(conv_doc)
        except DuplicateKeyError:
            existing = conv_col.find_one({"project_id": pid, "student_id": canon_sid, "faculty_id": canon_fid})
            if existing is not None:
                conv = serialize_doc(existing)
                conv["is_active_assignment"] = True
                return conv
            raise
        res = serialize_doc(conv_doc)
        res["is_active_assignment"] = True
        return res

    def list_conversations(
        self,
        auth_uid: Optional[str],
        *,
        search: Optional[str] = None,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """List authorized Mentor Connect conversations with live reassignment filtering."""
        database = self.db
        user_doc = self._resolve_auth_user(auth_uid, session_email=session_email)
        self._reject_admin_private_access(user_doc)

        role = user_doc["role"]
        caller_ids = list(_collect_user_ids(user_doc))
        conv_col = database[Config.MONGODB_COLLECTION_MC_CONVERSATIONS]

        if role in FACULTY_ROLES:
            raw_convs = list(conv_col.find({"faculty_id": {"$in": caller_ids}}).sort("updated_at", -1))
        elif role == "student":
            raw_convs = list(conv_col.find({"student_id": {"$in": caller_ids}}).sort("updated_at", -1))
        else:
            raise ForbiddenError("Your role does not have access to Mentor Connect.")

        q = str(search or "").strip().lower()
        items: list[dict[str, Any]] = []
        total_unread = 0

        for raw in raw_convs:
            conv = serialize_doc(raw)
            project_doc = self._find_project(database, conv.get("project_id"))
            if project_doc is None:
                continue
            current_faculty = self._resolve_current_faculty_for_project(database, project_doc)
            current_fids: set[str] = set()
            for f in current_faculty:
                current_fids.update(_collect_user_ids(f))
            is_active = str(conv.get("faculty_id") or "") in current_fids

            # Faculty MUST lose access immediately after reassignment
            if role in FACULTY_ROLES and not is_active:
                continue

            conv["is_active_assignment"] = is_active
            conv["project_title"] = str(
                project_doc.get("project_title") or project_doc.get("title") or conv.get("project_title") or "Untitled Project"
            )
            conv["unread_count"] = int(conv.get("unread_faculty" if role in FACULTY_ROLES else "unread_student") or 0)
            if is_active:
                total_unread += conv["unread_count"]

            if q:
                hay = " ".join([
                    str(conv.get("project_title") or ""),
                    str(conv.get("student_name") or ""),
                    str(conv.get("faculty_name") or ""),
                    str(conv.get("last_message_preview") or ""),
                ]).lower()
                if q not in hay:
                    continue

            items.append(conv)

        # Also provide available assigned projects so UI can start conversations with newly assigned advisors
        available_targets: list[dict[str, Any]] = []
        if role == "student":
            s_cands = list(_collect_user_ids(user_doc))
            proj_docs = list(
                database[Config.MONGODB_COLLECTION_PROJECTS].find(
                    {"$or": [{"student_id": {"$in": s_cands}}, {"owner_id": {"$in": s_cands}}, {"team_member_ids": {"$in": s_cands}}]}
                )
            )
            for p in proj_docs:
                p_ser = serialize_doc(p)
                p_ser["project_id"] = str(p_ser.get("project_id") or p_ser.get("id") or p_ser.get("_id") or "")
                for f in self._resolve_current_faculty_for_project(database, p_ser):
                    available_targets.append({
                        "project_id": p_ser["project_id"],
                        "project_title": str(p_ser.get("project_title") or p_ser.get("title") or "Untitled Project"),
                        "faculty_id": str(f["id"]),
                        "faculty_name": str(f.get("name") or f["id"]),
                        "faculty_email": str(f.get("email") or ""),
                        "student_id": str(user_doc["id"]),
                        "student_name": str(user_doc.get("name") or user_doc["id"]),
                    })
        elif role in FACULTY_ROLES:
            fa_col_name = getattr(Config, "MONGODB_COLLECTION_FACULTY_ASSIGNMENTS", "faculty_assignments")
            fa_docs = list(database[fa_col_name].find({"faculty_id": {"$in": caller_ids}}))
            assigned_pids: set[str] = set()
            for fa in fa_docs:
                for pid in (fa.get("project_ids") or []):
                    if pid is not None and str(pid).strip():
                        assigned_pids.add(str(pid).strip())
            # Include legacy project advisor links
            for p in database[Config.MONGODB_COLLECTION_PROJECTS].find(
                {"$or": [{"faculty_id": {"$in": caller_ids}}, {"mentor_id": {"$in": caller_ids}}]}
            ):
                p_ser = serialize_doc(p)
                pid_val = str(p_ser.get("project_id") or p_ser.get("id") or p_ser.get("_id") or "")
                if pid_val and self._is_faculty_currently_assigned(database, p_ser, user_doc):
                    assigned_pids.add(pid_val)
            for pid_val in sorted(assigned_pids):
                p_ser = self._find_project(database, pid_val)
                if p_ser is None or not self._is_faculty_currently_assigned(database, p_ser, user_doc):
                    continue
                for sid in sorted(self._project_student_ids(p_ser)):
                    sdoc = self._find_user(database, sid)
                    available_targets.append({
                        "project_id": str(p_ser["project_id"]),
                        "project_title": str(p_ser.get("project_title") or p_ser.get("title") or "Untitled Project"),
                        "faculty_id": str(user_doc["id"]),
                        "faculty_name": str(user_doc.get("name") or user_doc["id"]),
                        "student_id": sid,
                        "student_name": str((sdoc or {}).get("name") or sid),
                        "student_email": str((sdoc or {}).get("email") or ""),
                    })

        return {
            "conversations": items,
            "available_targets": available_targets,
            "total_unread": total_unread,
            "poll_interval_ms": int(getattr(Config, "MENTOR_CONNECT_POLL_INTERVAL_MS", 5000)),
        }

    def get_messages(
        self,
        auth_uid: Optional[str],
        conversation_id: str,
        *,
        after_seq: Optional[int] = None,
        before_seq: Optional[int] = None,
        limit: int = 50,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """Fetch paginated or incremental messages for an authorized conversation."""
        database = self.db
        user_doc = self._resolve_auth_user(auth_uid, session_email=session_email)
        conv_doc, project_doc, is_active = self._authorize_conversation(database, user_doc, conversation_id)

        safe_limit = max(1, min(100, int(limit or 50)))
        query: dict[str, Any] = {"conversation_id": str(conv_doc["conversation_id"])}
        if after_seq is not None:
            query["seq"] = {"$gt": int(after_seq)}
            cursor = database[Config.MONGODB_COLLECTION_MC_MESSAGES].find(query).sort("seq", 1).limit(safe_limit)
            msgs = serialize_docs(list(cursor))
            has_more = len(msgs) == safe_limit
        else:
            if before_seq is not None:
                query["seq"] = {"$lt": int(before_seq)}
            cursor = database[Config.MONGODB_COLLECTION_MC_MESSAGES].find(query).sort("seq", -1).limit(safe_limit + 1)
            raw_list = list(cursor)
            has_more = len(raw_list) > safe_limit
            msgs = serialize_docs(list(reversed(raw_list[:safe_limit])))

        # Hydrate live attachment review statuses and reminder statuses
        doc_ids = {
            a["document_id"]
            for m in msgs
            for a in (m.get("attachments") or [])
            if isinstance(a, dict) and a.get("document_id")
        }
        if doc_ids:
            doc_map = {
                str(d["document_id"]): serialize_doc(d)
                for d in database[Config.MONGODB_COLLECTION_MC_DOCUMENTS].find({"document_id": {"$in": list(doc_ids)}})
            }
            for m in msgs:
                for a in (m.get("attachments") or []):
                    live = doc_map.get(str(a.get("document_id") or ""))
                    if live:
                        a["review_status"] = live.get("review_status", "submitted")
                        a["version"] = live.get("version", 1)
                        a["latest_review_comment"] = live.get("latest_review_comment")

        rem_ids = {m["reminder_id"] for m in msgs if m.get("reminder_id")}
        if rem_ids:
            rem_map = {
                str(r["reminder_id"]): serialize_doc(r)
                for r in database[Config.MONGODB_COLLECTION_MC_REMINDERS].find({"reminder_id": {"$in": list(rem_ids)}})
            }
            for m in msgs:
                if m.get("reminder_id") and str(m["reminder_id"]) in rem_map:
                    m["reminder_snapshot"] = rem_map[str(m["reminder_id"])]

        role = user_doc["role"]
        unread_count = int(conv_doc.get("unread_faculty" if role in FACULTY_ROLES else "unread_student") or 0)
        return {
            "conversation": {**conv_doc, "is_active_assignment": is_active, "unread_count": unread_count},
            "messages": msgs,
            "has_more": has_more,
            "last_seq": int(conv_doc.get("last_seq") or 0),
        }

    def send_message(
        self,
        auth_uid: Optional[str],
        conversation_id: str,
        *,
        body: str,
        client_message_id: Optional[str] = None,
        session_email: Optional[str] = None,
    ) -> tuple[dict[str, Any], bool]:
        """Send a human-to-human text message in an active authorized conversation."""
        database = self.db
        user_doc = self._resolve_auth_user(auth_uid, session_email=session_email)
        conv_doc, project_doc, _is_active = self._authorize_conversation(
            database, user_doc, conversation_id, require_active_assignment=True
        )
        clean_body = str(body or "").strip()
        if not clean_body:
            raise ValidationError("Message text cannot be empty.")

        role = user_doc["role"]
        recipient_id = str(conv_doc["faculty_id"] if role == "student" else conv_doc["student_id"])
        msg, deduped = self._append_message(
            database,
            conv_doc,
            sender_id=str(user_doc["id"]),
            sender_name=str(user_doc.get("name") or user_doc["id"]),
            sender_role=role,
            recipient_id=recipient_id,
            body=clean_body,
            message_type="text",
            client_message_id=client_message_id,
        )
        if not deduped:
            project_title = str(project_doc.get("project_title") or project_doc.get("title") or "your project")
            sender_name = str(user_doc.get("name") or "Participant")
            if role == "student":
                notif_title = f"New message from {sender_name} regarding {project_title}."
            else:
                notif_title = "Your assigned faculty has responded to your message."
            self._create_notification(
                database,
                recipient_id=recipient_id,
                notif_type="mentor_connect_message",
                title=notif_title,
                message=clean_body[:160],
                project_id=str(conv_doc["project_id"]),
                dedup_key=f"mc_msg_notif_{msg['message_id']}",
                metadata={
                    "conversation_id": conv_doc["conversation_id"],
                    "message_id": msg["message_id"],
                    "project_title": project_title,
                },
            )
        return msg, deduped

    def mark_conversation_read(
        self,
        auth_uid: Optional[str],
        conversation_id: str,
        *,
        up_to_seq: Optional[int] = None,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """Mark unread messages addressed to the caller as read and reset unread counter."""
        database = self.db
        user_doc = self._resolve_auth_user(auth_uid, session_email=session_email)
        conv_doc, _project_doc, _is_active = self._authorize_conversation(database, user_doc, conversation_id)

        role = user_doc["role"]
        caller_ids = list(_collect_user_ids(user_doc))
        msg_filter: dict[str, Any] = {
            "conversation_id": str(conv_doc["conversation_id"]),
            "recipient_id": {"$in": caller_ids},
            "read_at": None,
        }
        if up_to_seq is not None:
            msg_filter["seq"] = {"$lte": int(up_to_seq)}

        now_iso = _utc_iso()
        res = database[Config.MONGODB_COLLECTION_MC_MESSAGES].update_many(
            msg_filter, {"$set": {"read_at": now_iso}}
        )
        unread_field = "unread_faculty" if role in FACULTY_ROLES else "unread_student"
        remaining = database[Config.MONGODB_COLLECTION_MC_MESSAGES].count_documents(
            {
                "conversation_id": str(conv_doc["conversation_id"]),
                "recipient_id": {"$in": caller_ids},
                "read_at": None,
            }
        )
        database[Config.MONGODB_COLLECTION_MC_CONVERSATIONS].update_one(
            {"conversation_id": str(conv_doc["conversation_id"])},
            {"$set": {unread_field: int(remaining), "updated_at": now_iso}},
        )
        return {"marked_read": int(res.modified_count), "unread_count": int(remaining), "read_at": now_iso}

    def upload_attachments_and_send(
        self,
        auth_uid: Optional[str],
        conversation_id: str,
        *,
        files: list[tuple[str, Optional[str], bytes]],
        body: str = "",
        client_message_id: Optional[str] = None,
        revises_document_id: Optional[str] = None,
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """Validate, store in GridFS, persist metadata, and post an attachment message.

        Includes full orphan cleanup if any file fails validation or persistence.
        """
        database = self.db
        user_doc = self._resolve_auth_user(auth_uid, session_email=session_email)
        conv_doc, project_doc, _is_active = self._authorize_conversation(
            database, user_doc, conversation_id, require_active_assignment=True
        )
        max_count = int(getattr(Config, "MENTOR_CONNECT_MAX_ATTACHMENTS_PER_MESSAGE", 5))
        if not files:
            raise ValidationError("Please select at least one file to upload.")
        if len(files) > max_count:
            raise ValidationError(f"Maximum {max_count} attachments are allowed per message.")

        # Validate ALL files BEFORE writing any bytes to GridFS
        validated_files: list[dict[str, Any]] = []
        for raw_name, declared_mime, content in files:
            display_name = _sanitize_display_filename(raw_name)
            ext = os.path.splitext(display_name)[1].lower()
            canonical_mime = _validate_file_content(ext, content, declared_mime)
            safe_name = secure_filename(display_name) or f"file{ext}"
            checksum = hashlib.sha256(content).hexdigest()
            validated_files.append({
                "original_filename": display_name,
                "safe_filename": safe_name,
                "extension": ext,
                "mime_type": canonical_mime,
                "file_size": len(content),
                "checksum": checksum,
                "content": content,
            })

        # Handle optional revision linkage (must belong to same conversation & project)
        base_version = 1
        clean_revises_id = str(revises_document_id or "").strip() or None
        if clean_revises_id:
            prev_doc = database[Config.MONGODB_COLLECTION_MC_DOCUMENTS].find_one(
                {
                    "document_id": clean_revises_id,
                    "conversation_id": str(conv_doc["conversation_id"]),
                    "project_id": str(conv_doc["project_id"]),
                }
            )
            if prev_doc is None:
                raise NotFoundError("Original document to revise was not found in this conversation.")
            base_version = int(prev_doc.get("version") or 1) + 1

        fs = self._get_fs(database)
        doc_col = database[Config.MONGODB_COLLECTION_MC_DOCUMENTS]
        stored_gridfs_ids: list[Any] = []
        stored_doc_ids: list[str] = []
        attachment_summaries: list[dict[str, Any]] = []
        now_iso = _utc_iso()
        role = user_doc["role"]

        try:
            for item in validated_files:
                doc_id = f"mc_doc_{uuid.uuid4().hex[:12]}"
                storage_oid = fs.put(
                    item["content"],
                    filename=f"{doc_id}_{item['safe_filename']}",
                    content_type=item["mime_type"],
                    metadata={
                        "document_id": doc_id,
                        "conversation_id": conv_doc["conversation_id"],
                        "project_id": conv_doc["project_id"],
                        "uploaded_by": user_doc["id"],
                        "checksum": item["checksum"],
                    },
                )
                stored_gridfs_ids.append(storage_oid)
                doc_meta = {
                    "document_id": doc_id,
                    "storage_id": str(storage_oid),
                    "original_filename": item["original_filename"],
                    "safe_filename": item["safe_filename"],
                    "extension": item["extension"],
                    "mime_type": item["mime_type"],
                    "file_size": item["file_size"],
                    "checksum": item["checksum"],
                    "uploaded_by": str(user_doc["id"]),
                    "uploaded_by_name": str(user_doc.get("name") or user_doc["id"]),
                    "uploader_role": "faculty" if role in FACULTY_ROLES else "student",
                    "conversation_id": str(conv_doc["conversation_id"]),
                    "project_id": str(conv_doc["project_id"]),
                    "student_id": str(conv_doc["student_id"]),
                    "faculty_id": str(conv_doc["faculty_id"]),
                    "review_status": "submitted",
                    "latest_review_comment": None,
                    "latest_reviewed_by": None,
                    "latest_reviewed_at": None,
                    "version": base_version,
                    "revises_document_id": clean_revises_id,
                    "uploaded_at": now_iso,
                }
                doc_col.insert_one(doc_meta)
                stored_doc_ids.append(doc_id)
                attachment_summaries.append({
                    "document_id": doc_id,
                    "original_filename": item["original_filename"],
                    "extension": item["extension"],
                    "mime_type": item["mime_type"],
                    "file_size": item["file_size"],
                    "checksum": item["checksum"],
                    "review_status": "submitted",
                    "version": base_version,
                    "revises_document_id": clean_revises_id,
                    "uploaded_at": now_iso,
                    "can_preview": item["extension"] in SAFE_INLINE_PREVIEW_EXTS,
                })

            recipient_id = str(conv_doc["faculty_id"] if role == "student" else conv_doc["student_id"])
            msg, _deduped = self._append_message(
                database,
                conv_doc,
                sender_id=str(user_doc["id"]),
                sender_name=str(user_doc.get("name") or user_doc["id"]),
                sender_role=role,
                recipient_id=recipient_id,
                body=body,
                message_type="attachment",
                client_message_id=client_message_id,
                attachments=attachment_summaries,
            )
            self._create_notification(
                database,
                recipient_id=recipient_id,
                notif_type="mentor_connect_document",
                title=(
                    f"Revised document shared by {user_doc.get('name') or 'Participant'}"
                    if clean_revises_id
                    else f"Document shared by {user_doc.get('name') or 'Participant'}"
                ),
                message=f"{len(attachment_summaries)} file(s): {', '.join(a['original_filename'] for a in attachment_summaries[:2])}",
                project_id=str(conv_doc["project_id"]),
                dedup_key=f"mc_doc_notif_{msg['message_id']}",
                metadata={
                    "conversation_id": conv_doc["conversation_id"],
                    "message_id": msg["message_id"],
                    "document_ids": stored_doc_ids,
                },
            )
            return {"message": msg, "attachments": attachment_summaries}
        except Exception:
            # Cleanup orphaned GridFS blobs and metadata records on any failure
            for gid in stored_gridfs_ids:
                try:
                    fs.delete(gid)
                except Exception:
                    pass
            if stored_doc_ids:
                try:
                    doc_col.delete_many({"document_id": {"$in": stored_doc_ids}})
                except Exception:
                    pass
            raise

    def get_document_metadata(
        self, auth_uid: Optional[str], document_id: str, *, session_email: Optional[str] = None
    ) -> dict[str, Any]:
        database = self.db
        user_doc = self._resolve_auth_user(auth_uid, session_email=session_email)
        doc_raw = database[Config.MONGODB_COLLECTION_MC_DOCUMENTS].find_one(
            {"document_id": str(document_id).strip()}
        )
        if doc_raw is None:
            raise NotFoundError("Document not found.")
        doc = serialize_doc(doc_raw)
        self._authorize_conversation(database, user_doc, str(doc["conversation_id"]))
        doc["can_preview"] = doc.get("extension") in SAFE_INLINE_PREVIEW_EXTS
        return doc

    def get_document_stream(
        self, auth_uid: Optional[str], document_id: str, *, session_email: Optional[str] = None
    ) -> tuple[dict[str, Any], bytes]:
        """Authorize ownership & live faculty assignment, then fetch bytes from GridFS."""
        doc = self.get_document_metadata(auth_uid, document_id, session_email=session_email)
        fs = self._get_fs(self.db)
        storage_id = str(doc.get("storage_id") or "")
        grid_key: Any = ObjectId(storage_id) if ObjectId.is_valid(storage_id) else storage_id
        if not fs.exists(grid_key):
            raise NotFoundError("Stored file binary could not be located in MongoDB GridFS.")
        grid_out = fs.get(grid_key)
        return doc, grid_out.read()

    def submit_document_review(
        self,
        auth_uid: Optional[str],
        document_id: str,
        *,
        status: str,
        comments: str = "",
        session_email: Optional[str] = None,
    ) -> dict[str, Any]:
        """Faculty-only review & status update with append-only history.

        Does NOT automatically mark any project milestone as completed.
        """
        database = self.db
        user_doc = self._resolve_auth_user(auth_uid, session_email=session_email)
        self._reject_admin_private_access(user_doc)
        if user_doc["role"] not in FACULTY_ROLES:
            raise ForbiddenError("Only the assigned faculty advisor may review submitted documents.")

        clean_status = str(status or "").strip().lower()
        if clean_status not in REVIEW_STATUSES:
            raise ValidationError(
                f"Invalid review status '{status}'. Allowed: {', '.join(sorted(REVIEW_STATUSES))}."
            )

        doc_col = database[Config.MONGODB_COLLECTION_MC_DOCUMENTS]
        doc_raw = doc_col.find_one({"document_id": str(document_id).strip()})
        if doc_raw is None:
            raise NotFoundError("Document not found.")
        doc = serialize_doc(doc_raw)
        conv_doc, project_doc, _is_active = self._authorize_conversation(
            database, user_doc, str(doc["conversation_id"]), require_faculty=True
        )

        prev_status = str(doc.get("review_status") or "submitted")
        now_iso = _utc_iso()
        clean_comments = str(comments or "").strip()[:2000]
        if clean_status in ("changes_requested", "rejected") and not clean_comments:
            raise ValidationError("Please provide review comments explaining the requested changes or rejection.")

        review_doc = {
            "review_id": f"mc_rev_{uuid.uuid4().hex[:12]}",
            "document_id": str(doc["document_id"]),
            "conversation_id": str(conv_doc["conversation_id"]),
            "project_id": str(conv_doc["project_id"]),
            "student_id": str(doc["student_id"]),
            "reviewer_id": str(user_doc["id"]),
            "reviewer_name": str(user_doc.get("name") or user_doc["id"]),
            "previous_status": prev_status,
            "new_status": clean_status,
            "comments": clean_comments,
            "document_version": int(doc.get("version") or 1),
            "created_at": now_iso,
        }
        database[Config.MONGODB_COLLECTION_MC_REVIEWS].insert_one(review_doc)

        doc_col.update_one(
            {"document_id": str(doc["document_id"])},
            {
                "$set": {
                    "review_status": clean_status,
                    "latest_review_comment": clean_comments,
                    "latest_reviewed_by": str(user_doc["id"]),
                    "latest_reviewed_by_name": str(user_doc.get("name") or user_doc["id"]),
                    "latest_reviewed_at": now_iso,
                }
            },
        )
        updated_doc = serialize_doc(doc_col.find_one({"document_id": str(doc["document_id"])}))
        review_ser = serialize_doc(review_doc)

        # Post traceable review update card inside conversation
        label = clean_status.replace("_", " ").title()
        msg_body = clean_comments or f"Updated review status for {doc['original_filename']} to {label}."
        msg, _ = self._append_message(
            database,
            conv_doc,
            sender_id=str(user_doc["id"]),
            sender_name=str(user_doc.get("name") or user_doc["id"]),
            sender_role=user_doc["role"],
            recipient_id=str(conv_doc["student_id"]),
            body=msg_body,
            message_type="review_update",
            review_snapshot={
                "review_id": review_ser["review_id"],
                "document_id": doc["document_id"],
                "original_filename": doc["original_filename"],
                "previous_status": prev_status,
                "new_status": clean_status,
                "comments": clean_comments,
                "reviewer_name": review_ser["reviewer_name"],
                "created_at": now_iso,
            },
        )
        self._create_notification(
            database,
            recipient_id=str(conv_doc["student_id"]),
            notif_type="mentor_connect_review",
            title=f"Document {label}: {doc['original_filename']}",
            message=clean_comments[:180] or f"Your document was marked {label}.",
            project_id=str(conv_doc["project_id"]),
            metadata={
                "conversation_id": conv_doc["conversation_id"],
                "document_id": doc["document_id"],
                "review_id": review_ser["review_id"],
                "new_status": clean_status,
                "project_title": project_doc.get("project_title") or project_doc.get("title"),
            },
        )
        return {"document": updated_doc, "review": review_ser, "message": msg}

    def get_document_review_history(
        self, auth_uid: Optional[str], document_id: str, *, session_email: Optional[str] = None
    ) -> list[dict[str, Any]]:
        database = self.db
        self.get_document_metadata(auth_uid, document_id, session_email=session_email)
        items = list(
            database[Config.MONGODB_COLLECTION_MC_REVIEWS]
            .find({"document_id": str(document_id).strip()})
            .sort("created_at", -1)
        )
        return serialize_docs(items)

    def create_reminder(
        self,
        auth_uid: Optional[str],
        conversation_id: str,
        *,
        title: str,
        description: str = "",
        reminder_type: str = "general",
        due_date: Optional[str] = None,
        milestone_id: Optional[str] = None,
        task_id: Optional[str] = None,
        dedup_key: Optional[str] = None,
        session_email: Optional[str] = None,
    ) -> tuple[dict[str, Any], bool]:
        """Create a project-specific faculty deadline reminder (never alters deadlines automatically)."""
        database = self.db
        user_doc = self._resolve_auth_user(auth_uid, session_email=session_email)
        conv_doc, project_doc, _is_active = self._authorize_conversation(
            database, user_doc, conversation_id, require_faculty=True
        )
        clean_title = str(title or "").strip()[:180]
        if not clean_title:
            raise ValidationError("Reminder title is required.")
        clean_type = str(reminder_type or "general").strip().lower()
        if clean_type not in REMINDER_TYPES:
            clean_type = "general"

        pid = str(conv_doc["project_id"])
        linked_milestone_title = None
        if milestone_id:
            m_raw = database[Config.MONGODB_COLLECTION_MILESTONES].find_one(
                {"project_id": pid, "$or": [{"milestone_id": str(milestone_id)}, {"id": str(milestone_id)}]}
            )
            if m_raw is not None:
                linked_milestone_title = str(m_raw.get("title") or "")
                due_date = due_date or m_raw.get("deadline") or m_raw.get("due_date")

        linked_task_title = None
        if task_id:
            t_raw = database[Config.MONGODB_COLLECTION_TASKS].find_one(
                {"project_id": pid, "$or": [{"task_id": str(task_id)}, {"id": str(task_id)}]}
            )
            if t_raw is not None:
                linked_task_title = str(t_raw.get("title") or "")
                due_date = due_date or t_raw.get("due_date") or t_raw.get("deadline")

        rem_col = database[Config.MONGODB_COLLECTION_MC_REMINDERS]
        clean_dedup = str(dedup_key or "").strip()[:160] or None
        if clean_dedup:
            existing = rem_col.find_one({"dedup_key": clean_dedup})
            if existing is not None:
                return serialize_doc(existing), True

        now_iso = _utc_iso()
        rem_doc: dict[str, Any] = {
            "reminder_id": f"mc_rem_{uuid.uuid4().hex[:12]}",
            "conversation_id": str(conv_doc["conversation_id"]),
            "project_id": pid,
            "project_title": str(project_doc.get("project_title") or project_doc.get("title") or "Project"),
            "student_id": str(conv_doc["student_id"]),
            "faculty_id": str(user_doc["id"]),
            "faculty_name": str(user_doc.get("name") or user_doc["id"]),
            "title": clean_title,
            "description": str(description or "").strip()[:1500],
            "reminder_type": clean_type,
            "milestone_id": str(milestone_id) if milestone_id else None,
            "milestone_title": linked_milestone_title,
            "task_id": str(task_id) if task_id else None,
            "task_title": linked_task_title,
            "due_date": str(due_date).strip()[:40] if due_date else None,
            "status": "pending",
            "acknowledged_at": None,
            "acknowledged_by": None,
            "created_at": now_iso,
        }
        if clean_dedup:
            rem_doc["dedup_key"] = clean_dedup

        try:
            rem_col.insert_one(rem_doc)
        except DuplicateKeyError:
            if clean_dedup:
                existing = rem_col.find_one({"dedup_key": clean_dedup})
                if existing is not None:
                    return serialize_doc(existing), True
            raise

        rem_ser = serialize_doc(rem_doc)
        self._append_message(
            database,
            conv_doc,
            sender_id=str(user_doc["id"]),
            sender_name=str(user_doc.get("name") or user_doc["id"]),
            sender_role=user_doc["role"],
            recipient_id=str(conv_doc["student_id"]),
            body=rem_ser["description"] or clean_title,
            message_type="reminder",
            reminder_id=rem_ser["reminder_id"],
            reminder_snapshot=rem_ser,
        )
        self._create_notification(
            database,
            recipient_id=str(conv_doc["student_id"]),
            notif_type="mentor_connect_reminder",
            title=f"Reminder: {clean_title}",
            message=(rem_ser["description"] or f"Due: {rem_ser['due_date'] or 'See details'}")[:180],
            project_id=pid,
            dedup_key=f"notif_{clean_dedup}" if clean_dedup else None,
            metadata={
                "conversation_id": conv_doc["conversation_id"],
                "reminder_id": rem_ser["reminder_id"],
                "due_date": rem_ser["due_date"],
            },
        )
        return rem_ser, False

    def acknowledge_reminder(
        self, auth_uid: Optional[str], reminder_id: str, *, session_email: Optional[str] = None
    ) -> dict[str, Any]:
        database = self.db
        user_doc = self._resolve_auth_user(auth_uid, session_email=session_email)
        rem_col = database[Config.MONGODB_COLLECTION_MC_REMINDERS]
        raw = rem_col.find_one({"reminder_id": str(reminder_id).strip()})
        if raw is None:
            raise NotFoundError("Reminder not found.")
        rem = serialize_doc(raw)
        conv_doc, _proj, _is_active = self._authorize_conversation(
            database, user_doc, str(rem["conversation_id"]), require_student=True
        )
        now_iso = _utc_iso()
        rem_col.update_one(
            {"reminder_id": str(reminder_id).strip()},
            {"$set": {"status": "acknowledged", "acknowledged_at": now_iso, "acknowledged_by": str(user_doc["id"])}},
        )
        updated = serialize_doc(rem_col.find_one({"reminder_id": str(reminder_id).strip()}))
        # Notify currently assigned faculty only if conversation is still active
        if _is_active:
            self._create_notification(
                database,
                recipient_id=str(conv_doc["faculty_id"]),
                notif_type="mentor_connect_reminder_ack",
                title=f"Reminder acknowledged: {rem['title']}",
                message=f"{user_doc.get('name') or 'Student'} acknowledged this reminder.",
                project_id=str(conv_doc["project_id"]),
                metadata={"conversation_id": conv_doc["conversation_id"], "reminder_id": rem["reminder_id"]},
            )
        return updated

    def list_reminders(
        self, auth_uid: Optional[str], *, conversation_id: Optional[str] = None, session_email: Optional[str] = None
    ) -> list[dict[str, Any]]:
        database = self.db
        user_doc = self._resolve_auth_user(auth_uid, session_email=session_email)
        self._reject_admin_private_access(user_doc)

        if conversation_id:
            self._authorize_conversation(database, user_doc, conversation_id)
            items = list(
                database[Config.MONGODB_COLLECTION_MC_REMINDERS]
                .find({"conversation_id": str(conversation_id).strip()})
                .sort("created_at", -1)
            )
            return serialize_docs(items)

        role = user_doc["role"]
        caller_ids = list(_collect_user_ids(user_doc))
        if role in FACULTY_ROLES:
            raw_list = list(
                database[Config.MONGODB_COLLECTION_MC_REMINDERS]
                .find({"faculty_id": {"$in": caller_ids}})
                .sort("created_at", -1)
            )
            # Filter out reassigned-away projects!
            allowed = []
            for r in raw_list:
                r_ser = serialize_doc(r)
                p = self._find_project(database, r_ser.get("project_id"))
                if p is not None and self._is_faculty_currently_assigned(database, p, user_doc):
                    allowed.append(r_ser)
            return allowed
        if role == "student":
            raw_list = list(
                database[Config.MONGODB_COLLECTION_MC_REMINDERS]
                .find({"student_id": {"$in": caller_ids}})
                .sort("created_at", -1)
            )
            return serialize_docs(raw_list)
        raise ForbiddenError("Your role does not have access to reminders.")

    def list_notifications(
        self, auth_uid: Optional[str], *, unread_only: bool = False, session_email: Optional[str] = None
    ) -> dict[str, Any]:
        database = self.db
        user_doc = self._resolve_auth_user(auth_uid, session_email=session_email)
        caller_ids = list(_collect_user_ids(user_doc))
        query: dict[str, Any] = {"user_id": {"$in": caller_ids}}
        if unread_only:
            query["$or"] = [{"read": False}, {"is_read": False}]
        items = list(
            database[Config.MONGODB_COLLECTION_NOTIFICATIONS].find(query).sort("created_at", -1).limit(50)
        )
        unread_count = database[Config.MONGODB_COLLECTION_NOTIFICATIONS].count_documents(
            {"user_id": {"$in": caller_ids}, "read": {"$ne": True}}
        )
        return {"notifications": serialize_docs(items), "unread_count": int(unread_count)}

    def mark_notification_read(
        self, auth_uid: Optional[str], notification_id: str, *, session_email: Optional[str] = None
    ) -> dict[str, Any]:
        database = self.db
        user_doc = self._resolve_auth_user(auth_uid, session_email=session_email)
        caller_ids = list(_collect_user_ids(user_doc))
        res = database[Config.MONGODB_COLLECTION_NOTIFICATIONS].update_one(
            {
                "notification_id": str(notification_id).strip(),
                "$or": [{"user_id": {"$in": caller_ids}}, {"student_id": {"$in": caller_ids}}],
            },
            {"$set": {"unread": False, "read": True, "is_read": True, "read_at": _utc_iso()}},
        )
        if res.matched_count == 0:
            raise NotFoundError("Notification not found.")
        return {"marked_read": True, "notification_id": notification_id}

    def list_project_milestones_and_tasks(
        self, auth_uid: Optional[str], conversation_id: str, *, session_email: Optional[str] = None
    ) -> dict[str, Any]:
        """Return project milestones & tasks for linking faculty reminders (no LLM call)."""
        database = self.db
        user_doc = self._resolve_auth_user(auth_uid, session_email=session_email)
        conv_doc, _proj, _is_active = self._authorize_conversation(database, user_doc, conversation_id)
        pid = str(conv_doc["project_id"])
        milestones = serialize_docs(
            list(
                database[Config.MONGODB_COLLECTION_MILESTONES]
                .find({"project_id": pid}, {"milestone_id": 1, "id": 1, "title": 1, "status": 1, "deadline": 1, "due_date": 1})
                .sort("created_at", 1)
                .limit(50)
            )
        )
        tasks = serialize_docs(
            list(
                database[Config.MONGODB_COLLECTION_TASKS]
                .find({"project_id": pid}, {"task_id": 1, "id": 1, "title": 1, "status": 1, "due_date": 1, "deadline": 1})
                .sort("created_at", 1)
                .limit(100)
            )
        )
        return {"milestones": milestones, "tasks": tasks}
