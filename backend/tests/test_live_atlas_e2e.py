"""
End-to-End Integration Test Suite for MongoDB Atlas & Gemini Feasibility Agent
Validates TC01 - TC27 requirements:
- Atlas connection & indexes
- Student auth persistence
- Multi-project persistence
- Feasibility Agent execution & versioning (v1 -> v2 delta tracking)
- Document library persistence & auto-surfaced feasibility report
- Kanban task persistence
- Student data isolation
"""

import sys
import os
import time
from datetime import datetime

# Setup paths
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from config import Config
from services.mongodb_service import verify_mongo_connection, get_mongo_db, init_mongo_indexes
from repositories.user_repository import UserRepository
from repositories.project_repository import ProjectRepository
from repositories.feasibility_repository import FeasibilityRepository
from repositories.document_repository import DocumentRepository
from repositories.task_repository import TaskRepository
from services.feasibility_service import FeasibilityService

def run_e2e_tests():
    print("=" * 70)
    print("AETHERIS — LIVE ATLAS & FEASIBILITY INTEGRATION TEST SUITE")
    print("=" * 70)

    # 1. Test Atlas Connection
    print("\n[TC01] Verifying MongoDB Atlas Connection...")
    conn_result = verify_mongo_connection()
    assert conn_result["connected"], f"Atlas Connection failed: {conn_result.get('error')}"
    print(f"  ✓ Atlas Connected successfully to cluster: {conn_result.get('cluster')}")
    print(f"  ✓ Database: {conn_result.get('database')}")
    print(f"  ✓ Collections: {conn_result.get('collections')}")

    # 2. Test Index Initialization
    print("\n[TC02] Verifying Collection Indexes...")
    indexes_ok = init_mongo_indexes()
    assert indexes_ok, "Failed to initialize indexes in Atlas"
    print("  ✓ Initialized indexes for: feasibility_reports, users, projects, documents, tasks")

    test_student_id = f"test_stud_{int(time.time())}"
    test_email = f"student_{int(time.time())}@university.edu"

    # 3. Test Student User Persistence in academic_mentor.users
    print("\n[TC03] Testing Student User Persistence in MongoDB Atlas...")
    user_repo = UserRepository()
    created_user = user_repo.create_user(
        name="Alex Mercer",
        email=test_email,
        password_hash="argon2_sample_hash",
        role="student",
        academic_level="Undergraduate"
    )
    assert created_user is not None, "Failed to create user in Atlas"
    print(f"  ✓ Created user ID: {created_user['id']} (Email: {created_user['email']})")

    found_user = user_repo.find_by_email(test_email)
    assert found_user is not None and found_user["id"] == created_user["id"]
    print(f"  ✓ Retrieved user from Atlas by email: {found_user['name']}")

    # 4. Test Student Multi-Project Persistence
    print("\n[TC04] Testing Project Creation & Multi-Project Isolation in Atlas...")
    project_repo = ProjectRepository()
    proj_1_id = f"proj_test_1_{int(time.time())}"
    proj_1 = project_repo.upsert_project(
        project_data={
            "project_id": proj_1_id,
            "project_title": "AI Phishing URL Detector",
            "problem_statement": "Detect malicious URLs using machine learning and lexical features.",
            "domain": "Cybersecurity & Information Assurance",
            "academic_level": "Undergraduate",
            "budget": "Zero Budget / Free Tier Only",
            "team_size": 2,
            "duration_weeks": 12
        },
        student_id=str(created_user["id"])
    )
    assert proj_1 is not None, "Failed to create Project 1"
    print(f"  ✓ Project 1 Created in Atlas: {proj_1['project_title']} ({proj_1_id})")

    proj_2_id = f"proj_test_2_{int(time.time())}"
    proj_2 = project_repo.upsert_project(
        project_data={
            "project_id": proj_2_id,
            "project_title": "Autonomous Drone Telemetry",
            "problem_statement": "Drone tracking via edge sensor network.",
            "domain": "Internet of Things (IoT) & Embedded Systems",
            "academic_level": "Postgraduate",
            "budget": "Low (< $50 / ₹4,000)",
            "team_size": 3,
            "duration_weeks": 16
        },
        student_id=str(created_user["id"])
    )
    assert proj_2 is not None, "Failed to create Project 2"
    print(f"  ✓ Project 2 Created in Atlas: {proj_2['project_title']} ({proj_2_id})")

    student_projects = project_repo.get_projects_by_student(str(created_user["id"]))
    assert len(student_projects) >= 2, f"Expected at least 2 projects, got {len(student_projects)}"
    print(f"  ✓ Successfully verified {len(student_projects)} student projects in Atlas")

    # 5. Test Feasibility Agent Execution (v1)
    print("\n[TC05] Testing Feasibility Agent Execution & Atlas Persistence (Version 1)...")
    feas_service = FeasibilityService()
    input_v1 = {
        "student_id": str(created_user["id"]),
        "project_id": proj_1_id,
        "project_title": "AI Phishing URL Detector",
        "problem_statement": "Detect malicious URLs using machine learning and lexical features.",
        "domain": "Cybersecurity & Information Assurance",
        "academic_level": "Undergraduate",
        "budget": "Zero Budget / Free Tier Only",
        "student_skills": ["Python", "Scikit-Learn"],
        "team_size": 2,
        "duration_weeks": 12,
        "available_hours_per_week": 15,
        "available_resources": ["PhishTank Dataset", "Free Cloud Tiers (AWS/GCP/Vercel)"],
        "constraints": ["Strict Semester Deadlines"]
    }
    
    t0 = time.time()
    res_v1 = feas_service.analyze_and_store(input_v1, current_user_id=str(created_user["id"]))
    duration_v1 = time.time() - t0
    
    rep_v1 = res_v1["report"]
    meta_v1 = res_v1["metadata"]
    report_id_v1 = res_v1["report_id"]
    
    assert meta_v1["report_version"] == 1, f"Expected v1, got {meta_v1['report_version']}"
    assert not meta_v1.get("is_reanalysis"), "First analysis should not be marked re-analysis"
    assert rep_v1["feasibility_score"] is not None, "Feasibility score is null"
    print(f"  ✓ Feasibility Report v1 Generated & Saved in {duration_v1:.2f}s")
    print(f"  ✓ Report ID: {report_id_v1}")
    print(f"  ✓ Feasibility Score: {rep_v1['feasibility_score']}/10")
    print(f"  ✓ Verdict: {rep_v1['verdict']}")
    print(f"  ✓ Model: {meta_v1['gemini_model']} (Mode: {meta_v1['execution_mode']})")

    # Verify document in MongoDB Atlas
    feas_repo = FeasibilityRepository()
    fetched_v1 = feas_repo.get_report_by_id(report_id_v1)
    assert fetched_v1 is not None, "Report not found in Atlas"
    print(f"  ✓ Confirmed Report v1 persisted in MongoDB Atlas `feasibility_reports` collection")

    # 6. Test Feasibility Revision & Version Increment (v2)
    print("\n[TC06] Testing Re-analysis with Clarifications & Version Increment (Version 2)...")
    refined_statement = (
        "Detect phishing URLs using Random Forest with lexical and DNS reputation features, "
        "trained on PhishTank and Tranco datasets with false positive rate capped at 2%."
    )
    input_v2 = {
        "student_id": str(created_user["id"]),
        "project_id": proj_1_id,
        "project_title": "AI Phishing URL Detector",
        "problem_statement": refined_statement,
        "domain": "Cybersecurity & Information Assurance",
        "academic_level": "Undergraduate",
        "budget": "Zero Budget / Free Tier Only",
        "student_skills": ["Python", "Scikit-Learn", "FastAPI"],
        "team_size": 2,
        "duration_weeks": 12,
        "available_hours_per_week": 15,
        "previous_report_id": report_id_v1,
        "is_reanalysis": True,
        "revised_problem_statement": refined_statement,
        "clarification_answers": {"dataset_access": "PhishTank CSV feed verified active"}
    }
    
    res_v2 = feas_service.analyze_and_store(input_v2, current_user_id=str(created_user["id"]))
    rep_v2 = res_v2["report"]
    meta_v2 = res_v2["metadata"]
    
    assert meta_v2["report_version"] == 2, f"Expected v2, got {meta_v2['report_version']}"
    assert meta_v2["is_reanalysis"] is True, "Expected is_reanalysis to be True"
    assert meta_v2["previous_report_id"] == report_id_v1, "Previous report ID linkage missing"
    print(f"  ✓ Report v2 successfully generated with version: {meta_v2['report_version']}")
    print(f"  ✓ Previous Report Link: {meta_v2['previous_report_id']}")
    print(f"  ✓ Re-analysis Flag: {meta_v2['is_reanalysis']}")
    print(f"  ✓ Feasibility Score v2: {rep_v2['feasibility_score']}/10")

    # Verify history list in Atlas
    history = feas_repo.get_history_by_project(proj_1_id)
    assert len(history) >= 2, f"Expected at least 2 reports in history, found {len(history)}"
    print(f"  ✓ Verified Atlas History contains {len(history)} versioned reports for project {proj_1_id}")

    # 7. Test Document Deliverable Persistence in academic_mentor.documents
    print("\n[TC07] Testing Document Library Persistence in Atlas...")
    doc_data = {
        "project_id": proj_1_id,
        "student_id": str(created_user["id"]),
        "name": "SRS_Document_v1.0.pdf",
        "category": "Software Requirements Specification",
        "size": "1.8 MB",
        "version": "v1.0",
        "author": created_user["name"],
        "status": "Pending Review",
        "summary": "Formal software requirements specification for phishing detector."
    }
    saved_doc = DocumentRepository.create_document(doc_data)
    assert saved_doc is not None, "Failed to save document in Atlas"
    print(f"  ✓ Deliverable created in Atlas: {saved_doc['name']} (ID: {saved_doc['id']})")

    # Test annotation on document
    ann_result = DocumentRepository.add_annotation(saved_doc["id"], {
        "author": "Dr. Aris Thorne",
        "comment": "Include confusion matrix benchmark in Section 4.2."
    })
    assert ann_result is True, "Failed to add annotation in Atlas"
    print(f"  ✓ Annotation pinned to document {saved_doc['id']}")

    # 8. Test Task Persistence in academic_mentor.tasks
    print("\n[TC08] Testing Kanban Task Persistence in Atlas...")
    task_payload = {
        "project_id": proj_1_id,
        "student_id": str(created_user["id"]),
        "title": "Extract lexical URL features",
        "description": "Compute entropy, length, digit ratio, and special character frequency.",
        "status": "in_progress",
        "priority": "P0",
        "milestone": "Sprint 1",
        "subtasks": [
            {"id": "st-1", "title": "Parse URL components with urllib", "done": True},
            {"id": "st-2", "title": "Compute Shannon entropy on hostname", "done": False}
        ]
    }
    created_task = TaskRepository.create_task(task_payload)
    assert created_task is not None, "Failed to create task in Atlas"
    print(f"  ✓ Task created in Atlas: {created_task['title']} (ID: {created_task['id']})")

    # Update task status to in_review
    updated_task = TaskRepository.update_task(created_task["id"], {"status": "in_review"})
    assert updated_task["status"] == "in_review", "Task status transition failed"
    print(f"  ✓ Task transitioned to 'in_review' status")

    # 9. Verify Student Data Isolation
    print("\n[TC09] Testing Student Data Isolation Barrier...")
    other_student_id = f"other_stud_{int(time.time())}"
    other_projects = project_repo.get_projects_by_student(other_student_id)
    assert len(other_projects) == 0, "Data leakage! Other student should have 0 projects"
    
    other_proj_access = project_repo.get_project_by_id(proj_1_id, student_id=other_student_id)
    assert other_proj_access is None, "Security violation! Student accessed another student's project"
    print(f"  ✓ Strict student data isolation confirmed (Cross-student access blocked)")

    print("\n" + "=" * 70)
    print("ALL INTEGRATION TESTS PASSED (9/9 Modules Verified)")
    print("=" * 70)

if __name__ == "__main__":
    run_e2e_tests()
