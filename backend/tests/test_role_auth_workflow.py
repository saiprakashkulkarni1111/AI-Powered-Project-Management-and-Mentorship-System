import os
import sys
from datetime import datetime, timedelta, timezone

import mongomock
import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from routes.auth import hash_password  # noqa: E402
from services.mongodb_service import set_custom_mongo_db  # noqa: E402


@pytest.fixture
def auth_mock_db():
    client = mongomock.MongoClient()
    db = client["aetheris_auth_test"]
    set_custom_mongo_db(db)
    yield db
    set_custom_mongo_db(None)


def test_student_registration_login_and_session_refresh(auth_mock_db):
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        # 1. Public student registration succeeds and binds role in MongoDB + session
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Priya Nair",
                "email": "priya@university.edu",
                "password": "Password123!",
                "role": "student",
            },
        )
        assert reg.status_code == 201
        reg_user = reg.get_json()["user"]
        assert reg_user["role"] == "student"
        db_user = auth_mock_db[Config.MONGODB_COLLECTION_USERS].find_one({"email": "priya@university.edu"})
        assert db_user is not None and db_user["role"] == "student"

        # 2. Logout clears session
        assert client.post("/api/v1/auth/logout").status_code == 200
        assert client.get("/api/v1/auth/me").get_json()["authenticated"] is False

        # 3. Login uses email + password and ignores client role spoofing
        login_res = client.post(
            "/api/v1/auth/login",
            json={
                "email": "priya@university.edu",
                "password": "Password123!",
                "role": "admin",
            },
        )
        assert login_res.status_code == 200
        assert login_res.get_json()["user"]["role"] == "student"

        # 4. Page refresh (/auth/me) restores authoritative MongoDB role even if session role was tampered
        with client.session_transaction() as sess:
            sess["role"] = "admin"
        me_res = client.get("/api/v1/auth/me")
        assert me_res.status_code == 200
        assert me_res.get_json()["authenticated"] is True
        assert me_res.get_json()["user"]["role"] == "student"

        # 5. Profile update cannot escalate role
        prof = client.put("/api/v1/auth/profile", json={"role": "admin", "interests": "NLP"})
        assert prof.status_code == 200
        assert prof.get_json()["user"]["role"] == "student"
        assert prof.get_json()["user"]["interests"] == "NLP"


def test_privileged_registration_requires_valid_invitation_and_preserves_existing_accounts(auth_mock_db, monkeypatch):
    flask_app.config["TESTING"] = True
    monkeypatch.setattr(Config, "FACULTY_REGISTRATION_CODE", "")
    monkeypatch.setattr(Config, "ADMIN_REGISTRATION_CODE", "")

    # Pre-seed an existing Admin and existing legacy Mentor ('Dr. Elena Vance')
    auth_mock_db[Config.MONGODB_COLLECTION_USERS].insert_many([
        {
            "id": "3",
            "student_id": "3",
            "name": "Dr. Elena Vance",
            "email": "elena.vance@mit.edu",
            "password_hash": hash_password("CapstonePass2026!"),
            "role": "mentor",
        },
        {
            "id": "adm_seed_1",
            "student_id": "adm_seed_1",
            "name": "Root Admin",
            "email": "admin@university.edu",
            "password_hash": hash_password("AdminPass2026!"),
            "role": "admin",
        },
    ])

    with flask_app.test_client() as anon:
        # 1. Public self-registration for faculty or admin without code -> 403
        for attempted_role in ("faculty", "mentor", "admin"):
            resp = anon.post(
                "/api/v1/auth/register",
                json={
                    "name": "Attacker",
                    "email": f"{attempted_role}_try@test.edu",
                    "password": "Password123!",
                    "role": attempted_role,
                },
            )
            assert resp.status_code == 403
            assert auth_mock_db[Config.MONGODB_COLLECTION_USERS].find_one({"email": f"{attempted_role}_try@test.edu"}) is None

        # Invalid invite code -> 403
        bad = anon.post(
            "/api/v1/auth/register",
            json={
                "name": "Fake Prof",
                "email": "fakeprof@test.edu",
                "password": "Password123!",
                "role": "faculty",
                "invitation_code": "INVALID-CODE",
            },
        )
        assert bad.status_code == 403

        # Duplicate email for existing mentor must not overwrite role -> 409
        dup = anon.post(
            "/api/v1/auth/register",
            json={
                "name": "Overwrite Attempt",
                "email": "elena.vance@mit.edu",
                "password": "Password123!",
                "role": "student",
            },
        )
        assert dup.status_code == 409
        elena = auth_mock_db[Config.MONGODB_COLLECTION_USERS].find_one({"email": "elena.vance@mit.edu"})
        assert elena["role"] == "mentor" and elena["id"] == "3"

    # 2. Admin issues email-scoped single-use faculty invite & admin invite
    with flask_app.test_client() as admin_client:
        login_adm = admin_client.post(
            "/api/v1/auth/login",
            json={"email": "admin@university.edu", "password": "AdminPass2026!"},
        )
        assert login_adm.status_code == 200
        assert login_adm.get_json()["user"]["role"] == "admin"

        fac_inv = admin_client.post(
            "/api/v1/admin/invitations",
            json={"target_role": "faculty", "email": "prof.singh@university.edu"},
        )
        assert fac_inv.status_code == 201
        fac_code = fac_inv.get_json()["data"]["invitation_code"]

        adm_inv = admin_client.post(
            "/api/v1/admin/invitations",
            json={"target_role": "admin"},
        )
        assert adm_inv.status_code == 201
        adm_code = adm_inv.get_json()["data"]["invitation_code"]

        revoked_inv = admin_client.post(
            "/api/v1/admin/invitations",
            json={"target_role": "faculty"},
        ).get_json()["data"]
        assert admin_client.delete(f"/api/v1/admin/invitations/{revoked_inv['invite_id']}").status_code == 200

    # 3. Wrong email / wrong role / revoked invite checks
    with flask_app.test_client() as fac_client:
        # Wrong email for email-scoped invite -> 403
        assert fac_client.post(
            "/api/v1/auth/register",
            json={
                "name": "Wrong Email",
                "email": "someone.else@university.edu",
                "password": "Password123!",
                "role": "faculty",
                "invitation_code": fac_code,
            },
        ).status_code == 403

        # Wrong target role (using faculty code for admin) -> 403
        assert fac_client.post(
            "/api/v1/auth/register",
            json={
                "name": "Role Escalation",
                "email": "prof.singh@university.edu",
                "password": "Password123!",
                "role": "admin",
                "invitation_code": fac_code,
            },
        ).status_code == 403

        # Revoked invite -> 403
        assert fac_client.post(
            "/api/v1/auth/register",
            json={
                "name": "Revoked Invite",
                "email": "revoked@university.edu",
                "password": "Password123!",
                "role": "faculty",
                "invitation_code": revoked_inv["invitation_code"],
            },
        ).status_code == 403

        # Valid registration succeeds with role='faculty'
        ok_fac = fac_client.post(
            "/api/v1/auth/register",
            json={
                "name": "Dr. Vikram Singh",
                "email": "prof.singh@university.edu",
                "password": "Password123!",
                "role": "faculty",
                "invitation_code": fac_code,
            },
        )
        assert ok_fac.status_code == 201
        assert ok_fac.get_json()["user"]["role"] == "faculty"

        # Single-use code replay fails -> 403
        assert fac_client.post(
            "/api/v1/auth/register",
            json={
                "name": "Replay User",
                "email": "replay@university.edu",
                "password": "Password123!",
                "role": "faculty",
                "invitation_code": fac_code,
            },
        ).status_code == 403

    # 4. Valid Admin registration via admin invite succeeds
    with flask_app.test_client() as adm_reg_client:
        ok_adm = adm_reg_client.post(
            "/api/v1/auth/register",
            json={
                "name": "Second Admin",
                "email": "admin2@university.edu",
                "password": "Password123!",
                "role": "admin",
                "invitation_code": adm_code,
            },
        )
        assert ok_adm.status_code == 201
        assert ok_adm.get_json()["user"]["role"] == "admin"


def test_role_requests_approval_and_strict_backend_rbac(auth_mock_db):
    flask_app.config["TESTING"] = True
    auth_mock_db[Config.MONGODB_COLLECTION_USERS].insert_many([
        {
            "id": "adm_1",
            "student_id": "adm_1",
            "name": "Admin User",
            "email": "adm@edu.test",
            "password_hash": hash_password("AdminPass123!"),
            "role": "admin",
        },
        {
            "id": "fac_1",
            "student_id": "fac_1",
            "name": "Faculty One",
            "email": "fac@edu.test",
            "password_hash": hash_password("FacPass123!"),
            "role": "faculty",
        },
        {
            "id": "stu_1",
            "student_id": "stu_1",
            "name": "Student One",
            "email": "stu@edu.test",
            "password_hash": hash_password("StuPass123!"),
            "role": "student",
        },
    ])

    # 1. Student blocked from ALL faculty and admin endpoints; can submit approval request
    with flask_app.test_client() as stu_client:
        stu_client.post("/api/v1/auth/login", json={"email": "stu@edu.test", "password": "StuPass123!"})
        assert stu_client.get("/api/v1/faculty/mentor-summaries").status_code == 403
        assert stu_client.get("/api/v1/faculty/mentors").status_code == 403
        assert stu_client.get("/api/v1/faculty/assignments").status_code == 403
        assert stu_client.get("/api/v1/admin/invitations").status_code == 403
        assert stu_client.post("/api/v1/admin/invitations", json={"target_role": "faculty"}).status_code == 403
        assert stu_client.get("/api/v1/admin/role-requests").status_code == 403

        # Student submits upgrade request (stays student until approved)
        req_res = stu_client.post(
            "/api/v1/auth/role-requests",
            json={"requested_role": "faculty", "reason": "Joining as teaching fellow"},
        )
        assert req_res.status_code == 202
        request_id = req_res.get_json()["data"]["request_id"]
        assert stu_client.get("/api/v1/auth/me").get_json()["user"]["role"] == "student"

    # 2. Faculty user accesses faculty routes (200) but is blocked from all admin routes (403)
    with flask_app.test_client() as fac_client:
        fac_login = fac_client.post("/api/v1/auth/login", json={"email": "fac@edu.test", "password": "FacPass123!"})
        assert fac_login.status_code == 200
        assert fac_login.get_json()["user"]["role"] == "faculty"
        assert fac_client.get("/api/v1/faculty/mentor-summaries").status_code == 200
        assert fac_client.get("/api/v1/faculty/mentors").status_code == 200
        assert fac_client.get("/api/v1/faculty/assignments").status_code == 403
        assert fac_client.post("/api/v1/faculty/assignments", json={"faculty_id": "fac_1", "student_id": "stu_1"}).status_code == 403
        assert fac_client.get("/api/v1/admin/invitations").status_code == 403
        assert fac_client.get("/api/v1/admin/role-requests").status_code == 403
        assert fac_client.post(f"/api/v1/admin/role-requests/{request_id}/decision", json={"decision": "approve"}).status_code == 403

    # 3. Admin approves student upgrade -> MongoDB updates role -> /auth/me reflects faculty
    with flask_app.test_client() as adm_client:
        adm_client.post("/api/v1/auth/login", json={"email": "adm@edu.test", "password": "AdminPass123!"})
        reqs = adm_client.get("/api/v1/admin/role-requests").get_json()["data"]
        assert len(reqs) == 1
        dec = adm_client.post(
            f"/api/v1/admin/role-requests/{request_id}/decision",
            json={"decision": "approve"},
        )
        assert dec.status_code == 200
        assert dec.get_json()["data"]["status"] == "approved"

    with flask_app.test_client() as upgraded_client:
        upgraded_client.post("/api/v1/auth/login", json={"email": "stu@edu.test", "password": "StuPass123!"})
        assert upgraded_client.get("/api/v1/auth/me").get_json()["user"]["role"] == "faculty"
        assert upgraded_client.get("/api/v1/faculty/mentor-summaries").status_code == 200
        assert upgraded_client.get("/api/v1/admin/invitations").status_code == 403


def test_default_faculty_and_admin_onboarding_codes_and_cross_role_rejection(auth_mock_db, monkeypatch):
    """Verifies empty default codes reject privileged registration and configured codes validate strictly per role."""
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        # With empty defaults (no env override), privileged registration MUST fail even with blank or guessed code
        monkeypatch.setattr(Config, "FACULTY_REGISTRATION_CODE", "")
        monkeypatch.setattr(Config, "ADMIN_REGISTRATION_CODE", "")
        assert client.post(
            "/api/v1/auth/register",
            json={
                "name": "Blank Code Faculty",
                "email": "blank_fac@edu.test",
                "password": "Password123!",
                "role": "faculty",
                "invitation_code": "",
            },
        ).status_code == 403
        assert client.post(
            "/api/v1/auth/register",
            json={
                "name": "Old Default Faculty",
                "email": "old_def_fac@edu.test",
                "password": "Password123!",
                "role": "faculty",
                "invitation_code": "AETHERIS_FACULTY_2026",
            },
        ).status_code == 403

        # Explicitly configured codes via environment validate strictly per role
        monkeypatch.setattr(Config, "FACULTY_REGISTRATION_CODE", "AETHERIS_FACULTY_2026")
        monkeypatch.setattr(Config, "ADMIN_REGISTRATION_CODE", "AETHERIS_ADMIN_2026")

        # Cross-role / invalid / blank checks still return 403
        assert client.post(
            "/api/v1/auth/register",
            json={
                "name": "Cross Role Attempt",
                "email": "cross1@edu.test",
                "password": "Password123!",
                "role": "admin",
                "invitation_code": "AETHERIS_FACULTY_2026",
            },
        ).status_code == 403
        assert client.post(
            "/api/v1/auth/register",
            json={
                "name": "Cross Role Attempt 2",
                "email": "cross2@edu.test",
                "password": "Password123!",
                "role": "faculty",
                "invitation_code": "AETHERIS_ADMIN_2026",
            },
        ).status_code == 403
        assert client.post(
            "/api/v1/auth/register",
            json={
                "name": "Wrong Code",
                "email": "wrong@edu.test",
                "password": "Password123!",
                "role": "admin",
                "invitation_code": "WRONG_CODE",
            },
        ).status_code == 403

        # Student registration unaffected (no code needed)
        stu_res = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Default Student",
                "email": "def_stu@edu.test",
                "password": "Password123!",
                "role": "student",
            },
        )
        assert stu_res.status_code == 201
        assert stu_res.get_json()["user"]["role"] == "student"

        # Faculty registration with default AETHERIS_FACULTY_2026 succeeds -> role='faculty'
        fac_res = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Default Faculty",
                "email": "def_fac@edu.test",
                "password": "Password123!",
                "role": "faculty",
                "invitation_code": "AETHERIS_FACULTY_2026",
            },
        )
        assert fac_res.status_code == 201
        assert fac_res.get_json()["user"]["role"] == "faculty"

        # Admin registration with default AETHERIS_ADMIN_2026 succeeds -> role='admin'
        adm_res = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Default Admin",
                "email": "def_adm@edu.test",
                "password": "Password123!",
                "role": "admin",
                "invitation_code": "AETHERIS_ADMIN_2026",
            },
        )
        assert adm_res.status_code == 201
        assert adm_res.get_json()["user"]["role"] == "admin"


def test_registration_retry_idempotency_and_duplicate_prevention(auth_mock_db, monkeypatch):
    """Ensures retrying a timed-out registration never creates duplicates and unique email collisions return 409."""
    from pymongo.errors import DuplicateKeyError
    from repositories.user_repository import UserRepository

    monkeypatch.setattr(Config, "FACULTY_REGISTRATION_CODE", "AETHERIS_FACULTY_2026")
    auth_mock_db[Config.MONGODB_COLLECTION_USERS].create_index("email", unique=True)
    flask_app.config["TESTING"] = True

    with flask_app.test_client() as client:
        req_id = "req_timeout_retry_123"
        payload = {
            "name": "Retry Faculty",
            "email": "retry_fac@edu.test",
            "password": "Password123!",
            "role": "faculty",
            "invitation_code": "AETHERIS_FACULTY_2026",
            "registration_request_id": req_id,
        }

        first = client.post("/api/v1/auth/register", json=payload)
        assert first.status_code == 201
        assert first.get_json()["user"]["role"] == "faculty"

        # Same registration_request_id + matching password -> idempotent sign-in without duplicate user
        retry_same = client.post("/api/v1/auth/register", json=payload)
        assert retry_same.status_code == 200
        retry_json = retry_same.get_json()
        assert retry_json["already_created"] is True
        assert retry_json["user"]["role"] == "faculty"
        assert auth_mock_db[Config.MONGODB_COLLECTION_USERS].count_documents({"email": "retry_fac@edu.test"}) == 1

        # Same registration_request_id with WRONG password -> 409 Conflict (never leaks/bypasses password)
        wrong_pw_retry = client.post(
            "/api/v1/auth/register",
            json={**payload, "password": "DifferentPassword123!"},
        )
        assert wrong_pw_retry.status_code == 409

        # Different request ID with same email -> 409 Conflict
        dup_new = client.post(
            "/api/v1/auth/register",
            json={**payload, "registration_request_id": "different_req_456"},
        )
        assert dup_new.status_code == 409

        # Direct repository DuplicateKeyError handling raises DuplicateEmailError (mapped to 409, not 500)
        repo = UserRepository(db=auth_mock_db)
        try:
            repo.create_user(
                name="Race Dup",
                email="retry_fac@edu.test",
                password_hash=hash_password("Password123!"),
                role="student",
                skip_email_precheck=True,
            )
            assert False, "Expected DuplicateEmailError"
        except ValueError as err:
            assert "already registered" in str(err).lower()
        assert isinstance(DuplicateKeyError, type)
