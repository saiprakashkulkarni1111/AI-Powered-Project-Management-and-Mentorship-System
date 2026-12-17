"""
MongoDB Repository for AETHERIS Risk Assessment & Mitigation Agent.

Collection: Config.MONGODB_COLLECTION_PROJECT_RISKS (`project_risks`)
Enforces project/student isolation, normalized title duplicate prevention,
mitigation step identity, deterministic scoring summaries, and reassessment history.
"""

from datetime import datetime, timezone
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
import uuid

from config import Config
from schemas.risk_schema import compute_risk_score_and_severity, normalize_category
from services.mongodb_service import get_mongo_db, serialize_mongo_doc

logger = logging.getLogger("Aetheris.RiskRepository")


def normalize_risk_title(title: str) -> str:
    return re.sub(r"\s+", " ", str(title or "").strip().lower())


def _normalize_mitigations(raw_mitigations: Any) -> List[Dict[str, Any]]:
    steps: List[Dict[str, Any]] = []
    for idx, item in enumerate(raw_mitigations or []):
        if isinstance(item, dict):
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            steps.append({
                "step_id": item.get("step_id") or f"mit_{idx + 1}_{uuid.uuid4().hex[:6]}",
                "text": text,
                "done": bool(item.get("done", False)),
                "linked_task_id": item.get("linked_task_id"),
            })
        else:
            text = str(item or "").strip()
            if not text:
                continue
            steps.append({
                "step_id": f"mit_{idx + 1}_{uuid.uuid4().hex[:6]}",
                "text": text,
                "done": False,
                "linked_task_id": None,
            })
    return steps


def _normalize_risk_doc(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not doc:
        return None
    clean = serialize_mongo_doc(doc)
    clean["id"] = clean.get("risk_id") or str(clean.get("_id") or "")
    mits = clean.get("mitigations") or clean.get("mitigation") or []
    clean["mitigations"] = mits
    clean["mitigation"] = mits
    return clean


class RiskRepository:
    def __init__(self, db=None):
        self._db = db

    @property
    def db(self):
        return self._db if self._db is not None else get_mongo_db()

    @property
    def collection(self):
        database = self.db
        if database is None:
            raise ConnectionError("MongoDB Atlas unavailable for project_risks collection.")
        return database[Config.MONGODB_COLLECTION_PROJECT_RISKS]

    def get_risk_by_id(self, risk_id: str) -> Optional[Dict[str, Any]]:
        doc = self.collection.find_one({"risk_id": str(risk_id)})
        return _normalize_risk_doc(doc)

    def list_project_risks(
        self,
        project_id: str,
        student_id: Optional[str] = None,
        *,
        category: Optional[str] = None,
        severity: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query: Dict[str, Any] = {"project_id": str(project_id)}
        if student_id:
            query["student_id"] = str(student_id)
        if category:
            query["category"] = normalize_category(category)
        if severity:
            query["severity"] = str(severity).strip().title()
        if status:
            query["status"] = str(status).strip().lower()

        cursor = self.collection.find(query).sort([("score", -1), ("updated_at", -1)])
        return [_normalize_risk_doc(d) for d in cursor]

    def upsert_risks_bulk(
        self,
        project_id: str,
        student_id: str,
        candidates: List[Dict[str, Any]],
        *,
        assessment_source: str = "ai_predicted",
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Inserts newly identified risks and prevents duplicates on normalized title.
        Existing unresolved duplicates receive a non-destructive history update while
        preserving their existing mitigation checklist completion state.
        Returns `(added_risks, updated_existing_risks)`.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        existing = self.list_project_risks(project_id, student_id=student_id)
        by_norm: Dict[str, Dict[str, Any]] = {
            normalize_risk_title(r.get("title", "")): r for r in existing
        }

        added: List[Dict[str, Any]] = []
        updated_dups: List[Dict[str, Any]] = []

        for cand in candidates or []:
            title = str(cand.get("title") or "").strip()
            if not title:
                continue
            norm_title = normalize_risk_title(title)
            likelihood = max(1, min(5, int(cand.get("likelihood") or 3)))
            impact = max(1, min(5, int(cand.get("impact") or 3)))
            score, severity = compute_risk_score_and_severity(likelihood, impact)
            category = normalize_category(cand.get("category") or "Technical")
            mits = _normalize_mitigations(cand.get("mitigations") or cand.get("mitigation"))
            task_refs = [str(x) for x in (cand.get("relevant_task_ids") or []) if x]
            ms_refs = [str(x) for x in (cand.get("relevant_milestone_ids") or []) if x]

            dup = by_norm.get(norm_title)
            if dup and dup.get("status") != "resolved":
                hist = list(dup.get("history") or [])
                hist.append({
                    "event": "duplicate_scan_merged",
                    "timestamp": now_iso,
                    "previous_score": dup.get("score"),
                    "candidate_score": score,
                    "source": assessment_source,
                })
                merged_task_refs = list(dict.fromkeys(list(dup.get("relevant_task_ids") or []) + task_refs))
                merged_ms_refs = list(dict.fromkeys(list(dup.get("relevant_milestone_ids") or []) + ms_refs))
                self.collection.update_one(
                    {"risk_id": dup["risk_id"], "student_id": str(student_id)},
                    {
                        "$set": {
                            "relevant_task_ids": merged_task_refs,
                            "relevant_milestone_ids": merged_ms_refs,
                            "last_monitored_at": now_iso,
                            "updated_at": now_iso,
                            "history": hist[-25:],
                        }
                    },
                )
                refreshed = self.get_risk_by_id(dup["risk_id"])
                if refreshed:
                    updated_dups.append(refreshed)
                continue

            risk_id = f"risk_{uuid.uuid4().hex[:10]}"
            doc = {
                "risk_id": risk_id,
                "project_id": str(project_id),
                "student_id": str(student_id),
                "title": title,
                "normalized_title": norm_title,
                "category": category,
                "description": str(cand.get("description") or title).strip(),
                "likelihood": likelihood,
                "impact": impact,
                "score": score,
                "severity": severity,
                "status": "open",
                "mitigations": mits,
                "mitigation": mits,
                "monitor_note": str(cand.get("monitor_note") or ""),
                "last_monitored_at": now_iso if cand.get("monitor_note") else None,
                "assessment_source": assessment_source,
                "is_confirmed_blocker": False,
                "relevant_task_ids": task_refs,
                "relevant_milestone_ids": ms_refs,
                "history": [
                    {
                        "event": "created",
                        "timestamp": now_iso,
                        "likelihood": likelihood,
                        "impact": impact,
                        "score": score,
                        "severity": severity,
                        "status": "open",
                        "source": assessment_source,
                    }
                ],
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            self.collection.insert_one(doc)
            normalized = _normalize_risk_doc(doc)
            by_norm[norm_title] = normalized
            added.append(normalized)

        return added, updated_dups

    def update_risk(
        self,
        risk_id: str,
        student_id: str,
        updates: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        now_iso = datetime.now(timezone.utc).isoformat()
        payload = dict(updates)
        payload["updated_at"] = now_iso
        if "mitigations" in payload:
            payload["mitigation"] = payload["mitigations"]
        self.collection.update_one(
            {"risk_id": str(risk_id), "student_id": str(student_id)},
            {"$set": payload},
        )
        return self.get_risk_by_id(risk_id)

    def delete_risk(self, risk_id: str, student_id: str) -> bool:
        res = self.collection.delete_one({"risk_id": str(risk_id), "student_id": str(student_id)})
        return res.deleted_count > 0

    @staticmethod
    def compute_summary(risks: List[Dict[str, Any]]) -> Dict[str, Any]:
        total = len(risks)
        unresolved = [r for r in risks if r.get("status") != "resolved"]
        resolved = [r for r in risks if r.get("status") == "resolved"]
        mitigating = [r for r in risks if r.get("status") == "mitigating"]
        open_risks = [r for r in risks if r.get("status") == "open"]

        counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
        unresolved_counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
        matrix: Dict[str, int] = {}
        for r in risks:
            sev = str(r.get("severity") or "Medium")
            if sev in counts:
                counts[sev] += 1
            if r.get("status") != "resolved" and sev in unresolved_counts:
                unresolved_counts[sev] += 1
            l_val = int(r.get("likelihood") or 1)
            i_val = int(r.get("impact") or 1)
            key = f"{l_val}x{i_val}"
            matrix[key] = matrix.get(key, 0) + 1

        total_score = sum(int(r.get("score") or 0) for r in unresolved)
        risk_index = (
            min(100, round((total_score / (len(unresolved) * 25)) * 100))
            if unresolved
            else 0
        )
        resolved_pct = round((len(resolved) / total) * 100) if total else 0

        if unresolved_counts["Critical"] > 0 or risk_index >= 65:
            health_label = "Critical"
        elif unresolved_counts["High"] > 0 or risk_index >= 40:
            health_label = "Elevated"
        elif unresolved:
            health_label = "Watch"
        else:
            health_label = "Healthy"

        return {
            "total": total,
            "unresolved": len(unresolved),
            "open": len(open_risks),
            "mitigating": len(mitigating),
            "resolved": len(resolved),
            "resolved_pct": resolved_pct,
            "critical": counts["Critical"],
            "high": counts["High"],
            "medium": counts["Medium"],
            "low": counts["Low"],
            "unresolved_critical": unresolved_counts["Critical"],
            "unresolved_high": unresolved_counts["High"],
            "risk_index": risk_index,
            "status_label": health_label,
            "matrix_counts": matrix,
        }
