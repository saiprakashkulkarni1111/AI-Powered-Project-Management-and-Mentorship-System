"""
Deterministic Progress Intelligence Helpers (Milestone 3).

Provides:
- Explainable 0-100 project health score + normalized factor breakdown + delta vs prior snapshot
- Real-data Recharts payload builders (planned vs actual curve, task distribution,
  weekly completions, timeline schedule, upcoming deadlines, health & velocity trends)
- Deduplicated historical progress snapshots stored in `progress_updates` (`record_type="snapshot"`)
- Predictive completion & schedule variance calculations with milestones-at-risk detection
- Team contribution & workload breakdown strictly from `team_profiles` and task assignments
- Circular & cross-project dependency validation + dependency bottleneck graph
- Read-only What-If delay scenario simulator (zero DB mutations)
- Unified chronological project activity feed from persisted MongoDB events
"""

from __future__ import annotations

from collections import deque
from datetime import date, datetime, timedelta, timezone
import hashlib
import logging
from typing import Any, Optional
import uuid

from config import Config
from db.mongo import serialize_doc, serialize_docs
from services.milestone_service import (
    ValidationError,
    _canonical_project_str,
    _resolve_project_members,
    format_date,
    parse_date_value,
    today_utc,
    utc_now,
)

logger = logging.getLogger("Aetheris.ProgressIntelligence")


def health_band_from_score(score: int) -> str:
    """Map numeric 0-100 health score to standard human-readable band."""
    if score >= 80:
        return "Healthy"
    if score >= 60:
        return "Needs attention"
    if score >= 40:
        return "At risk"
    return "Critical"


def sanitize_completion_evidence(raw_evidence: Any) -> Optional[dict[str, Any]]:
    """Normalize optional completion evidence without forcing external verification."""
    if raw_evidence is None:
        return None
    if isinstance(raw_evidence, str):
        text = raw_evidence.strip()
        if not text:
            return None
        if text.lower().startswith(("http://", "https://")):
            return {
                "repo_or_commit_url": text[:500],
                "testing_notes": "",
                "implementation_summary": "",
                "document_ref": "",
                "submitted_at": utc_now().isoformat(),
            }
        return {
            "repo_or_commit_url": "",
            "testing_notes": "",
            "implementation_summary": text[:1000],
            "document_ref": "",
            "submitted_at": utc_now().isoformat(),
        }
    if not isinstance(raw_evidence, dict):
        raise ValidationError("completion_evidence must be an object or string.")

    url = str(raw_evidence.get("repo_or_commit_url") or raw_evidence.get("url") or "").strip()
    if url and not url.lower().startswith(("http://", "https://")):
        raise ValidationError("Completion evidence repository/commit URL must start with http:// or https://.")

    testing_notes = str(raw_evidence.get("testing_notes") or "").strip()[:1500]
    impl_summary = str(raw_evidence.get("implementation_summary") or "").strip()[:1500]
    doc_ref = str(raw_evidence.get("document_ref") or "").strip()[:200]
    if not any([url, testing_notes, impl_summary, doc_ref]):
        return None

    return {
        "repo_or_commit_url": url[:500],
        "testing_notes": testing_notes,
        "implementation_summary": impl_summary,
        "document_ref": doc_ref,
        "submitted_at": str(raw_evidence.get("submitted_at") or utc_now().isoformat()),
    }


def _resolve_task_key_map(tasks: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    mapping: dict[str, dict[str, Any]] = {}
    for t in tasks:
        tid = str(t.get("id") or t.get("task_id") or t.get("_id") or "").strip()
        if tid:
            mapping[tid] = t
        title = str(t.get("title") or "").strip().lower()
        if title:
            mapping[title] = t
    return mapping


def validate_task_dependencies(
    db: Any,
    project_id: str,
    task_id: Optional[str],
    dependencies: Any,
    *,
    pid_filter: Any = None,
) -> list[str]:
    """Validate task dependency references exist in the same project and introduce no cycles."""
    if dependencies is None:
        return []
    if not isinstance(dependencies, list):
        raise ValidationError("dependencies must be a list of task IDs or titles.")

    clean_inputs = [str(d).strip() for d in dependencies if str(d).strip()]
    if not clean_inputs:
        return []

    query_filter = {"project_id": pid_filter if pid_filter is not None else str(project_id)}
    project_tasks = list(db["tasks"].find(query_filter))
    by_key = _resolve_task_key_map(project_tasks)

    current_id = str(task_id or "").strip()
    canonical_deps: list[str] = []
    seen: set[str] = set()

    for ref in clean_inputs:
        dep_doc = by_key.get(ref) or by_key.get(ref.lower())
        if not dep_doc:
            raise ValidationError(
                f"Dependency '{ref}' was not found inside project '{project_id}'. Cross-project or invalid references are not allowed."
            )
        dep_id = str(dep_doc.get("id") or dep_doc.get("task_id") or dep_doc.get("_id"))
        if current_id and dep_id == current_id:
            raise ValidationError("A task cannot depend on itself.")
        if dep_id not in seen:
            seen.add(dep_id)
            canonical_deps.append(dep_id)

    # Check circular dependencies via DFS from each prerequisite
    if current_id:
        adj: dict[str, list[str]] = {}
        for t in project_tasks:
            tid = str(t.get("id") or t.get("task_id") or t.get("_id"))
            t_deps = canonical_deps if tid == current_id else (t.get("dependencies") or [])
            resolved_ids: list[str] = []
            for d in t_deps:
                match = by_key.get(str(d).strip()) or by_key.get(str(d).strip().lower())
                if match:
                    resolved_ids.append(str(match.get("id") or match.get("task_id") or match.get("_id")))
            adj[tid] = resolved_ids
        adj.setdefault(current_id, canonical_deps)

        visiting: set[str] = set()
        visited: set[str] = set()

        def has_cycle(node: str) -> bool:
            if node in visiting:
                return True
            if node in visited:
                return False
            visiting.add(node)
            for nxt in adj.get(node, []):
                if has_cycle(nxt):
                    return True
            visiting.remove(node)
            visited.add(node)
            return False

        if has_cycle(current_id):
            raise ValidationError(
                "Circular task dependency detected; dependencies must form an acyclic graph."
            )

    return canonical_deps


def build_dependency_intelligence(
    enriched_tasks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute blocking relationships, dependent chains, bottlenecks, and cycle warnings."""
    by_key = _resolve_task_key_map(enriched_tasks)
    edges: list[dict[str, Any]] = []
    blocking_counts: dict[str, int] = {}
    blocked_by_map: dict[str, list[dict[str, Any]]] = {}
    blocks_map: dict[str, list[dict[str, Any]]] = {}
    adj: dict[str, list[str]] = {}

    for t in enriched_tasks:
        tid = t["id"]
        adj.setdefault(tid, [])
        for dep_ref in t.get("dependencies") or []:
            dep = by_key.get(str(dep_ref).strip()) or by_key.get(str(dep_ref).strip().lower())
            if not dep or dep["id"] == tid:
                continue
            dep_id = dep["id"]
            adj[tid].append(dep_id)
            is_blocking = dep["status"] != "Completed" and t["status"] != "Completed"
            edge = {
                "from_task_id": dep_id,
                "from_title": dep["title"],
                "from_status": dep["status"],
                "from_overdue": dep["is_overdue"],
                "to_task_id": tid,
                "to_title": t["title"],
                "to_status": t["status"],
                "is_blocking": is_blocking,
            }
            edges.append(edge)
            blocked_by_map.setdefault(tid, []).append({
                "id": dep_id,
                "title": dep["title"],
                "status": dep["status"],
                "due_date": dep.get("due_date"),
                "is_overdue": dep["is_overdue"],
                "is_blocking": is_blocking,
            })
            blocks_map.setdefault(dep_id, []).append({
                "id": tid,
                "title": t["title"],
                "status": t["status"],
                "due_date": t.get("due_date"),
            })
            if is_blocking:
                blocking_counts[dep_id] = blocking_counts.get(dep_id, 0) + 1

    # Identify bottlenecks & delayed prerequisite impacts
    task_by_id = {t["id"]: t for t in enriched_tasks}
    bottlenecks: list[dict[str, Any]] = []
    for dep_id, downstream_list in blocks_map.items():
        dep_task = task_by_id.get(dep_id)
        if not dep_task or dep_task["status"] == "Completed":
            continue
        active_downstream = [d for d in downstream_list if d["status"] != "Completed"]
        if len(active_downstream) >= 1 and (dep_task["is_overdue"] or dep_task["status"] == "Blocked" or len(active_downstream) >= 2):
            impact_note = (
                f"Prerequisite '{dep_task['title']}' is {dep_task['status'].lower()}"
                + (f" ({dep_task['days_overdue']}d overdue)" if dep_task["is_overdue"] else "")
                + f", holding up {len(active_downstream)} downstream task(s)."
            )
            bottlenecks.append({
                "task_id": dep_id,
                "title": dep_task["title"],
                "status": dep_task["status"],
                "is_overdue": dep_task["is_overdue"],
                "days_overdue": dep_task["days_overdue"],
                "downstream_count": len(active_downstream),
                "downstream_tasks": active_downstream,
                "impact_explanation": impact_note,
            })

    bottlenecks.sort(key=lambda b: (-b["downstream_count"], -int(b["is_overdue"])))

    # Detect any pre-existing cycles cleanly
    cycles: list[list[str]] = []
    color: dict[str, int] = {}
    for root in adj:
        if color.get(root, 0) != 0:
            continue
        stack: list[tuple[str, list[str]]] = [(root, [root])]
        while stack:
            node, path = stack.pop()
            if color.get(node) == 2:
                continue
            color[node] = 1
            for nxt in adj.get(node, []):
                if nxt in path:
                    cycles.append(path[path.index(nxt):] + [nxt])
                elif color.get(nxt, 0) == 0:
                    stack.append((nxt, path + [nxt]))
            color[node] = 2

    return {
        "has_dependencies": len(edges) > 0,
        "edge_count": len(edges),
        "edges": edges,
        "blocking_tasks": bottlenecks,
        "tasks_waiting_on_dependencies": [
            {
                "task_id": tid,
                "title": task_by_id[tid]["title"],
                "status": task_by_id[tid]["status"],
                "unmet_prerequisites": [d for d in deps if d["is_blocking"]],
            }
            for tid, deps in blocked_by_map.items()
            if any(d["is_blocking"] for d in deps) and tid in task_by_id and task_by_id[tid]["status"] != "Completed"
        ],
        "circular_warnings": cycles,
    }


def _collect_risk_summary(db: Any, project_id: str) -> dict[str, Any]:
    """Read active risks from `project_risks` without invoking Groq."""
    col_name = getattr(Config, "MONGODB_COLLECTION_PROJECT_RISKS", "project_risks")
    summary = {"total": 0, "open": 0, "critical": 0, "high": 0, "medium": 0, "low": 0, "top_risks": []}
    try:
        docs = list(db[col_name].find({"project_id": str(project_id)}))
    except Exception:
        return summary

    active_docs = [
        d for d in docs
        if str(d.get("status") or "Identified").strip().lower() not in ("resolved", "closed", "mitigated")
    ]
    summary["total"] = len(docs)
    summary["open"] = len(active_docs)
    for d in active_docs:
        sev = str(d.get("severity") or "Low").strip().lower()
        if sev in summary:
            summary[sev] += 1
    active_docs.sort(key=lambda x: -int(x.get("score") or 0))
    summary["top_risks"] = [
        {
            "risk_id": d.get("risk_id") or str(d.get("_id")),
            "title": d.get("title") or "Untitled Risk",
            "category": d.get("category") or "Technical",
            "severity": d.get("severity") or "Medium",
            "score": int(d.get("score") or 0),
            "status": d.get("status") or "Identified",
        }
        for d in active_docs[:5]
    ]
    return summary


def compute_numeric_health_score(
    *,
    task_stats: dict[str, Any],
    milestone_stats: dict[str, Any],
    planned_vs_actual: dict[str, Any],
    unresolved_blockers: list[dict[str, Any]],
    dependency_conflicts: list[dict[str, Any]],
    risk_summary: dict[str, Any],
    previous_snapshot: Optional[dict[str, Any]] = None,
    snapshot_history: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """
    Deterministic, explainable 0-100 project health score.

    Weighted components (100% normalized):
    - Schedule Adherence (30%): trails planned % -> linear deduction
    - Overdue Control (25%): fraction of tasks currently overdue
    - Blocker & Dependency Health (20%): deduplicated blockers + dependency conflicts
    - Milestone Alignment (15%): delayed vs total milestones & milestone completion
    - Risk & Momentum Health (10%): unresolved High/Critical risks & velocity trend
    """
    total_tasks = int(task_stats.get("total") or 0)
    completed_tasks = int(task_stats.get("completed") or 0)
    overdue_count = int(task_stats.get("overdue") or 0)
    blocked_tasks = int(task_stats.get("blocked") or 0)
    total_ms = int(milestone_stats.get("total") or 0)
    completed_ms = int(milestone_stats.get("completed") or 0)
    delayed_ms = int(milestone_stats.get("delayed") or 0)

    if total_tasks > 0 and completed_tasks == total_tasks and (total_ms == 0 or completed_ms == total_ms):
        prev_score = previous_snapshot.get("health_score") if previous_snapshot else None
        delta = (100 - int(prev_score)) if isinstance(prev_score, (int, float)) else None
        return {
            "score": 100,
            "band": "Healthy",
            "previous_score": prev_score,
            "score_delta": delta,
            "delta_explanation": "All tasks and milestones are completed.",
            "score_breakdown": [
                {"key": "completion", "label": "All Work Completed", "score": 100, "weight_pct": 100, "detail": "100% tasks & milestones finished."}
            ],
            "formula_summary": "100/100 because all tasks and milestones are completed.",
        }

    if total_tasks == 0 and total_ms == 0 and not unresolved_blockers and risk_summary.get("open", 0) == 0:
        prev_score = previous_snapshot.get("health_score") if previous_snapshot else None
        return {
            "score": 100,
            "band": "Healthy",
            "previous_score": prev_score,
            "score_delta": None,
            "delta_explanation": "No tasks or blockers exist yet (baseline healthy).",
            "score_breakdown": [
                {"key": "baseline", "label": "Project Baseline", "score": 100, "weight_pct": 100, "detail": "Add tasks and milestones to begin execution tracking."}
            ],
            "formula_summary": "Baseline score 100/100 for an initialized empty project with no active blockers or risks.",
        }

    # 1. Schedule Adherence (weight 30)
    planned_pct = float(planned_vs_actual.get("planned_completion_pct") or 0.0)
    actual_pct = float(planned_vs_actual.get("actual_completion_pct") or 0.0)
    if planned_pct <= 5.0:
        sched_score = 100.0
        sched_detail = "Early project window; schedule adherence on track."
    else:
        trail_gap = max(0.0, planned_pct - actual_pct)
        sched_score = max(0.0, min(100.0, 100.0 - trail_gap * 1.8))
        sched_detail = (
            f"Actual {actual_pct:.1f}% vs planned {planned_pct:.1f}% ({trail_gap:.1f}% behind)."
            if trail_gap > 0
            else f"Actual {actual_pct:.1f}% meets/exceeds planned {planned_pct:.1f}%."
        )

    # 2. Overdue Task Control (weight 25)
    if total_tasks > 0:
        overdue_ratio = overdue_count / float(total_tasks)
        overdue_score = max(0.0, min(100.0, 100.0 - overdue_ratio * 150.0))
        overdue_detail = f"{overdue_count}/{total_tasks} tasks overdue."
    else:
        overdue_score = 100.0
        overdue_detail = "No tasks created yet."

    # 3. Blocker & Dependency Health (weight 20) - deduplicate blocked task vs blocker record on same task
    linked_blocked_tids = {
        str(b.get("affected_task_id"))
        for b in unresolved_blockers
        if b.get("affected_task_id")
    }
    sev_weights = {"critical": 2.0, "high": 1.5, "medium": 1.0, "low": 0.7}
    blocker_pressure = sum(sev_weights.get(str(b.get("severity") or "medium").lower(), 1.0) for b in unresolved_blockers)
    # Only add blocked tasks not already covered by an unresolved blocker entry
    extra_blocked_tasks = max(0, blocked_tasks - len(linked_blocked_tids))
    blocker_pressure += float(extra_blocked_tasks)
    dep_penalty = min(20.0, len(dependency_conflicts) * 8.0)
    blocker_score = max(0.0, min(100.0, 100.0 - blocker_pressure * 22.0 - dep_penalty))
    blocker_detail = f"{len(unresolved_blockers)} open blocker(s), {extra_blocked_tasks} additional blocked task(s), {len(dependency_conflicts)} dependency conflict(s)."

    # 4. Milestone Alignment (weight 15)
    if total_ms > 0:
        ms_delay_penalty = (delayed_ms / float(total_ms)) * 90.0
        ms_score = max(0.0, min(100.0, 100.0 - ms_delay_penalty))
        ms_detail = f"{completed_ms}/{total_ms} milestones completed, {delayed_ms} delayed."
    else:
        ms_score = 100.0
        ms_detail = "No milestones defined."

    # 5. Risk & Velocity Health (weight 10)
    crit_risks = int(risk_summary.get("critical") or 0)
    high_risks = int(risk_summary.get("high") or 0)
    risk_penalty = crit_risks * 30.0 + high_risks * 15.0
    velocity_adj = 0.0
    velocity_note = "Baseline velocity"
    if snapshot_history and len(snapshot_history) >= 2:
        newest = snapshot_history[0].get("overall_completion_pct", 0)
        oldest = snapshot_history[-1].get("overall_completion_pct", 0)
        if newest > oldest:
            velocity_adj = 10.0
            velocity_note = f"+{newest - oldest:.1f}% positive progress trend"
    risk_score = max(0.0, min(100.0, 100.0 - risk_penalty + velocity_adj))
    risk_detail = f"{crit_risks} critical, {high_risks} high active risk(s); {velocity_note}."

    raw_score = (
        sched_score * 0.30
        + overdue_score * 0.25
        + blocker_score * 0.20
        + ms_score * 0.15
        + risk_score * 0.10
    )
    final_score = max(0, min(100, int(round(raw_score))))
    band = health_band_from_score(final_score)

    prev_score = None
    score_delta = None
    delta_explanation = "Initial health evaluation."
    if previous_snapshot and isinstance(previous_snapshot.get("health_score"), (int, float)):
        prev_score = int(previous_snapshot["health_score"])
        score_delta = final_score - prev_score
        if score_delta > 0:
            delta_explanation = f"Improved by +{score_delta} pts since last snapshot due to task/blocker progress."
        elif score_delta < 0:
            delta_explanation = f"Decreased by {score_delta} pts since last snapshot due to new delays, blockers, or risk exposure."
        else:
            delta_explanation = "Unchanged since previous snapshot."

    return {
        "score": final_score,
        "band": band,
        "previous_score": prev_score,
        "score_delta": score_delta,
        "delta_explanation": delta_explanation,
        "score_breakdown": [
            {"key": "schedule", "label": "Schedule Adherence", "score": round(sched_score, 1), "weight_pct": 30, "detail": sched_detail},
            {"key": "overdue", "label": "Overdue Control", "score": round(overdue_score, 1), "weight_pct": 25, "detail": overdue_detail},
            {"key": "blockers", "label": "Blockers & Dependencies", "score": round(blocker_score, 1), "weight_pct": 20, "detail": blocker_detail},
            {"key": "milestones", "label": "Milestone Alignment", "score": round(ms_score, 1), "weight_pct": 15, "detail": ms_detail},
            {"key": "risks", "label": "Risks & Velocity", "score": round(risk_score, 1), "weight_pct": 10, "detail": risk_detail},
        ],
        "formula_summary": (
            "Weighted deterministic score: 30% Schedule Adherence + 25% Overdue Control + "
            "20% Blockers/Dependencies + 15% Milestone Alignment + 10% Active High/Critical Risks & Velocity."
        ),
    }


def _compute_snapshot_signature(
    *,
    overall_pct: float,
    task_stats: dict[str, Any],
    milestone_stats: dict[str, Any],
    unresolved_blockers: int,
    health_score: int,
) -> str:
    payload = (
        f"{round(overall_pct, 1)}|{task_stats.get('total', 0)}|{task_stats.get('completed', 0)}|"
        f"{task_stats.get('in_progress', 0)}|{task_stats.get('pending', 0)}|{task_stats.get('blocked', 0)}|"
        f"{task_stats.get('overdue', 0)}|{milestone_stats.get('completed', 0)}|{unresolved_blockers}|{health_score}"
    )
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]


def get_progress_snapshots(db: Any, project_id: str, limit: int = 30) -> list[dict[str, Any]]:
    """Fetch chronological snapshots (`record_type="snapshot"`) newest-first."""
    col_name = getattr(Config, "MONGODB_COLLECTION_PROGRESS_UPDATES", "progress_updates")
    try:
        docs = list(
            db[col_name]
            .find({"project_id": str(project_id), "record_type": "snapshot"})
            .sort("created_at", -1)
            .limit(limit)
        )
        return serialize_docs(docs)
    except Exception as exc:
        logger.warning("Failed to query progress snapshots: %s", exc)
        return []


def persist_progress_snapshot_if_changed(
    db: Any,
    *,
    project_doc: dict[str, Any],
    student_id: str,
    evaluation: dict[str, Any],
    source: str = "mutation",
    min_interval_seconds: int = 60,
) -> Optional[dict[str, Any]]:
    """
    Persist a meaningful historical progress snapshot only when project metrics changed
    (or significant interval elapsed with metric changes). Never called on passive GET!
    """
    col_name = getattr(Config, "MONGODB_COLLECTION_PROGRESS_UPDATES", "progress_updates")
    pid = _canonical_project_str(project_doc)
    task_stats = evaluation.get("task_stats") or {}
    ms_stats = evaluation.get("milestone_stats") or {}
    health = evaluation.get("health") or {}
    overall_pct = float(evaluation.get("overall_completion_pct") or 0.0)
    health_score = int(health.get("score") or 0)
    blocker_count = len(evaluation.get("blockers") or [])

    sig = _compute_snapshot_signature(
        overall_pct=overall_pct,
        task_stats=task_stats,
        milestone_stats=ms_stats,
        unresolved_blockers=blocker_count,
        health_score=health_score,
    )

    latest = None
    try:
        latest = db[col_name].find_one(
            {"project_id": pid, "record_type": "snapshot"},
            sort=[("created_at", -1)],
        )
    except Exception:
        latest = None

    now = utc_now()
    now_iso = now.isoformat()
    if latest:
        if latest.get("signature") == sig:
            return None
        prev_ts_raw = latest.get("created_at")
        if prev_ts_raw and source == "evaluate_poll":
            try:
                prev_dt = datetime.fromisoformat(str(prev_ts_raw).replace("Z", "+00:00"))
                if (now - prev_dt).total_seconds() < min_interval_seconds and latest.get("signature") == sig:
                    return None
            except Exception:
                pass

    snapshot_doc = {
        "update_id": f"snap_{uuid.uuid4().hex[:12]}",
        "record_type": "snapshot",
        "project_id": pid,
        "student_id": str(student_id),
        "snapshot_date": now.date().isoformat(),
        "timestamp": now_iso,
        "created_at": now_iso,
        "source": source,
        "signature": sig,
        "overall_completion_pct": overall_pct,
        "task_stats": task_stats,
        "milestone_progress_pct": ms_stats.get("completion_pct", 0.0),
        "milestone_stats": ms_stats,
        "overdue_count": int(task_stats.get("overdue") or 0),
        "blocker_count": blocker_count,
        "health_score": health_score,
        "health_band": health.get("band") or health_band_from_score(health_score),
        "health_status": health.get("status") or "On Track",
        "risk_summary": evaluation.get("risk_summary") or {},
        "forecast": {
            "estimated_completion_date": (evaluation.get("forecast") or {}).get("estimated_completion_date"),
            "velocity_tasks_per_day": (evaluation.get("forecast") or {}).get("velocity_tasks_per_day"),
            "days_variance_from_deadline": (evaluation.get("forecast") or {}).get("days_variance_from_deadline"),
        },
    }
    try:
        db[col_name].insert_one(snapshot_doc)
    except Exception as exc:
        logger.warning("Failed to insert progress snapshot: %s", exc)
        return None
    return serialize_doc(snapshot_doc)


def build_visualization_series(
    *,
    project_doc: dict[str, Any],
    enriched_tasks: list[dict[str, Any]],
    enriched_milestones: list[dict[str, Any]],
    planned_vs_actual: dict[str, Any],
    task_stats: dict[str, Any],
    snapshots: list[dict[str, Any]],
    reference_date: Optional[date] = None,
) -> dict[str, Any]:
    """Build honest Recharts-ready series strictly from real MongoDB records."""
    today = today_utc(reference_date)
    start_str = planned_vs_actual.get("start_date")
    deadline_str = planned_vs_actual.get("deadline")
    has_explicit_schedule = bool(deadline_str and start_str)
    planned_basis = "explicit_schedule" if has_explicit_schedule else "estimated_duration"

    duration_weeks = project_doc.get("duration_weeks") or project_doc.get("total_weeks")
    start_d = None
    end_d = None
    if start_str:
        try:
            start_d = parse_date_value(start_str, "start_date")
        except ValidationError:
            start_d = None
    if deadline_str:
        try:
            end_d = parse_date_value(deadline_str, "deadline")
        except ValidationError:
            end_d = None
    if not end_d and start_d and isinstance(duration_weeks, (int, float)) and duration_weeks > 0:
        end_d = start_d + timedelta(weeks=int(duration_weeks))

    # 1. Actual vs Planned Progress Series (Chronological snapshots + completion dates)
    chron_snaps = list(reversed(snapshots))  # oldest -> newest
    planned_vs_actual_series: list[dict[str, Any]] = []
    if len(chron_snaps) >= 2:
        total_days = max(1, (end_d - start_d).days) if (start_d and end_d and end_d >= start_d) else None
        for snap in chron_snaps[-12:]:
            sdate = snap.get("snapshot_date") or str(snap.get("created_at") or "")[:10]
            planned_at = None
            if total_days and start_d and sdate:
                try:
                    sd = parse_date_value(sdate, "snapshot_date")
                    planned_at = round(min(100.0, max(0.0, ((sd - start_d).days / float(total_days)) * 100.0)), 1)
                except ValidationError:
                    planned_at = None
            planned_vs_actual_series.append({
                "date": sdate,
                "label": sdate[5:] if len(sdate) >= 10 else sdate,
                "actual_pct": round(float(snap.get("overall_completion_pct") or 0.0), 1),
                "planned_pct": planned_at if planned_at is not None else planned_vs_actual.get("planned_completion_pct", 0.0),
                "planned_basis": planned_basis,
            })
    elif enriched_tasks and any(t.get("completed_at") for t in enriched_tasks):
        # Construct genuine points from actual task completion timestamps
        completed_dates = sorted(
            t["completed_at"] for t in enriched_tasks if t.get("completed_at")
        )
        total_tasks = max(1, len(enriched_tasks))
        total_days = max(1, (end_d - start_d).days) if (start_d and end_d and end_d >= start_d) else None
        done_so_far = 0
        seen_dates: dict[str, int] = {}
        for d_str in completed_dates:
            done_so_far += 1
            seen_dates[d_str] = done_so_far
        for d_str, cnt in sorted(seen_dates.items()):
            planned_at = None
            if total_days and start_d:
                try:
                    sd = parse_date_value(d_str, "d")
                    planned_at = round(min(100.0, max(0.0, ((sd - start_d).days / float(total_days)) * 100.0)), 1)
                except ValidationError:
                    planned_at = None
            planned_vs_actual_series.append({
                "date": d_str,
                "label": d_str[5:],
                "actual_pct": round((cnt / float(total_tasks)) * 100.0, 1),
                "planned_pct": planned_at if planned_at is not None else planned_vs_actual.get("planned_completion_pct", 0.0),
                "planned_basis": planned_basis,
            })

    # 2. Task Distribution (mutually exclusive core statuses; overdue reported separately)
    task_distribution = [
        {"name": "Completed", "value": int(task_stats.get("completed") or 0), "color": "#10B981"},
        {"name": "In Progress", "value": int(task_stats.get("in_progress") or 0), "color": "#38BDF8"},
        {"name": "Pending", "value": int(task_stats.get("pending") or 0), "color": "#94A3B8"},
        {"name": "Blocked", "value": int(task_stats.get("blocked") or 0), "color": "#F43F5E"},
    ]

    # 3. Weekly Completions (from real week_number or completed_at ISO week)
    week_buckets: dict[str, dict[str, Any]] = {}
    for t in enriched_tasks:
        wk_num = t.get("week_number")
        if wk_num is not None:
            wk_key = f"W{int(wk_num):02d}"
            sort_k = (0, int(wk_num), wk_key)
        elif t.get("completed_at") or t.get("due_date"):
            ref_d_str = t.get("completed_at") or t.get("due_date")
            try:
                rd = parse_date_value(ref_d_str, "d")
                iso = rd.isocalendar()
                wk_key = f"{iso.year}-W{iso.week:02d}"
                sort_k = (1, iso.year * 100 + iso.week, wk_key)
            except ValidationError:
                continue
        else:
            continue

        bucket = week_buckets.setdefault(wk_key, {"week": wk_key, "completed": 0, "total": 0, "_sort": sort_k})
        bucket["total"] += 1
        if t["status"] == "Completed":
            bucket["completed"] += 1

    weekly_completions = sorted(week_buckets.values(), key=lambda x: x["_sort"])
    for b in weekly_completions:
        b.pop("_sort", None)

    # 4. Upcoming Deadlines & Overdue Tasks Lists
    upcoming_deadlines = []
    overdue_tasks_list = []
    for t in enriched_tasks:
        if t["is_overdue"]:
            overdue_tasks_list.append({
                "id": t["id"],
                "title": t["title"],
                "due_date": t.get("due_date"),
                "days_overdue": t.get("days_overdue", 0),
                "priority": t.get("priority", "Medium"),
                "status": t["status"],
                "milestone": t.get("milestone", "Unassigned"),
            })
        elif t["status"] != "Completed" and t.get("due_date"):
            try:
                dd = parse_date_value(t["due_date"], "due_date")
                days_rem = (dd - today).days
                upcoming_deadlines.append({
                    "id": t["id"],
                    "title": t["title"],
                    "due_date": t["due_date"],
                    "days_remaining": days_rem,
                    "priority": t.get("priority", "Medium"),
                    "status": t["status"],
                    "milestone": t.get("milestone", "Unassigned"),
                })
            except ValidationError:
                pass
    overdue_tasks_list.sort(key=lambda x: -x["days_overdue"])
    upcoming_deadlines.sort(key=lambda x: x["due_date"])

    # 5. Project Health & Velocity Trends strictly from persisted snapshots
    health_trend = [
        {
            "date": s.get("snapshot_date") or str(s.get("created_at") or "")[:10],
            "label": (s.get("snapshot_date") or str(s.get("created_at") or "")[:10])[5:],
            "health_score": int(s.get("health_score") or 0),
            "completion_pct": round(float(s.get("overall_completion_pct") or 0.0), 1),
        }
        for s in chron_snaps[-12:]
        if s.get("health_score") is not None
    ]

    velocity_trend = []
    for s in chron_snaps[-12:]:
        vel = (s.get("forecast") or {}).get("velocity_tasks_per_day")
        if vel is not None:
            d_label = s.get("snapshot_date") or str(s.get("created_at") or "")[:10]
            velocity_trend.append({
                "date": d_label,
                "label": d_label[5:] if len(d_label) >= 10 else d_label,
                "tasks_per_day": round(float(vel), 2),
                "weekly_tasks": round(float(vel) * 7.0, 2),
            })

    # 6. Timeline visualization items (Milestones + Tasks with dates)
    timeline_items = [
        {
            "id": m["id"],
            "title": m["title"],
            "type": "milestone",
            "start_date": m.get("start_date"),
            "end_date": m.get("deadline"),
            "status": m["status"],
            "progress_pct": m["progress_pct"],
            "is_overdue": m["is_overdue"],
        }
        for m in enriched_milestones
        if m.get("deadline") or m.get("start_date")
    ]

    return {
        "planned_basis": planned_basis,
        "has_historical_snapshots": len(snapshots) >= 2,
        "snapshot_count": len(snapshots),
        "planned_vs_actual_series": planned_vs_actual_series,
        "task_distribution": task_distribution,
        "weekly_completions": weekly_completions,
        "upcoming_deadlines": upcoming_deadlines[:10],
        "overdue_tasks_list": overdue_tasks_list,
        "health_trend": health_trend,
        "velocity_trend": velocity_trend,
        "timeline_items": timeline_items,
    }


def compute_team_workload(
    db: Any,
    project_doc: dict[str, Any],
    raw_tasks: list[dict[str, Any]],
    enriched_tasks: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Calculate real per-member workload and contribution from `team_profiles` / `_resolve_project_members`
    and actual task assignments (`assigned_to`, `assignee`). Never fabricates members or metrics.
    """
    members = _resolve_project_members(db, project_doc)
    raw_map = {str(t.get("id") or t.get("task_id") or t.get("_id")): t for t in raw_tasks}
    explicit_profiles = project_doc.get("team_profiles") or []
    has_team_profiles = bool(explicit_profiles)

    stats_by_member: dict[str, dict[str, Any]] = {}
    name_lookup: dict[str, str] = {}
    email_lookup: dict[str, str] = {}

    for m in members:
        mid = str(m["id"])
        stats_by_member[mid] = {
            "id": mid,
            "name": m["name"],
            "role": m.get("role") or "team member",
            "skills": list(m.get("skills") or []),
            "responsibility": m.get("responsibility") or "",
            "is_account_user": bool(m.get("is_account_user")),
            "profile_type": "project_owner" if m.get("is_account_user") else "collaborator_profile",
            "assigned_tasks": 0,
            "completed_tasks": 0,
            "pending_tasks": 0,
            "in_progress_tasks": 0,
            "blocked_tasks": 0,
            "overdue_tasks": 0,
            "workload_pct": 0.0,
            "contribution_pct": 0.0,
        }
        if m.get("name"):
            name_lookup[m["name"].strip().lower()] = mid
        if m.get("email"):
            email_lookup[m["email"].strip().lower()] = mid

    unassigned_count = 0
    total_completed = sum(1 for t in enriched_tasks if t["status"] == "Completed")
    total_active_assigned = 0

    for et in enriched_tasks:
        raw_t = raw_map.get(et["id"], {})
        assigned_id = str(raw_t.get("assigned_to") or "").strip()
        assignee_obj = raw_t.get("assignee") if isinstance(raw_t.get("assignee"), dict) else {}
        assignee_name = (
            str(assignee_obj.get("name") or raw_t.get("assignee") or "").strip()
            if not isinstance(raw_t.get("assignee"), dict) or assignee_obj.get("name")
            else ""
        )
        assignee_email = str(assignee_obj.get("email") or "").strip().lower()

        matched_mid = None
        if assigned_id and assigned_id in stats_by_member:
            matched_mid = assigned_id
        elif assignee_obj.get("id") and str(assignee_obj["id"]) in stats_by_member:
            matched_mid = str(assignee_obj["id"])
        elif assignee_email and assignee_email in email_lookup:
            matched_mid = email_lookup[assignee_email]
        elif assignee_name and assignee_name.lower() in name_lookup:
            matched_mid = name_lookup[assignee_name.lower()]
        elif assigned_id and assigned_id.lower() in name_lookup:
            matched_mid = name_lookup[assigned_id.lower()]

        if not matched_mid:
            unassigned_count += 1
            continue

        entry = stats_by_member[matched_mid]
        entry["assigned_tasks"] += 1
        if et["status"] == "Completed":
            entry["completed_tasks"] += 1
        else:
            total_active_assigned += 1
            if et["status"] == "In Progress":
                entry["in_progress_tasks"] += 1
            elif et["status"] == "Blocked":
                entry["blocked_tasks"] += 1
            else:
                entry["pending_tasks"] += 1
        if et["is_overdue"]:
            entry["overdue_tasks"] += 1

    member_list = list(stats_by_member.values())
    for entry in member_list:
        active_cnt = entry["assigned_tasks"] - entry["completed_tasks"]
        entry["workload_pct"] = (
            round((active_cnt / float(total_active_assigned)) * 100.0, 1)
            if total_active_assigned > 0
            else 0.0
        )
        entry["contribution_pct"] = (
            round((entry["completed_tasks"] / float(total_completed)) * 100.0, 1)
            if total_completed > 0
            else 0.0
        )

    return {
        "has_team_profiles": has_team_profiles,
        "member_count": len(member_list),
        "members": member_list,
        "unassigned_tasks_count": unassigned_count,
        "total_completed_tasks": total_completed,
        "account_note": (
            "Teammate profiles are descriptive team records managed by the authenticated project owner "
            "and are not separate authenticated user accounts."
        ),
    }


def build_deterministic_recommendations(
    *,
    enriched_tasks: list[dict[str, Any]],
    enriched_milestones: list[dict[str, Any]],
    blockers: list[dict[str, Any]],
    dependency_intel: dict[str, Any],
    risk_summary: dict[str, Any],
    team_workload: dict[str, Any],
    planned_vs_actual: dict[str, Any],
) -> list[dict[str, Any]]:
    """Zero-token deterministic recommendations grounded in actual project records."""
    recs: list[dict[str, Any]] = []

    overdue = sorted([t for t in enriched_tasks if t["is_overdue"]], key=lambda x: -x["days_overdue"])
    if overdue:
        top = overdue[0]
        recs.append({
            "category": "overdue",
            "priority": "high",
            "title": f"Recover overdue task: {top['title']}",
            "action": f"Task is {top['days_overdue']} day(s) past due ({top.get('due_date')}). Complete it or propose a timeline adjustment.",
            "target_id": top["id"],
        })

    if blockers:
        top_blk = blockers[0]
        recs.append({
            "category": "blocker",
            "priority": "high" if str(top_blk.get("severity")).lower() in ("high", "critical") else "medium",
            "title": f"Resolve active blocker: {top_blk.get('title')}",
            "action": "Address or escalate this blocker before dependent deliverables stall.",
            "target_id": top_blk.get("blocker_id"),
        })

    for bneck in (dependency_intel.get("blocking_tasks") or [])[:2]:
        recs.append({
            "category": "dependency",
            "priority": "high",
            "title": f"Unblock prerequisite bottleneck: {bneck['title']}",
            "action": bneck["impact_explanation"],
            "target_id": bneck["task_id"],
        })

    if risk_summary.get("critical", 0) > 0 or risk_summary.get("high", 0) > 0:
        top_risk = (risk_summary.get("top_risks") or [{}])[0]
        recs.append({
            "category": "risk",
            "priority": "high",
            "title": f"Execute mitigation for {top_risk.get('severity', 'High')} risk",
            "action": f"Review mitigation checklist for '{top_risk.get('title', 'project risk')}' in Risk Assessment.",
            "target_id": top_risk.get("risk_id"),
        })

    members = team_workload.get("members") or []
    if len(members) >= 2:
        active_counts = [(m["name"], m["assigned_tasks"] - m["completed_tasks"]) for m in members]
        max_m = max(active_counts, key=lambda x: x[1])
        min_m = min(active_counts, key=lambda x: x[1])
        if max_m[1] >= min_m[1] + 3:
            recs.append({
                "category": "workload",
                "priority": "medium",
                "title": "Rebalance team task distribution",
                "action": f"{max_m[0]} has {max_m[1]} active tasks while {min_m[0]} has {min_m[1]}. Consider reassigning pending tasks.",
            })

    if not recs:
        next_ready = [
            t for t in enriched_tasks
            if t["status"] in ("Pending", "In Progress")
        ]
        if next_ready:
            first = next_ready[0]
            recs.append({
                "category": "next_step",
                "priority": "normal",
                "title": f"Continue next planned deliverable: {first['title']}",
                "action": f"Status is {first['status']}; keep steady velocity toward milestone '{first.get('milestone', 'Unassigned')}'.",
                "target_id": first["id"],
            })
        elif enriched_tasks:
            recs.append({
                "category": "completed",
                "priority": "low",
                "title": "All tracked tasks are completed",
                "action": "Review milestones and generate a final Progress Report in Documentation Generation.",
            })
        else:
            recs.append({
                "category": "setup",
                "priority": "normal",
                "title": "Add project tasks to begin tracking",
                "action": "Create tasks in the Kanban Board or Roadmap & Milestones workspace.",
            })

    return recs[:6]


def simulate_task_delay_scenario(
    *,
    project_doc: dict[str, Any],
    enriched_tasks: list[dict[str, Any]],
    enriched_milestones: list[dict[str, Any]],
    forecast: dict[str, Any],
    task_id: str,
    delay_days: int,
    reference_date: Optional[date] = None,
) -> dict[str, Any]:
    """
    Pure read-only What-If delay simulator. Never mutates MongoDB.
    """
    if delay_days < 1 or delay_days > 180:
        raise ValidationError("delay_days must be an integer between 1 and 180.")

    today = today_utc(reference_date)
    by_key = _resolve_task_key_map(enriched_tasks)
    target = by_key.get(str(task_id).strip()) or by_key.get(str(task_id).strip().lower())
    if not target:
        raise ValidationError(f"Task '{task_id}' was not found in this project.")

    # Build forward graph: prerequisite -> list[dependent_tasks]
    forward_adj: dict[str, list[dict[str, Any]]] = {}
    for t in enriched_tasks:
        for dep_ref in t.get("dependencies") or []:
            dep = by_key.get(str(dep_ref).strip()) or by_key.get(str(dep_ref).strip().lower())
            if dep and dep["id"] != t["id"]:
                forward_adj.setdefault(dep["id"], []).append(t)

    # BFS downstream dependent tasks
    queue: deque[dict[str, Any]] = deque([target])
    seen_ids: set[str] = {target["id"]}
    impacted_tasks: list[dict[str, Any]] = []
    impacted_milestone_names: set[str] = set()
    latest_shifted_due: Optional[date] = None

    while queue:
        curr = queue.popleft()
        orig_due_str = curr.get("due_date")
        shifted_due_str = None
        if orig_due_str:
            try:
                orig_d = parse_date_value(orig_due_str, "due_date")
                shifted_d = orig_d + timedelta(days=delay_days)
                shifted_due_str = shifted_d.isoformat()
                if latest_shifted_due is None or shifted_d > latest_shifted_due:
                    latest_shifted_due = shifted_d
            except ValidationError:
                pass
        else:
            shifted_due_str = (today + timedelta(days=delay_days)).isoformat()

        impacted_tasks.append({
            "task_id": curr["id"],
            "title": curr["title"],
            "relationship": "Selected Task" if curr["id"] == target["id"] else "Dependent Downstream Task",
            "original_due_date": orig_due_str,
            "simulated_due_date": shifted_due_str,
            "milestone": curr.get("milestone") or "Unassigned",
            "status": curr["status"],
        })
        if curr.get("milestone") and curr.get("milestone") != "Unassigned":
            impacted_milestone_names.add(curr["milestone"])

        for child in forward_adj.get(curr["id"], []):
            if child["id"] not in seen_ids and child["status"] != "Completed":
                seen_ids.add(child["id"])
                queue.append(child)

    impacted_milestones: list[dict[str, Any]] = []
    for m in enriched_milestones:
        if m["status"] == "Completed":
            continue
        if m["title"] in impacted_milestone_names or any(
            t.get("milestone_id") == m["id"] for t in impacted_tasks
        ):
            orig_dl = m.get("deadline")
            sim_dl = None
            if orig_dl:
                try:
                    dl_d = parse_date_value(orig_dl, "deadline")
                    sim_dl = (dl_d + timedelta(days=delay_days)).isoformat()
                except ValidationError:
                    pass
            impacted_milestones.append({
                "milestone_id": m["id"],
                "title": m["title"],
                "original_deadline": orig_dl,
                "simulated_deadline": sim_dl,
            })

    proj_deadline_str = format_date(project_doc.get("deadline"))
    curr_est_str = forecast.get("estimated_completion_date")
    sim_est_str = None
    if curr_est_str:
        try:
            sim_est_str = (parse_date_value(curr_est_str, "est") + timedelta(days=delay_days)).isoformat()
        except ValidationError:
            pass
    elif latest_shifted_due:
        sim_est_str = latest_shifted_due.isoformat()

    exceeds_project_deadline = False
    days_over_deadline = None
    if proj_deadline_str and sim_est_str:
        try:
            pdl = parse_date_value(proj_deadline_str, "deadline")
            sest = parse_date_value(sim_est_str, "sim")
            days_over_deadline = (sest - pdl).days
            exceeds_project_deadline = days_over_deadline > 0
        except ValidationError:
            pass

    return {
        "is_simulation": True,
        "persisted": False,
        "selected_task": {
            "id": target["id"],
            "title": target["title"],
            "original_due_date": target.get("due_date"),
        },
        "hypothetical_delay_days": delay_days,
        "affected_tasks_count": len(impacted_tasks),
        "dependent_downstream_count": max(0, len(impacted_tasks) - 1),
        "impacted_tasks": impacted_tasks,
        "impacted_milestones": impacted_milestones,
        "current_estimated_completion_date": curr_est_str,
        "simulated_estimated_completion_date": sim_est_str,
        "project_deadline": proj_deadline_str,
        "exceeds_project_deadline": exceeds_project_deadline,
        "days_over_project_deadline": days_over_deadline,
        "summary": (
            f"Simulating a {delay_days}-day delay on '{target['title']}' affects {len(impacted_tasks)} task(s) "
            f"({max(0, len(impacted_tasks) - 1)} downstream dependent) and {len(impacted_milestones)} milestone(s)."
            + (
                f" Estimated completion shifts to {sim_est_str}."
                if sim_est_str
                else ""
            )
        ),
    }


def get_unified_activity_feed(
    db: Any,
    project_doc: dict[str, Any],
    student_id: str,
    limit: int = 30,
) -> list[dict[str, Any]]:
    """Aggregate chronological real project events across persisted MongoDB collections."""
    pid = _canonical_project_str(project_doc)
    events: list[dict[str, Any]] = []

    # 1. Task Activity Logs
    try:
        tlogs = db[Config.MONGODB_COLLECTION_TASK_ACTIVITY].find({"project_id": pid}).sort("timestamp", -1).limit(limit)
        for doc in tlogs:
            events.append({
                "id": str(doc.get("log_id") or doc.get("_id")),
                "type": "task",
                "title": doc.get("task_title") or "Task updated",
                "detail": doc.get("details") or doc.get("action") or "Task activity",
                "status": doc.get("action") or "TASK_UPDATED",
                "timestamp": str(doc.get("timestamp") or ""),
                "source": "kanban_or_progress",
            })
    except Exception:
        pass

    # 2. Progress Updates (non-snapshot audit records: milestones, timeline, blockers)
    try:
        pus = (
            db[getattr(Config, "MONGODB_COLLECTION_PROGRESS_UPDATES", "progress_updates")]
            .find({"project_id": pid, "record_type": {"$ne": "snapshot"}})
            .sort("created_at", -1)
            .limit(limit)
        )
        for doc in pus:
            etype = doc.get("entity_type") or "progress"
            if etype == "task":
                # Avoid noisy duplicate if already in task_activity_logs with same source/status unless timeline
                continue
            detail = doc.get("reason") or f"{doc.get('previous_status') or ''} -> {doc.get('updated_status') or doc.get('updated_deadline') or ''}".strip(" ->")
            events.append({
                "id": str(doc.get("update_id") or doc.get("_id")),
                "type": etype,
                "title": doc.get("entity_title") or etype.replace("_", " ").title(),
                "detail": detail,
                "status": doc.get("updated_status") or doc.get("updated_deadline") or "updated",
                "timestamp": str(doc.get("created_at") or ""),
                "source": doc.get("source") or "progress_tracking",
            })
    except Exception:
        pass

    # 3. Project Risks
    try:
        risks = db[Config.MONGODB_COLLECTION_PROJECT_RISKS].find({"project_id": pid}).sort("updated_at", -1).limit(15)
        for doc in risks:
            events.append({
                "id": f"risk_{doc.get('risk_id') or doc.get('_id')}",
                "type": "risk",
                "title": f"Risk: {doc.get('title') or 'Identified risk'}",
                "detail": f"Severity {doc.get('severity')} (score {doc.get('score')}) • Status: {doc.get('status')}",
                "status": str(doc.get("severity") or "Medium"),
                "timestamp": str(doc.get("updated_at") or doc.get("created_at") or ""),
                "source": "risk_assessment_agent",
            })
    except Exception:
        pass

    # 4. Progress & Documentation Reports
    try:
        preps = db[getattr(Config, "MONGODB_COLLECTION_PROGRESS_REPORTS", "progress_reports")].find({"project_id": pid}).sort("created_at", -1).limit(10)
        for doc in preps:
            events.append({
                "id": str(doc.get("report_id") or doc.get("_id")),
                "type": "report",
                "title": f"Progress Report ({doc.get('report_type', 'weekly')})",
                "detail": f"Completion recorded at {doc.get('overall_completion_pct', 0)}% ({doc.get('project_health', '')})",
                "status": "generated",
                "timestamp": str(doc.get("created_at") or ""),
                "source": "progress_tracking_agent",
            })
    except Exception:
        pass

    try:
        dreports = db[Config.MONGODB_COLLECTION_DOCUMENTATION_REPORTS].find({"project_id": pid, "student_id": str(student_id)}).sort("created_at", -1).limit(10)
        for doc in dreports:
            events.append({
                "id": f"doc_{doc.get('doc_id') or doc.get('_id')}",
                "type": "documentation",
                "title": doc.get("title") or f"Document ({doc.get('capability', 'report')})",
                "detail": f"Generated v{doc.get('version', 1)} ({doc.get('capability', '')})",
                "status": doc.get("status") or "complete",
                "timestamp": str(doc.get("created_at") or ""),
                "source": "documentation_agent",
            })
    except Exception:
        pass

    # 5. Timeline Adjustments
    try:
        adjs = db[getattr(Config, "MONGODB_COLLECTION_TIMELINE_ADJUSTMENTS", "timeline_adjustments")].find({"project_id": pid}).sort("updated_at", -1).limit(10)
        for doc in adjs:
            events.append({
                "id": f"adj_{doc.get('adjustment_id') or doc.get('_id')}",
                "type": "timeline",
                "title": f"Timeline Adjustment ({doc.get('status', '').replace('_', ' ').title()})",
                "detail": doc.get("reason") or "Schedule adjustment",
                "status": doc.get("status") or "pending_approval",
                "timestamp": str(doc.get("updated_at") or doc.get("created_at") or ""),
                "source": "timeline_adjustment",
            })
    except Exception:
        pass

    events.sort(key=lambda e: e.get("timestamp") or "", reverse=True)
    return events[:limit]
