"""
Offline Backend Tests for Groq Whisper Speech-to-Text Integration.

Verifies:
- Successful transcription with configurable Whisper model (default: whisper-large-v3-turbo).
- Zero raw audio persistence in MongoDB or GridFS.
- Zero LLM chat-completion token accounting for Whisper transcription.
- Missing GROQ_API_KEY handling (503, no secret leak).
- Unsupported audio format / MIME type rejection (415).
- Empty recording rejection (400).
- Oversized audio rejection (413).
- Groq timeout handling (504).
- Groq rate-limit handling (429).
- Unauthenticated (401) and non-student role (403) session enforcement.
- API key redaction on upstream errors.
"""

import io
import os
import sys
from types import SimpleNamespace

import mongomock
import pytest
import requests

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import set_db_override  # noqa: E402
from services.mongodb_service import init_mongo_indexes, set_custom_mongo_db  # noqa: E402


@pytest.fixture()
def whisper_db(monkeypatch):
    client = mongomock.MongoClient()
    db = client["test_groq_whisper"]
    set_custom_mongo_db(db)
    set_db_override(db)
    assert init_mongo_indexes(db) is True
    flask_app.config["TESTING"] = True
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret_whisper_test_key_12345")
    monkeypatch.setattr("services.groq_service.Config.GROQ_API_KEY", "gsk_secret_whisper_test_key_12345")
    monkeypatch.delenv("GROQ_WHISPER_MODEL", raising=False)
    monkeypatch.setattr("services.groq_service.Config.GROQ_WHISPER_MODEL", "whisper-large-v3-turbo")
    monkeypatch.setattr("services.groq_service.Config.GROQ_WHISPER_MAX_AUDIO_BYTES", 10 * 1024 * 1024)
    yield db
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


def _register_onboarded_student(client, db, email="whisper.student@uni.edu"):
    reg = client.post(
        "/api/v1/auth/register",
        json={"name": "Whisper Student", "email": email, "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    uid = reg.get_json()["user"]["id"]
    db[Config.MONGODB_COLLECTION_USERS].update_one(
        {"id": uid},
        {"$set": {"onboarding_completed": True, "onboarding_status": "completed"}},
    )
    return uid


def _register_faculty(client, monkeypatch, email="whisper.faculty@uni.edu"):
    monkeypatch.setattr(Config, "FACULTY_REGISTRATION_CODE", "FAC-TEST-INVITE-99")
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Whisper Faculty",
            "email": email,
            "password": "StrongPassword123!",
            "role": "faculty",
            "invitation_code": "FAC-TEST-INVITE-99",
        },
    )
    assert reg.status_code == 201
    return reg.get_json()["user"]["id"]


def _audio_data(content=b"fake-webm-audio-bytes-for-unit-test", filename="recording.webm", content_type="audio/webm", language="en-IN"):
    data = {
        "audio": (io.BytesIO(content), filename, content_type),
    }
    if language:
        data["language"] = language
    return data


def test_transcribe_success_default_model_no_tokens_no_storage(whisper_db, monkeypatch):
    captured = {}

    def _fake_post(url, headers=None, files=None, data=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["data"] = data
        captured["timeout"] = timeout
        captured["file_tuple"] = files["file"]
        return SimpleNamespace(
            status_code=200,
            json=lambda: {
                "text": "Update my API documentation milestone status.",
                "language": "english",
                "duration": 2.75,
            },
        )

    monkeypatch.setattr(requests, "post", _fake_post)

    client = flask_app.test_client()
    _register_onboarded_student(client, whisper_db)

    res = client.post(
        "/api/v1/mentor/transcribe",
        data=_audio_data(),
        content_type="multipart/form-data",
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["success"] is True
    assert body["data"]["text"] == "Update my API documentation milestone status."
    assert body["data"]["transcription"] == "Update my API documentation milestone status."
    assert body["data"]["model"] == "whisper-large-v3-turbo"
    assert body["data"]["provider"] == "groq_whisper"
    assert body["data"]["duration_seconds"] == 2.75
    assert body["data"]["counted_as_llm_tokens"] is False
    assert body["data"]["audio_persisted"] is False

    # Verify Groq endpoint & normalized ISO-639-1 language
    assert captured["url"] == "https://api.groq.com/openai/v1/audio/transcriptions"
    assert captured["data"]["model"] == "whisper-large-v3-turbo"
    assert captured["data"]["language"] == "en"
    assert captured["data"]["response_format"] == "verbose_json"
    assert "gsk_secret_whisper_test_key_12345" in captured["headers"]["Authorization"]

    # Must NEVER leak API key in response
    assert "gsk_secret_whisper_test_key_12345" not in res.get_data(as_text=True)

    # Must NOT count as LLM chat-completion tokens
    assert whisper_db[Config.MONGODB_COLLECTION_AI_TOKEN_USAGE].count_documents({}) == 0
    # Must NOT persist raw audio in documents collection
    assert whisper_db[Config.MONGODB_COLLECTION_DOCUMENTS].count_documents({}) == 0


def test_transcribe_uses_configurable_whisper_model(whisper_db, monkeypatch):
    seen_models = []

    def _fake_post(_url, headers=None, files=None, data=None, timeout=None):
        seen_models.append(data["model"])
        return SimpleNamespace(status_code=200, json=lambda: {"text": "Hello mentor."})

    monkeypatch.setenv("GROQ_WHISPER_MODEL", "whisper-large-v3")
    monkeypatch.setattr(requests, "post", _fake_post)

    client = flask_app.test_client()
    _register_onboarded_student(client, whisper_db, email="custom.model@uni.edu")

    res = client.post(
        "/api/v1/mentor/transcribe",
        data=_audio_data(filename="clip.ogg", content_type="audio/ogg;codecs=opus"),
        content_type="multipart/form-data",
    )
    assert res.status_code == 200
    assert seen_models == ["whisper-large-v3"]
    assert res.get_json()["data"]["model"] == "whisper-large-v3"


def test_transcribe_missing_api_key_returns_503(whisper_db, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setattr("services.groq_service.Config.GROQ_API_KEY", "")

    client = flask_app.test_client()
    _register_onboarded_student(client, whisper_db, email="nokey@uni.edu")

    res = client.post(
        "/api/v1/mentor/transcribe",
        data=_audio_data(),
        content_type="multipart/form-data",
    )
    assert res.status_code == 503
    assert res.get_json()["success"] is False


def test_transcribe_rejects_unsupported_audio_format(whisper_db):
    client = flask_app.test_client()
    _register_onboarded_student(client, whisper_db, email="badfmt@uni.edu")

    res = client.post(
        "/api/v1/mentor/transcribe",
        data=_audio_data(content=b"not-audio", filename="notes.exe", content_type="application/x-msdownload"),
        content_type="multipart/form-data",
    )
    assert res.status_code == 415
    assert res.get_json()["code"] == "INVALID_AUDIO"


def test_transcribe_rejects_empty_recording(whisper_db):
    client = flask_app.test_client()
    _register_onboarded_student(client, whisper_db, email="empty@uni.edu")

    res = client.post(
        "/api/v1/mentor/transcribe",
        data=_audio_data(content=b"", filename="empty.webm", content_type="audio/webm"),
        content_type="multipart/form-data",
    )
    assert res.status_code == 400
    assert res.get_json()["success"] is False


def test_transcribe_rejects_oversized_audio(whisper_db, monkeypatch):
    monkeypatch.setenv("GROQ_WHISPER_MAX_AUDIO_BYTES", "2048")

    client = flask_app.test_client()
    _register_onboarded_student(client, whisper_db, email="big@uni.edu")

    res = client.post(
        "/api/v1/mentor/transcribe",
        data=_audio_data(content=b"a" * 4096, filename="large.webm", content_type="audio/webm"),
        content_type="multipart/form-data",
    )
    assert res.status_code == 413
    assert res.get_json()["code"] == "PAYLOAD_TOO_LARGE"


def test_transcribe_handles_groq_timeout(whisper_db, monkeypatch):
    def _fake_timeout(*_args, **_kwargs):
        raise requests.Timeout("upstream timed out")

    monkeypatch.setattr(requests, "post", _fake_timeout)

    client = flask_app.test_client()
    _register_onboarded_student(client, whisper_db, email="timeout@uni.edu")

    res = client.post(
        "/api/v1/mentor/transcribe",
        data=_audio_data(),
        content_type="multipart/form-data",
    )
    assert res.status_code == 504
    assert res.get_json()["success"] is False
    assert "timed out" in res.get_json()["error"].lower()


def test_transcribe_handles_groq_rate_limit(whisper_db, monkeypatch):
    def _fake_429(*_args, **_kwargs):
        return SimpleNamespace(
            status_code=429,
            json=lambda: {"error": {"message": "Rate limit reached with key gsk_secret_whisper_test_key_12345"}},
        )

    monkeypatch.setattr(requests, "post", _fake_429)

    client = flask_app.test_client()
    _register_onboarded_student(client, whisper_db, email="rate@uni.edu")

    res = client.post(
        "/api/v1/mentor/transcribe",
        data=_audio_data(),
        content_type="multipart/form-data",
    )
    assert res.status_code == 429
    raw = res.get_data(as_text=True)
    assert "gsk_secret_whisper_test_key_12345" not in raw
    assert "rate limit" in res.get_json()["error"].lower()


def test_transcribe_requires_authenticated_student_session(whisper_db, monkeypatch):
    unauth_client = flask_app.test_client()
    res_unauth = unauth_client.post(
        "/api/v1/mentor/transcribe",
        data=_audio_data(),
        content_type="multipart/form-data",
    )
    assert res_unauth.status_code == 401

    fac_client = flask_app.test_client()
    _register_faculty(fac_client, monkeypatch)
    res_fac = fac_client.post(
        "/api/v1/mentor/transcribe",
        data=_audio_data(),
        content_type="multipart/form-data",
    )
    assert res_fac.status_code == 403
