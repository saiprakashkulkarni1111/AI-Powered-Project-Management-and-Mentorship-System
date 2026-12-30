"""
Non-destructive backward-compatibility migration script for pre-Milestone-4 student accounts.

Usage (dry-run by default — NEVER mutates the database unless `--apply` is passed):
    python backend/scripts/migrate_onboarding_compatibility.py
    python backend/scripts/migrate_onboarding_compatibility.py --apply

Only touches student documents in `users` that are missing BOTH `onboarding_required`
and `onboarding_status`. Never overwrites existing accounts, project data, assessment history,
or newly registered Milestone 4 student accounts.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import os
import sys

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from config import Config  # noqa: E402
from services.mongodb_service import get_mongo_db  # noqa: E402


def run_migration(*, apply: bool = False, db=None) -> dict:
    database = db if db is not None else get_mongo_db()
    if database is None:
        raise ConnectionError("MongoDB Atlas unavailable.")

    users_col = database[Config.MONGODB_COLLECTION_USERS]
    query = {
        "role": {"$in": ["student", None]},
        "onboarding_required": {"$exists": False},
        "onboarding_status": {"$exists": False},
    }
    candidates = list(users_col.find(query, {"_id": 1, "id": 1, "email": 1, "skills": 1}))
    summary = {
        "database": getattr(database, "name", "unknown"),
        "mode": "apply" if apply else "dry_run",
        "eligible_legacy_students": len(candidates),
        "modified_count": 0,
    }

    if not apply or not candidates:
        return summary

    now_iso = datetime.now(timezone.utc).isoformat()
    modified = 0
    for doc in candidates:
        existing_skills = list(doc.get("skills") or [])
        res = users_col.update_one(
            {
                "_id": doc["_id"],
                "onboarding_required": {"$exists": False},
                "onboarding_status": {"$exists": False},
            },
            {
                "$set": {
                    "onboarding_required": False,
                    "onboarding_completed": True,
                    "onboarding_status": "completed",
                    "onboarding_legacy_grandfathered": True,
                    "selected_technologies": existing_skills,
                    "updated_at": now_iso,
                }
            },
        )
        modified += res.modified_count
    summary["modified_count"] = modified
    return summary


def main():
    parser = argparse.ArgumentParser(description="Grandfather pre-Milestone-4 students safely (dry-run by default).")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Explicitly apply changes to MongoDB. Without this flag, runs in dry-run mode.",
    )
    args = parser.parse_args()
    result = run_migration(apply=args.apply)
    print(f"[Migration] database={result['database']} mode={result['mode']} "
          f"eligible={result['eligible_legacy_students']} modified={result['modified_count']}")
    if not args.apply:
        print("Dry-run complete. Re-run with --apply after explicit approval to persist changes.")


if __name__ == "__main__":
    main()
