"""Comprehensive tests for the Milestone & Timeline Planning Agent (MongoDB + ReportLab)."""

from datetime import date, datetime, timedelta, timezone
import json
import os
import sys
from types import SimpleNamespace

from bson import ObjectId
import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from db.mongo import (  # noqa: E402
    MongoConfigError,
    ensure_indexes,
    get_mongo_client,
    parse_object_id,
    serialize_doc,
    set_db_override,
)
from services.milestone_service import (  # noqa: E402
    sync_deadlines,
)


@pytest.fixture()
def mongo_test_db():
    client = mongomock.MongoClient()
    db = client["aetheris_test"]
    ensure_indexes(db)
    set_db_override(db)
    yield db
    set_db_override(None)
    client.close()


@pytest.fixture()
def seed_entities(mongo_test_db):
    """Create isolated test users, team, and project directly in test MongoDB."""
    today = datetime.now(timezone.utc).date()
    proj_start = today - timedelta(days=7)
    proj_end = today + timedelta(days=20)

    lead_id = ObjectId()
    dev_id = ObjectId()
    mentor_id = ObjectId()
    outsider_id = ObjectId()

    mongo_test_db["users"].insert_many(
        [
            {
                "_id": lead_id,
                "name": "Lead Student",
                "email": "lead@test.edu",
                "password_hash": "hash",
                "role": "student",
            },
            {
                "_id": dev_id,
                "name": "Team Developer",
                "email": "dev@test.edu",
                "password_hash": "hash",
                "role": "student",
            },
            {
                "_id": mentor_id,
                "name": "Faculty Mentor",
                "email": "mentor@test.edu",
                "password_hash": "hash",
                "role": "mentor",
            },
            {
                "_id": outsider_id,
                "name": "Non Member",
                "email": "outsider@test.edu",
                "password_hash": "hash",
                "role": "student",
            },
        ]
    )

    team_id = ObjectId()
    project_id = ObjectId()

    mongo_test_db["teams"].insert_one(
        {
            "_id": team_id,
            "name": "Capstone Team One",
            "lead_id": lead_id,
            "mentor_id": mentor_id,
            "member_ids": [lead_id, dev_id],
            "project_id": project_id,
        }
    )

    mongo_test_db["projects"].insert_one(
        {
            "_id": project_id,
            "code": "CAP-TEST-01",
            "title": "Autonomous Telemetry Capstone",
            "description": "Integration test project",
            "department": "Computer Science",
            "owner_id": lead_id,
            "mentor_id": mentor_id,
            "team_id": team_id,
            "member_ids": [lead_id, dev_id],
            "start_date": proj_start.isoformat(),
            "deadline": proj_end.isoformat(),
            "created_at": datetime.now(timezone.utc),
        }
    )

    return {
        "lead_id": str(lead_id),
        "dev_id": str(dev_id),
        "mentor_id": str(mentor_id),
        "outsider_id": str(outsider_id),
        "project_id": str(project_id),
        "team_id": str(team_id),
        "today": today,
        "proj_start": proj_start,
        "proj_end": proj_end,
    }


@pytest.fixture()
def auth_client(seed_entities):
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = seed_entities["lead_id"]
        yield client


def test_existing_blueprints_and_mongo_helpers(monkeypatch):
    assert "auth" in flask_app.blueprints
    assert "skill_assessment" in flask_app.blueprints
    assert "milestone_timeline" in flask_app.blueprints

    oid = ObjectId()
    assert parse_object_id(str(oid)) == oid
    assert parse_object_id("not-an-object-id") is None
    doc = serialize_doc({"_id": oid, "ref": oid, "date": date(2026, 11, 28)})
    assert doc == {"id": str(oid), "ref": str(oid), "date": "2026-11-28"}

    monkeypatch.delenv("MONGO_URI", raising=False)
    monkeypatch.setattr("db.mongo.Config.MONGO_URI", "")
    with pytest.raises(MongoConfigError):
        get_mongo_client()


def test_auth_and_project_access_control(mongo_test_db, seed_entities):
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as anon_client:
        res = anon_client.get("/api/v1/milestone-agent/projects")
        assert res.status_code == 401

    # Duplicate /session auth route should not exist
    with flask_app.test_client() as client:
        assert client.get("/api/v1/milestone-agent/session").status_code == 404

    with flask_app.test_client() as outsider_client:
        with outsider_client.session_transaction() as sess:
            sess["user_id"] = seed_entities["outsider_id"]
        res = outsider_client.get(
            f"/api/v1/milestone-agent/projects/{seed_entities['project_id']}/milestones"
        )
        assert res.status_code == 403

    # Legacy numeric MySQL-style session user_id mapped to MongoDB user via legacy_id/id
    legacy_user_oid = ObjectId()
    mongo_test_db["users"].insert_one(
        {
            "_id": legacy_user_oid,
            "id": 42,
            "legacy_id": 42,
            "name": "Migrated Legacy User",
            "email": "legacy@test.edu",
            "password_hash": "hash",
            "role": "student",
        }
    )
    mongo_test_db["projects"].update_one(
        {"_id": ObjectId(seed_entities["project_id"])},
        {"$addToSet": {"member_ids": 42}},
    )
    with flask_app.test_client() as legacy_client:
        with legacy_client.session_transaction() as sess:
            sess["user_id"] = 42
        res = legacy_client.get("/api/v1/milestone-agent/projects")
        assert res.status_code == 200
        data = res.get_json()
        assert data["user"]["id"] == str(legacy_user_oid)
        assert len(data["projects"]) == 1


def test_feature1_milestone_crud_and_chronology(auth_client, seed_entities):
    pid = seed_entities["project_id"]
    start = seed_entities["proj_start"]

    # Invalid dates should fail validation
    bad = auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/milestones",
        json={
            "title": "Invalid Phase",
            "start_date": (start + timedelta(days=10)).isoformat(),
            "deadline": (start + timedelta(days=5)).isoformat(),
        },
    )
    assert bad.status_code == 400

    # Create Phase 2 first, then Phase 1 to verify chronological sorting
    r2 = auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/milestones",
        json={
            "title": "Phase 2: Core API",
            "description": "Implement backend services",
            "start_date": (start + timedelta(days=14)).isoformat(),
            "deadline": (start + timedelta(days=24)).isoformat(),
            "priority": "High",
            "status": "Not Started",
        },
    )
    assert r2.status_code == 201
    m2_id = r2.get_json()["milestone"]["id"]

    r1 = auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/milestones",
        json={
            "title": "Phase 1: Architecture",
            "description": "Finalize DB schema",
            "start_date": start.isoformat(),
            "deadline": (start + timedelta(days=13)).isoformat(),
            "priority": "Critical",
            "status": "In Progress",
        },
    )
    assert r1.status_code == 201
    m1_id = r1.get_json()["milestone"]["id"]

    listed = auth_client.get(f"/api/v1/milestone-agent/projects/{pid}/milestones")
    assert listed.status_code == 200
    titles = [m["title"] for m in listed.get_json()["milestones"]]
    assert titles == ["Phase 1: Architecture", "Phase 2: Core API"]

    # Update milestone
    upd = auth_client.patch(
        f"/api/v1/milestone-agent/projects/{pid}/milestones/{m1_id}",
        json={"status": "Completed", "priority": "High"},
    )
    assert upd.status_code == 200
    assert upd.get_json()["milestone"]["status"] == "Completed"

    # Delete milestone
    dlt = auth_client.delete(
        f"/api/v1/milestone-agent/projects/{pid}/milestones/{m2_id}"
    )
    assert dlt.status_code == 200
    after = auth_client.get(f"/api/v1/milestone-agent/projects/{pid}/milestones").get_json()[
        "milestones"
    ]
    assert [m["id"] for m in after] == [m1_id]


def test_features_2_3_4_weekly_plan_allocation_and_progress(auth_client, seed_entities):
    pid = seed_entities["project_id"]
    start = seed_entities["proj_start"]
    today = seed_entities["today"]

    # Create milestone
    m_res = auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/milestones",
        json={
            "title": "Phase 1: Weekly Execution",
            "start_date": start.isoformat(),
            "deadline": (today + timedelta(days=15)).isoformat(),
            "priority": "High",
            "status": "In Progress",
        },
    )
    m_id = m_res.get_json()["milestone"]["id"]

    # Generate week-wise plan
    plan_res = auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/weekly-plan/generate",
        json={},
    )
    assert plan_res.status_code == 201
    weeks = plan_res.get_json()["weekly_plan"]["weeks"]
    assert len(weeks) >= 4
    assert weeks[0]["week_number"] == 1

    # Reject assignment to nonexistent / non-team member
    bad_assign = auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/tasks",
        json={
            "title": "Unauthorized Assignment",
            "assigned_to": seed_entities["outsider_id"],
            "start_date": today.isoformat(),
            "due_date": (today + timedelta(days=5)).isoformat(),
        },
    )
    assert bad_assign.status_code == 400

    # Create 2 tasks for valid members
    t1_res = auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/tasks",
        json={
            "title": "Design MongoDB Indexes",
            "description": "Add compound indexes",
            "assigned_to": seed_entities["lead_id"],
            "milestone_id": m_id,
            "week_number": 2,
            "start_date": today.isoformat(),
            "due_date": (today + timedelta(days=5)).isoformat(),
            "priority": "High",
            "status": "In Progress",
        },
    )
    assert t1_res.status_code == 201
    t1_id = t1_res.get_json()["task"]["id"]

    t2_res = auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/tasks",
        json={
            "title": "Build Weekly Planner Grid",
            "description": "Create UI component",
            "assigned_to": seed_entities["dev_id"],
            "milestone_id": m_id,
            "week_number": 2,
            "start_date": today.isoformat(),
            "due_date": (today + timedelta(days=6)).isoformat(),
            "priority": "Medium",
            "status": "Pending",
        },
    )
    assert t2_res.status_code == 201
    t2_id = t2_res.get_json()["task"]["id"]

    # Complete task 1 -> progress should automatically become 50.0%
    upd_t1 = auth_client.patch(
        f"/api/v1/milestone-agent/projects/{pid}/tasks/{t1_id}",
        json={"status": "Completed"},
    )
    assert upd_t1.status_code == 200
    assert upd_t1.get_json()["progress"]["overall_completion_pct"] == 50.0

    # Reschedule task 2 to Week 3
    resch = auth_client.patch(
        f"/api/v1/milestone-agent/projects/{pid}/tasks/{t2_id}/reschedule",
        json={"week_number": 3},
    )
    assert resch.status_code == 200
    assert resch.get_json()["task"]["week_number"] == 3

    # Verify Team Task Allocation counts
    alloc_res = auth_client.get(
        f"/api/v1/milestone-agent/projects/{pid}/team-allocation"
    )
    assert alloc_res.status_code == 200
    allocs = {a["member"]["id"]: a for a in alloc_res.get_json()["allocations"]}
    assert allocs[seed_entities["lead_id"]]["counts"]["completed"] == 1
    assert allocs[seed_entities["dev_id"]]["counts"]["pending"] == 1

    # Verify Progress Tracking endpoint
    prog_res = auth_client.get(f"/api/v1/milestone-agent/projects/{pid}/progress")
    assert prog_res.status_code == 200
    prog = prog_res.get_json()["progress"]
    assert prog["overall_completion_pct"] == 50.0
    assert prog["task_stats"]["completed"] == 1
    assert prog["task_stats"]["pending"] == 1


def test_feature5_and_6_deadlines_auto_delay_reports_and_pdf(
    auth_client, mongo_test_db, seed_entities
):
    pid = seed_entities["project_id"]
    today = seed_entities["today"]
    start = seed_entities["proj_start"]

    # Generate weekly plan
    auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/weekly-plan/generate",
        json={},
    )

    # Create a completed milestone & an overdue incomplete milestone
    m_done = auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/milestones",
        json={
            "title": "M1: Foundation Completed",
            "start_date": start.isoformat(),
            "deadline": (today - timedelta(days=1)).isoformat(),
            "priority": "High",
            "status": "Completed",
        },
    )
    assert m_done.status_code == 201

    m_late = auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/milestones",
        json={
            "title": "M2: Overdue Phase",
            "start_date": start.isoformat(),
            "deadline": (today - timedelta(days=2)).isoformat(),
            "priority": "Critical",
            "status": "In Progress",
        },
    )
    assert m_late.status_code == 201
    assert m_late.get_json()["milestone"]["status"] == "Delayed"

    # Insert an un-synced overdue task directly in DB to verify sync_deadlines transitions it
    raw_overdue_id = ObjectId()
    mongo_test_db["tasks"].insert_one(
        {
            "_id": raw_overdue_id,
            "project_id": ObjectId(pid),
            "milestone_id": None,
            "week_number": 1,
            "title": "Pre-existing Overdue Task",
            "description": "Inserted before deadline scan",
            "assigned_to": ObjectId(seed_entities["lead_id"]),
            "start_date": start.isoformat(),
            "due_date": (today - timedelta(days=3)).isoformat(),
            "priority": "High",
            "status": "In Progress",
        }
    )

    # Create an overdue incomplete task, an approaching task, and a Week 2 upcoming task
    t_overdue = auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/tasks",
        json={
            "title": "Overdue Integration Task",
            "assigned_to": seed_entities["lead_id"],
            "week_number": 1,
            "start_date": start.isoformat(),
            "due_date": (today - timedelta(days=2)).isoformat(),
            "priority": "Critical",
            "status": "In Progress",
        },
    )
    t_overdue_id = t_overdue.get_json()["task"]["id"]

    auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/tasks",
        json={
            "title": "Approaching Deadline Task",
            "assigned_to": seed_entities["dev_id"],
            "week_number": 2,
            "start_date": today.isoformat(),
            "due_date": (today + timedelta(days=2)).isoformat(),
            "priority": "High",
            "status": "Pending",
        },
    )

    # Trigger deadline sync and inspect deadlines endpoint
    dl_res = auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/deadlines/sync"
    )
    assert dl_res.status_code == 200
    dl_data = dl_res.get_json()
    assert len(dl_data["overdue_tasks"]) == 2
    assert all(t["status"] == "Delayed" for t in dl_data["overdue_tasks"])
    assert len(dl_data["overdue_milestones"]) == 1
    assert dl_data["overdue_milestones"][0]["status"] == "Delayed"
    assert len(dl_data["approaching_tasks"]) == 1
    assert len(dl_data["alerts"]) >= 4

    # Acknowledge an alert
    alert_id = dl_data["alerts"][0]["id"]
    ack_res = auth_client.patch(
        f"/api/v1/milestone-agent/projects/{pid}/alerts/{alert_id}/acknowledge"
    )
    assert ack_res.status_code == 200
    assert seed_entities["lead_id"] in ack_res.get_json()["alert"]["acknowledged_by"]

    # Generate Weekly Report for Week 1 -> upcoming week is Week 2
    rep_res = auth_client.post(
        f"/api/v1/milestone-agent/projects/{pid}/reports/generate",
        json={"week_number": 1},
    )
    assert rep_res.status_code == 201
    report = rep_res.get_json()["report"]
    report_id = report["id"]

    assert report["summary"]["total_tasks_assigned"] == 3
    assert report["summary"]["delayed_tasks"] == 2
    assert report["summary"]["tasks_pending"] == 1
    assert report["summary"]["milestones_achieved_count"] == 1
    assert len(report["team_member_contributions"]) >= 2
    assert len(report["upcoming_week_activities"]["tasks"]) == 1

    # List historical reports
    hist_res = auth_client.get(f"/api/v1/milestone-agent/projects/{pid}/reports")
    assert hist_res.status_code == 200
    assert len(hist_res.get_json()["reports"]) == 1

    # Download ReportLab PDF
    pdf_res = auth_client.get(
        f"/api/v1/milestone-agent/projects/{pid}/reports/{report_id}/pdf"
    )
    assert pdf_res.status_code == 200
    assert pdf_res.mimetype == "application/pdf"
    assert pdf_res.data.startswith(b"%PDF-")

    # Reschedule the delayed task into the future -> should recover status & clear overdue alert
    resch_res = auth_client.patch(
        f"/api/v1/milestone-agent/projects/{pid}/tasks/{t_overdue_id}/reschedule",
        json={
            "start_date": today.isoformat(),
            "due_date": (today + timedelta(days=10)).isoformat(),
        },
    )
    assert resch_res.status_code == 200
    assert resch_res.get_json()["task"]["status"] == "In Progress"

    # Re-check deadlines: only the un-rescheduled raw overdue task remains overdue
    sync_deadlines(mongo_test_db, ObjectId(pid), reference_date=today)
    dl_after = auth_client.get(
        f"/api/v1/milestone-agent/projects/{pid}/deadlines"
    ).get_json()
    assert len(dl_after["overdue_tasks"]) == 1
    assert dl_after["overdue_tasks"][0]["id"] == str(raw_overdue_id)


def test_mongo_env_singleton_pooling_tls_timeouts_and_restart(monkeypatch):
    from config import Config
    from db import mongo as mongo_mod

    # 1. Explicit backend/.env loading path
    assert os.path.basename(Config.ENV_FILE_PATH) == ".env"
    assert os.path.basename(os.path.dirname(Config.ENV_FILE_PATH)) == "backend"

    mongo_mod.set_db_override(None)
    mongo_mod.close_mongo_client()
    secret_pw = "SuperSecretAtlasPass999"
    monkeypatch.setenv(
        "MONGO_URI",
        f"mongodb+srv://testuser:{secret_pw}@aetheris-cluster.example.mongodb.net/?retryWrites=true",
    )
    monkeypatch.setenv("MONGO_DB_NAME", "aetheris")

    created_clients = []

    class _FakeAdmin:
        def command(self, name):
            assert name == "ping"
            return {"ok": 1}

    class _FakeClient:
        def __init__(self, uri, **kwargs):
            self.uri = uri
            self.kwargs = kwargs
            self.closed = False
            self.admin = _FakeAdmin()
            created_clients.append(self)

        def __getitem__(self, db_name):
            return {"db_name": db_name, "client": self}

        def close(self):
            self.closed = True

    monkeypatch.setattr(mongo_mod, "MongoClient", _FakeClient)

    # Repeated requests reuse one singleton pooled client
    c1 = mongo_mod.get_mongo_client()
    db1 = mongo_mod.get_db()
    db2 = mongo_mod.get_db()
    c2 = mongo_mod.get_mongo_client()
    assert c1 is c2
    assert db1["client"] is db2["client"]
    assert len(created_clients) == 1

    # Verify timeouts (15000-30000ms), pooling, and strict TLS verification
    kw = c1.kwargs
    assert kw["serverSelectionTimeoutMS"] == 20000
    assert kw["connectTimeoutMS"] == 20000
    assert kw["socketTimeoutMS"] == 30000
    assert kw["maxPoolSize"] == 50
    assert kw["minPoolSize"] == 1
    assert kw["retryWrites"] is True
    assert kw["retryReads"] is True
    assert kw["tls"] is True
    assert kw["tlsCAFile"]
    assert "tlsAllowInvalidCertificates" not in kw
    assert "tlsInsecure" not in kw

    # Simulated application restart: close & re-initialize cleanly
    mongo_mod.close_mongo_client()
    assert c1.closed is True
    c3 = mongo_mod.get_mongo_client()
    assert c3 is not c1
    assert len(created_clients) == 2
    mongo_mod.close_mongo_client()


def test_mongo_diagnostics_sanitization_transient_retry_and_503_graceful_failure(
    monkeypatch, caplog
):
    from pymongo.errors import AutoReconnect, ServerSelectionTimeoutError
    from db import mongo as mongo_mod

    mongo_mod.set_db_override(None)
    mongo_mod.close_mongo_client()
    secret_pw = "HiddenSecretToken456"
    monkeypatch.setenv(
        "MONGO_URI",
        f"mongodb+srv://atlasuser:{secret_pw}@cluster0.example.mongodb.net/?retryWrites=true",
    )

    # 1. Transient AutoReconnect during ensure_indexes recovers on retry
    calls = {"users_idx": 0}

    class _TransientColl:
        def __init__(self, name):
            self.name = name

        def create_index(self, *_args, **_kwargs):
            if self.name == "users":
                calls["users_idx"] += 1
                if calls["users_idx"] == 1:
                    raise AutoReconnect("transient TLS reset")
            return "ok"

    class _TransientDb(dict):
        def __getitem__(self, key):
            return _TransientColl(key)

    mongo_mod.ensure_indexes(db=_TransientDb())
    assert calls["users_idx"] == 3

    # 2. Persistent TLSV1_ALERT_INTERNAL_ERROR -> sanitized /api/v1/health/db (503) & protected endpoints (503)
    class _FailingAdmin:
        def command(self, _name):
            raise ServerSelectionTimeoutError(
                "SSL handshake failed: ac-cw5n43k-shard-00-00.qwljeb4.mongodb.net:27017: "
                "[SSL: TLSV1_ALERT_INTERNAL_ERROR] tlsv1 alert internal error"
            )

    class _FailingClient:
        def __init__(self, *_a, **_kw):
            self.admin = _FailingAdmin()

        def __getitem__(self, _name):
            class _FailColl:
                def find_one(self, *_a, **_kw):
                    raise ServerSelectionTimeoutError(
                        "SSL handshake failed: TLSV1_ALERT_INTERNAL_ERROR"
                    )

                def find(self, *_a, **_kw):
                    raise ServerSelectionTimeoutError(
                        "SSL handshake failed: TLSV1_ALERT_INTERNAL_ERROR"
                    )

            class _FailDb:
                def __getitem__(self, _coll):
                    return _FailColl()

            return _FailDb()

        def close(self):
            pass

    monkeypatch.setattr(mongo_mod, "MongoClient", _FailingClient)
    monkeypatch.setattr(
        mongo_mod.dns.resolver,
        "resolve",
        lambda *_a, **_kw: [SimpleNamespace(target="ac-cw5n43k-shard-00-00.qwljeb4.mongodb.net.", port=27017)],
    )

    caplog.clear()
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        health = client.get("/api/v1/health/db")
        assert health.status_code == 503
        h_json = health.get_json()
        assert h_json["ping_ok"] is False
        assert h_json["dns_ok"] is True
        assert h_json["tls_verification"] is True
        assert h_json["timeouts_ms"]["serverSelectionTimeoutMS"] == 20000
        assert "TLSV1_ALERT_INTERNAL_ERROR" in h_json["error"] or "TLS handshake failed" in h_json["error"]
        assert secret_pw not in json.dumps(h_json)
        assert secret_pw not in caplog.text

        # Protected auth & milestone routes return 503 with safe error instead of 500
        auth_fail = client.post(
            "/api/v1/auth/login",
            json={"email": "user@gmail.com", "password": "Password123"},
        )
        assert auth_fail.status_code == 503
        assert secret_pw not in auth_fail.get_json()["error"]

        with client.session_transaction() as sess:
            sess["user_id"] = str(ObjectId())
        ms_fail = client.get("/api/v1/milestone-agent/projects")
        assert ms_fail.status_code == 503
        assert secret_pw not in ms_fail.get_json()["error"]

    mongo_mod.close_mongo_client()

