"""
Background Workflow Execution Runner.
Coordinates non-blocking multi-agent execution with durable MongoDB state,
atomic concurrency leases, thread pool execution, and startup crash recovery.
Compatible with standard Python and MongoDB Atlas without Redis/Celery.
"""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Optional, Dict, Any

from agents.orchestrator_agent import OrchestratorAgent
from repositories.workflow_repository import WorkflowRepository

logger = logging.getLogger(__name__)

# Bounded thread pool for background agent execution
_EXECUTOR: Optional[ThreadPoolExecutor] = None
_EXECUTOR_LOCK = threading.Lock()
MAX_CONCURRENT_AGENT_WORKFLOWS = 5


def get_workflow_executor() -> ThreadPoolExecutor:
    """Returns the singleton bounded ThreadPoolExecutor."""
    global _EXECUTOR
    with _EXECUTOR_LOCK:
        if _EXECUTOR is None:
            _EXECUTOR = ThreadPoolExecutor(
                max_workers=MAX_CONCURRENT_AGENT_WORKFLOWS,
                thread_name_prefix="AetherisAgentWorker"
            )
            logger.info(
                f"Initialized background Agent ThreadPoolExecutor with {MAX_CONCURRENT_AGENT_WORKFLOWS} workers."
            )
        return _EXECUTOR


class WorkflowRunner:
    def __init__(
        self,
        orchestrator: Optional[OrchestratorAgent] = None,
        workflow_repo: Optional[WorkflowRepository] = None,
    ):
        self.orchestrator = orchestrator or OrchestratorAgent()
        self.workflow_repo = workflow_repo or WorkflowRepository()

    def submit_execution(self, workflow_id: str) -> None:
        """
        Dispatches workflow state-machine execution to the background thread pool.
        Returns immediately to caller (< 100ms) without blocking HTTP request.
        """
        executor = get_workflow_executor()
        executor.submit(self._run_task, workflow_id)
        logger.info(f"Dispatched workflow {workflow_id} to background worker pool.")

    def _run_task(self, workflow_id: str):
        """Worker thread entry point."""
        try:
            logger.info(f"[Worker] Starting background execution for workflow {workflow_id}")
            self.orchestrator.execute_stage(workflow_id)
            logger.info(f"[Worker] Completed background execution pass for workflow {workflow_id}")
        except Exception as exc:
            logger.error(f"[Worker] Unhandled error during workflow {workflow_id}: {exc}", exc_info=True)
            try:
                self.workflow_repo.update_workflow(workflow_id, {
                    "workflow_status": "failed",
                    "error_details": f"Background execution failure: {str(exc)}"
                })
                self.workflow_repo.release_lease(workflow_id)
            except Exception as db_err:
                logger.error(f"Failed to record execution error for {workflow_id}: {db_err}")

    def recover_interrupted_workflows(self) -> int:
        """
        Durable crash recovery: Scans MongoDB Atlas for workflows left in 'running'
        status with expired leases (e.g. from backend restarts or abrupt termination).
        Recovers their state so students can resume or retry.
        """
        count = self.workflow_repo.recover_expired_leases()
        if count > 0:
            logger.info(f"Crash Recovery: Restored {count} interrupted workflows.")
        return count


# Singleton runner instance
workflow_runner = WorkflowRunner()
