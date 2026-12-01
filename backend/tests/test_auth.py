import mongomock
import pytest

from app import create_app


@pytest.fixture
def client():
    mongo_client = mongomock.MongoClient()
    app = create_app(
        {
            "TESTING": True,
            "JWT_SECRET": "test-secret-value-that-is-at-least-32-characters-long",
            "ADMIN_REGISTRATION_CODE": "test-college-code",
            "CORS_ORIGINS": "http://localhost:3000,http://127.0.0.1:3001",
        },
        mongo_client=mongo_client,
    )
    with app.test_client() as test_client:
        yield test_client
    mongo_client.close()


def test_vite_fallback_origin_is_allowed_for_auth_requests(client):
    response = client.options(
        "/api/v1/auth/register",
        headers={
            "Origin": "http://127.0.0.1:3001",
            "Access-Control-Request-Method": "POST",
        },
    )

    assert response.headers["Access-Control-Allow-Origin"] == "http://127.0.0.1:3001"


def student_account(**overrides):
    account = {
        "role": "student",
        "full_name": "Ari Student",
        "email": "ari@college.edu",
        "role_number": "CS-1024",
        "college_name": "North College",
        "department": "Computer Science",
        "program": "BSc Computer Science",
        "academic_year": "3",
        "skills": ["Python", "SQL"],
        "password": "test-password-123",
    }
    account.update(overrides)
    return account


def test_student_registration_persists_hashed_password_and_authenticates(client):
    response = client.post("/api/v1/auth/register", json=student_account())

    assert response.status_code == 201
    payload = response.get_json()
    assert payload["user"]["role"] == "student"
    assert payload["user"]["email"] == "ari@college.edu"
    assert payload["access_token"]

    app = client.application
    stored_user = app.extensions["aetheris_db"].users.find_one({"email": "ari@college.edu"})
    assert stored_user["password_hash"] != "test-password-123"
    assert stored_user["profile"]["skills"] == ["Python", "SQL"]

    login_response = client.post(
        "/api/v1/auth/login",
        json={"identifier": "CS-1024", "password": "test-password-123", "role": "student"},
    )
    assert login_response.status_code == 200


def test_duplicate_student_role_number_is_rejected(client):
    assert client.post("/api/v1/auth/register", json=student_account()).status_code == 201

    response = client.post(
        "/api/v1/auth/register",
        json=student_account(email="another@college.edu"),
    )

    assert response.status_code == 409


def test_admin_registration_requires_server_configured_code(client):
    account = {
        "role": "administrator",
        "college_name": "North College",
        "college_code": "wrong-code",
        "college_address": "1 Campus Way",
        "manager_name": "Morgan Admin",
        "manager_email": "admin@college.edu",
        "password": "test-password-123",
    }

    response = client.post("/api/v1/auth/register", json=account)

    assert response.status_code == 403
    assert client.application.extensions["aetheris_db"].users.count_documents({}) == 0


def test_admin_registration_does_not_expose_institution_code(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "role": "administrator",
            "college_name": "North College",
            "college_code": "test-college-code",
            "college_address": "1 Campus Way",
            "manager_name": "Morgan Admin",
            "manager_email": "admin@college.edu",
            "password": "test-password-123",
        },
    )

    assert response.status_code == 201
    assert "college_code" not in response.get_json()["user"]["profile"]


def test_user_cannot_sign_in_through_a_different_portal(client):
    client.post("/api/v1/auth/register", json=student_account())

    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": "ari@college.edu", "password": "test-password-123", "role": "administrator"},
    )

    assert response.status_code == 401


def test_logout_revokes_access_token(client):
    login_response = client.post("/api/v1/auth/register", json=student_account())
    token = login_response.get_json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
