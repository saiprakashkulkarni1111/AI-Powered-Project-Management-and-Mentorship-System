"""
Security, Isolation, and Vercel Deployment Compatibility Regression Tests.
Uses mongomock and unittest.mock ONLY — never mutates shared MongoDB Atlas records or indexes.
"""

import json
import os
import sys
import unittest
from unittest.mock import patch, MagicMock
import mongomock

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from config import Config, sanitize_sensitive_text
from services.mongodb_service import set_custom_mongo_db, init_mongo_indexes
from repositories.feasibility_repository import FeasibilityRepository
from repositories.document_repository import DocumentRepository
from repositories.task_repository import TaskRepository
from services.feasibility_service import FeasibilityService
from agents.feasibility_agent import FeasibilityAgent
from schemas.feasibility_schema import FeasibilityAnalysisInput
from services.gemini_service import GeminiUnavailableError
from scripts.migrate_indexes import inspect_and_migrate_indexes


SYNTHETIC_SECRET_URI = "mongodb+srv://synthetic_user:SyntheticPass999!@cluster.synthetic.mongodb.net/academic_mentor"


class TestCredentialLeakagePrevention(unittest.TestCase):
    """AUD-05: Ensure MongoDB URIs, passwords, and API keys never appear in responses or exceptions."""

    def test_sanitize_sensitive_text(self):
        raw = f"Connection error for {SYNTHETIC_SECRET_URI} with key AIzaFakeKey12345"
        with patch.dict(os.environ, {"MONGODB_URI": SYNTHETIC_SECRET_URI, "GEMINI_API_KEY": "AIzaFakeKey12345"}):
            cleaned = sanitize_sensitive_text(raw)
        self.assertNotIn("SyntheticPass999!", cleaned)
        self.assertNotIn("synthetic_user", cleaned)
        self.assertNotIn("AIzaFakeKey12345", cleaned)

    def test_repository_connection_error_hides_uri(self):
        repo = FeasibilityRepository(db=None)
        with patch.object(Config, "MONGODB_URI", SYNTHETIC_SECRET_URI), \
             patch("repositories.feasibility_repository.get_mongo_db", return_value=None):
            with self.assertRaises(ConnectionError) as ctx:
                _ = repo.collection
            self.assertNotIn("SyntheticPass999!", str(ctx.exception))
            self.assertNotIn("mongodb+srv://", str(ctx.exception))

    def test_service_and_http_503_never_leak_uri(self):
        mock_repo = MagicMock()
        mock_repo.find_recent_duplicate.return_value = None
        mock_repo.get_next_report_version.return_value = 1
        mock_repo.insert_report.side_effect = Exception(f"Auth failure on {SYNTHETIC_SECRET_URI}")

        service = FeasibilityService(repository=mock_repo, agent=FeasibilityAgent())

        with patch.object(Config, "DEMO_MODE", True), \
             patch.object(Config, "MONGODB_URI", SYNTHETIC_SECRET_URI):
            with self.assertRaises(RuntimeError) as ctx:
                service.analyze_and_store({
                    "student_id": "stud_sec_1",
                    "project_id": "proj_sec_1",
                    "project_title": "Security Audit Project",
                    "problem_statement": "Testing credential masking during database outages."
                })
            self.assertNotIn("SyntheticPass999!", str(ctx.exception))
            self.assertNotIn("synthetic_user", str(ctx.exception))
            self.assertIsNone(ctx.exception.__cause__)

        from app import app
        client = app.test_client()
        with client.session_transaction() as sess:
            sess["user_id"] = "stud_sec_1"
        with patch("routes.feasibility.feasibility_service.analyze_and_store", side_effect=RuntimeError(f"Leaked? {SYNTHETIC_SECRET_URI}")), \
             patch.object(Config, "MONGODB_URI", SYNTHETIC_SECRET_URI):
            res = client.post("/api/feasibility/analyze", json={
                "project_id": "proj_sec_1",
                "project_title": "Security Audit Project",
                "problem_statement": "Testing HTTP 503 credential sanitization."
            })
        self.assertEqual(res.status_code, 503)
        body = res.get_data(as_text=True)
        self.assertNotIn("SyntheticPass999!", body)
        self.assertNotIn("mongodb+srv://", body)


class TestAuthAndStudentIsolation(unittest.TestCase):
    """AUD-04 & Section 5: MongoDB-only auth, error handling, and strict cross-student isolation."""

    def setUp(self):
        self.mock_client = mongomock.MongoClient()
        self.mock_db = self.mock_client["test_academic_mentor"]
        set_custom_mongo_db(self.mock_db)

        from app import app
        self.app = app
        self.client = app.test_client()

    def tearDown(self):
        set_custom_mongo_db(None)

    def test_register_login_unknown_user_and_legacy_bcrypt_safety(self):
        # Register Student A
        res_reg = self.client.post("/api/v1/auth/register", json={
            "name": "Alice Test",
            "email": "alice@example.edu",
            "password": "StrongPassword123!"
        })
        self.assertEqual(res_reg.status_code, 201)
        data_reg = json.loads(res_reg.data)
        self.assertEqual(data_reg["user"]["email"], "alice@example.edu")

        # Verify session works
        res_me = self.client.get("/api/v1/auth/me")
        self.assertEqual(res_me.status_code, 200)
        self.assertTrue(json.loads(res_me.data)["authenticated"])

        # Logout
        self.client.post("/api/v1/auth/logout")

        # Unknown user must return 401 (never 500 or SQLite error)
        res_unknown = self.client.post("/api/v1/auth/login", json={
            "email": "nobody@example.edu",
            "password": "AnyPassword123!"
        })
        self.assertEqual(res_unknown.status_code, 401)

        # Legacy $2b$ hash without bcrypt installed must fail closed with 401 (no NameError)
        self.mock_db[Config.MONGODB_COLLECTION_USERS].insert_one({
            "id": "99",
            "name": "Legacy User",
            "email": "legacy@example.edu",
            "password_hash": "$2b$12$abcdefghijklmnopqrstuuABCDEFGHIJKLMNOPQRSTUVWXYZ01234",
            "role": "student"
        })
        res_legacy = self.client.post("/api/v1/auth/login", json={
            "email": "legacy@example.edu",
            "password": "AnyPassword123!"
        })
        self.assertEqual(res_legacy.status_code, 401)

    def test_auth_returns_503_when_mongodb_unavailable(self):
        with patch("routes.auth.db_find_user_by_email", side_effect=RuntimeError("Authentication database is unavailable.")):
            res = self.client.post("/api/v1/auth/login", json={
                "email": "alice@example.edu",
                "password": "StrongPassword123!"
            })
        self.assertEqual(res.status_code, 503)
        self.assertFalse(json.loads(res.data)["success"])

    def test_unauthenticated_private_endpoints_blocked_even_with_client_student_id(self):
        endpoints = [
            ("POST", "/api/feasibility/analyze", {"student_id": "victim_1", "project_title": "X", "problem_statement": "Valid idea"}),
            ("GET", "/api/student/feasibility/latest?student_id=victim_1", None),
            ("GET", "/api/student/feasibility/history?student_id=victim_1", None),
            ("GET", "/api/feasibility/reports/rep_1", None),
            ("GET", "/api/projects/proj_1/feasibility", None),
            ("GET", "/api/projects?student_id=victim_1", None),
            ("POST", "/api/projects", {"student_id": "victim_1", "project_title": "Hack"}),
            ("GET", "/api/documents?student_id=victim_1", None),
            ("POST", "/api/documents", {"student_id": "victim_1", "name": "file.pdf"}),
            ("GET", "/api/tasks?student_id=victim_1", None),
            ("POST", "/api/tasks", {"student_id": "victim_1", "title": "Task"}),
        ]
        for method, path, payload in endpoints:
            if method == "GET":
                res = self.client.get(path)
            else:
                res = self.client.post(path, json=payload)
            self.assertEqual(res.status_code, 401, f"Expected 401 for {method} {path}, got {res.status_code}")

    def test_cross_student_isolation_across_projects_reports_docs_tasks(self):
        # Seed records owned by Student B ("200")
        self.mock_db[Config.MONGODB_COLLECTION_PROJECTS].insert_one({
            "project_id": "proj_b",
            "student_id": "200",
            "project_title": "Student B Secret Project"
        })
        self.mock_db[Config.MONGODB_COLLECTION_FEASIBILITY].insert_one({
            "report_id": "rep_b",
            "project_id": "proj_b",
            "student_id": "200",
            "project_title": "Student B Secret Project",
            "feasibility_score": 8.2,
            "verdict": "feasible",
            "feasibility_report": {"refined_problem_statement": "Secret statement"},
            "created_at": "2026-12-01T00:00:00Z"
        })
        self.mock_db[Config.MONGODB_COLLECTION_DOCUMENTS].insert_one({
            "id": "doc_b",
            "project_id": "proj_b",
            "student_id": "200",
            "name": "Secret.pdf"
        })
        self.mock_db[Config.MONGODB_COLLECTION_TASKS].insert_one({
            "id": "TASK-B",
            "project_id": "proj_b",
            "student_id": "200",
            "title": "Secret Task",
            "status": "in_progress"
        })

        # Authenticate as Student A ("100")
        with self.client.session_transaction() as sess:
            sess["user_id"] = "100"

        # Attempting to spoof student_id in POST /api/projects binds strictly to session "100"
        res_create = self.client.post("/api/projects", json={
            "student_id": "200",
            "project_id": "proj_a",
            "project_title": "Student A Project"
        })
        self.assertEqual(res_create.status_code, 201)
        self.assertEqual(json.loads(res_create.data)["data"]["student_id"], "100")

        # Cross-student reads/writes must return 403
        self.assertEqual(self.client.get("/api/projects/proj_b").status_code, 403)
        self.assertEqual(self.client.delete("/api/projects/proj_b").status_code, 403)
        self.assertEqual(self.client.get("/api/feasibility/reports/rep_b").status_code, 403)
        self.assertEqual(self.client.get("/api/projects/proj_b/feasibility").status_code, 403)
        self.assertEqual(self.client.get("/api/projects/proj_b/feasibility/history").status_code, 403)
        self.assertEqual(self.client.get("/api/documents?project_id=proj_b").status_code, 403)
        self.assertEqual(self.client.delete("/api/documents/doc_b").status_code, 403)
        self.assertEqual(self.client.get("/api/tasks?project_id=proj_b").status_code, 403)
        self.assertEqual(self.client.patch("/api/tasks/TASK-B", json={"status": "completed"}).status_code, 403)
        self.assertEqual(self.client.delete("/api/tasks/TASK-B").status_code, 403)


class TestDocumentAndIndexConsistency(unittest.TestCase):
    """AUD-06 & AUD-07: Verify get_latest_by_project auto-surfacing and MongoDB id_1 indexes."""

    def setUp(self):
        self.mock_client = mongomock.MongoClient()
        self.mock_db = self.mock_client["test_academic_mentor"]
        set_custom_mongo_db(self.mock_db)

    def tearDown(self):
        set_custom_mongo_db(None)

    def test_document_route_autosurfaces_feasibility_report(self):
        self.mock_db[Config.MONGODB_COLLECTION_PROJECTS].insert_one({
            "project_id": "proj_doc_1",
            "student_id": "101",
            "project_title": "Doc Test Capstone"
        })
        self.mock_db[Config.MONGODB_COLLECTION_FEASIBILITY].insert_one({
            "report_id": "feas_doc_test_1",
            "project_id": "proj_doc_1",
            "student_id": "101",
            "project_title": "Doc Test Capstone",
            "report_version": 2,
            "feasibility_score": 8.7,
            "verdict": "feasible",
            "feasibility_report": {"refined_problem_statement": "Refined capstone summary."},
            "created_at": "2026-12-01T10:00:00Z"
        })

        from app import app
        client = app.test_client()
        with client.session_transaction() as sess:
            sess["user_id"] = "101"

        res = client.get("/api/documents?project_id=proj_doc_1")
        self.assertEqual(res.status_code, 200)
        docs = json.loads(res.data)["data"]
        self.assertEqual(len(docs), 1)
        self.assertEqual(docs[0]["name"], "AI_Feasibility_Report_v2.pdf")
        self.assertEqual(docs[0]["category"], "Feasibility report")

    def test_index_consistency_and_safe_migration(self):
        # 1. Initialize corrected indexes on isolated mongomock DB
        self.assertTrue(init_mongo_indexes())
        doc_indexes = self.mock_db[Config.MONGODB_COLLECTION_DOCUMENTS].index_information()
        task_indexes = self.mock_db[Config.MONGODB_COLLECTION_TASKS].index_information()

        self.assertIn("id_1", doc_indexes)
        self.assertEqual(list(doc_indexes["id_1"]["key"]), [("id", 1)])
        self.assertTrue(doc_indexes["id_1"].get("unique"))
        self.assertNotIn("document_id_1", doc_indexes)

        self.assertIn("id_1", task_indexes)
        self.assertEqual(list(task_indexes["id_1"]["key"]), [("id", 1)])
        self.assertTrue(task_indexes["id_1"].get("unique"))
        self.assertNotIn("task_id_1", task_indexes)

        # 2. Verify multiple inserts succeed without E11000
        d1 = DocumentRepository.create_document({"id": "doc-a", "project_id": "p1", "student_id": "1", "name": "A.pdf"})
        d2 = DocumentRepository.create_document({"id": "doc-b", "project_id": "p1", "student_id": "1", "name": "B.pdf"})
        self.assertEqual(d1["id"], "doc-a")
        self.assertEqual(d2["id"], "doc-b")

        t1 = TaskRepository.create_task({"id": "TASK-1", "project_id": "p1", "student_id": "1", "title": "Task 1"})
        t2 = TaskRepository.create_task({"id": "TASK-2", "project_id": "p1", "student_id": "1", "title": "Task 2"})
        self.assertEqual(t1["id"], "TASK-1")
        self.assertEqual(t2["id"], "TASK-2")

    def test_migrate_indexes_rejects_wrong_database(self):
        wrong_db = self.mock_client["wrong_database"]
        with self.assertRaises(ValueError):
            inspect_and_migrate_indexes(db=wrong_db, apply_changes=False)
        with self.assertRaises(ValueError):
            inspect_and_migrate_indexes(db=wrong_db, apply_changes=True)

    def test_migrate_indexes_dry_run_is_readonly_and_default(self):
        atlas_sim = self.mock_client["academic_mentor"]
        atlas_sim[Config.MONGODB_COLLECTION_DOCUMENTS].create_index("document_id", unique=True)
        atlas_sim[Config.MONGODB_COLLECTION_TASKS].create_index("task_id", unique=True)
        atlas_sim[Config.MONGODB_COLLECTION_DOCUMENTS].insert_one({"id": "doc-1", "name": "Valid.pdf"})
        atlas_sim[Config.MONGODB_COLLECTION_TASKS].insert_one({"id": "TASK-1", "title": "Valid task"})

        res = inspect_and_migrate_indexes(db=atlas_sim)
        self.assertTrue(res["dry_run"])
        self.assertEqual(res["database"], "academic_mentor")
        self.assertEqual(res["applied_actions"], [])
        self.assertEqual(res["conflicts"], [])

        # Planned order must create unique id index BEFORE dropping legacy index per collection
        doc_ops = [op for op, col, _ in res["planned_actions"] if col == Config.MONGODB_COLLECTION_DOCUMENTS]
        self.assertEqual(doc_ops, ["create_unique_id_index", "drop_legacy_index"])

        # Dry-run must NOT mutate indexes
        doc_info = atlas_sim[Config.MONGODB_COLLECTION_DOCUMENTS].index_information()
        self.assertIn("document_id_1", doc_info)
        self.assertNotIn("id_1", doc_info)

    def test_migrate_indexes_aborts_on_invalid_or_duplicate_ids(self):
        bad_client = mongomock.MongoClient()
        bad_db = bad_client["academic_mentor"]
        bad_db[Config.MONGODB_COLLECTION_DOCUMENTS].create_index("document_id", unique=True)
        bad_db[Config.MONGODB_COLLECTION_DOCUMENTS].insert_many([
            {"document_id": "leg-1", "id": "dup-1", "name": "A.pdf"},
            {"document_id": "leg-2", "id": "dup-1", "name": "B.pdf"},
            {"document_id": "leg-3", "name": "MissingId.pdf"},
            {"document_id": "leg-4", "id": None, "name": "NullId.pdf"},
            {"document_id": "leg-5", "id": "   ", "name": "WhitespaceId.pdf"},
        ])

        dry = inspect_and_migrate_indexes(db=bad_db, apply_changes=False)
        self.assertTrue(dry["conflicts"])
        self.assertFalse(dry["integrity"][Config.MONGODB_COLLECTION_DOCUMENTS]["clean"])
        self.assertEqual(dry["integrity"][Config.MONGODB_COLLECTION_DOCUMENTS]["duplicate_groups"], 1)
        self.assertEqual(dry["integrity"][Config.MONGODB_COLLECTION_DOCUMENTS]["missing_ids"], 1)
        self.assertEqual(dry["integrity"][Config.MONGODB_COLLECTION_DOCUMENTS]["null_ids"], 1)
        self.assertEqual(dry["integrity"][Config.MONGODB_COLLECTION_DOCUMENTS]["invalid_ids"], 1)

        with self.assertRaises(ValueError):
            inspect_and_migrate_indexes(db=bad_db, apply_changes=True)

        # Legacy index must remain intact after pre-flight abort
        self.assertIn("document_id_1", bad_db[Config.MONGODB_COLLECTION_DOCUMENTS].index_information())
        self.assertNotIn("id_1", bad_db[Config.MONGODB_COLLECTION_DOCUMENTS].index_information())

        # Also test non-unique existing id_1 index conflict detection (with clean docs)
        non_unique_db = mongomock.MongoClient()["academic_mentor"]
        non_unique_db[Config.MONGODB_COLLECTION_TASKS].create_index([("id", 1)], unique=False)
        non_unique_db[Config.MONGODB_COLLECTION_TASKS].insert_one({"id": "TASK-1"})
        dry_nu = inspect_and_migrate_indexes(db=non_unique_db, apply_changes=False)
        self.assertTrue(any("conflicting non-unique" in c for c in dry_nu["conflicts"]))
        with self.assertRaises(ValueError):
            inspect_and_migrate_indexes(db=non_unique_db, apply_changes=True)

    def test_migrate_indexes_preserves_legacy_on_create_or_verify_failure(self):
        # Case A: create_index fails -> legacy index preserved, never calls drop_index, CLI never prints [APPLIED]
        mock_db = MagicMock()
        mock_db.name = "academic_mentor"
        docs_col = MagicMock()
        tasks_col = MagicMock()
        docs_col.find.return_value = [{"id": "doc-1"}]
        tasks_col.find.return_value = [{"id": "TASK-1"}]
        docs_col.index_information.return_value = {
            "_id_": {"key": [("_id", 1)]},
            "document_id_1": {"key": [("document_id", 1)], "unique": True},
        }
        docs_col.create_index.side_effect = RuntimeError("Simulated index creation failure")

        mock_db.__getitem__.side_effect = lambda name: docs_col if name == Config.MONGODB_COLLECTION_DOCUMENTS else tasks_col

        with self.assertRaises(RuntimeError):
            inspect_and_migrate_indexes(db=mock_db, apply_changes=True)
        docs_col.drop_index.assert_not_called()
        tasks_col.create_index.assert_not_called()

        # Verify CLI main() exits non-zero and never reports [APPLIED] on failure
        import io
        from contextlib import redirect_stdout, redirect_stderr
        from scripts import migrate_indexes

        out_buf = io.StringIO()
        err_buf = io.StringIO()
        with patch("scripts.migrate_indexes.get_mongo_db", return_value=mock_db), \
             patch.object(sys, "argv", ["migrate_indexes.py", "--apply"]), \
             redirect_stdout(out_buf), \
             redirect_stderr(err_buf):
            code = migrate_indexes.main()
        self.assertEqual(code, 1)
        self.assertNotIn("[APPLIED]", out_buf.getvalue())
        self.assertIn("Migration halted", err_buf.getvalue())

        # Case B: create_index finishes, but verification finds non-unique id_1 -> halts and preserves legacy index
        docs_col2 = MagicMock()
        docs_col2.find.return_value = [{"id": "doc-1"}]
        docs_col2.index_information.side_effect = [
            {"_id_": {"key": [("_id", 1)]}, "document_id_1": {"key": [("document_id", 1)], "unique": True}},
            {"_id_": {"key": [("_id", 1)]}, "document_id_1": {"key": [("document_id", 1)], "unique": True}, "id_1": {"key": [("id", 1)], "unique": False}},
        ]
        mock_db2 = MagicMock()
        mock_db2.name = "academic_mentor"
        mock_db2.__getitem__.side_effect = lambda name: docs_col2 if name == Config.MONGODB_COLLECTION_DOCUMENTS else tasks_col

        with self.assertRaises(RuntimeError):
            inspect_and_migrate_indexes(db=mock_db2, apply_changes=True)
        docs_col2.drop_index.assert_not_called()

    def test_migrate_indexes_applies_safely_only_to_documents_and_tasks(self):
        sim_client = mongomock.MongoClient()
        sim_db = sim_client["academic_mentor"]
        sim_db[Config.MONGODB_COLLECTION_DOCUMENTS].create_index("document_id", unique=True)
        sim_db[Config.MONGODB_COLLECTION_TASKS].create_index("task_id", unique=True)
        sim_db[Config.MONGODB_COLLECTION_DOCUMENTS].insert_one({"id": "doc-1"})
        sim_db[Config.MONGODB_COLLECTION_TASKS].insert_one({"id": "TASK-1"})
        # Other collections must not be touched by migration
        sim_db[Config.MONGODB_COLLECTION_USERS].insert_one({"id": "1", "email": "u@test.edu"})

        with patch("scripts.migrate_indexes.get_mongo_db", return_value=sim_db):
            import io
            from contextlib import redirect_stdout
            from scripts import migrate_indexes

            buf = io.StringIO()
            with patch.object(sys, "argv", ["migrate_indexes.py", "--apply"]), redirect_stdout(buf):
                exit_code = migrate_indexes.main()

        self.assertEqual(exit_code, 0)
        output = buf.getvalue()
        self.assertIn("[APPLIED] create_unique_id_index on academic_mentor.documents", output)
        self.assertIn("[APPLIED] drop_legacy_index on academic_mentor.documents: document_id_1", output)

        doc_info = sim_db[Config.MONGODB_COLLECTION_DOCUMENTS].index_information()
        task_info = sim_db[Config.MONGODB_COLLECTION_TASKS].index_information()
        self.assertIn("id_1", doc_info)
        self.assertEqual(list(doc_info["id_1"]["key"]), [("id", 1)])
        self.assertTrue(doc_info["id_1"].get("unique"))
        self.assertNotIn("document_id_1", doc_info)

        self.assertIn("id_1", task_info)
        self.assertEqual(list(task_info["id_1"]["key"]), [("id", 1)])
        self.assertTrue(task_info["id_1"].get("unique"))
        self.assertNotIn("task_id_1", task_info)

        # Unrelated collection must remain without indexes created by init_mongo_indexes
        self.assertNotIn("email_1", sim_db[Config.MONGODB_COLLECTION_USERS].index_information())


class TestProductionCorsCookiesAndDeadline(unittest.TestCase):
    """AUD-02, AUD-03, AUD-12, and Gemini deadline bounds."""

    def test_production_rejects_insecure_default_secret_key(self):
        from app import create_app
        with patch.dict(os.environ, {"VERCEL": "1", "SECRET_KEY": "aetheris-development-key"}):
            with self.assertRaises(RuntimeError):
                create_app()

    def test_production_cors_cookies_and_csrf_protection(self):
        from app import create_app
        env_vars = {
            "VERCEL": "1",
            "SECRET_KEY": "super-strong-production-secret-key-2026",
            "FRONTEND_URL": "https://aetheris-app.vercel.app",
            "CORS_ORIGINS": "https://aetheris-app.vercel.app,*"
        }
        with patch.dict(os.environ, env_vars):
            # Wildcard '*' must be stripped
            origins = Config.get_allowed_origins()
            self.assertNotIn("*", origins)
            self.assertIn("https://aetheris-app.vercel.app", origins)

            prod_app = create_app()
            self.assertTrue(prod_app.config["SESSION_COOKIE_HTTPONLY"])
            self.assertTrue(prod_app.config["SESSION_COOKIE_SECURE"])
            self.assertEqual(prod_app.config["SESSION_COOKIE_SAMESITE"], "None")

            client = prod_app.test_client()
            # Allowed origin CORS preflight / GET
            res_ok = client.get("/", headers={"Origin": "https://aetheris-app.vercel.app"})
            self.assertEqual(res_ok.headers.get("Access-Control-Allow-Origin"), "https://aetheris-app.vercel.app")
            self.assertEqual(res_ok.headers.get("Access-Control-Allow-Credentials"), "true")

            # Untrusted origin mutating POST blocked by CSRF origin check (403)
            res_csrf = client.post(
                "/api/v1/auth/logout",
                headers={"Origin": "https://attacker.example.com"}
            )
            self.assertEqual(res_csrf.status_code, 403)

    @patch.object(Config, "DEMO_MODE", False)
    @patch.object(Config, "GEMINI_API_KEY", "test_key_123")
    @patch.object(Config, "FEASIBILITY_ANALYSIS_TIMEOUT", 2)
    @patch("agents.feasibility_agent.generate_structured_completion")
    def test_gemini_retry_respects_overall_deadline(self, mock_gen):
        mock_gen.side_effect = GeminiUnavailableError("503 Unavailable")
        agent = FeasibilityAgent()
        inp = FeasibilityAnalysisInput(
            student_id="1",
            project_id="p1",
            project_title="Deadline Test",
            problem_statement="Verify retry skips backoff when budget is under 10s."
        )
        with self.assertRaises(GeminiUnavailableError):
            agent.analyze(inp)
        # Should fail fast after 1 attempt because remaining_budget < 10s
        self.assertEqual(mock_gen.call_count, 1)


if __name__ == "__main__":
    unittest.main()
