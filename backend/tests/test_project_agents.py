import mongomock
import pytest

from app import create_app
from routes import project_agents


@pytest.fixture
def authenticated_project_client():
    mongo_client = mongomock.MongoClient()
    app = create_app(
        {
            "TESTING": True,
            "JWT_SECRET": "test-secret-value-that-is-at-least-32-characters-long",
            "ADMIN_REGISTRATION_CODE": "test-code",
            "CORS_ORIGINS": "http://127.0.0.1:3000",
        },
        mongo_client=mongo_client,
    )
    client = app.test_client()
    response = client.post(
        "/api/v1/auth/register",
        json={
            "role": "student",
            "full_name": "Ari Student",
            "email": "ari@example.edu",
            "role_number": "CS-1024",
            "college_name": "North College",
            "department": "Computer Science",
            "program": "BSc",
            "academic_year": "3",
            "skills": ["Python"],
            "password": "test-password-123",
        },
    )
    assert response.status_code == 201
    token = response.get_json()["access_token"]
    with app.test_client() as test_client:
        yield test_client, {"Authorization": f"Bearer {token}"}, app
    mongo_client.close()


def plan_for(payload):
    duration = payload["target_duration_weeks"]
    return {
        "feasibility": {
            "feasibility_score": 82,
            "summary_verdict": "Feasible",
            "technical_feasibility": "Suitable",
            "time_feasibility": "Achievable",
            "resource_feasibility": "Resources available",
            "objective": "Validate the project objective.",
            "in_scope": ["Build the prototype"],
            "out_of_scope": ["Production deployment"],
        },
        "tech_stack": {"recommendations": []},
        "timeline": {
            "weeks": [
                {
                    "week_number": week,
                    "phase_name": f"Phase {week}",
                    "objectives": ["Complete a testable increment"],
                    "deliverables": [f"Deliverable {week}"],
                    "verification_criteria": ["Run project tests"],
                    "estimated_hours": 10,
                    "status": "pending",
                }
                for week in range(1, duration + 1)
            ]
        },
        "risk_assessment": {"risks": []},
    }


def create_project(client, headers, monkeypatch):
    monkeypatch.setattr(project_agents, "generate_project_plan", plan_for)
    response = client.post(
        "/api/v1/projects/bootstrap",
        headers=headers,
        json={
            "title": "Campus energy study",
            "problem_statement": "Forecast energy demand from meter readings.",
            "domain": "Sustainability",
            "target_duration_weeks": 2,
            "team_size": 2,
            "student_skills": ["Python", "Data analysis"],
        },
    )
    assert response.status_code == 201
    return response.get_json()["project"]


def test_project_endpoints_require_a_valid_access_token(authenticated_project_client):
    client, _, _ = authenticated_project_client

    response = client.get("/api/v1/projects")

    assert response.status_code == 401


def test_bootstrap_and_milestone_updates_are_persisted(
    authenticated_project_client, monkeypatch
):
    client, headers, app = authenticated_project_client
    project = create_project(client, headers, monkeypatch)

    response = client.patch(
        f"/api/v1/projects/{project['id']}/milestones/2",
        headers=headers,
        json={"status": "completed"},
    )

    assert response.status_code == 200
    saved = app.extensions["aetheris_db"].projects.find_one()
    assert saved["timeline"]["weeks"][1]["status"] == "completed"
    assert response.get_json()["project"]["id"] == project["id"]


def test_checkin_persists_mentor_response_and_replans_when_requested(
    authenticated_project_client, monkeypatch
):
    client, headers, app = authenticated_project_client
    project = create_project(client, headers, monkeypatch)
    monkeypatch.setattr(
        project_agents,
        "respond_to_checkin",
        lambda _context: {
            "mentor_reply": "Resolve the data access blocker first.",
            "progress_assessment": "At Risk",
            "action_items": ["Confirm data availability"],
            "requires_plan_adjustment": True,
        },
    )
    monkeypatch.setattr(
        project_agents,
        "plan_milestones",
        lambda context: plan_for(
            {
                **context,
                "target_duration_weeks": context["target_duration_weeks"],
            }
        )["timeline"],
    )

    response = client.post(
        f"/api/v1/projects/{project['id']}/checkin",
        headers=headers,
        json={
            "completed_tasks": ["Reviewed available datasets"],
            "blockers": ["Data access"],
            "delay_days": 2,
            "student_message": "I need help deciding the next step.",
        },
    )

    assert response.status_code == 201
    payload = response.get_json()
    assert payload["checkin"]["mentor_response"]["mentor_reply"].startswith("Resolve")
    assert payload["project"]["plan_revisions"]
    db = app.extensions["aetheris_db"]
    saved_checkin = db.project_checkins.find_one()
    assert saved_checkin["project_id"] == db.projects.find_one()["_id"]
    assert db.project_checkins.count_documents({}) == 1


def test_generated_documents_and_dashboard_summary_use_saved_project_data(
    authenticated_project_client, monkeypatch
):
    client, headers, app = authenticated_project_client
    project = create_project(client, headers, monkeypatch)
    monkeypatch.setattr(
        project_agents,
        "generate_document",
        lambda _context: {
            "title": "Project synopsis",
            "summary": "A saved synopsis.",
            "full_markdown": "# Project synopsis",
        },
    )

    document_response = client.post(
        f"/api/v1/projects/{project['id']}/documents",
        headers=headers,
        json={"doc_type": "synopsis"},
    )
    summary_response = client.get("/api/v1/dashboard/summary", headers=headers)

    assert document_response.status_code == 201
    assert document_response.get_json()["document"]["full_markdown"] == "# Project synopsis"
    summary = summary_response.get_json()
    assert summary["metrics"]["total_projects"] == 1
    assert summary["metrics"]["average_feasibility"] == 82
    assert summary["documents"][0]["doc_type"] == "synopsis"
    assert {event["action"] for event in summary["recent_activity"]} >= {
        "project_created",
        "document_generated",
    }