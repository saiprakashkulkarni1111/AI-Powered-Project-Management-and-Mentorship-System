"""
Centralized Multi-Agent Orchestrator Agent.
Coordinates the academic mentoring pipeline between Feasibility Analysis Agent,
Scope Definition Agent, and future teammate agents.
Uses a deterministic Python state machine for workflow control and conditional routing.
"""

import logging
import uuid
import time
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List

from config import Config
from schemas.workflow_schema import (
    WorkflowStateDocument,
    WorkflowStatus,
    WorkflowStage,
    ExecutionStatus,
    StudentActionType,
    AgentExecutionRecord,
)
from repositories.workflow_repository import WorkflowRepository
from repositories.project_repository import ProjectRepository
from repositories.user_repository import UserRepository
from services.feasibility_service import FeasibilityService
from services.scope_service import ScopeService
from agents.agent_registry import AgentRegistry

logger = logging.getLogger(__name__)


class OrchestratorAgent:
    def __init__(
        self,
        workflow_repo: Optional[WorkflowRepository] = None,
        feasibility_service: Optional[FeasibilityService] = None,
        scope_service: Optional[ScopeService] = None,
        project_repo: Optional[ProjectRepository] = None,
        user_repo: Optional[UserRepository] = None,
        milestone_planner_fn: Optional[Any] = None,
    ):
        self.workflow_repo = workflow_repo or WorkflowRepository()
        self.feasibility_service = feasibility_service or FeasibilityService()
        self.scope_service = scope_service or ScopeService()
        self.project_repo = project_repo or ProjectRepository()
        self.user_repo = user_repo or UserRepository()
        self.milestone_planner_fn = milestone_planner_fn

    def start_or_resume_workflow(
        self,
        student_id: str,
        project_id: str,
        initial_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Starts a new workflow or resumes an active one for the given student and project.
        Returns the initial workflow document.
        """
        # 1. Check existing workflows for project
        latest_wf = self.workflow_repo.get_latest_for_project(project_id, student_id=student_id)
        if latest_wf:
            status = latest_wf.get("workflow_status")
            if status in [
                WorkflowStatus.RUNNING.value,
                WorkflowStatus.AWAITING_CLARIFICATION.value,
                WorkflowStatus.AWAITING_CONFIRMATION.value,
            ]:
                logger.info(
                    f"Resuming active workflow {latest_wf.get('workflow_id')} (status: {status}) for project {project_id}"
                )
                return latest_wf

        # 2. Determine workflow version
        history = self.workflow_repo.get_workflows_for_project(project_id, student_id=student_id)
        next_ver = len(history) + 1

        # 3. Create new workflow state document
        workflow_id = f"wf_{uuid.uuid4().hex[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()

        wf_doc = WorkflowStateDocument(
            workflow_id=workflow_id,
            student_id=student_id,
            project_id=project_id,
            workflow_version=next_ver,
            workflow_status=WorkflowStatus.RUNNING,
            current_stage=WorkflowStage.FEASIBILITY.value,
            completed_stages=[],
            pending_stages=[
                WorkflowStage.FEASIBILITY.value,
                WorkflowStage.SCOPE.value,
                WorkflowStage.TECH_STACK.value,
                WorkflowStage.MILESTONES.value,
                WorkflowStage.ROADMAP.value,
            ],
            failed_stages=[],
            pending_student_action=StudentActionType.NONE,
            created_at=now_iso,
            updated_at=now_iso,
        )

        self.workflow_repo.create_workflow(wf_doc.model_dump())

        # If project inputs were passed, synchronize them to ProjectRepository
        if initial_context:
            try:
                sync_payload = dict(initial_context)
                sync_payload["project_id"] = project_id
                sync_payload["student_id"] = student_id
                self.project_repo.upsert_project(sync_payload, student_id=student_id)
            except Exception as sync_err:
                logger.warning(f"Project sync warning during workflow initialization: {sync_err}")

        return wf_doc.model_dump()

    def execute_stage(self, workflow_id: str) -> Dict[str, Any]:
        """
        Main deterministic state-machine execution cycle.
        Safely acquires lease, runs current agent stage, handles conditional routing,
        and transitions state.
        """
        lease_token = self.workflow_repo.acquire_lease(workflow_id)
        if not lease_token:
            logger.info(f"Workflow {workflow_id} is currently leased or executing.")
            wf = self.workflow_repo.get_workflow(workflow_id)
            return wf or {}

        try:
            wf = self.workflow_repo.get_workflow(workflow_id)
            if not wf:
                raise ValueError(f"Workflow {workflow_id} not found.")

            current_stage = wf.get("current_stage")
            student_id = wf.get("student_id")
            project_id = wf.get("project_id")

            # Retrieve fresh project context
            project_doc = self.project_repo.get_project_by_id(project_id, student_id=student_id) or {}
            student_user = self.user_repo.find_by_id(student_id) or {}

            # =========================================================================
            # STAGE 1: FEASIBILITY ANALYSIS
            # =========================================================================
            if current_stage == WorkflowStage.FEASIBILITY.value or current_stage == "feasibility_analysis":
                logger.info(f"Executing Feasibility Analysis stage for workflow {workflow_id}")
                exec_id = f"exec_{uuid.uuid4().hex[:10]}"
                t0 = time.time()

                self.workflow_repo.record_execution({
                    "execution_id": exec_id,
                    "workflow_id": workflow_id,
                    "student_id": student_id,
                    "project_id": project_id,
                    "agent_name": "Feasibility Analysis Agent",
                    "execution_status": ExecutionStatus.RUNNING.value,
                    "started_at": datetime.now(timezone.utc).isoformat(),
                    "retry_count": wf.get("retry_count", 0),
                })

                feas_input = {
                    "student_id": student_id,
                    "project_id": project_id,
                    "project_title": project_doc.get("project_title") or "Academic Project",
                    "problem_statement": project_doc.get("problem_statement") or "Academic Project Proposal",
                    "domain": project_doc.get("domain") or "Computer Science",
                    "academic_level": project_doc.get("academic_level") or "Undergraduate",
                    "student_skills": project_doc.get("student_skills") or student_user.get("skills") or [],
                    "team_size": project_doc.get("team_size") or 1,
                    "duration_weeks": project_doc.get("duration_weeks") or 12,
                    "available_hours_per_week": project_doc.get("available_hours_per_week") or 15.0,
                    "budget": project_doc.get("budget"),
                    "preferred_technologies": project_doc.get("preferred_technologies") or [],
                    "available_resources": project_doc.get("available_resources") or [],
                    "constraints": project_doc.get("constraints") or [],
                    "clarification_answers": wf.get("clarification_answers") or {},
                    "is_reanalysis": bool(wf.get("clarification_answers") or wf.get("feasibility_report_id")),
                    "previous_report_id": wf.get("feasibility_report_id"),
                }

                try:
                    feas_res = self.feasibility_service.analyze_and_store(
                        raw_input_dict=feas_input, current_user_id=student_id
                    )
                except Exception as feas_err:
                    dur_ms = round((time.time() - t0) * 1000, 2)
                    self.workflow_repo.update_execution(exec_id, {
                        "execution_status": ExecutionStatus.FAILED.value,
                        "completed_at": datetime.now(timezone.utc).isoformat(),
                        "duration_ms": dur_ms,
                        "sanitized_error_details": str(feas_err),
                    })
                    self.workflow_repo.update_workflow(workflow_id, {
                        "workflow_status": WorkflowStatus.FAILED.value,
                        "failed_stages": list(set(wf.get("failed_stages", []) + [WorkflowStage.FEASIBILITY.value])),
                        "error_details": f"Feasibility Agent failed: {str(feas_err)}",
                    })
                    return self.workflow_repo.get_workflow(workflow_id)

                dur_ms = round((time.time() - t0) * 1000, 2)
                feas_rep = feas_res.get("report") or {}
                verdict = feas_rep.get("verdict", "feasible")
                score = feas_rep.get("feasibility_score")
                report_id = feas_res.get("report_id")

                self.workflow_repo.update_execution(exec_id, {
                    "execution_status": ExecutionStatus.COMPLETED.value,
                    "output_report_reference": report_id,
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "duration_ms": dur_ms,
                })

                completed_stages = list(set(wf.get("completed_stages", []) + [WorkflowStage.FEASIBILITY.value]))
                summary = {
                    "report_id": report_id,
                    "verdict": verdict,
                    "feasibility_score": score,
                    "refined_problem_statement": feas_rep.get("refined_problem_statement"),
                    "strengths": feas_rep.get("strengths", []),
                    "concerns": feas_rep.get("concerns", []),
                    "suggested_changes": feas_rep.get("suggested_changes", []),
                    "clarifying_questions": feas_rep.get("clarifying_questions", []),
                }

                # -------------------------------------------------------------
                # CONDITIONAL ROUTING BASED ON FEASIBILITY VERDICT
                # -------------------------------------------------------------
                if verdict == "feasible":
                    # FEASIBLE: Advance automatically to Scope Definition Agent
                    logger.info(f"Verdict 'feasible' -> Advancing workflow {workflow_id} to Scope Definition")
                    self.workflow_repo.update_workflow(workflow_id, {
                        "feasibility_report_id": report_id,
                        "feasibility_summary": summary,
                        "completed_stages": completed_stages,
                        "current_stage": WorkflowStage.SCOPE.value,
                        "workflow_status": WorkflowStatus.RUNNING.value,
                        "pending_student_action": StudentActionType.NONE.value,
                    })
                    # Immediately cascade to Stage 2 within the same leased cycle
                    return self._execute_scope_stage_internal(
                        workflow_id, report_id, feas_rep, project_doc, student_id, student_skills_fallback=student_user.get("skills") or []
                    )

                elif verdict == "feasible_with_changes":
                    # FEASIBLE WITH CHANGES: Pause workflow, require student confirmation/revision
                    logger.info(f"Verdict 'feasible_with_changes' -> Pausing workflow {workflow_id} for student confirmation")
                    self.workflow_repo.update_workflow(workflow_id, {
                        "feasibility_report_id": report_id,
                        "feasibility_summary": summary,
                        "completed_stages": completed_stages,
                        "current_stage": WorkflowStage.SCOPE.value,
                        "workflow_status": WorkflowStatus.AWAITING_CONFIRMATION.value,
                        "pending_student_action": StudentActionType.CONFIRMATION_REQUIRED.value,
                    })
                    return self.workflow_repo.get_workflow(workflow_id)

                elif verdict == "too_vague":
                    # TOO VAGUE: Pause workflow, require clarification answers
                    logger.info(f"Verdict 'too_vague' -> Pausing workflow {workflow_id} for student clarification")
                    self.workflow_repo.update_workflow(workflow_id, {
                        "feasibility_report_id": report_id,
                        "feasibility_summary": summary,
                        "completed_stages": completed_stages,
                        "current_stage": WorkflowStage.FEASIBILITY.value,
                        "workflow_status": WorkflowStatus.AWAITING_CLARIFICATION.value,
                        "pending_student_action": StudentActionType.CLARIFICATION_REQUIRED.value,
                        "clarification_questions": feas_rep.get("clarifying_questions", []),
                    })
                    return self.workflow_repo.get_workflow(workflow_id)

                else:
                    # NOT FEASIBLE: Pause workflow, blockers identified, do not proceed downstream
                    logger.info(f"Verdict 'not_feasible' -> Halting downstream pipeline for workflow {workflow_id}")
                    self.workflow_repo.update_workflow(workflow_id, {
                        "feasibility_report_id": report_id,
                        "feasibility_summary": summary,
                        "completed_stages": completed_stages,
                        "current_stage": WorkflowStage.FEASIBILITY.value,
                        "workflow_status": WorkflowStatus.PAUSED_NOT_FEASIBLE.value,
                        "failed_stages": list(set(wf.get("failed_stages", []) + ["feasibility_analysis"])),
                        "pending_student_action": StudentActionType.NONE.value,
                    })
                    return self.workflow_repo.get_workflow(workflow_id)

            # =========================================================================
            # STAGE 2: SCOPE DEFINITION
            # =========================================================================
            elif current_stage == WorkflowStage.SCOPE.value or current_stage == "scope_definition":
                feas_id = wf.get("feasibility_report_id")
                feas_doc = self.feasibility_service.repository.get_report_by_id(feas_id) if feas_id else None
                feas_rep = feas_doc.get("feasibility_report", {}) if feas_doc else {}
                return self._execute_scope_stage_internal(
                    workflow_id, feas_id, feas_rep, project_doc, student_id, student_skills_fallback=student_user.get("skills") or []
                )

            # =========================================================================
            # STAGE 3/4 -> STAGE 5: MILESTONE & TIMELINE PLANNING (TECH STACK OPTIONAL)
            # =========================================================================
            elif current_stage in (WorkflowStage.MILESTONES.value, WorkflowStage.TECH_STACK.value, "milestone_timeline_planning"):
                return self._execute_milestone_stage_internal(workflow_id, wf, project_doc, student_id)

            return self.workflow_repo.get_workflow(workflow_id)

        finally:
            self.workflow_repo.release_lease(workflow_id, lease_token)

    def _execute_scope_stage_internal(
        self,
        workflow_id: str,
        feasibility_report_id: str,
        feas_rep: Dict[str, Any],
        project_doc: Dict[str, Any],
        student_id: str,
        student_skills_fallback: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Internal worker executing Scope Definition Agent with upstream feasibility data."""
        project_id = project_doc.get("project_id") or "proj_default"
        logger.info(f"Executing Academic Scope Agent stage for workflow {workflow_id}")

        exec_id = f"exec_{uuid.uuid4().hex[:10]}"
        t0 = time.time()
        wf = self.workflow_repo.get_workflow(workflow_id) or {}

        self.workflow_repo.record_execution({
            "execution_id": exec_id,
            "workflow_id": workflow_id,
            "student_id": student_id,
            "project_id": project_id,
            "agent_name": "Scope Definition Agent",
            "execution_status": ExecutionStatus.RUNNING.value,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "input_report_references": {"feasibility_report_id": feasibility_report_id},
            "retry_count": wf.get("retry_count", 0),
        })

        scope_input = {
            "student_id": student_id,
            "project_id": project_id,
            "feasibility_report_id": feasibility_report_id,
            "workflow_id": workflow_id,
            "project_title": project_doc.get("project_title") or "Academic Project",
            "original_problem_statement": project_doc.get("problem_statement") or "Proposal",
            "approved_problem_statement": feas_rep.get("refined_problem_statement") or project_doc.get("problem_statement"),
            "academic_level": project_doc.get("academic_level") or "Undergraduate",
            "project_domain": project_doc.get("domain") or "Computer Science",
            "student_skills": project_doc.get("student_skills") or student_skills_fallback or [],
            "feasibility_score": feas_rep.get("feasibility_score"),
            "feasibility_verdict": feas_rep.get("verdict", "feasible"),
            "feasibility_recommendations": feas_rep.get("suggested_changes", []),
            "identified_risks": feas_rep.get("concerns", []),
            "duration_weeks": project_doc.get("duration_weeks") or 12,
            "team_size": project_doc.get("team_size") or 1,
            "available_resources": project_doc.get("available_resources") or [],
            "constraints": project_doc.get("constraints") or [],
            "clarification_answers": wf.get("clarification_answers") or {},
        }

        try:
            scope_res = self.scope_service.generate_and_store(
                raw_input_dict=scope_input, current_user_id=student_id
            )
        except Exception as scope_err:
            dur_ms = round((time.time() - t0) * 1000, 2)
            self.workflow_repo.update_execution(exec_id, {
                "execution_status": ExecutionStatus.FAILED.value,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "duration_ms": dur_ms,
                "sanitized_error_details": str(scope_err),
            })
            self.workflow_repo.update_workflow(workflow_id, {
                "workflow_status": WorkflowStatus.FAILED.value,
                "failed_stages": list(set(wf.get("failed_stages", []) + [WorkflowStage.SCOPE.value])),
                "error_details": f"Scope Agent failed: {str(scope_err)}",
            })
            return self.workflow_repo.get_workflow(workflow_id)

        dur_ms = round((time.time() - t0) * 1000, 2)
        scope_report_id = scope_res["scope_report_id"]
        scope_report = scope_res["report"]

        self.workflow_repo.update_execution(exec_id, {
            "execution_status": ExecutionStatus.COMPLETED.value,
            "output_report_reference": scope_report_id,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "duration_ms": dur_ms,
        })

        # Pass upstream Feasibility + Scope + Technology Stack context cleanly to Milestone Agent
        selected_tech = (
            project_doc.get("selected_technologies")
            or project_doc.get("preferred_technologies")
            or project_doc.get("technology_stack")
            or []
        )
        milestone_handoff = {
            "feasibility_report_id": feasibility_report_id,
            "scope_report_id": scope_report_id,
            "selected_technologies": selected_tech,
            "duration_weeks": project_doc.get("duration_weeks") or project_doc.get("total_weeks") or 12,
            "team_size": project_doc.get("team_size") or 1,
            "constraints": project_doc.get("constraints") or [],
            "available_resources": project_doc.get("available_resources") or [],
            "tech_stack_backend_available": False,
            "ready_for_milestone_planning": True,
        }
        # Persist selected technologies & objectives back to project_doc so Milestone & Tech Stack workspaces share canonical records
        try:
            proj_sync = dict(project_doc)
            proj_sync["project_id"] = project_id
            proj_sync["student_id"] = student_id
            if scope_report.get("project_objectives") and not proj_sync.get("objectives"):
                proj_sync["objectives"] = scope_report.get("project_objectives")
            if scope_report.get("project_overview") and not proj_sync.get("expected_outcome"):
                proj_sync["expected_outcome"] = scope_report.get("project_overview")
            if selected_tech and not proj_sync.get("technology_stack"):
                proj_sync["technology_stack"] = selected_tech
            self.project_repo.upsert_project(proj_sync, student_id=student_id)
        except Exception as proj_sync_err:
            logger.warning(f"Non-fatal project handoff sync warning: {proj_sync_err}")

        completed_stages = list(set(wf.get("completed_stages", []) + [WorkflowStage.SCOPE.value]))
        unavailable_stages = list(set((wf.get("unavailable_stages") or []) + [WorkflowStage.TECH_STACK.value]))
        pending_stages = [
            s for s in (wf.get("pending_stages") or [WorkflowStage.MILESTONES.value, WorkflowStage.ROADMAP.value])
            if s not in completed_stages and s not in unavailable_stages
        ]
        now_iso = datetime.now(timezone.utc).isoformat()

        # Check if workflow was configured to auto-run Milestone Planning immediately
        auto_run_milestones = bool(wf.get("auto_run_milestones"))
        self.workflow_repo.update_workflow(workflow_id, {
            "scope_report_id": scope_report_id,
            "scope_summary": {
                "scope_report_id": scope_report_id,
                "project_overview": scope_report.get("project_overview"),
                "core_modules_count": len(scope_report.get("core_modules", [])),
                "required_concepts": scope_report.get("required_concepts", []),
                "in_scope_features": scope_report.get("in_scope_features", []),
                "out_of_scope_features": scope_report.get("out_of_scope_features", []),
                "expected_deliverables": scope_report.get("expected_deliverables", []),
            },
            "milestone_handoff": milestone_handoff,
            "unavailable_stages": unavailable_stages,
            "tech_stack_status": "frontend_preview_only",
            "completed_stages": completed_stages,
            "pending_stages": pending_stages,
            "current_stage": WorkflowStage.MILESTONES.value,
            "workflow_status": WorkflowStatus.RUNNING.value if auto_run_milestones else WorkflowStatus.COMPLETED.value,
            "completed_at": None if auto_run_milestones else now_iso,
            "pending_student_action": StudentActionType.NONE.value,
        })

        updated_wf = self.workflow_repo.get_workflow(workflow_id)
        if auto_run_milestones:
            return self._execute_milestone_stage_internal(workflow_id, updated_wf, project_doc, student_id)
        return updated_wf

    def _execute_milestone_stage_internal(
        self,
        workflow_id: str,
        wf: Dict[str, Any],
        project_doc: Dict[str, Any],
        student_id: str,
    ) -> Dict[str, Any]:
        """Execute Stage 5 (Milestone & Timeline Planning Agent) using upstream Feasibility/Scope/Tech context."""
        project_id = project_doc.get("project_id") or wf.get("project_id") or "proj_default"
        logger.info(f"Executing Milestone & Timeline Planning stage for workflow {workflow_id}")

        exec_id = f"exec_{uuid.uuid4().hex[:10]}"
        t0 = time.time()
        self.workflow_repo.record_execution({
            "execution_id": exec_id,
            "workflow_id": workflow_id,
            "student_id": student_id,
            "project_id": project_id,
            "agent_name": "Milestone and Timeline Planning Agent",
            "execution_status": ExecutionStatus.RUNNING.value,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "input_report_references": {
                "feasibility_report_id": wf.get("feasibility_report_id"),
                "scope_report_id": wf.get("scope_report_id"),
            },
            "retry_count": wf.get("retry_count", 0),
        })

        try:
            if self.milestone_planner_fn is not None:
                proposal = self.milestone_planner_fn(wf=wf, project_doc=project_doc, student_id=student_id)
            else:
                from db.mongo import get_db
                from services.milestone_service import get_authenticated_user, get_project_context
                from services.planning_agent_service import generate_ai_project_plan

                db = get_db()
                user_doc = get_authenticated_user(db, student_id)
                mongo_project, members, member_map = get_project_context(db, project_id, user_doc)
                proposal = generate_ai_project_plan(
                    db,
                    mongo_project,
                    user_doc,
                    members,
                    member_map,
                    {
                        "title": mongo_project.get("title") or project_doc.get("project_title"),
                        "duration_weeks": project_doc.get("duration_weeks") or project_doc.get("total_weeks") or 12,
                        "technology_stack": (
                            project_doc.get("selected_technologies")
                            or project_doc.get("preferred_technologies")
                            or project_doc.get("technology_stack")
                            or []
                        ),
                    },
                )
        except Exception as ms_err:
            dur_ms = round((time.time() - t0) * 1000, 2)
            self.workflow_repo.update_execution(exec_id, {
                "execution_status": ExecutionStatus.FAILED.value,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "duration_ms": dur_ms,
                "sanitized_error_details": str(ms_err),
            })
            self.workflow_repo.update_workflow(workflow_id, {
                "workflow_status": WorkflowStatus.FAILED.value,
                "failed_stages": list(set(wf.get("failed_stages", []) + [WorkflowStage.MILESTONES.value])),
                "error_details": f"Milestone Planning Agent failed: {str(ms_err)}",
            })
            return self.workflow_repo.get_workflow(workflow_id)

        dur_ms = round((time.time() - t0) * 1000, 2)
        proposal_id = str(proposal.get("id") or proposal.get("_id") or "")
        self.workflow_repo.update_execution(exec_id, {
            "execution_status": ExecutionStatus.COMPLETED.value,
            "output_report_reference": proposal_id,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "duration_ms": dur_ms,
        })

        completed_stages = list(set((wf.get("completed_stages") or []) + [WorkflowStage.MILESTONES.value]))
        unavailable_stages = list(set((wf.get("unavailable_stages") or []) + [WorkflowStage.TECH_STACK.value]))
        pending_stages = [
            s for s in (wf.get("pending_stages") or [WorkflowStage.ROADMAP.value])
            if s not in completed_stages and s not in unavailable_stages
        ]
        now_iso = datetime.now(timezone.utc).isoformat()
        self.workflow_repo.update_workflow(workflow_id, {
            "milestone_proposal_id": proposal_id,
            "milestone_summary": {
                "proposal_id": proposal_id,
                "milestones_count": len(proposal.get("milestones") or []),
                "tasks_count": len(proposal.get("weekly_tasks") or []),
                "model_used": proposal.get("model_used"),
                "executive_summary": proposal.get("executive_summary"),
                "status": proposal.get("status", "pending_review"),
            },
            "unavailable_stages": unavailable_stages,
            "completed_stages": completed_stages,
            "pending_stages": pending_stages,
            "current_stage": WorkflowStage.ROADMAP.value,
            "workflow_status": WorkflowStatus.COMPLETED.value,
            "completed_at": now_iso,
            "pending_student_action": StudentActionType.NONE.value,
        })
        return self.workflow_repo.get_workflow(workflow_id)

    def run_milestone_stage(self, workflow_id: str, student_id: str) -> Dict[str, Any]:
        """Trigger Milestone & Timeline Planning stage for an existing completed/pending workflow."""
        wf = self.workflow_repo.get_workflow(workflow_id)
        if not wf:
            raise ValueError(f"Workflow {workflow_id} not found.")
        if wf.get("student_id") != student_id:
            raise PermissionError("Unauthorized: cannot run milestone planning for another student's workflow.")
        self.workflow_repo.update_workflow(workflow_id, {
            "current_stage": WorkflowStage.MILESTONES.value,
            "workflow_status": WorkflowStatus.RUNNING.value,
            "error_details": None,
        })
        return self.execute_stage(workflow_id)

    def submit_clarifications(
        self, workflow_id: str, student_id: str, answers: Dict[str, str]
    ) -> Dict[str, Any]:
        """
        Receives student answers to clarification questions.
        Updates workflow answers, clears action, and triggers context-aware reanalysis.
        """
        wf = self.workflow_repo.get_workflow(workflow_id)
        if not wf:
            raise ValueError(f"Workflow {workflow_id} not found.")
        if wf.get("student_id") != student_id:
            raise PermissionError("Unauthorized: cannot submit clarifications for another student's workflow.")

        existing_answers = wf.get("clarification_answers", {})
        existing_answers.update(answers)

        self.workflow_repo.update_workflow(workflow_id, {
            "clarification_answers": existing_answers,
            "pending_student_action": StudentActionType.NONE.value,
            "workflow_status": WorkflowStatus.RUNNING.value,
            "current_stage": WorkflowStage.FEASIBILITY.value,
        })

        return self.execute_stage(workflow_id)

    def confirm_recommendations(
        self,
        workflow_id: str,
        student_id: str,
        action: str = "approve",
        revised_statement: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Handles student decision when feasibility verdict is 'feasible_with_changes'.
        Action can be 'approve' (accept recommendations and proceed to Scope) or
        'revise' (adopt revised problem statement and re-analyze).
        """
        wf = self.workflow_repo.get_workflow(workflow_id)
        if not wf:
            raise ValueError(f"Workflow {workflow_id} not found.")
        if wf.get("student_id") != student_id:
            raise PermissionError("Unauthorized: cannot confirm recommendations for another student's workflow.")

        project_id = wf.get("project_id")

        if action == "revise" and revised_statement:
            # Update project problem statement cleanly via upsert_project
            existing_proj = self.project_repo.get_project_by_id(project_id, student_id=student_id) or {"project_id": project_id}
            existing_proj["problem_statement"] = revised_statement
            self.project_repo.upsert_project(existing_proj, student_id=student_id)
            self.workflow_repo.update_workflow(workflow_id, {
                "pending_student_action": StudentActionType.NONE.value,
                "workflow_status": WorkflowStatus.RUNNING.value,
                "current_stage": WorkflowStage.FEASIBILITY.value,
            })
            return self.execute_stage(workflow_id)

        # Action: approve recommendations and proceed directly to Scope Definition Agent
        self.workflow_repo.update_workflow(workflow_id, {
            "pending_student_action": StudentActionType.NONE.value,
            "workflow_status": WorkflowStatus.RUNNING.value,
            "current_stage": WorkflowStage.SCOPE.value,
        })
        return self.execute_stage(workflow_id)

    def retry_stage(
        self, workflow_id: str, student_id: str, stage_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Retries a failed stage without rerunning successfully completed stages.
        """
        wf = self.workflow_repo.get_workflow(workflow_id)
        if not wf:
            raise ValueError(f"Workflow {workflow_id} not found.")
        if wf.get("student_id") != student_id:
            raise PermissionError("Unauthorized: cannot retry another student's workflow.")

        failed = wf.get("failed_stages", [])
        stage_to_retry = stage_name or (failed[-1] if failed else wf.get("current_stage"))

        self.workflow_repo.update_workflow(workflow_id, {
            "current_stage": stage_to_retry,
            "workflow_status": WorkflowStatus.RUNNING.value,
            "failed_stages": [s for s in failed if s != stage_to_retry],
            "retry_count": wf.get("retry_count", 0) + 1,
            "error_details": None,
        })

        return self.execute_stage(workflow_id)

    def resume_workflow(self, workflow_id: str, student_id: str) -> Dict[str, Any]:
        """Resumes an interrupted or paused workflow."""
        wf = self.workflow_repo.get_workflow(workflow_id)
        if not wf:
            raise ValueError(f"Workflow {workflow_id} not found.")
        if wf.get("student_id") != student_id:
            raise PermissionError("Unauthorized: cannot resume another student's workflow.")

        # Release any dead leases
        self.workflow_repo.release_lease(workflow_id)

        self.workflow_repo.update_workflow(workflow_id, {
            "workflow_status": WorkflowStatus.RUNNING.value,
        })

        return self.execute_stage(workflow_id)
