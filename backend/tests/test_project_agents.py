from datetime import datetime, timezone
from io import BytesIO

import mongomock
import pytest
from bson import ObjectId

from app import create_app
from routes import project_agents
from services.agents.usage_tracker import AgentResult, AgentTextResult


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


def test_project_owner_deletion_cascades_and_records_audit_event(
    authenticated_project_client, monkeypatch
):
    client, headers, app = authenticated_project_client
    project = create_project(client, headers, monkeypatch)
    db = app.extensions["aetheris_db"]
    project_id = db.projects.find_one()["_id"]
    for collection in (
        db.project_checkins,
        db.project_documents,
        db.token_usage_logs,
    ):
        collection.insert_one({"project_id": project_id})

    response = client.delete(
        f"/api/v1/projects/{project['id']}",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "message": "Project deleted.",
        "deleted_project_id": project["id"],
    }
    assert db.projects.count_documents({"_id": project_id}) == 0
    assert db.project_checkins.count_documents({"project_id": project_id}) == 0
    assert db.project_documents.count_documents({"project_id": project_id}) == 0
    assert db.token_usage_logs.count_documents({"project_id": project_id}) == 0
    audit_event = db.audit_events.find_one(
        {"action": "project_deleted", "project_id": project_id}
    )
    assert audit_event["project_title"] == project["title"]
    assert audit_event["actor_name"] == "Ari Student"
    assert audit_event["actor_role"] == "student"


def test_project_deletion_rejects_non_owner_and_returns_404_for_missing(
    authenticated_project_client, monkeypatch
):
    client, owner_headers, _ = authenticated_project_client
    project = create_project(client, owner_headers, monkeypatch)
    second_student = client.post(
        "/api/v1/auth/register",
        json={
            "role": "student",
            "full_name": "Bea Student",
            "email": "bea@example.edu",
            "role_number": "CS-2048",
            "college_name": "North College",
            "department": "Computer Science",
            "program": "BSc",
            "academic_year": "2",
            "skills": ["Python"],
            "password": "test-password-456",
        },
    )
    assert second_student.status_code == 201
    other_headers = {
        "Authorization": f"Bearer {second_student.get_json()['access_token']}"
    }

    forbidden = client.delete(
        f"/api/v1/projects/{project['id']}",
        headers=other_headers,
    )
    invalid_id = client.delete("/api/v1/projects/not-an-object-id", headers=owner_headers)
    missing = client.delete(
        f"/api/v1/projects/{ObjectId()}",
        headers=owner_headers,
    )

    assert forbidden.status_code == 403
    assert invalid_id.status_code == 404
    assert missing.status_code == 404


def test_administrator_can_delete_any_project(authenticated_project_client, monkeypatch):
    client, student_headers, _ = authenticated_project_client
    project = create_project(client, student_headers, monkeypatch)
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "role": "administrator",
            "college_name": "North College",
            "college_code": "test-code",
            "college_address": "1 Campus Way",
            "manager_name": "Morgan Admin",
            "manager_email": "admin@example.edu",
            "password": "admin-password-123",
        },
    )
    assert registration.status_code == 201
    admin_headers = {
        "Authorization": f"Bearer {registration.get_json()['access_token']}"
    }

    response = client.delete(
        f"/api/v1/projects/{project['id']}",
        headers=admin_headers,
    )

    assert response.status_code == 200


def test_voice_transcription_requires_auth_and_returns_gemini_text(
    authenticated_project_client, monkeypatch
):
    client, headers, _ = authenticated_project_client
    received = {}
    audio_bytes = b"voice-sample" * (16 * 1024)

    def transcribe_audio(audio_bytes, mime_type):
        received["audio_bytes"] = audio_bytes
        received["mime_type"] = mime_type
        return "Please help me prioritize this week's tasks."

    monkeypatch.setattr(project_agents, "transcribe_audio", transcribe_audio)

    unauthenticated = client.post(
        "/api/v1/voice/transcribe",
        data={"audio": (BytesIO(audio_bytes), "voice.webm", "audio/webm")},
        content_type="multipart/form-data",
    )
    assert unauthenticated.status_code == 401

    response = client.post(
        "/api/v1/voice/transcribe",
        headers=headers,
        data={"audio": (BytesIO(audio_bytes), "voice.webm", "audio/webm")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "transcript": "Please help me prioritize this week's tasks."
    }
    assert received == {
        "audio_bytes": audio_bytes,
        "mime_type": "audio/webm",
    }


def test_voice_transcription_can_record_usage_to_its_project(
    authenticated_project_client, monkeypatch
):
    client, headers, app = authenticated_project_client
    project = create_project(client, headers, monkeypatch)
    monkeypatch.setattr(
        project_agents,
        "transcribe_audio",
        lambda _audio, _mime: AgentTextResult(
            "Prioritize data access.",
            {
                "agent_name": "voice_transcription",
                "prompt_tokens": 8,
                "output_tokens": 4,
                "total_tokens": 12,
                "last_model": "gemini-voice",
            },
        ),
    )

    response = client.post(
        "/api/v1/voice/transcribe",
        headers=headers,
        data={
            "project_id": project["id"],
            "audio": (BytesIO(b"voice"), "voice.webm", "audio/webm"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert response.get_json()["transcript"] == "Prioritize data access."
    assert response.get_json()["token_usage"]["total_tokens"] == 12
    assert app.extensions["aetheris_db"].token_usage_logs.count_documents(
        {"project_id": app.extensions["aetheris_db"].projects.find_one()["_id"]}
    ) == 1


def test_student_faculty_and_admin_can_read_live_dashboard_summary(
    authenticated_project_client, monkeypatch
):
    client, student_headers, _ = authenticated_project_client
    create_project(client, student_headers, monkeypatch)
    admin_registration = client.post(
        "/api/v1/auth/register",
        json={
            "role": "administrator",
            "college_name": "North College",
            "college_code": "test-code",
            "college_address": "1 Campus Way",
            "manager_name": "Morgan Admin",
            "manager_email": "admin@example.edu",
            "password": "admin-password-123",
        },
    )
    assert admin_registration.status_code == 201
    admin_headers = {
        "Authorization": (
            f"Bearer {admin_registration.get_json()['access_token']}"
        )
    }
    provisioned = client.post(
        "/api/v1/admin/faculty",
        headers=admin_headers,
        json={
            "full_name": "Riley Faculty",
            "email": "faculty@example.edu",
            "faculty_id": "FAC-17",
            "password": "faculty-password-123",
        },
    )
    assert provisioned.status_code == 201
    faculty_login = client.post(
        "/api/v1/auth/login",
        json={
            "identifier": "FAC-17",
            "password": "faculty-password-123",
            "role": "faculty",
        },
    )
    assert faculty_login.status_code == 200
    faculty_headers = {
        "Authorization": f"Bearer {faculty_login.get_json()['access_token']}"
    }

    for headers in (student_headers, faculty_headers, admin_headers):
        response = client.get("/api/v1/dashboard/summary", headers=headers)
        assert response.status_code == 200
        assert response.get_json()["metrics"]["total_projects"] == 1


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


def test_bootstrap_persists_initial_agent_token_usage(
    authenticated_project_client, monkeypatch
):
    client, headers, app = authenticated_project_client
    usage_entries = [
        {
            "agent_name": "feasibility_assessment",
            "prompt_tokens": 10,
            "output_tokens": 5,
            "total_tokens": 15,
            "last_model": "gemini-test",
        },
        {
            "agent_name": "risk_assessment",
            "prompt_tokens": 20,
            "output_tokens": 8,
            "total_tokens": 28,
            "last_model": "gemini-test",
        },
    ]
    monkeypatch.setattr(
        project_agents,
        "generate_project_plan",
        lambda payload: AgentResult(plan_for(payload), usage_entries),
    )

    response = client.post(
        "/api/v1/projects/bootstrap",
        headers=headers,
        json={
            "title": "Campus energy study",
            "problem_statement": "Forecast energy demand from meter readings.",
            "domain": "Sustainability",
            "target_duration_weeks": 2,
            "team_size": 2,
            "student_skills": ["Python"],
        },
    )

    assert response.status_code == 201
    project = response.get_json()["project"]
    assert project["token_usage"]["prompt_tokens"] == 30
    assert project["token_usage"]["output_tokens"] == 13
    assert project["token_usage"]["total_tokens"] == 43
    assert project["token_usage"]["calls_count"] == 2
    detail_response = client.get(
        f"/api/v1/projects/{project['id']}", headers=headers
    )
    list_response = client.get("/api/v1/projects", headers=headers)
    assert detail_response.get_json()["project"]["token_usage"]["total_tokens"] == 43
    assert list_response.get_json()["projects"][0]["token_usage"]["total_tokens"] == 43
    db = app.extensions["aetheris_db"]
    assert db.token_usage_logs.count_documents({"project_id": db.projects.find_one()["_id"]}) == 2


def test_checkin_persists_mentor_response_and_replans_when_requested(
    authenticated_project_client, monkeypatch
):
    client, headers, app = authenticated_project_client
    project = create_project(client, headers, monkeypatch)
    client.patch(
        f"/api/v1/projects/{project['id']}/milestones/1",
        headers=headers,
        json={"status": "completed", "deliverables": ["Verified completed work"]},
    )
    completed_week = (
        app.extensions["aetheris_db"].projects.find_one()["timeline"]["weeks"][0]
    )
    app.extensions["aetheris_db"].projects.update_one(
        {"_id": app.extensions["aetheris_db"].projects.find_one()["_id"]},
        {"$set": {"plan_revisions": [{"summary": "Earlier revision"}]}},
    )
    monkeypatch.setattr(
        project_agents,
        "respond_to_checkin",
        lambda _context: AgentResult(
            {
                "mentor_reply": "Resolve the data access blocker first.",
                "progress_assessment": "At Risk",
                "action_items": ["Confirm data availability"],
                "requires_plan_adjustment": True,
            },
            [
                {
                    "agent_name": "mentor_checkin",
                    "prompt_tokens": 12,
                    "output_tokens": 7,
                    "total_tokens": 19,
                    "last_model": "gemini-checkin",
                }
            ],
        ),
    )
    monkeypatch.setattr(
        project_agents,
        "plan_milestones",
        lambda context: AgentResult(
            plan_for(
                {
                    **context,
                    "target_duration_weeks": context["target_duration_weeks"],
                }
            )["timeline"],
            [
                {
                    "agent_name": "milestone_planner",
                    "prompt_tokens": 20,
                    "output_tokens": 10,
                    "total_tokens": 30,
                    "last_model": "gemini-planner",
                }
            ],
        ),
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
    assert payload["project"]["plan_revisions"][-1]["trigger"] == "weekly_checkin"
    assert payload["project"]["token_usage"]["total_tokens"] == 49
    assert payload["project"]["token_usage"]["calls_count"] == 2
    assert payload["project"]["timeline"]["weeks"][0] == completed_week
    db = app.extensions["aetheris_db"]
    saved_checkin = db.project_checkins.find_one()
    assert saved_checkin["project_id"] == db.projects.find_one()["_id"]
    assert db.project_checkins.count_documents({}) == 1
    assert db.token_usage_logs.count_documents({"project_id": saved_checkin["project_id"]}) == 2


def test_adjusted_milestone_replans_remaining_weeks_and_preserves_completed_work(
    authenticated_project_client, monkeypatch
):
    client, headers, app = authenticated_project_client
    project = create_project(client, headers, monkeypatch)
    client.patch(
        f"/api/v1/projects/{project['id']}/milestones/1",
        headers=headers,
        json={"status": "completed", "deliverables": ["Signed-off prototype"]},
    )
    completed_week = (
        app.extensions["aetheris_db"].projects.find_one()["timeline"]["weeks"][0]
    )
    planner_contexts = []

    def replan(context):
        planner_contexts.append(context)
        return AgentResult(
            plan_for(context)["timeline"],
            [
                {
                    "agent_name": "milestone_planner",
                    "prompt_tokens": 18,
                    "output_tokens": 6,
                    "total_tokens": 24,
                    "last_model": "gemini-planner",
                }
            ],
        )

    monkeypatch.setattr(project_agents, "plan_milestones", replan)
    response = client.patch(
        f"/api/v1/projects/{project['id']}/milestones/2",
        headers=headers,
        json={"status": "adjusted"},
    )

    assert response.status_code == 200
    updated = response.get_json()["project"]
    assert planner_contexts[0]["adjusted_week"] == 2
    assert updated["timeline"]["weeks"][0] == completed_week
    assert updated["plan_revisions"][-1]["trigger"] == "milestone_adjustment"
    assert updated["token_usage"]["total_tokens"] == 24
    saved = app.extensions["aetheris_db"].projects.find_one()
    assert saved["timeline"]["weeks"][0] == completed_week
    assert app.extensions["aetheris_db"].token_usage_logs.count_documents(
        {"project_id": saved["_id"]}
    ) == 1


def test_adjusted_milestone_rejects_wrong_week_count_without_saving(
    authenticated_project_client, monkeypatch
):
    client, headers, app = authenticated_project_client
    project = create_project(client, headers, monkeypatch)
    before = app.extensions["aetheris_db"].projects.find_one()
    monkeypatch.setattr(
        project_agents,
        "plan_milestones",
        lambda _context: {"weeks": [{"week_number": 1}]},
    )

    response = client.patch(
        f"/api/v1/projects/{project['id']}/milestones/2",
        headers=headers,
        json={"status": "adjusted"},
    )

    assert response.status_code == 502
    after = app.extensions["aetheris_db"].projects.find_one()
    assert after["timeline"] == before["timeline"]
    assert after.get("plan_revisions", []) == before.get("plan_revisions", [])


def test_generated_documents_and_dashboard_summary_use_saved_project_data(
    authenticated_project_client, monkeypatch
):
    client, headers, _ = authenticated_project_client
    project = create_project(client, headers, monkeypatch)
    monkeypatch.setattr(
        project_agents,
        "generate_document",
        lambda _context: AgentResult(
            {
                "title": "Project synopsis",
                "summary": "A saved synopsis.",
                "full_markdown": "# Project synopsis",
            },
            [
                {
                    "agent_name": "documentation",
                    "prompt_tokens": 14,
                    "output_tokens": 7,
                    "total_tokens": 21,
                    "last_model": "gemini-docs",
                }
            ],
        ),
    )

    document_response = client.post(
        f"/api/v1/projects/{project['id']}/documents",
        headers=headers,
        json={"doc_type": "synopsis"},
    )
    summary_response = client.get("/api/v1/dashboard/summary", headers=headers)

    assert document_response.status_code == 201
    assert document_response.get_json()["document"]["full_markdown"] == "# Project synopsis"
    assert document_response.get_json()["token_usage"]["total_tokens"] == 21
    summary = summary_response.get_json()
    assert summary["metrics"]["total_projects"] == 1
    assert summary["metrics"]["average_feasibility"] == 82
    assert summary["metrics"]["total_tokens_used"] == 21
    assert summary["projects"][0]["token_usage"]["total_tokens"] == 21
    usage_response = client.get(
        f"/api/v1/projects/{project['id']}/token-usage", headers=headers
    )
    assert usage_response.status_code == 200
    assert usage_response.get_json()["per_agent"] == [
        {
            "agent_name": "documentation",
            "prompt_tokens": 14,
            "output_tokens": 7,
            "total_tokens": 21,
            "calls_count": 1,
        }
    ]
    assert summary["documents"][0]["doc_type"] == "synopsis"
    assert {event["action"] for event in summary["recent_activity"]} >= {
        "project_created",
        "document_generated",
    }


def test_dashboard_summary_includes_health_risks_domain_and_latest_checkin(
    authenticated_project_client, monkeypatch
):
    client, headers, app = authenticated_project_client
    create_project(client, headers, monkeypatch)
    db = app.extensions["aetheris_db"]
    db.projects.update_one(
        {"_id": db.projects.find_one()["_id"]},
        {
            "$set": {
                "progress_assessment": "Delayed",
                "risk_assessment.risks": [
                    {
                        "title": "Dataset access",
                        "category": "Data",
                        "severity": "high",
                        "probability": 0.8,
                        "early_warning_sign": "No access approval",
                        "mitigation_steps": ["Request approval"],
                        "fallback_plan": "Use an open dataset",
                    }
                ],
            }
        },
    )
    db.project_checkins.insert_one(
        {
            "project_id": db.projects.find_one()["_id"],
            "student_message": "Dataset access is delayed.",
            "mentor_response": {"mentor_reply": "Use the approved fallback dataset."},
            "created_at": datetime.now(timezone.utc),
        }
    )

    response = client.get("/api/v1/dashboard/summary", headers=headers)

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["metrics"]["delayed_projects"] == 1
    assert payload["metrics"]["high_risk_projects"] == 1
    assert payload["projects"][0]["progress"] == 0
    assert payload["projects"][0]["latest_checkin"]["mentor_response"]["mentor_reply"]
    assert payload["high_risks"][0]["title"] == "Dataset access"
    assert payload["domains"] == [{"name": "Sustainability", "count": 1}]


def test_faculty_student_oversight_exposes_profile_tokens_and_respects_resume_privacy(
    authenticated_project_client, monkeypatch
):
    client, student_headers, app = authenticated_project_client
    student_update = client.patch(
        "/api/v1/auth/profile",
        headers=student_headers,
        json={
            "semester": "6",
            "address": "42 Campus Lane",
            "city": "Bengaluru Urban",
            "state": "Karnataka",
            "country": "India",
            "interests": ["Artificial Intelligence", "Data Science"],
            "linkedin_url": "https://linkedin.com/in/ari",
            "resume_visibility": "faculty_only",
            "resume_url": "https://example.edu/ari-resume.pdf",
        },
    )
    assert student_update.status_code == 200
    student_id = student_update.get_json()["user"]["id"]

    project = create_project(client, student_headers, monkeypatch)
    db = app.extensions["aetheris_db"]
    db.projects.update_one(
        {"_id": ObjectId(project["id"])},
        {
            "$set": {
                "token_usage": {
                    "prompt_tokens": 120,
                    "output_tokens": 80,
                    "total_tokens": 200,
                    "calls_count": 3,
                    "last_model": "gemini-3.5-flash-lite",
                    "last_updated_at": datetime.now(timezone.utc),
                }
            }
        },
    )

    # Students cannot access faculty oversight endpoint or students aggregate list
    assert client.get(f"/api/v1/faculty/students/{student_id}", headers=student_headers).status_code == 403
    assert "students" not in client.get("/api/v1/dashboard/summary", headers=student_headers).get_json()

    # Register admin and provision faculty
    admin_reg = client.post(
        "/api/v1/auth/register",
        json={
            "role": "administrator",
            "college_name": "North College",
            "college_code": "test-code",
            "college_address": "1 Campus Way",
            "manager_name": "Morgan Admin",
            "manager_email": "admin@example.edu",
            "password": "admin-password-123",
        },
    )
    admin_headers = {"Authorization": f"Bearer {admin_reg.get_json()['access_token']}"}
    assert client.post(
        "/api/v1/admin/faculty",
        headers=admin_headers,
        json={
            "full_name": "Riley Faculty",
            "email": "riley@example.edu",
            "faculty_id": "FAC-22",
            "password": "faculty-password-123",
        },
    ).status_code == 201
    faculty_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "FAC-22", "password": "faculty-password-123", "role": "faculty"},
    )
    faculty_headers = {"Authorization": f"Bearer {faculty_login.get_json()['access_token']}"}

    projects_payload = client.get("/api/v1/projects", headers=faculty_headers).get_json()
    joined = projects_payload["projects"][0]["student"]
    assert joined["usn"] == "CS-1024"
    assert joined["semester"] == "6"
    assert joined["resume_url"] == "https://example.edu/ari-resume.pdf"
    assert projects_payload["projects"][0]["token_usage"]["total_tokens"] == 200

    summary_payload = client.get("/api/v1/dashboard/summary", headers=faculty_headers).get_json()
    assert summary_payload["students"][0]["id"] == student_id
    assert summary_payload["students"][0]["total_tokens_used"] == 200
    assert summary_payload["students"][0]["project_count"] == 1

    detail_response = client.get(f"/api/v1/faculty/students/{student_id}", headers=faculty_headers)
    assert detail_response.status_code == 200
    detail = detail_response.get_json()
    assert detail["student"]["city"] == "Bengaluru Urban"
    assert detail["student"]["interests"] == ["Artificial Intelligence", "Data Science"]
    assert detail["student"]["resume_url"] == "https://example.edu/ari-resume.pdf"
    assert detail["token_totals"]["prompt_tokens"] == 120
    assert detail["token_totals"]["output_tokens"] == 80
    assert detail["token_totals"]["total_tokens"] == 200

    # When student sets resume visibility to private, faculty no longer receives resume_url
    assert client.patch(
        "/api/v1/auth/profile",
        headers=student_headers,
        json={"resume_visibility": "private"},
    ).status_code == 200

    private_detail = client.get(
        f"/api/v1/faculty/students/{student_id}", headers=faculty_headers
    ).get_json()
    assert private_detail["student"]["resume_visibility"] == "private"
    assert private_detail["student"]["resume_url"] is None
    assert private_detail["student"]["has_resume"] is True