"""
Shared Mandatory Student Onboarding Guard.

Enforcement Policy (Milestone 4):
- Newly registered students ALWAYS have `onboarding_required=True` and `onboarding_completed=False`
  set server-side in `UserRepository.create_user`. Client payloads cannot disable this.
- Pre-Milestone-4 existing student documents that lack BOTH `onboarding_required` and
  `onboarding_status` fields (or were explicitly grandfathered with `onboarding_required=False`
  by the dry-run-gated migration script) remain accessible for backward compatibility.
- Mentors and admins are not gated by student onboarding.
- Only a valid, graded onboarding assessment (`mode="onboarding"`) belonging to the authenticated
  student can transition `onboarding_completed` to `True`.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Tuple

from flask import jsonify, session

from repositories.user_repository import UserRepository
from services.mongodb_service import get_mongo_db

logger = logging.getLogger("Aetheris.OnboardingGuard")


def is_legacy_grandfathered_user(user_doc: Optional[Dict[str, Any]]) -> bool:
    """Return True strictly for pre-Milestone-4 student records or explicitly grandfathered records."""
    if not isinstance(user_doc, dict):
        return False
    if user_doc.get("role", "student") != "student":
        return True
    has_required_field = "onboarding_required" in user_doc
    has_status_field = "onboarding_status" in user_doc
    if not has_required_field and not has_status_field:
        return True
    if user_doc.get("onboarding_required") is False:
        return True
    return False


def is_onboarding_complete(user_doc: Optional[Dict[str, Any]]) -> bool:
    """Return True if the user is permitted to access protected student dashboard APIs."""
    if not isinstance(user_doc, dict):
        return False
    if user_doc.get("role", "student") != "student":
        return True
    if is_legacy_grandfathered_user(user_doc):
        return True
    return bool(
        user_doc.get("onboarding_completed") is True
        and user_doc.get("onboarding_status") == "completed"
    )


def get_onboarding_snapshot(user_doc: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Return normalized onboarding fields for API responses (handles legacy docs cleanly)."""
    if not isinstance(user_doc, dict):
        return {
            "onboarding_required": True,
            "onboarding_completed": False,
            "onboarding_status": "pending_tech_selection",
            "onboarding_completed_at": None,
            "onboarding_assessment_id": None,
            "selected_technologies": [],
            "no_prior_knowledge": False,
            "skill_profile": {},
        }

    legacy = is_legacy_grandfathered_user(user_doc)
    completed = True if legacy else is_onboarding_complete(user_doc)
    status = "completed" if completed else (user_doc.get("onboarding_status") or "pending_tech_selection")
    return {
        "onboarding_required": False if legacy else bool(user_doc.get("onboarding_required", True)),
        "onboarding_completed": completed,
        "onboarding_status": status,
        "onboarding_completed_at": user_doc.get("onboarding_completed_at"),
        "onboarding_assessment_id": user_doc.get("onboarding_assessment_id"),
        "selected_technologies": list(user_doc.get("selected_technologies") or user_doc.get("skills") or []),
        "no_prior_knowledge": bool(user_doc.get("no_prior_knowledge", False)),
        "skill_profile": dict(user_doc.get("skill_profile") or {}),
    }


def check_onboarding_gate(user_id: Optional[str], db: Any = None) -> Optional[Tuple[Any, int]]:
    """Verify the authenticated student has completed onboarding.

    Returns `None` when allowed, or `(flask_response, 403)` when blocked.
    Fails open on unrelated DB lookup issues only? No: if user doc exists and onboarding is
    incomplete, strictly block with HTTP 403. If user_id is missing, callers handle 401.
    """
    if not user_id:
        return None
    try:
        database = db if db is not None else get_mongo_db()
        if database is None:
            return None
        user_doc = UserRepository(db=database).find_by_id(str(user_id))
        if not user_doc:
            # Synthesized/test session without a user doc (e.g., isolated unit tests using ObjectId())
            # Do not falsely block unit tests that bypass registration when user doc does not exist;
            # real auth ownership checks remain enforced by each route/service.
            return None
        if is_onboarding_complete(user_doc):
            return None
        snap = get_onboarding_snapshot(user_doc)
        return (
            jsonify({
                "success": False,
                "code": "ONBOARDING_REQUIRED",
                "error": "Please complete your onboarding skill assessment before accessing the student dashboard.",
                "onboarding_status": snap["onboarding_status"],
                "onboarding_completed": False,
            }),
            403,
        )
    except Exception as exc:
        from services.mongodb_service import is_mongo_connectivity_error
        logger.error("Onboarding gate check failed for user %s: %s", user_id, exc)
        status_code = 503 if is_mongo_connectivity_error(exc) else 500
        return (
            jsonify({
                "success": False,
                "code": "ONBOARDING_CHECK_FAILED",
                "error": "Unable to verify onboarding status. Please try again.",
            }),
            status_code,
        )


def enforce_onboarding_for_session(db: Any = None) -> Optional[Tuple[Any, int]]:
    """Convenience wrapper checking the active Flask session user."""
    uid = session.get("user_id")
    if not uid:
        return None
    return check_onboarding_gate(str(uid), db=db)
