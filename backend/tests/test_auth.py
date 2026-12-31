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
    assert response.get_json()["code"] == "ACCOUNT_NOT_FOUND"


def test_login_distinguishes_missing_account_and_invalid_password(client):
    client.post("/api/v1/auth/register", json=student_account())

    missing_response = client.post(
        "/api/v1/auth/login",
        json={
            "identifier": "missing@college.edu",
            "password": "test-password-123",
            "role": "student",
        },
    )
    assert missing_response.status_code == 401
    assert missing_response.get_json() == {
        "message": "No account found with those details.",
        "code": "ACCOUNT_NOT_FOUND",
    }

    wrong_password_response = client.post(
        "/api/v1/auth/login",
        json={
            "identifier": "ari@college.edu",
            "password": "wrong-password-123",
            "role": "student",
        },
    )
    assert wrong_password_response.status_code == 401
    assert wrong_password_response.get_json() == {
        "message": "Invalid email or password.",
        "code": "INVALID_CREDENTIALS",
    }


def test_logout_revokes_access_token(client):
    login_response = client.post("/api/v1/auth/register", json=student_account())
    token = login_response.get_json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_student_can_update_profile_and_public_identity_fields(client):
    registration = client.post("/api/v1/auth/register", json=student_account())
    token = registration.get_json()["access_token"]

    response = client.patch(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "full_name": "Ari Updated",
            "bio": "Building research tools.",
            "github_url": "https://github.com/ari",
            "avatar_accent": "emerald",
            "skills": ["Python", "Data modeling"],
        },
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["message"] == "Profile updated."
    assert payload["user"]["name"] == payload["user"]["full_name"] == "Ari Updated"
    assert payload["user"]["role_number"] == "CS-1024"
    assert isinstance(payload["user"]["created_at"], str)
    assert payload["user"]["profile"]["bio"] == "Building research tools."
    assert payload["user"]["profile"]["github_url"] == "https://github.com/ari"
    assert payload["user"]["profile"]["avatar_accent"] == "emerald"
    assert payload["user"]["profile"]["skills"] == ["Python", "Data modeling"]

    stored_user = client.application.extensions["aetheris_db"].users.find_one(
        {"email": "ari@college.edu"}
    )
    assert stored_user["name"] == "Ari Updated"
    assert stored_user["email"] == "ari@college.edu"
    assert stored_user["role"] == "student"


def test_faculty_and_administrator_can_update_role_specific_fields(client):
    admin_registration = client.post(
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
    admin_token = admin_registration.get_json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    admin_update = client.patch(
        "/api/v1/auth/profile",
        headers=admin_headers,
        json={"designation": "Registrar", "college_address": "2 Campus Way"},
    )
    assert admin_update.status_code == 200
    assert admin_update.get_json()["user"]["admin_id"]
    assert admin_update.get_json()["user"]["profile"]["designation"] == "Registrar"

    provisioned = client.post(
        "/api/v1/admin/faculty",
        headers=admin_headers,
        json={
            "full_name": "Riley Faculty",
            "email": "riley@college.edu",
            "faculty_id": "FAC-17",
            "password": "faculty-password-123",
        },
    )
    assert provisioned.status_code == 201
    faculty_login = client.post(
        "/api/v1/auth/login",
        json={
            "identifier": "riley@college.edu",
            "password": "faculty-password-123",
            "role": "faculty",
        },
    )
    faculty_token = faculty_login.get_json()["access_token"]

    faculty_update = client.patch(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {faculty_token}"},
        json={"designation": "Associate Professor", "research_areas": ["AI", "HCI"]},
    )
    assert faculty_update.status_code == 200
    assert faculty_update.get_json()["user"]["faculty_id"] == "FAC-17"
    assert faculty_update.get_json()["user"]["profile"]["research_areas"] == ["AI", "HCI"]


@pytest.mark.parametrize(
    "payload",
    [
        {"role": "administrator"},
        {"email": "changed@college.edu"},
        {"password_hash": "replacement"},
        {"_id": "another-user"},
        {"designation": "Professor"},
    ],
)
def test_profile_update_rejects_immutable_and_role_inapplicable_fields(client, payload):
    registration = client.post("/api/v1/auth/register", json=student_account())
    token = registration.get_json()["access_token"]

    response = client.patch(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )

    assert response.status_code == 400
    stored_user = client.application.extensions["aetheris_db"].users.find_one(
        {"email": "ari@college.edu"}
    )
    assert stored_user["role"] == "student"
    assert stored_user["email"] == "ari@college.edu"


@pytest.mark.parametrize(
    "payload",
    [
        {"full_name": "A"},
        {"phone": 123},
        {"avatar_accent": "blue"},
        {"skills": [""]},
        {"skills": ["x" * 101]},
        {"skills": ["Python"] * 51},
    ],
)
def test_profile_update_rejects_invalid_values(client, payload):
    registration = client.post("/api/v1/auth/register", json=student_account())
    token = registration.get_json()["access_token"]

    response = client.patch(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )

    assert response.status_code == 400


def test_student_registration_and_profile_update_support_extended_schema(client):
    response = client.post(
        "/api/v1/auth/register",
        json=student_account(
            role_number="CS2024001",
            semester="6",
            program="Bachelor of Engineering (B.E/B.Tech)",
            department="Artificial Intelligence and Machine Learning",
            address="123 Tech Park Road",
            country="India",
            state="Karnataka",
            city="Bengaluru Urban",
            skills=["Google Cloud", "Machine learning", "MongoDB"],
            interests=["Artificial Intelligence", "Data Science"],
            linkedin_url="https://linkedin.com/in/ari-student",
            resume_visibility="faculty_only",
            resume_url="https://example.edu/resumes/ari.pdf",
        ),
    )

    assert response.status_code == 201
    data = response.get_json()
    assert data["user"]["usn"] == "CS2024001"
    assert data["user"]["role_number"] == "CS2024001"
    profile = data["user"]["profile"]
    assert profile["semester"] == "6"
    assert profile["address"] == "123 Tech Park Road"
    assert profile["country"] == "India"
    assert profile["state"] == "Karnataka"
    assert profile["city"] == "Bengaluru Urban"
    assert profile["interests"] == ["Artificial Intelligence", "Data Science"]
    assert profile["linkedin_url"] == "https://linkedin.com/in/ari-student"
    assert profile["resume_visibility"] == "faculty_only"
    assert profile["resume_url"] == "https://example.edu/resumes/ari.pdf"

    headers = {"Authorization": f"Bearer {data['access_token']}"}
    updated = client.patch(
        "/api/v1/auth/profile",
        headers=headers,
        json={
            "semester": "7",
            "city": "Mysuru",
            "interests": ["NLP", "MLOps"],
            "resume_visibility": "private",
            "resume_url": "https://example.edu/resumes/ari-v2.pdf",
        },
    )
    assert updated.status_code == 200
    updated_profile = updated.get_json()["user"]["profile"]
    assert updated_profile["semester"] == "7"
    assert updated_profile["city"] == "Mysuru"
    assert updated_profile["interests"] == ["NLP", "MLOps"]
    assert updated_profile["resume_visibility"] == "private"
    assert updated_profile["resume_url"] == "https://example.edu/resumes/ari-v2.pdf"

    for bad_payload in (
        {"usn": "NEW-USN"},
        {"college_name": "Other College"},
        {"resume_visibility": "everyone"},
        {"resume_url": "javascript:alert(1)"},
        {"linkedin_url": "ftp://example.com"},
        {"interests": ["x"] * 26},
    ):
        bad_response = client.patch(
            "/api/v1/auth/profile",
            headers=headers,
            json=bad_payload,
        )
        assert bad_response.status_code == 400
