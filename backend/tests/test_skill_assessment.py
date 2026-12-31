import mongomock
import pytest

from app import create_app
from routes import skill_assessment


@pytest.fixture
def authenticated_client():
    mongo_client = mongomock.MongoClient()
    app = create_app(
        {
            "TESTING": True,
            "JWT_SECRET": "test-secret-value-that-is-at-least-32-characters-long",
            "ADMIN_REGISTRATION_CODE": "test-code",
        },
        mongo_client=mongo_client,
    )
    client = app.test_client()
    registration = client.post(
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
    assert registration.status_code == 201
    headers = {
        "Authorization": f"Bearer {registration.get_json()['access_token']}"
    }
    yield client, headers, app
    mongo_client.close()


def question(index):
    return {
        "q": f"Question {index}",
        "o": ["A", "B", "C", "D"],
        "a": index % 4,
        "d": "Beginner",
        "explanation": f"Answer rationale {index}",
    }


def test_skill_assessment_generation_and_submission_are_persisted(
    authenticated_client, monkeypatch
):
    client, headers, app = authenticated_client
    monkeypatch.setattr(
        skill_assessment,
        "generate_questions",
        lambda _skill, count: [question(index) for index in range(count)],
    )

    generated = client.post(
        "/api/v1/skill-assessment/generate",
        headers=headers,
        json={"skills": ["Python"]},
    )

    assert generated.status_code == 200
    payload = generated.get_json()
    assert payload["total_questions"] == 10
    assert [item["id"] for item in payload["questions"]] == list(range(1, 11))
    assert "a" not in payload["questions"][0]
    answers = {str(index + 1): question(index)["a"] for index in range(10)}
    submitted = client.post(
        "/api/v1/skill-assessment/submit",
        headers=headers,
        json={"assessment_id": payload["assessment_id"], "answers": answers},
    )

    assert submitted.status_code == 200
    assert submitted.get_json()["percentage"] == 100
    db = app.extensions["aetheris_db"]
    assert db.skill_assessments.find_one()["completed"] is True
    assert db.skill_assessment_results.find_one()["score"] == 10


def test_skill_assessment_rejects_invalid_skills(authenticated_client):
    client, headers, _ = authenticated_client

    response = client.post(
        "/api/v1/skill-assessment/generate",
        headers=headers,
        json={"skills": ["Python", "", "SQL", "Java", "C++", "Rust"]},
    )

    assert response.status_code == 400


def test_skill_assessment_generation_failure_is_returned_and_not_saved(
    authenticated_client, monkeypatch
):
    client, headers, app = authenticated_client

    def fail_generation(_skill, count):
        assert count == 10
        raise RuntimeError("Provider is unavailable.")

    monkeypatch.setattr(
        skill_assessment,
        "generate_questions",
        fail_generation,
    )

    response = client.post(
        "/api/v1/skill-assessment/generate",
        headers=headers,
        json={"skills": ["Python"]},
    )

    assert response.status_code == 502
    assert response.get_json()["message"] == "Provider is unavailable."
    assert app.extensions["aetheris_db"].skill_assessments.count_documents({}) == 0
