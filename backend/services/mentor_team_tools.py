"""
Team-Aware & Technology Stack Native Tools for AETHERIS Conversational Mentor Agent.

All read-only tools read strictly from verified MongoDB records (never inventing teammates
or task counts). All mutating team/task-assignment tools enforce confirmation records,
ownership isolation, ambiguity clarification, and atomic idempotent execution.
"""

from __future__ import annotations

from typing import Any, Callable, Optional
import uuid

from bson import ObjectId
from pydantic import BaseModel, Field

from agents.progress_tracking_agent import ProgressTrackingAgent
from config import Config
from db.mongo import serialize_doc
from repositories.task_repository import TaskRepository
from repositories.tech_stack_repository import TechStackRepository
from services.milestone_service import (
    ValidationError,
    _canonical_project_str,
    _resolve_project_members,
    update_project_team,
    utc_now,
)
from services.progress_intelligence import compute_team_workload


# ============================================================
# PYDANTIC ARGUMENT SCHEMAS
# ============================================================


class EmptyTeamArgs(BaseModel):
    pass


class MemberLookupArgs(BaseModel):
    member_id: Optional[str] = Field(default=None)
    member_query: Optional[str] = Field(default=None)


class RecommendAssignmentArgs(BaseModel):
    task_id: Optional[str] = Field(default=None)
    task_query: Optional[str] = Field(default=None)


class AddTeamMemberArgs(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    role: str = Field(default="Team Member", max_length=120)
    skills: list[str] = Field(default_factory=list)
    responsibility: str = Field(default="", max_length=300)
    availability: str = Field(default="", max_length=200)


class UpdateTeamMemberArgs(BaseModel):
    member_id: Optional[str] = Field(default=None)
    member_query: Optional[str] = Field(default=None)
    role: Optional[str] = Field(default=None, max_length=120)
    skills: Optional[list[str]] = Field(default=None)
    responsibility: Optional[str] = Field(default=None, max_length=300)
    availability: Optional[str] = Field(default=None, max_length=200)


class AssignTaskArgs(BaseModel):
    task_id: Optional[str] = Field(default=None)
    task_query: Optional[str] = Field(default=None)
    member_id: Optional[str] = Field(default=None)
    member_query: Optional[str] = Field(default=None)
    reason: str = Field(default="Assigned via Conversational Mentor", max_length=300)


class GetTechStackToolArgs(BaseModel):
    generate_if_missing: bool = Field(default=False)


# ============================================================
# SHARED RESOLUTION HELPERS
# ============================================================


def _require_project(ctx: Any) -> dict[str, Any]:
    if not ctx.project_doc:
        raise ValidationError("No active project selected. Select or create a project first.")
    return ctx.project_doc


def _match_members(
    members: list[dict[str, Any]],
    member_id: Optional[str],
    member_query: Optional[str],
) -> list[dict[str, Any]]:
    if member_id:
        mid_clean = str(member_id).strip()
        exact = [m for m in members if str(m.get("id")) == mid_clean]
        if exact:
            return exact
    if member_query:
        q = str(member_query).strip().lower()
        exact_name = [m for m in members if (m.get("name") or "").strip().lower() == q]
        if exact_name:
            return exact_name
        name_partial = [m for m in members if q in (m.get("name") or "").strip().lower()]
        if name_partial:
            return name_partial
        role_partial = [
            m for m in members
            if q in (m.get("role") or "").strip().lower()
            or q in (m.get("responsibility") or "").strip().lower()
        ]
        if role_partial:
            return role_partial
    return []


def _resolve_single_task(ctx: Any, task_id: Optional[str], task_query: Optional[str]) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    from services.mentor_tool_registry import _match_tasks

    proj = _require_project(ctx)
    snap = ProgressTrackingAgent(ctx.db).evaluate_project_progress(proj, user_doc=ctx.user_doc)
    matches = _match_tasks(snap["tasks"], task_id, task_query)
    if not matches:
        return None, {
            "status": "not_found",
            "message": "No matching task found. Ask the student to clarify the exact task title.",
            "available_tasks": [{"id": t["id"], "title": t["title"], "status": t["status"]} for t in snap["tasks"][:10]],
        }
    if len(matches) > 1:
        return None, {
            "status": "clarification_required",
            "message": f"Multiple tasks ({len(matches)}) matched. Ask the student which task they mean.",
            "matching_tasks": [{"id": t["id"], "title": t["title"], "status": t["status"]} for t in matches[:8]],
        }
    return matches[0], None


def _resolve_single_member(ctx: Any, member_id: Optional[str], member_query: Optional[str]) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    proj = _require_project(ctx)
    if proj.get("_id") is not None and ctx.db is not None:
        proj = ctx.db[Config.MONGODB_COLLECTION_PROJECTS].find_one({"_id": proj["_id"]}) or proj
    members = _resolve_project_members(ctx.db, proj)
    matches = _match_members(members, member_id, member_query)
    if not matches:
        return None, {
            "status": "not_found",
            "message": "No matching teammate profile was found. Ask the student to provide teammate details or clarify the name.",
            "available_members": [{"id": m["id"], "name": m["name"], "role": m.get("role")} for m in members],
        }
    if len(matches) > 1:
        return None, {
            "status": "clarification_required",
            "message": f"Multiple team members ({len(matches)}) matched. Ask the student which teammate they mean.",
            "matching_members": [{"id": m["id"], "name": m["name"], "role": m.get("role")} for m in matches],
        }
    return matches[0], None


def _normalize_str_skills(skills: Any) -> list[str]:
    if not isinstance(skills, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for s in skills:
        clean = str(s or "").strip()
        if clean and clean.lower() not in seen:
            seen.add(clean.lower())
            out.append(clean[:60])
    return out


# ============================================================
# TOOL HANDLERS
# ============================================================


def build_team_tool_specs(tool_spec_cls: Any, create_conf_fn: Callable[..., dict[str, Any]]) -> list[Any]:
    """Build all 10 team-aware ToolSpecs plus tech stack advisor tool."""

    def handle_get_project_team(ctx: Any, _args: EmptyTeamArgs) -> dict[str, Any]:
        proj = _require_project(ctx)
        pid = _canonical_project_str(proj)
        members = _resolve_project_members(ctx.db, proj)
        explicit_profiles = proj.get("team_profiles") or []
        team_id = proj.get("team_id") or None
        team_name = proj.get("team_name") or None
        teams_col_name = getattr(Config, "MONGODB_COLLECTION_TEAMS", "teams")
        try:
            if ctx.db is not None and teams_col_name in ctx.db.list_collection_names():
                tdoc = ctx.db[teams_col_name].find_one({"project_id": pid})
                if tdoc:
                    team_id = team_id or str(tdoc.get("team_id") or tdoc.get("id") or tdoc.get("_id") or "")
                    team_name = team_name or tdoc.get("team_name") or tdoc.get("name")
        except Exception:
            pass
        return {
            "project_id": pid,
            "team_id": team_id,
            "team_name": team_name,
            "authenticated_student_id": str(ctx.student_id),
            "has_team_profiles": bool(explicit_profiles),
            "member_count": len(members),
            "members": [
                {
                    "id": m["id"],
                    "name": m["name"],
                    "role": m.get("role"),
                    "skills": m.get("skills") or [],
                    "responsibility": m.get("responsibility") or "",
                    "availability": m.get("availability") or "",
                    "is_account_user": bool(m.get("is_account_user")),
                    "is_current_user": str(m["id"]) == str(ctx.student_id)
                    or (
                        bool(ctx.user_doc.get("name"))
                        and (m.get("name") or "").strip().lower() == str(ctx.user_doc.get("name") or "").strip().lower()
                        and bool(m.get("is_account_user"))
                    ),
                }
                for m in members
            ],
            "note": (
                "No additional teammates are recorded yet beyond the project owner; ask the student to share teammate details if working in a team."
                if len(members) <= 1 and not explicit_profiles
                else "Verified team membership retrieved for your project (no private contact details exposed)."
            ),
        }

    def handle_get_team_member_details(ctx: Any, args: MemberLookupArgs) -> dict[str, Any]:
        member, err = _resolve_single_member(ctx, args.member_id, args.member_query)
        if err:
            return err
        safe_member = {
            k: v for k, v in member.items() if k not in ("password_hash", "email", "phone", "credentials")
        }
        return {"status": "found", "member": safe_member}

    def handle_get_team_member_tasks(ctx: Any, args: MemberLookupArgs) -> dict[str, Any]:
        proj = _require_project(ctx)
        pid = _canonical_project_str(proj)
        agent = ProgressTrackingAgent(ctx.db)
        raw_tasks, raw_milestones = agent._load_raw_tasks_and_milestones(proj)
        metrics = agent._compute_completion_metrics(raw_tasks, raw_milestones)
        enriched = metrics["tasks"]

        team_id = proj.get("team_id") or None
        team_name = proj.get("team_name") or None
        teams_col_name = getattr(Config, "MONGODB_COLLECTION_TEAMS", "teams")
        try:
            if ctx.db is not None and teams_col_name in ctx.db.list_collection_names():
                tdoc = ctx.db[teams_col_name].find_one({"project_id": pid})
                if tdoc:
                    team_id = team_id or str(tdoc.get("team_id") or tdoc.get("id") or tdoc.get("_id") or "")
                    team_name = team_name or tdoc.get("team_name") or tdoc.get("name")
        except Exception:
            pass

        def _summarize_task(t: dict[str, Any]) -> dict[str, Any]:
            raw_status = str(t.get("status") or "Pending")
            if t.get("is_overdue") and raw_status.lower() != "completed":
                display_status = "Delayed"
            elif raw_status.lower() == "in progress":
                display_status = "Ongoing"
            else:
                display_status = raw_status
            return {
                "id": t["id"],
                "title": t["title"],
                "status": raw_status,
                "display_status": display_status,
                "priority": t["priority"],
                "due_date": t.get("due_date"),
                "is_overdue": bool(t.get("is_overdue")),
            }

        def _counts(task_items: list[dict[str, Any]]) -> dict[str, int]:
            c = {"completed": 0, "ongoing": 0, "pending": 0, "delayed": 0}
            for item in task_items:
                st = str(item.get("display_status") or item.get("status") or "").lower()
                if st == "completed":
                    c["completed"] += 1
                elif st == "delayed" or item.get("is_overdue"):
                    c["delayed"] += 1
                elif st in ("ongoing", "in progress"):
                    c["ongoing"] += 1
                else:
                    c["pending"] += 1
            return c

        # If no specific member query provided, return per-member grouped view + unassigned tasks
        if not args.member_id and not args.member_query:
            members = _resolve_project_members(ctx.db, proj)
            grouped: list[dict[str, Any]] = []
            assigned_task_ids: set[str] = set()
            for m in members:
                mid = str(m["id"])
                mname = (m.get("name") or "").strip().lower()
                mtasks = []
                for t in enriched:
                    if str(t.get("assigned_to") or "") == mid or (
                        isinstance(t.get("assignee"), dict)
                        and (
                            str(t["assignee"].get("id") or "") == mid
                            or (t["assignee"].get("name") or "").strip().lower() == mname
                        )
                    ):
                        assigned_task_ids.add(str(t["id"]))
                        mtasks.append(_summarize_task(t))
                is_me = mid == str(ctx.student_id)
                grouped.append(
                    {
                        "member_id": mid,
                        "member": m["name"],
                        "role": m.get("role"),
                        "responsibility": m.get("responsibility") or "",
                        "is_current_user": is_me,
                        "task_count": len(mtasks),
                        "status_counts": _counts(mtasks),
                        "tasks": mtasks,
                    }
                )
            unassigned = [_summarize_task(t) for t in enriched if str(t["id"]) not in assigned_task_ids]
            has_assignments = bool(assigned_task_ids)
            return {
                "project_id": pid,
                "project_title": proj.get("project_title") or proj.get("title"),
                "project_objectives": proj.get("objectives") or [],
                "team_id": team_id,
                "team_name": team_name,
                "authenticated_student_id": str(ctx.student_id),
                "has_recorded_assignments": has_assignments,
                "grouped_tasks": grouped,
                "unassigned_tasks": unassigned,
                "note": (
                    "Formal task assignments are not recorded yet. Clearly tell the student before suggesting a task distribution based on project objectives and roles."
                    if not has_assignments
                    else "Verified task assignments grouped by team member (current user marked with is_current_user=true)."
                ),
            }

        member, err = _resolve_single_member(ctx, args.member_id, args.member_query)
        if err:
            return err
        mid = str(member["id"])
        mname = (member.get("name") or "").strip().lower()
        assigned = [
            _summarize_task(t)
            for t in enriched
            if str(t.get("assigned_to") or "") == mid
            or (isinstance(t.get("assignee"), dict) and ((t["assignee"].get("id") == mid) or (t["assignee"].get("name") or "").strip().lower() == mname))
        ]
        return {
            "member": {
                "id": mid,
                "name": member["name"],
                "role": member.get("role"),
                "is_current_user": mid == str(ctx.student_id),
            },
            "count": len(assigned),
            "status_counts": _counts(assigned),
            "tasks": assigned,
        }

    def handle_get_team_workload(ctx: Any, _args: EmptyTeamArgs) -> dict[str, Any]:
        proj = _require_project(ctx)
        agent = ProgressTrackingAgent(ctx.db)
        raw_tasks, raw_milestones = agent._load_raw_tasks_and_milestones(proj)
        metrics = agent._compute_completion_metrics(raw_tasks, raw_milestones)
        wl = compute_team_workload(ctx.db, proj, raw_tasks, metrics["tasks"])
        total_assigned = sum(m["assigned_tasks"] for m in wl["members"])
        wl["workload_calculable"] = total_assigned > 0
        if total_assigned == 0:
            wl["message"] = "No tasks are currently assigned to team members, so workload cannot be calculated accurately yet."
        return wl

    def handle_get_team_progress_summary(ctx: Any, _args: EmptyTeamArgs) -> dict[str, Any]:
        proj = _require_project(ctx)
        snap = ProgressTrackingAgent(ctx.db).evaluate_project_progress(proj, user_doc=ctx.user_doc)
        return {
            "project_id": snap["project_id"],
            "overall_completion_pct": snap["overall_completion_pct"],
            "health": {
                "score": snap["health"].get("score"),
                "band": snap["health"].get("band"),
                "status": snap["health"].get("status"),
            },
            "task_stats": snap["task_stats"],
            "milestone_stats": snap["milestone_stats"],
            "overdue_tasks": [
                {"id": t["id"], "title": t["title"], "assignee": (t.get("assignee") or {}).get("name") if isinstance(t.get("assignee"), dict) else None, "days_overdue": t["days_overdue"]}
                for t in (snap.get("delays") or {}).get("overdue_tasks", [])[:8]
            ],
            "blockers": [{"title": b.get("title"), "severity": b.get("severity")} for b in snap.get("blockers", [])[:5]],
            "team_workload": snap.get("team_workload"),
        }

    def handle_recommend_task_assignment(ctx: Any, args: RecommendAssignmentArgs) -> dict[str, Any]:
        proj = _require_project(ctx)
        members = _resolve_project_members(ctx.db, proj)
        if not members:
            return {
                "is_recommendation": True,
                "status": "missing_team_data",
                "message": "No team profiles exist yet. Ask the student to add teammate names, roles, and skills before suggesting assignments.",
            }
        agent = ProgressTrackingAgent(ctx.db)
        raw_tasks, raw_milestones = agent._load_raw_tasks_and_milestones(proj)
        metrics = agent._compute_completion_metrics(raw_tasks, raw_milestones)
        wl = compute_team_workload(ctx.db, proj, raw_tasks, metrics["tasks"])
        wl_by_id = {m["id"]: m for m in wl["members"]}

        if args.task_id or args.task_query:
            target, err = _resolve_single_task(ctx, args.task_id, args.task_query)
            if err:
                return err
            target_tasks = [target]
        else:
            target_tasks = [t for t in metrics["tasks"] if t["status"] != "Completed"][:6]

        recs: list[dict[str, Any]] = []
        for t in target_tasks:
            text_blob = f"{t.get('title', '')} {t.get('milestone', '')}".lower()
            best_member = None
            best_score = -1e9
            best_reason = ""
            for m in members:
                m_skills = [s.lower() for s in (m.get("skills") or [])]
                role_text = f"{m.get('role', '')} {m.get('responsibility', '')}".lower()
                skill_hits = [s for s in m_skills if s in text_blob]
                role_words = [w for w in role_text.split() if len(w) > 3 and w in text_blob]
                m_wl = wl_by_id.get(m["id"], {})
                active_load = int(m_wl.get("in_progress_tasks", 0)) + int(m_wl.get("pending_tasks", 0))
                score = len(skill_hits) * 4.0 + len(role_words) * 2.0 - active_load * 1.2
                if score > best_score:
                    best_score = score
                    best_member = m
                    matched_bits = skill_hits or role_words
                    best_reason = (
                        f"Matches skills/role ({', '.join(matched_bits[:3])}); currently {active_load} active task(s)."
                        if matched_bits
                        else f"Lowest active workload ({active_load} active task(s)) among recorded teammates."
                    )
            if best_member:
                recs.append({
                    "task_id": t["id"],
                    "task_title": t["title"],
                    "recommended_member_id": best_member["id"],
                    "recommended_member": best_member["name"],
                    "role": best_member.get("role"),
                    "reason": best_reason,
                })

        return {
            "is_recommendation": True,
            "distinction_note": "These are skill-and-workload-based suggestions, not verified commitments.",
            "recommendations": recs,
        }

    def handle_add_project_team_member(ctx: Any, args: AddTeamMemberArgs) -> dict[str, Any]:
        proj = _require_project(ctx)
        clean_name = args.name.strip()
        existing_members = _resolve_project_members(ctx.db, proj)
        dup = [m for m in existing_members if (m.get("name") or "").strip().lower() == clean_name.lower()]
        if dup and not ctx.is_direct_confirmed_execution:
            return {
                "status": "clarification_required",
                "message": f"A teammate named '{dup[0]['name']}' already exists on this project. Did you mean to update their details instead?",
                "existing_member": dup[0],
            }

        clean_skills = _normalize_str_skills(args.skills)
        if not ctx.is_direct_confirmed_execution:
            conf = create_conf_fn(
                ctx,
                action_name="add_project_team_member",
                title=f"Add Team Member: {clean_name}",
                summary=f"Add '{clean_name}' ({args.role}) with skills [{', '.join(clean_skills) or 'none'}] to project team profiles.",
                payload={
                    "name": clean_name,
                    "role": args.role.strip(),
                    "skills": clean_skills,
                    "responsibility": args.responsibility.strip(),
                    "availability": args.availability.strip(),
                },
                preview={
                    "entity_type": "team_member",
                    "name": clean_name,
                    "role": args.role.strip(),
                    "skills": clean_skills,
                },
            )
            return {
                "status": "confirmation_required",
                "message": f"Confirmation required before adding teammate '{clean_name}' ({args.role}) to MongoDB.",
                "confirmation": conf,
            }

        current_profiles = list(proj.get("team_profiles") or [])
        if not current_profiles and existing_members:
            current_profiles = [
                {
                    "id": m["id"],
                    "name": m["name"],
                    "email": m.get("email", ""),
                    "role": m.get("role", "student"),
                    "skills": m.get("skills") or [],
                    "responsibility": m.get("responsibility", ""),
                    "availability": m.get("availability", ""),
                }
                for m in existing_members
            ]
        current_profiles.append({
            "id": f"member-{len(current_profiles) + 1}-{uuid.uuid4().hex[:6]}",
            "name": clean_name,
            "email": "",
            "role": args.role.strip(),
            "skills": clean_skills,
            "responsibility": args.responsibility.strip(),
            "availability": args.availability.strip(),
        })
        updated_members = update_project_team(ctx.db, proj, ctx.user_doc, {"team_members": current_profiles})
        return {"status": "executed", "member_count": len(updated_members), "members": updated_members}

    def handle_update_team_member_details(ctx: Any, args: UpdateTeamMemberArgs) -> dict[str, Any]:
        proj = _require_project(ctx)
        member, err = _resolve_single_member(ctx, args.member_id, args.member_query)
        if err:
            return err

        changes: dict[str, Any] = {}
        if args.role is not None:
            changes["role"] = args.role.strip()
        if args.skills is not None:
            changes["skills"] = _normalize_str_skills(args.skills)
        if args.responsibility is not None:
            changes["responsibility"] = args.responsibility.strip()
        if args.availability is not None:
            changes["availability"] = args.availability.strip()
        if not changes:
            raise ValidationError("Provide at least one field (role, skills, responsibility, or availability) to update.")

        if not ctx.is_direct_confirmed_execution:
            conf = create_conf_fn(
                ctx,
                action_name="update_team_member_details",
                title=f"Update Team Member: {member['name']}",
                summary=f"Update profile details ({', '.join(changes.keys())}) for '{member['name']}'.",
                payload={"member_id": str(member["id"]), **changes},
                preview={"entity_type": "team_member", "member_id": member["id"], "name": member["name"], "updates": changes},
            )
            return {
                "status": "confirmation_required",
                "message": f"Confirmation required before updating '{member['name']}' profile details.",
                "confirmation": conf,
            }

        existing_members = _resolve_project_members(ctx.db, proj)
        updated_profiles = []
        for m in existing_members:
            entry = {
                "id": m["id"],
                "name": m["name"],
                "email": m.get("email", ""),
                "role": m.get("role", "team member"),
                "skills": m.get("skills") or [],
                "responsibility": m.get("responsibility", ""),
                "availability": m.get("availability", ""),
            }
            if str(m["id"]) == str(member["id"]):
                entry.update(changes)
            updated_profiles.append(entry)

        updated_members = update_project_team(ctx.db, proj, ctx.user_doc, {"team_members": updated_profiles})
        return {"status": "executed", "member": next((x for x in updated_members if x["id"] == member["id"]), None), "members": updated_members}

    def _assign_task_common(ctx: Any, args: AssignTaskArgs, action_name: str) -> dict[str, Any]:
        proj = _require_project(ctx)
        task, t_err = _resolve_single_task(ctx, args.task_id, args.task_query)
        if t_err:
            return t_err
        member, m_err = _resolve_single_member(ctx, args.member_id, args.member_query)
        if m_err:
            return m_err

        if not ctx.is_direct_confirmed_execution:
            verb = "Reassign" if action_name == "reassign_project_task" else "Assign"
            conf = create_conf_fn(
                ctx,
                action_name=action_name,
                title=f"{verb} Task: {task['title']}",
                summary=f"{verb} '{task['title']}' to {member['name']} ({member.get('role')}).",
                payload={
                    "task_id": task["id"],
                    "member_id": str(member["id"]),
                    "reason": args.reason,
                },
                preview={
                    "entity_type": "task_assignment",
                    "task_id": task["id"],
                    "task_title": task["title"],
                    "assignee_id": member["id"],
                    "assignee_name": member["name"],
                },
            )
            return {
                "status": "confirmation_required",
                "message": f"Confirmation required before assigning '{task['title']}' to '{member['name']}'.",
                "confirmation": conf,
            }

        updated = TaskRepository.update_task(
            task["id"],
            {
                "assigned_to": str(member["id"]),
                "assignee": {"id": str(member["id"]), "name": member["name"], "role": member.get("role")},
            },
            student_id=ctx.student_id,
            db=ctx.db,
        )
        if not updated:
            raise ValidationError(f"Could not update assignment for task '{task['title']}'.")
        TaskRepository.log_activity(
            task_id=task["id"],
            project_id=_canonical_project_str(proj),
            student_id=ctx.student_id,
            action="TASK_ASSIGNED",
            details=f"Assigned to {member['name']} ({args.reason})",
            task_title=task["title"],
            db=ctx.db,
        )
        return {
            "status": "executed",
            "task": updated,
            "assigned_to": member["name"],
            "member_id": member["id"],
        }

    def handle_assign_task_to_team_member(ctx: Any, args: AssignTaskArgs) -> dict[str, Any]:
        return _assign_task_common(ctx, args, "assign_task_to_team_member")

    def handle_reassign_project_task(ctx: Any, args: AssignTaskArgs) -> dict[str, Any]:
        return _assign_task_common(ctx, args, "reassign_project_task")

    def handle_get_tech_stack_recommendations(ctx: Any, args: GetTechStackToolArgs) -> dict[str, Any]:
        from services.tech_stack_service import TechStackService

        proj = _require_project(ctx)
        pid = _canonical_project_str(proj)
        svc = TechStackService(db=ctx.db)
        if args.generate_if_missing:
            state = svc.get_project_tech_stack_state(pid, ctx.student_id)
            if not state.get("latest_report"):
                rec = svc.recommend_for_project(pid, ctx.student_id)
                return {
                    "selected_technologies": rec.get("selected_technologies") or [],
                    "report": rec.get("report"),
                    "generated": True,
                }
        return svc.get_project_tech_stack_state(pid, ctx.student_id)

    return [
        tool_spec_cls(
            name="get_project_team",
            description="List project team member profiles, roles, skills, responsibilities, and availability.",
            category="read_only",
            requires_confirmation=False,
            args_model=EmptyTeamArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=handle_get_project_team,
        ),
        tool_spec_cls(
            name="get_team_member_details",
            description="Retrieve profile, skills, and role details for a specific team member by ID, name, or role.",
            category="read_only",
            requires_confirmation=False,
            args_model=MemberLookupArgs,
            parameters_schema={
                "type": "object",
                "properties": {"member_id": {"type": "string"}, "member_query": {"type": "string"}},
                "required": [],
            },
            handler=handle_get_team_member_details,
        ),
        tool_spec_cls(
            name="get_team_member_tasks",
            description="List tasks assigned to a specific team member or grouped across the team.",
            category="read_only",
            requires_confirmation=False,
            args_model=MemberLookupArgs,
            parameters_schema={
                "type": "object",
                "properties": {"member_id": {"type": "string"}, "member_query": {"type": "string"}},
                "required": [],
            },
            handler=handle_get_team_member_tasks,
        ),
        tool_spec_cls(
            name="get_team_workload",
            description="Calculate active task workload, completed contribution %, and overdue counts per teammate.",
            category="read_only",
            requires_confirmation=False,
            args_model=EmptyTeamArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=handle_get_team_workload,
        ),
        tool_spec_cls(
            name="get_team_progress_summary",
            description="Summarize overall team progress, milestones, overdue assigned tasks, and blockers.",
            category="read_only",
            requires_confirmation=False,
            args_model=EmptyTeamArgs,
            parameters_schema={"type": "object", "properties": {}, "required": []},
            handler=handle_get_team_progress_summary,
        ),
        tool_spec_cls(
            name="recommend_task_assignment",
            description="Recommend balanced task assignments matching teammate skills and active workload.",
            category="analysis",
            requires_confirmation=False,
            args_model=RecommendAssignmentArgs,
            parameters_schema={
                "type": "object",
                "properties": {"task_id": {"type": "string"}, "task_query": {"type": "string"}},
                "required": [],
            },
            handler=handle_recommend_task_assignment,
        ),
        tool_spec_cls(
            name="add_project_team_member",
            description="Propose adding a teammate profile (name, role, skills, responsibility) to project; requires confirmation.",
            category="state_changing",
            requires_confirmation=True,
            args_model=AddTeamMemberArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "role": {"type": "string"},
                    "skills": {"type": "array", "items": {"type": "string"}},
                    "responsibility": {"type": "string"},
                    "availability": {"type": "string"},
                },
                "required": ["name"],
            },
            handler=handle_add_project_team_member,
        ),
        tool_spec_cls(
            name="update_team_member_details",
            description="Propose updating an existing teammate's role, skills, or responsibilities; requires confirmation.",
            category="state_changing",
            requires_confirmation=True,
            args_model=UpdateTeamMemberArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "member_id": {"type": "string"},
                    "member_query": {"type": "string"},
                    "role": {"type": "string"},
                    "skills": {"type": "array", "items": {"type": "string"}},
                    "responsibility": {"type": "string"},
                    "availability": {"type": "string"},
                },
                "required": [],
            },
            handler=handle_update_team_member_details,
        ),
        tool_spec_cls(
            name="assign_task_to_team_member",
            description="Propose assigning a project task to a team member; requires confirmation.",
            category="state_changing",
            requires_confirmation=True,
            args_model=AssignTaskArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "task_id": {"type": "string"},
                    "task_query": {"type": "string"},
                    "member_id": {"type": "string"},
                    "member_query": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": [],
            },
            handler=handle_assign_task_to_team_member,
        ),
        tool_spec_cls(
            name="reassign_project_task",
            description="Propose reassigning a project task to another team member; requires confirmation.",
            category="state_changing",
            requires_confirmation=True,
            args_model=AssignTaskArgs,
            parameters_schema={
                "type": "object",
                "properties": {
                    "task_id": {"type": "string"},
                    "task_query": {"type": "string"},
                    "member_id": {"type": "string"},
                    "member_query": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": [],
            },
            handler=handle_reassign_project_task,
        ),
        tool_spec_cls(
            name="get_tech_stack_recommendations",
            description="Retrieve saved technologies & AI Tech Stack recommendations tailored to team skills.",
            category="analysis",
            requires_confirmation=False,
            args_model=GetTechStackToolArgs,
            parameters_schema={
                "type": "object",
                "properties": {"generate_if_missing": {"type": "boolean"}},
                "required": [],
            },
            handler=handle_get_tech_stack_recommendations,
        ),
    ]
