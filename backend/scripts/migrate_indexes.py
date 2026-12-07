"""
Safe MongoDB Atlas Index Migration Utility for `academic_mentor`.
Default mode is strictly read-only dry-run.
Pass `--apply` ONLY after explicit approval to migrate `documents` and `tasks`:
  1. Validates target database is `academic_mentor`.
  2. Rechecks duplicate, missing, null, and invalid `id` values before any mutation.
  3. Creates and verifies unique `id_1` index (`key=[('id', 1)], unique=True`) BEFORE dropping legacy indexes.
  4. Restricts operations strictly to `documents` and `tasks` (never calls `init_mongo_indexes()`).
  5. Stops immediately on any failure and preserves existing indexes if creation/verification fails.
"""

import argparse
import os
import sys
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

# Ensure backend directory is on sys.path
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from config import Config, sanitize_sensitive_text
from services.mongodb_service import get_mongo_db

EXPECTED_DATABASE_NAME = "academic_mentor"
TARGET_COLLECTION_LEGACY_FIELDS = {
    Config.MONGODB_COLLECTION_DOCUMENTS: "document_id",
    Config.MONGODB_COLLECTION_TASKS: "task_id",
}


def validate_target_database(database: Any, using_default_config: bool = False) -> None:
    """Validates that operations strictly target the `academic_mentor` database."""
    if using_default_config and Config.MONGODB_DATABASE != EXPECTED_DATABASE_NAME:
        raise ValueError(
            f"Refusing migration: Config.MONGODB_DATABASE is '{Config.MONGODB_DATABASE}', "
            f"expected '{EXPECTED_DATABASE_NAME}'."
        )
    if database is None:
        raise RuntimeError("MongoDB database is unavailable.")

    db_name = getattr(database, "name", None)
    if db_name != EXPECTED_DATABASE_NAME:
        raise ValueError(
            f"Refusing migration on database '{db_name}'; "
            f"target database must be '{EXPECTED_DATABASE_NAME}'."
        )


def check_collection_id_integrity(col: Any) -> Dict[str, Any]:
    """
    Performs a read-only scan of `id` field integrity across all documents in a collection.
    Detects missing, null, invalid, and duplicate `id` values.
    """
    total_docs = 0
    missing_count = 0
    null_count = 0
    invalid_count = 0
    id_counts: Counter = Counter()

    for doc in col.find({}, {"id": 1}):
        total_docs += 1
        if "id" not in doc:
            missing_count += 1
            continue

        val = doc["id"]
        if val is None:
            null_count += 1
            continue

        if isinstance(val, bool) or not isinstance(val, (str, int)) or (isinstance(val, str) and not val.strip()):
            invalid_count += 1
            continue

        id_counts[(type(val).__name__, val)] += 1

    duplicate_groups = sum(1 for count in id_counts.values() if count > 1)
    is_clean = (
        missing_count == 0
        and null_count == 0
        and invalid_count == 0
        and duplicate_groups == 0
    )

    return {
        "total_docs": total_docs,
        "missing_ids": missing_count,
        "null_ids": null_count,
        "invalid_ids": invalid_count,
        "duplicate_groups": duplicate_groups,
        "clean": is_clean,
    }


def analyze_collection_indexes(
    index_info: Dict[str, Any], legacy_field: str
) -> Dict[str, Any]:
    """
    Inspects index definitions by field key and uniqueness rather than index name alone.
    """
    valid_unique_id_indexes: List[str] = []
    conflicting_id_indexes: List[str] = []
    legacy_indexes: List[str] = []

    for idx_name, meta in index_info.items():
        keys = list(meta.get("key") or [])
        is_unique = bool(meta.get("unique", False))

        if keys == [("id", 1)]:
            if is_unique:
                valid_unique_id_indexes.append(idx_name)
            else:
                conflicting_id_indexes.append(idx_name)
        elif idx_name == "id_1":
            # An index named `id_1` whose key or uniqueness does not match expected schema
            conflicting_id_indexes.append(idx_name)

        if keys == [(legacy_field, 1)] or idx_name == f"{legacy_field}_1":
            if idx_name not in legacy_indexes:
                legacy_indexes.append(idx_name)

    return {
        "valid_unique_id_indexes": valid_unique_id_indexes,
        "conflicting_id_indexes": conflicting_id_indexes,
        "legacy_indexes": legacy_indexes,
    }


def inspect_and_migrate_indexes(
    db: Any = None, apply_changes: bool = False
) -> Dict[str, Any]:
    """
    Inspects `academic_mentor.documents` and `academic_mentor.tasks` indexes and IDs.
    - When `apply_changes=False` (default): strictly read-only dry-run.
    - When `apply_changes=True`: re-validates DB & IDs, creates & verifies unique `id_1`
      before dropping legacy indexes, and halts immediately if any step fails.
    """
    using_default = db is None
    if using_default and Config.MONGODB_DATABASE != EXPECTED_DATABASE_NAME:
        raise ValueError(
            f"Refusing migration: Config.MONGODB_DATABASE is '{Config.MONGODB_DATABASE}', "
            f"expected '{EXPECTED_DATABASE_NAME}'."
        )

    database = db if db is not None else get_mongo_db()
    validate_target_database(database, using_default_config=using_default)

    integrity_report: Dict[str, Dict[str, Any]] = {}
    index_analysis: Dict[str, Dict[str, Any]] = {}
    planned_actions: List[Tuple[str, str, str]] = []
    conflicts: List[str] = []

    for col_name, legacy_field in TARGET_COLLECTION_LEGACY_FIELDS.items():
        col = database[col_name]
        integrity = check_collection_id_integrity(col)
        integrity_report[col_name] = integrity
        if not integrity["clean"]:
            conflicts.append(
                f"{col_name}: integrity check failed "
                f"(missing={integrity['missing_ids']}, null={integrity['null_ids']}, "
                f"invalid={integrity['invalid_ids']}, duplicate_groups={integrity['duplicate_groups']})"
            )

        idx_info = col.index_information()
        analysis = analyze_collection_indexes(idx_info, legacy_field)
        index_analysis[col_name] = analysis

        if analysis["conflicting_id_indexes"]:
            conflicts.append(
                f"{col_name}: conflicting non-unique or malformed id index(es): "
                f"{', '.join(analysis['conflicting_id_indexes'])}"
            )

        if not analysis["valid_unique_id_indexes"]:
            planned_actions.append(
                ("create_unique_id_index", col_name, "id_1 (key=[('id', 1)], unique=True)")
            )
        for legacy_name in analysis["legacy_indexes"]:
            planned_actions.append(("drop_legacy_index", col_name, legacy_name))

    if not apply_changes:
        return {
            "database": database.name,
            "dry_run": True,
            "integrity": integrity_report,
            "index_analysis": index_analysis,
            "conflicts": conflicts,
            "planned_actions": planned_actions,
            "applied_actions": [],
        }

    if conflicts:
        raise ValueError(
            "Migration aborted before any index modification due to pre-flight validation errors: "
            + "; ".join(conflicts)
        )

    applied_actions: List[Tuple[str, str, str]] = []
    for col_name, legacy_field in TARGET_COLLECTION_LEGACY_FIELDS.items():
        col = database[col_name]
        analysis = index_analysis[col_name]

        # 1. Create and verify unique `id` index BEFORE dropping any legacy index
        if not analysis["valid_unique_id_indexes"]:
            col.create_index([("id", 1)], unique=True, background=True)
            post_create_info = col.index_information()
            post_create_analysis = analyze_collection_indexes(post_create_info, legacy_field)
            if not post_create_analysis["valid_unique_id_indexes"]:
                raise RuntimeError(
                    f"Verification failed on {col_name}: unique index on [('id', 1)] "
                    f"was not present or not unique after create_index. Existing legacy indexes preserved."
                )
            applied_actions.append(
                ("create_unique_id_index", col_name, post_create_analysis["valid_unique_id_indexes"][0])
            )

        # 2. Only drop legacy indexes after unique `id` index is verified
        for legacy_name in analysis["legacy_indexes"]:
            col.drop_index(legacy_name)
            post_drop_info = col.index_information()
            if legacy_name in post_drop_info:
                raise RuntimeError(
                    f"Verification failed on {col_name}: legacy index '{legacy_name}' still exists after drop_index."
                )
            post_drop_analysis = analyze_collection_indexes(post_drop_info, legacy_field)
            if not post_drop_analysis["valid_unique_id_indexes"]:
                raise RuntimeError(
                    f"Verification failed on {col_name}: unique [('id', 1)] index missing after dropping '{legacy_name}'."
                )
            applied_actions.append(("drop_legacy_index", col_name, legacy_name))

    return {
        "database": database.name,
        "dry_run": False,
        "integrity": integrity_report,
        "index_analysis": index_analysis,
        "conflicts": [],
        "planned_actions": planned_actions,
        "applied_actions": applied_actions,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect or migrate conflicting MongoDB Atlas indexes in academic_mentor (documents & tasks only)."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Read-only inspection and plan output (default).",
    )
    mode_group.add_argument(
        "--apply",
        action="store_true",
        help="Execute index create/drop operations after validation.",
    )
    args = parser.parse_args()

    apply_mode = bool(args.apply)
    mode_label = "APPLY" if apply_mode else "DRY-RUN (read-only)"
    print(f"=== AETHERIS MongoDB Index Migration ({mode_label}) ===")

    try:
        result = inspect_and_migrate_indexes(apply_changes=apply_mode)
    except Exception as exc:
        print(f"  [ERROR] Migration halted: {sanitize_sensitive_text(str(exc))}", file=sys.stderr)
        return 1

    print(f"Target Database: {result['database']}")
    for col_name, stats in result["integrity"].items():
        print(
            f"  [INTEGRITY] {col_name}: total={stats['total_docs']}, "
            f"missing={stats['missing_ids']}, null={stats['null_ids']}, "
            f"invalid={stats['invalid_ids']}, duplicate_groups={stats['duplicate_groups']}"
        )

    if result["conflicts"]:
        for conflict in result["conflicts"]:
            print(f"  [CONFLICT] {conflict}")

    actions = result["applied_actions"] if apply_mode else result["planned_actions"]
    prefix = "[APPLIED]" if apply_mode else "[PLANNED]"
    if not actions:
        print("No index modifications required; documents and tasks indexes are aligned.")
    else:
        for op, col_name, detail in actions:
            print(f"  {prefix} {op} on {result['database']}.{col_name}: {detail}")

    return 1 if result["conflicts"] else 0


if __name__ == "__main__":
    sys.exit(main())
