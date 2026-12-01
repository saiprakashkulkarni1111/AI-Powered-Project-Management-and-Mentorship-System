"""
Portability & Concurrency Verification Tests for Vendored Reusable_AI_Scope_Agent.
Verifies:
- Self-contained resolution inside backend/vendor/Reusable_AI_Scope_Agent
- Zero sys.modules['app'] collision or sys.path mutation
- Preset configs and DomainKnowledgeManager knowledge resources loaded from vendor
- Thread-safe concurrent scope evaluation, classification, and chat execution
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

import mongomock

from agents.reusable_scope_adapter import (
    ReusableScopeAdapter,
    _get_reusable_scope_root,
    load_teammate_scope_modules,
)


def test_vendored_scope_root_and_no_app_collision():
    import app as flask_app_module

    before_app = sys.modules.get("app")
    assert before_app is flask_app_module

    root = _get_reusable_scope_root()
    expected_suffix = Path("backend") / "vendor" / "Reusable_AI_Scope_Agent"
    assert str(root).endswith(str(expected_suffix))
    assert (root / "scope_configs" / "cybersecurity.json").is_file()
    assert (root / "app" / "knowledge" / "retrieval.py").is_file()

    mods = load_teammate_scope_modules()
    assert mods["repo_root"] == root
    assert sys.modules.get("app") is before_app
    assert str(root) not in sys.path

    # Verify DomainKnowledgeManager loaded genuine knowledge base
    kb_docs = mods["DomainKnowledgeManager"].retrieve("Cybersecurity", "OWASP SQL injection")
    assert len(kb_docs) >= 1


def test_concurrent_scope_agent_requests_thread_safe():
    client = mongomock.MongoClient()
    db = client["academic_mentor_integration"]
    adapter = ReusableScopeAdapter(db=db)

    def _worker(idx: int):
        pid = f"proj_conc_{idx}"
        sid = f"stu_conc_{idx}"
        eval_res = adapter.evaluate_proposal_and_concepts(
            student_id=sid,
            project_id=pid,
            project_title=f"AI Phishing Detector {idx}",
            project_domain="Cybersecurity",
            approved_statement="Detect phishing URLs using lexical features and Random Forest.",
            candidate_concepts=["URL Lexical Features", "Random Forest Classifier"],
        )
        chk_in = adapter.check_concept_in_scope(
            project_id=pid,
            student_id=sid,
            question="Can we add URL Lexical Features?",
        )
        chk_out = adapter.check_concept_in_scope(
            project_id=pid,
            student_id=sid,
            question="Can we add Cryptocurrency smart contract mining?",
        )
        chat_res = adapter.process_project_question(
            project_id=pid,
            student_id=sid,
            question="How should URL Lexical Features be structured?",
        )
        return eval_res, chk_in, chk_out, chat_res

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_worker, range(6)))

    assert len(results) == 6
    for eval_res, chk_in, chk_out, chat_res in results:
        assert eval_res["scope_classification_status"] == "WITHIN_SCOPE"
        assert eval_res["safety_check_passed"] is True
        assert eval_res["response_validation_passed"] is True
        assert chk_in["classification"] == "WITHIN_SCOPE"
        assert chk_out["classification"] == "OUT_OF_SCOPE"
        assert chat_res["response_validation_passed"] is True

    # Ensure distinct monotonic audit IDs were generated across concurrent threads
    audit_ids = [doc["id"] for doc in db["classification_audit_logs"].find({})]
    assert len(audit_ids) == len(set(audit_ids))
