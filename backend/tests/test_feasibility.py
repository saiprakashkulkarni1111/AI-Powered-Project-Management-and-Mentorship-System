"""
Unit and Integration Test Suite for Feasibility Analysis Agent (Milestone 2).
Covers:
1. Pydantic input/output schemas and validation rules.
2. Configurable scoring rubric and Python weighting calculations.
3. Corrective retry mechanism (max 3 attempts) on invalid Gemini responses.
4. Input containment and prompt injection defense.
5. MongoDB repository CRUD, duplicate prevention, and ObjectId serialization.
6. Flask REST API endpoints and HTTP status codes.
7. The 6 required project test ideas + edge cases.
"""

import unittest
from unittest.mock import MagicMock, patch
import json
import os
import sys

# Add backend directory to sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from config import Config
from schemas.feasibility_schema import (
    FeasibilityAnalysisInput,
    RawAgentFeasibilityOutput,
    FeasibilityReport,
    FeasibilityVerdict,
    CategoryScores,
    CategoryExplanations,
    StoredFeasibilityDocument,
    DownstreamScopeContext,
)
from agents.feasibility_agent import FeasibilityAgent, analyze_feasibility
from repositories.feasibility_repository import FeasibilityRepository, compute_input_hash
from services.feasibility_service import FeasibilityService
from services.mongodb_service import serialize_mongo_doc


class TestFeasibilitySchemas(unittest.TestCase):
    """Verifies schema validation, data types, and default assignments."""

    def test_valid_input_minimal(self):
        payload = {
            "student_id": "std_101",
            "project_id": "proj_phishing_01",
            "project_title": "AI Phishing Detection",
            "problem_statement": "Detect fraudulent web URLs using machine learning and NLP feature extraction."
        }
        model = FeasibilityAnalysisInput(**payload)
        self.assertEqual(model.student_id, "std_101")
        self.assertEqual(model.team_size, 1)
        self.assertEqual(model.duration_weeks, 12)
        self.assertEqual(model.available_hours_per_week, 15.0)
        self.assertEqual(model.student_skills, [])

    def test_string_list_normalization(self):
        payload = {
            "student_id": "std_102",
            "project_id": "proj_attendance_02",
            "project_title": "Attendance Management",
            "problem_statement": "QR-code and facial recognition attendance tracking system.",
            "student_skills": "Python, React, OpenCV",
            "preferred_technologies": "FastAPI, PostgreSQL",
            "available_resources": "Webcam, Student ID dataset"
        }
        model = FeasibilityAnalysisInput(**payload)
        self.assertEqual(model.student_skills, ["Python", "React", "OpenCV"])
        self.assertEqual(model.preferred_technologies, ["FastAPI", "PostgreSQL"])
        self.assertEqual(model.available_resources, ["Webcam", "Student ID dataset"])

    def test_invalid_short_problem_statement(self):
        payload = {
            "student_id": "std_103",
            "project_id": "proj_invalid",
            "project_title": "Bad Project",
            "problem_statement": "help"  # Less than 5 characters
        }
        with self.assertRaises(Exception):
            FeasibilityAnalysisInput(**payload)

    def test_category_scores_bounds(self):
        # 11 is out of 0-10 bounds
        with self.assertRaises(Exception):
            CategoryScores(
                technical_feasibility=11.0,
                skill_alignment=5.0,
                timeline_feasibility=5.0,
                resource_availability=5.0
            )


class TestScoringRubric(unittest.TestCase):
    """Verifies configurable weighted feasibility score calculation in Python."""

    def setUp(self):
        self.agent = FeasibilityAgent()

    def test_weighted_score_calculation(self):
        # Rubric: Technical 30%, Skill 25%, Timeline 25%, Resource 20%
        # 0.30*8.0 + 0.25*7.0 + 0.25*6.0 + 0.20*8.0 = 2.4 + 1.75 + 1.5 + 1.6 = 7.25 -> 7.2 or 7.3
        raw_output = RawAgentFeasibilityOutput(
            verdict=FeasibilityVerdict.FEASIBLE_WITH_CHANGES,
            refined_problem_statement="Refined statement",
            strengths=["Good scope"],
            concerns=["Some risk"],
            suggested_changes=["Reduce scope"],
            clarifying_questions=[],
            category_scores=CategoryScores(
                technical_feasibility=8.0,
                skill_alignment=7.0,
                timeline_feasibility=6.0,
                resource_availability=8.0
            ),
            category_explanations=CategoryExplanations(
                technical_feasibility="Tech ok",
                skill_alignment="Skill ok",
                timeline_feasibility="Timeline ok",
                resource_availability="Resource ok"
            ),
            skill_gaps=[],
            learning_requirements=[],
            critical_blockers=[],
            missing_information=[],
            assumptions=[]
        )
        score = self.agent.calculate_feasibility_score(raw_output)
        self.assertAlmostEqual(score, 7.2, delta=0.1)
        self.assertTrue(0.0 <= score <= 10.0)

    def test_null_score_for_too_vague(self):
        raw_output = RawAgentFeasibilityOutput(
            verdict=FeasibilityVerdict.TOO_VAGUE,
            refined_problem_statement="Too vague to formulate refined statement.",
            strengths=[],
            concerns=["Idea lacks technical boundaries."],
            suggested_changes=["Specify problem and users."],
            clarifying_questions=["What specific domain will you address?"],
            category_scores=CategoryScores(
                technical_feasibility=None,
                skill_alignment=None,
                timeline_feasibility=None,
                resource_availability=None
            ),
            category_explanations=CategoryExplanations(
                technical_feasibility="Cannot evaluate unspecific concept.",
                skill_alignment="Cannot evaluate without architecture.",
                timeline_feasibility="Cannot evaluate without workload.",
                resource_availability="Cannot evaluate without data requirements."
            ),
            skill_gaps=[],
            learning_requirements=[],
            critical_blockers=[],
            missing_information=["Core workflow", "Intended users"],
            assumptions=[]
        )
        score = self.agent.calculate_feasibility_score(raw_output)
        self.assertIsNone(score)


class TestAgentExecutionAndRetry(unittest.TestCase):
    """Verifies retry mechanism, markdown stripping, and input formatting."""

    def setUp(self):
        self.agent = FeasibilityAgent()
        self.valid_input = FeasibilityAnalysisInput(
            student_id="alex_mercer",
            project_id="proj_phishing_01",
            project_title="AI-Based Phishing Website Detection",
            problem_statement="Detect phishing URLs and spoofed landing pages using ensemble machine learning and lexical feature extraction.",
            student_skills=["Python", "Scikit-Learn", "Flask"],
            duration_weeks=12,
            available_hours_per_week=15.0
        )

    def test_format_student_submission_escaping(self):
        formatted = self.agent.format_student_submission(self.valid_input)
        self.assertIn("<STUDENT_SUBMISSION>", formatted)
        self.assertIn("</STUDENT_SUBMISSION>", formatted)
        self.assertIn("AI-Based Phishing Website Detection", formatted)

    @patch.object(Config, "GEMINI_API_KEY", "test_key_12345")
    @patch("agents.feasibility_agent.generate_structured_completion")
    def test_successful_analysis_with_markdown_strip(self, mock_gemini):
        # Gemini returns markdown json code fences
        mock_response = """```json
{
  "verdict": "feasible",
  "refined_problem_statement": "Automated Machine-Learning Phishing Detection Pipeline",
  "strengths": ["Clear binary classification problem", "Accessible public datasets like PhishTank"],
  "concerns": ["Zero-day obfuscated URLs"],
  "suggested_changes": ["Incorporate WHOIS domain age features"],
  "clarifying_questions": [],
  "category_scores": {
    "technical_feasibility": 8.5,
    "skill_alignment": 8.0,
    "timeline_feasibility": 8.0,
    "resource_availability": 8.5
  },
  "category_explanations": {
    "technical_feasibility": "Standard NLP and tabular ML architecture.",
    "skill_alignment": "Student knows Python and Scikit-Learn.",
    "timeline_feasibility": "12 weeks is realistic for MVP.",
    "resource_availability": "Public datasets easily obtainable."
  },
  "skill_gaps": ["Browser extension integration"],
  "learning_requirements": ["Feature extraction from DOM elements"],
  "critical_blockers": [],
  "missing_information": [],
  "assumptions": ["PhishTank API is accessible"],
  "schema_version": "1.0"
}
```"""
        mock_gemini.return_value = mock_response

        report = self.agent.analyze(self.valid_input)
        self.assertEqual(report.verdict, FeasibilityVerdict.FEASIBLE)
        self.assertIsNotNone(report.feasibility_score)
        self.assertGreaterEqual(report.feasibility_score, 8.0)
        self.assertEqual(len(report.strengths), 2)

    @patch.object(Config, "GEMINI_API_KEY", "test_key_12345")
    @patch("agents.feasibility_agent.generate_structured_completion")
    def test_corrective_retry_on_invalid_json(self, mock_gemini):
        # Attempt 1: Invalid broken JSON
        # Attempt 2: Valid JSON
        valid_json = json.dumps({
            "verdict": "feasible_with_changes",
            "refined_problem_statement": "Valid refined statement",
            "strengths": ["Valid strength"],
            "concerns": ["Valid concern"],
            "suggested_changes": ["Valid change"],
            "clarifying_questions": [],
            "category_scores": {
                "technical_feasibility": 7.0,
                "skill_alignment": 6.5,
                "timeline_feasibility": 7.0,
                "resource_availability": 7.5
            },
            "category_explanations": {
                "technical_feasibility": "Good",
                "skill_alignment": "Good",
                "timeline_feasibility": "Good",
                "resource_availability": "Good"
            },
            "skill_gaps": [],
            "learning_requirements": [],
            "critical_blockers": [],
            "missing_information": [],
            "assumptions": [],
            "schema_version": "1.0"
        })

        mock_gemini.side_effect = [
            "This is broken text not json",
            valid_json
        ]

        report = self.agent.analyze(self.valid_input)
        self.assertEqual(report.verdict, FeasibilityVerdict.FEASIBLE_WITH_CHANGES)
        self.assertEqual(mock_gemini.call_count, 2)


class TestMongoDBRepository(unittest.TestCase):
    """Verifies repository CRUD, duplicate prevention, and ObjectId serialization."""

    def setUp(self):
        self.mock_collection = MagicMock()
        self.mock_db = {"feasibility_reports": self.mock_collection}
        self.repo = FeasibilityRepository(db=self.mock_db)

    def test_insert_and_retrieve_report(self):
        doc = {
            "report_id": "feas_test_001",
            "student_id": "alex_mercer",
            "project_id": "proj_edge_ai_2026",
            "project_title": "Edge AI",
            "original_input": {"problem_statement": "Sample idea", "student_skills": ["Python"]},
            "project_duration": 12,
            "feasibility_score": 8.2,
            "verdict": "feasible",
            "created_at": "2026-11-28T12:00:00+00:00"
        }

        self.repo.insert_report(doc)
        self.mock_collection.insert_one.assert_called_once()

    def test_safe_objectid_serialization(self):
        try:
            from bson import ObjectId
            fake_oid = ObjectId()
        except ImportError:
            class FakeObjectId:
                def __str__(self):
                    return "507f1f77bcf86cd799439011"
            fake_oid = FakeObjectId()

        doc = {
            "_id": fake_oid,
            "report_id": "feas_123",
            "score": 7.5
        }
        serialized = serialize_mongo_doc(doc)
        self.assertIsInstance(serialized["_id"], str)
        self.assertEqual(serialized["_id"], str(fake_oid))

    def test_duplicate_hash_computation(self):
        hash1 = compute_input_hash("p1", "Smart Attendance System", ["Python", "OpenCV"], 12)
        hash2 = compute_input_hash("p1", "smart attendance   system", ["OpenCV", "Python"], 12)
        # Should be identical regardless of whitespace or skill order
        self.assertEqual(hash1, hash2)


class TestProjectIdeaEvaluations(unittest.TestCase):
    """
    Tests the 6 specific requested project ideas using deterministic evaluation heuristics.
    1. AI-Based Phishing Website Detection
    2. Student Attendance Management System
    3. Employee Leave Management System
    4. Drug–Drug Interaction Detection
    5. Build a medical LLM from scratch
    6. Something with AI for students
    """

    def setUp(self):
        self.agent = FeasibilityAgent()

    def test_1_phishing_detection(self):
        inp = FeasibilityAnalysisInput(
            student_id="student_1",
            project_id="proj_1",
            project_title="AI-Based Phishing Website Detection",
            problem_statement="Detect malicious phishing domains using random forest classifier and lexical URL features.",
            student_skills=["Python", "Machine Learning", "Scikit-Learn"]
        )
        report = self.agent.generate_demo_analysis(inp)
        self.assertEqual(report.verdict, FeasibilityVerdict.FEASIBLE)
        self.assertGreaterEqual(report.feasibility_score, 7.0)

    def test_2_student_attendance_system(self):
        inp = FeasibilityAnalysisInput(
            student_id="student_2",
            project_id="proj_2",
            project_title="Student Attendance Management System",
            problem_statement="Automated classroom attendance management with QR code verification and student portal.",
            student_skills=["React", "Flask", "SQL"]
        )
        report = self.agent.generate_demo_analysis(inp)
        self.assertEqual(report.verdict, FeasibilityVerdict.FEASIBLE)
        self.assertGreaterEqual(report.feasibility_score, 7.5)

    def test_3_employee_leave_management(self):
        inp = FeasibilityAnalysisInput(
            student_id="student_3",
            project_id="proj_3",
            project_title="Employee Leave Management System",
            problem_statement="Web-based leave application, multi-tier approval workflow, and calendar sync.",
            student_skills=["React", "Flask"]
        )
        report = self.agent.generate_demo_analysis(inp)
        self.assertEqual(report.verdict, FeasibilityVerdict.FEASIBLE)

    def test_4_drug_drug_interaction(self):
        inp = FeasibilityAnalysisInput(
            student_id="student_4",
            project_id="proj_4",
            project_title="Drug–Drug Interaction Detection",
            problem_statement="Predict adverse drug interactions using molecular graph neural networks from DrugBank database.",
            student_skills=["Python", "PyTorch"]
        )
        report = self.agent.generate_demo_analysis(inp)
        self.assertIn(report.verdict, [FeasibilityVerdict.FEASIBLE, FeasibilityVerdict.FEASIBLE_WITH_CHANGES])

    def test_5_medical_llm_from_scratch(self):
        inp = FeasibilityAnalysisInput(
            student_id="student_5",
            project_id="proj_5",
            project_title="Medical LLM From Scratch",
            problem_statement="Build a medical LLM from scratch in 12 weeks with custom pre-training on clinical records.",
            student_skills=["Python"]
        )
        report = self.agent.generate_demo_analysis(inp)
        self.assertEqual(report.verdict, FeasibilityVerdict.NOT_FEASIBLE)
        self.assertLessEqual(report.feasibility_score, 3.0)
        self.assertTrue(len(report.critical_blockers) > 0)
        self.assertTrue(len(report.suggested_changes) > 0)

    def test_6_vague_ai_project(self):
        inp = FeasibilityAnalysisInput(
            student_id="student_6",
            project_id="proj_6",
            project_title="Something with AI for students",
            problem_statement="Something with AI for students to help with college.",
            student_skills=[]
        )
        report = self.agent.generate_demo_analysis(inp)
        self.assertEqual(report.verdict, FeasibilityVerdict.TOO_VAGUE)
        self.assertIsNone(report.feasibility_score)
        self.assertTrue(len(report.clarifying_questions) > 0)


class TestDownstreamOrchestratorContract(unittest.TestCase):
    """Verifies analyze_feasibility interface and downstream context generation."""

    def test_downstream_contract_structure(self):
        context = {
            "student_id": "alex",
            "project_id": "p_test",
            "project_title": "Traffic Telemetry",
            "problem_statement": "Edge compute traffic signal optimization with camera telemetry.",
            "student_skills": ["Python", "Flask", "React"],
            "team_size": 4,
            "duration_weeks": 12
        }
        with patch.object(Config, "DEMO_MODE", True):
            result = analyze_feasibility(context)

        self.assertIn("report", result)
        self.assertIn("downstream_scope_context", result)
        downstream = result["downstream_scope_context"]
        self.assertIn("can_proceed_to_scope", downstream)
        self.assertIn("policy_action", downstream)
        self.assertEqual(downstream["project_id"], "p_test")
        self.assertTrue(downstream["can_proceed_to_scope"])


class TestFlaskEndpoints(unittest.TestCase):
    """Verifies HTTP status codes and route handlers using Flask test client."""

    def setUp(self):
        from app import app
        self.app = app
        self.client = app.test_client()

    def test_health_endpoint(self):
        res = self.client.get("/api/feasibility/health")
        self.assertEqual(res.status_code, 200)
        data = json.loads(res.data)
        self.assertIn("status", data)
        self.assertIn("scoring_weights", data)

    def test_missing_fields_post(self):
        with self.client.session_transaction() as sess:
            sess["user_id"] = "std_101"
        res = self.client.post(
            "/api/feasibility/analyze",
            json={
                "student_id": "std_101",
                "project_title": "Title with no problem statement"
            },
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 400)
        data = json.loads(res.data)
        self.assertFalse(data["success"])

    @patch("routes.feasibility.feasibility_service.analyze_and_store")
    def test_successful_analyze_post(self, mock_analyze):
        with self.client.session_transaction() as sess:
            sess["user_id"] = "alex"
        mock_analyze.return_value = {
            "report_id": "feas_mock_123",
            "cached": False,
            "report": {
                "verdict": "feasible",
                "feasibility_score": 8.0,
                "refined_problem_statement": "Refined problem"
            }
        }
        payload = {
            "student_id": "alex",
            "project_id": "proj_1",
            "project_title": "Phishing Detection",
            "problem_statement": "Valid problem statement description."
        }
        res = self.client.post("/api/feasibility/analyze", json=payload, content_type="application/json")
        self.assertEqual(res.status_code, 201)
        data = json.loads(res.data)
        self.assertTrue(data["success"])
        self.assertEqual(data["data"]["report_id"], "feas_mock_123")

    @patch("routes.feasibility.feasibility_service.get_latest_student_report")
    def test_get_student_latest_endpoint(self, mock_latest):
        with self.client.session_transaction() as sess:
            sess["user_id"] = "std_101"
        mock_latest.return_value = {
            "report_id": "feas_std_latest",
            "student_id": "std_101",
            "project_id": "proj_101",
            "project_title": "Edge AI",
            "report_version": 2,
            "feasibility_score": 8.5
        }
        res = self.client.get("/api/student/feasibility/latest")
        self.assertEqual(res.status_code, 200)
        data = json.loads(res.data)
        self.assertTrue(data["success"])
        self.assertEqual(data["data"]["report_id"], "feas_std_latest")
        self.assertEqual(data["data"]["report_version"], 2)

    @patch("routes.feasibility.feasibility_service.get_student_history")
    def test_get_student_history_endpoint(self, mock_hist):
        with self.client.session_transaction() as sess:
            sess["user_id"] = "std_101"
        mock_hist.return_value = [
            {"report_id": "feas_v2", "report_version": 2},
            {"report_id": "feas_v1", "report_version": 1}
        ]
        res = self.client.get("/api/student/feasibility/history?limit=5")
        self.assertEqual(res.status_code, 200)
        data = json.loads(res.data)
        self.assertTrue(data["success"])
        self.assertEqual(len(data["data"]), 2)
        self.assertEqual(data["count"], 2)


class TestReanalysisAndVersioning(unittest.TestCase):
    """Verifies context-aware re-analysis, delta tracking, and version incrementing."""

    def setUp(self):
        self.agent = FeasibilityAgent()

    def test_reanalysis_version_and_delta(self):
        initial_input = FeasibilityAnalysisInput(
            student_id="student_rev_1",
            project_id="proj_rev_1",
            project_title="Vague Campus Helper",
            problem_statement="An app with AI for campus students to ask anything.",
            student_skills=["Python"]
        )
        report_v1 = self.agent.generate_demo_analysis(initial_input)
        self.assertEqual(report_v1.report_version, 1)

        previous_context = {
            "report_id": "feas_initial_1",
            "verdict": report_v1.verdict.value,
            "feasibility_score": report_v1.feasibility_score,
            "concerns": ["Target scope is excessively broad", "No clear dataset specified"],
            "clarifying_questions": ["What specific campus task is addressed?", "What data sources will be used?"]
        }

        revised_input = FeasibilityAnalysisInput(
            student_id="student_rev_1",
            project_id="proj_rev_1",
            project_title="Campus Dining Schedule AI Bot",
            problem_statement="A localized RAG bot using official campus dining schedules and menu PDFs.",
            student_skills=["Python", "FastAPI", "LangChain"],
            previous_report_id="feas_initial_1",
            is_reanalysis=True,
            clarification_answers={
                "What specific campus task is addressed?": "Campus dining hall hours and menu queries.",
                "What data sources will be used?": "Official university published dining PDFs and web menu API."
            }
        )

        report_v2 = self.agent.generate_demo_analysis(
            revised_input,
            previous_report_context=previous_context,
            report_version=2
        )

        self.assertEqual(report_v2.report_version, 2)
        self.assertEqual(report_v2.previous_report_id, "feas_initial_1")
        self.assertTrue(report_v2.is_reanalysis)
        self.assertIn("What specific campus task is addressed?", report_v2.clarification_answers)
        self.assertTrue(len(report_v2.resolved_concerns) > 0)
        self.assertEqual(report_v2.verdict, FeasibilityVerdict.FEASIBLE)


if __name__ == "__main__":
    unittest.main()
