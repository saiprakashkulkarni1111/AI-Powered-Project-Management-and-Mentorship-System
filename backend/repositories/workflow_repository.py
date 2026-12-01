"""
Workflow Repository.
Manages persistent state, atomic concurrency leases, and execution audit trails
for agent_workflows and agent_executions collections in MongoDB Atlas.
"""

import logging
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any

from config import Config
from services.mongodb_service import get_mongo_db, serialize_mongo_doc

logger = logging.getLogger(__name__)


class WorkflowRepository:
    def __init__(self, db=None):
        self._db = db

    @property
    def db(self):
        if self._db is not None:
            return self._db
        return get_mongo_db()

    @property
    def workflows_col(self):
        database = self.db
        if database is None:
            raise ConnectionError("MongoDB Atlas database unavailable for workflows collection.")
        col_name = getattr(Config, "MONGODB_COLLECTION_WORKFLOWS", "agent_workflows")
        return database[col_name]

    @property
    def executions_col(self):
        database = self.db
        if database is None:
            raise ConnectionError("MongoDB Atlas database unavailable for executions collection.")
        col_name = getattr(Config, "MONGODB_COLLECTION_EXECUTIONS", "agent_executions")
        return database[col_name]

    def create_workflow(self, workflow_doc: Dict[str, Any]) -> str:
        """Inserts a new persistent workflow state document."""
        now_iso = datetime.now(timezone.utc).isoformat()
        if "created_at" not in workflow_doc:
            workflow_doc["created_at"] = now_iso
        workflow_doc["updated_at"] = now_iso

        self.workflows_col.insert_one(workflow_doc)
        logger.info(
            f"Created workflow {workflow_doc.get('workflow_id')} for project {workflow_doc.get('project_id')}"
        )
        return workflow_doc["workflow_id"]

    def get_workflow(self, workflow_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a workflow by workflow_id."""
        doc = self.workflows_col.find_one({"workflow_id": workflow_id})
        return serialize_mongo_doc(doc)

    def get_latest_for_project(
        self, project_id: str, student_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Retrieves the latest workflow state for a project."""
        query: Dict[str, Any] = {"project_id": str(project_id)}
        if student_id:
            query["student_id"] = str(student_id)
        doc = self.workflows_col.find_one(query, sort=[("updated_at", -1)])
        return serialize_mongo_doc(doc)

    def get_workflows_for_project(
        self, project_id: str, student_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Retrieves all workflows for a project."""
        query: Dict[str, Any] = {"project_id": str(project_id)}
        if student_id:
            query["student_id"] = str(student_id)
        cursor = self.workflows_col.find(query, sort=[("created_at", -1)])
        return [serialize_mongo_doc(d) for d in cursor if d]

    def update_workflow(self, workflow_id: str, updates: Dict[str, Any]) -> bool:
        """Updates specific fields of a workflow document."""
        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        res = self.workflows_col.update_one({"workflow_id": workflow_id}, {"$set": updates})
        return res.modified_count > 0

    def acquire_lease(
        self, workflow_id: str, lease_duration_seconds: int = 300
    ) -> Optional[str]:
        """
        Atomically acquires an execution lease on a workflow to prevent duplicate simultaneous executions.
        Returns the unique lease_token if acquired, or None if currently held by another worker.
        """
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        expires_at = (now + timedelta(seconds=lease_duration_seconds)).isoformat()
        token = str(uuid.uuid4())

        # Allow lease acquisition if:
        # 1. No lease currently exists
        # 2. Existing lease has expired
        query = {
            "workflow_id": workflow_id,
            "$or": [
                {"lease_token": None},
                {"lease_expires_at": None},
                {"lease_expires_at": {"$lt": now_iso}},
            ],
        }
        update = {
            "$set": {
                "lease_token": token,
                "lease_expires_at": expires_at,
                "workflow_status": "running",
                "updated_at": now_iso,
            }
        }

        updated = self.workflows_col.find_one_and_update(
            query, update, return_document=True
        )
        if updated and updated.get("lease_token") == token:
            logger.info(f"Acquired execution lease for workflow {workflow_id} (token {token[:8]}...)")
            return token

        logger.warning(f"Could not acquire execution lease for workflow {workflow_id} (already locked)")
        return None

    def release_lease(self, workflow_id: str, lease_token: Optional[str] = None) -> bool:
        """Releases the execution lease on a workflow."""
        query: Dict[str, Any] = {"workflow_id": workflow_id}
        if lease_token:
            query["lease_token"] = lease_token

        res = self.workflows_col.update_one(
            query,
            {
                "$set": {
                    "lease_token": None,
                    "lease_expires_at": None,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            },
        )
        return res.modified_count > 0

    def record_execution(self, exec_doc: Dict[str, Any]) -> str:
        """Inserts a new agent execution audit record."""
        now_iso = datetime.now(timezone.utc).isoformat()
        if "started_at" not in exec_doc:
            exec_doc["started_at"] = now_iso
        self.executions_col.insert_one(exec_doc)
        return exec_doc["execution_id"]

    def update_execution(self, execution_id: str, updates: Dict[str, Any]) -> bool:
        """Updates an existing agent execution record."""
        res = self.executions_col.update_one({"execution_id": execution_id}, {"$set": updates})
        return res.modified_count > 0

    def get_executions_for_workflow(self, workflow_id: str) -> List[Dict[str, Any]]:
        """Retrieves all execution records for a workflow."""
        cursor = self.executions_col.find({"workflow_id": workflow_id}, sort=[("started_at", 1)])
        return [serialize_mongo_doc(d) for d in cursor if d]

    def recover_expired_leases(self) -> int:
        """
        Recovers workflows whose lease expired while in 'running' state
        (e.g. after backend restarts). Sets them to 'failed' or 'resumable'.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        query = {
            "workflow_status": "running",
            "lease_expires_at": {"$lt": now_iso},
        }
        res = self.workflows_col.update_many(
            query,
            {
                "$set": {
                    "workflow_status": "pending",
                    "lease_token": None,
                    "lease_expires_at": None,
                    "error_details": "Execution recovered after timeout or restart.",
                    "updated_at": now_iso,
                }
            },
        )
        if res.modified_count > 0:
            logger.info(f"Recovered {res.modified_count} workflows with expired execution leases.")
        return res.modified_count
