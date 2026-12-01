"""Integration tests for MongoDB Authentication, Account Management, RBAC, and Milestone Agent."""

from datetime import datetime, timedelta, timezone
import os
import sys

from bson import ObjectId
import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from db.mongo import ensure_indexes, set_db_override  # noqa: E402
from services.auth_service import require_auth  # noqa: E402


@pytest.fixture()
def mongo_auth_db():
    client = mongomock.MongoClient()
    db = client["aetheris_auth_test"]
    ensure_indexes(db)
    set_db_override(db)
    yield db
    set_db_override(None)
    client.close()


@pytest.fixture()
def client(mongo_auth_db):
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as test_client:
        yield test_client


def _register_payload(
    name="Jane Doe",
    email="jane.doe@gmail.com",
    role="student",
    password="Password123",
    confirm_password="Password123",
):
    return {
        "name": name,
        "email": email,
        "role": role,
        "password": password,
        "confirm_password": confirm_password,
    }


def test_registration_validation_and_duplicate_email(client, mongo_auth_db):
    # Mismatched passwords
    res = client.post(
        "/api/v1/auth/register",
        json=_register_payload(confirm_password="Different123"),
    )
    assert res.status_code == 400

    # Disallowed self-registration role
    res = client.post(
        "/api/v1/auth/register",
        json=_register_payload(role="admin"),
    )
    assert res.status_code == 400

    # Weak password (no digit)
    res = client.post(
        "/api/v1/auth/register",
        json=_register_payload(password="OnlyLetters", confirm_password="OnlyLetters"),
    )
    assert res.status_code == 400

    # Valid registration with personal Gmail address and no email verification gate
    ok = client.post("/api/v1/auth/register", json=_register_payload())
    assert ok.status_code == 201
    data = ok.get_json()
    assert data["requires_verification"] is False
    assert data["user"]["role"] == "student"
    assert data["user"]["email"] == "jane.doe@gmail.com"
    assert data["user"]["is_verified"] is True
    assert "dev_verification_code" not in data

    # Stored password must be bcrypt hashed, and removed fields must not exist
    stored = mongo_auth_db["users"].find_one({"email": "jane.doe@gmail.com"})
    assert stored is not None
    assert stored["password_hash"].startswith("$2")
    assert stored["password_hash"] != "Password123"
    assert "institutional_id" not in stored
    assert "institution" not in stored

    # Duplicate email rejected
    dup = client.post("/api/v1/auth/register", json=_register_payload())
    assert dup.status_code == 409


def test_direct_login_remember_me_and_logout(client):
    reg = client.post(
        "/api/v1/auth/register",
        json=_register_payload(
            name="Dr. Mentor User",
            email="mentor@gmail.com",
            role="mentor",
        ),
    )
    assert reg.status_code == 201

    # Wrong password rejected
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "mentor@gmail.com", "password": "WrongPassword1"},
    )
    assert bad_login.status_code == 401

    # Direct login succeeds immediately without OTP/verification
    login_res = client.post(
        "/api/v1/auth/login",
        json={
            "email": "mentor@gmail.com",
            "password": "Password123",
            "remember_me": True,
        },
    )
    assert login_res.status_code == 200
    login_data = login_res.get_json()
    assert login_data["remember_me"] is True
    assert login_data["user"]["role"] == "mentor"

    # /me hydrates authenticated session
    me_res = client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    assert me_res.get_json()["user"]["email"] == "mentor@gmail.com"

    # Logout clears session
    out_res = client.post("/api/v1/auth/logout")
    assert out_res.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401


def test_forgot_and_reset_password_flow(client):
    reg = client.post("/api/v1/auth/register", json=_register_payload())
    assert reg.status_code == 201

    forgot = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "jane.doe@gmail.com"},
    )
    assert forgot.status_code == 200
    reset_token = forgot.get_json()["dev_reset_token"]

    reset_res = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "password": "NewPassword456",
            "confirm_password": "NewPassword456",
        },
    )
    assert reset_res.status_code == 200

    # Old password fails, new password succeeds
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "jane.doe@gmail.com", "password": "Password123"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "jane.doe@gmail.com", "password": "NewPassword456"},
        ).status_code
        == 200
    )


def test_rbac_and_milestone_agent_end_to_end_session_integration(client, mongo_auth_db):
    # Register a student and a mentor in shared MongoDB `users`
    s_reg = client.post(
        "/api/v1/auth/register",
        json=_register_payload(
            name="Student Lead",
            email="student.lead@gmail.com",
            role="student",
        ),
    )
    s_id = s_reg.get_json()["user"]["id"]

    m_reg = client.post(
        "/api/v1/auth/register",
        json=_register_payload(
            name="Faculty Mentor",
            email="faculty.mentor@gmail.com",
            role="mentor",
        ),
    )
    m_id = m_reg.get_json()["user"]["id"]

    # Link both real MongoDB users to a shared project
    today = datetime.now(timezone.utc).date()
    project_oid = ObjectId()
    mongo_auth_db["projects"].insert_one(
        {
            "_id": project_oid,
            "code": "CAP-AUTH-01",
            "title": "Unified Auth Capstone",
            "owner_id": ObjectId(s_id),
            "mentor_id": ObjectId(m_id),
            "member_ids": [ObjectId(s_id)],
            "start_date": today.isoformat(),
            "deadline": (today + timedelta(days=21)).isoformat(),
            "created_at": datetime.now(timezone.utc),
        }
    )

    # Protected Milestone API blocks unauthenticated users
    assert client.get("/api/v1/milestone-agent/projects").status_code == 401

    # Login once via main auth API -> directly access all Milestone Agent features without re-login
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "student.lead@gmail.com", "password": "Password123"},
    )
    assert login_res.status_code == 200

    projects_res = client.get("/api/v1/milestone-agent/projects")
    assert projects_res.status_code == 200
    assert projects_res.get_json()["user"]["id"] == s_id
    assert len(projects_res.get_json()["projects"]) == 1

    # Verify RBAC decorator rejects student for admin-only function
    @require_auth("admin")
    def _admin_only_handler():
        return {"ok": True}, 200

    with flask_app.test_request_context("/"):
        from flask import session as flask_session

        flask_session["user_id"] = s_id
        resp, status = _admin_only_handler()
        assert status == 403

    # Create milestone, generate weekly plan, create task, generate report & PDF
    pid = str(project_oid)
    m_create = client.post(
        f"/api/v1/milestone-agent/projects/{pid}/milestones",
        json={
            "title": "Phase 1: Auth Integration",
            "start_date": today.isoformat(),
            "deadline": (today + timedelta(days=7)).isoformat(),
            "priority": "High",
            "status": "In Progress",
        },
    )
    assert m_create.status_code == 201

    plan_res = client.post(
        f"/api/v1/milestone-agent/projects/{pid}/weekly-plan/generate",
        json={},
    )
    assert plan_res.status_code == 201

    task_res = client.post(
        f"/api/v1/milestone-agent/projects/{pid}/tasks",
        json={
            "title": "Verify Session Cookie Across Modules",
            "assigned_to": s_id,
            "week_number": 1,
            "start_date": today.isoformat(),
            "due_date": (today + timedelta(days=4)).isoformat(),
            "status": "Completed",
        },
    )
    assert task_res.status_code == 201
    assert task_res.get_json()["progress"]["overall_completion_pct"] == 100.0

    rep_res = client.post(
        f"/api/v1/milestone-agent/projects/{pid}/reports/generate",
        json={"week_number": 1},
    )
    assert rep_res.status_code == 201
    rep_id = rep_res.get_json()["report"]["id"]
    pdf_res = client.get(
        f"/api/v1/milestone-agent/projects/{pid}/reports/{rep_id}/pdf"
    )
    assert pdf_res.status_code == 200
    assert pdf_res.data.startswith(b"%PDF-")
