"""End-to-end tests for the AI Project Planning Agent workflow, tools, and safety guards."""

from datetime import datetime, timedelta, timezone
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
from db.mongo import ensure_indexes, set_custom_mongo_db, set_db_override  # noqa: E402


@pytest.fixture()
def mongo_ai_db():
    client = mongomock.MongoClient()
    db = client["aetheris_ai_test"]
    ensure_indexes(db)
    set_db_override(db)
    set_custom_mongo_db(db)
    yield db
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


@pytest.fixture()
def ai_project_setup(mongo_ai_db):
    today = datetime.now(timezone.utc).date()
    lead_oid = ObjectId()
    dev_oid = ObjectId()
    project_oid = ObjectId()

    mongo_ai_db["users"].insert_many(
        [
            {
                "_id": lead_oid,
                "id": str(lead_oid),
                "student_id": str(lead_oid),
                "name": "Alice Lead",
                "email": "alice@gmail.com",
                "password_hash": "hash",
                "role": "student",
                "is_verified": True,
            },
            {
                "_id": dev_oid,
                "id": str(dev_oid),
                "student_id": str(dev_oid),
                "name": "Bob Engineer",
                "email": "bob@gmail.com",
                "password_hash": "hash",
                "role": "student",
                "is_verified": True,
            },
        ]
    )

    mongo_ai_db["projects"].insert_one(
        {
            "_id": project_oid,
            "project_id": str(project_oid),
            "id": str(project_oid),
            "student_id": str(lead_oid),
            "code": "CAP-AI-01",
            "title": "Smart Campus Energy Optimizer",
            "project_title": "Smart Campus Energy Optimizer",
            "description": "Forecast HVAC load using edge sensors and ML.",
            "owner_id": lead_oid,
            "member_ids": [lead_oid, dev_oid],
            "start_date": today.isoformat(),
            "deadline": (today + timedelta(days=27)).isoformat(),
            "created_at": datetime.now(timezone.utc),
        }
    )

    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = str(lead_oid)
        yield {
            "client": client,
            "db": mongo_ai_db,
            "project_id": str(project_oid),
            "lead_id": str(lead_oid),
            "dev_id": str(dev_oid),
            "today": today,
        }


def test_ai_missing_key_and_malformed_json_error_handling(ai_project_setup, monkeypatch):
    client = ai_project_setup["client"]
    pid = ai_project_setup["project_id"]

    # Missing GEMINI_API_KEY returns 503 gracefully
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr("services.planning_agent_service.Config.GEMINI_API_KEY", "")
    res = client.post(
        f"/api/v1/milestone-agent/projects/{pid}/ai/plan",
        json={"title": "Test Project", "duration_weeks": 4},
    )
    assert res.status_code == 503

    # Malformed JSON from Gemini returns 502 without corrupting MongoDB
    class _BrokenModels:
        def generate_content(self, **_kwargs):
            return SimpleNamespace(text="{not-valid-json")

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        "services.planning_agent_service.get_planning_gemini_client",
        lambda: SimpleNamespace(models=_BrokenModels()),
    )
    bad = client.post(
        f"/api/v1/milestone-agent/projects/{pid}/ai/plan",
        json={"title": "Test Project", "duration_weeks": 4},
    )
    assert bad.status_code == 502
    assert ai_project_setup["db"]["ai_planning_proposals"].count_documents({}) == 0


def test_complete_ai_planning_approval_progress_and_adaptive_workflow(
    ai_project_setup, monkeypatch
):
    client = ai_project_setup["client"]
    db = ai_project_setup["db"]
    pid = ai_project_setup["project_id"]
    lead_id = ai_project_setup["lead_id"]
    dev_id = ai_project_setup["dev_id"]
    today = ai_project_setup["today"]

    # Mock Gemini responses for (1) project plan, (2) assistant explanation, (3) adaptive plan
    call_state = {"mode": "plan"}

    def _mock_generate_content(**kwargs):
        if call_state["mode"] == "plan":
            payload = {
                "executive_summary": "4-week phased plan balancing ML backend and dashboard UI.",
                "workload_notes": "Balanced between Alice (ML/API) and Bob (Frontend/DB).",
                "milestones": [
                    {
                        "key": "M1",
                        "title": "Phase 1: Data & API Foundation",
                        "description": "Schema and ingestion APIs",
                        "start_date": today.isoformat(),
                        "deadline": (today + timedelta(days=13)).isoformat(),
                        "priority": "High",
                        "why_recommended": "Establishes clean data contracts early.",
                    },
                    {
                        "key": "M2",
                        "title": "Phase 2: Forecasting & Dashboard",
                        "description": "Train forecasting model and render UI",
                        "start_date": (today + timedelta(days=14)).isoformat(),
                        "deadline": (today + timedelta(days=27)).isoformat(),
                        "priority": "Critical",
                        "why_recommended": "Delivers core user-facing forecasting capability.",
                    },
                ],
                "weekly_tasks": [
                    {
                        "key": "T1",
                        "title": "Design MongoDB Telemetry Schema",
                        "description": "Define collections and indexes",
                        "milestone_key": "M1",
                        "week_number": 1,
                        "duration_days": 3,
                        "estimated_hours": 8,
                        "start_date": today.isoformat(),
                        "due_date": (today + timedelta(days=3)).isoformat(),
                        "priority": "High",
                        "dependencies": [],
                        "suggested_assignee_id": lead_id,
                        "why_recommended": "Matches Alice's backend architecture skills.",
                    },
                    {
                        "key": "T2",
                        "title": "Build Energy Forecast Dashboard",
                        "description": "Create responsive charts",
                        "milestone_key": "M2",
                        "week_number": 3,
                        "duration_days": 4,
                        "estimated_hours": 12,
                        "start_date": (today + timedelta(days=14)).isoformat(),
                        "due_date": (today + timedelta(days=18)).isoformat(),
                        "priority": "Medium",
                        "dependencies": ["T1"],
                        # Intentionally pass a hallucinated ID to verify backend sanitizes to real team member
                        "suggested_assignee_id": "nonexistent-user-id",
                        "why_recommended": "Visualizes forecasting outputs once APIs are ready.",
                    },
                ],
            }
            return SimpleNamespace(text=json.dumps(payload))

        if call_state["mode"] == "assistant":
            payload = {
                "answer": "Phase 1 establishes the MongoDB telemetry schema first so T2 can depend on T1 cleanly.",
                "key_recommendations": [
                    "Complete T1 in Week 1 before starting Week 3 UI charts.",
                ],
                "referenced_entities": ["Phase 1: Data & API Foundation", "T1"],
            }
            return SimpleNamespace(text=json.dumps(payload))

        # Adaptive planning response referencing live task IDs injected by test
        tasks_in_db = list(db["tasks"].find({"project_id": {"$in": [pid, ObjectId(pid)]}}))
        delayed_task = next(t for t in tasks_in_db if t["status"] == "Delayed")
        payload = {
            "progress_assessment": "50% complete; 1 task is delayed and needs rescheduling + reassignment.",
            "deadline_risks": [
                {
                    "severity": "High",
                    "entity_type": "task",
                    "title": delayed_task["title"],
                    "risk_reason": "Missed original due date by 2 days.",
                    "mitigation": "Move to Week 2 and reassign to Bob Engineer.",
                }
            ],
            "schedule_changes": [
                {
                    "task_id": str(delayed_task["_id"]),
                    "new_week_number": 2,
                    "new_start_date": (today + timedelta(days=1)).isoformat(),
                    "new_due_date": (today + timedelta(days=8)).isoformat(),
                    "reason": "Provides realistic recovery buffer in Week 2.",
                }
            ],
            "task_redistributions": [
                {
                    "task_id": str(delayed_task["_id"]),
                    "new_assigned_to": dev_id,
                    "reason": "Balance active workload to Bob Engineer.",
                }
            ],
            "updated_weekly_guidance": ["Focus Week 2 on clearing the rescheduled dashboard task."],
        }
        return SimpleNamespace(text=json.dumps(payload))

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        "services.planning_agent_service.get_planning_gemini_client",
        lambda: SimpleNamespace(models=SimpleNamespace(generate_content=_mock_generate_content)),
    )

    # 1. Student input -> AI planning (staged only, saved plans must remain untouched)
    plan_res = client.post(
        f"/api/v1/milestone-agent/projects/{pid}/ai/plan",
        json={
            "title": "Smart Campus Energy Optimizer",
            "description": "Forecast HVAC load using edge sensors.",
            "objectives": ["Build telemetry API", "Create dashboard"],
            "start_date": today.isoformat(),
            "duration_weeks": 4,
            "team_skills": {lead_id: "Python, MongoDB", dev_id: "React, Tailwind"},
            "mode": "full",
        },
    )
    assert plan_res.status_code == 201
    proposal = plan_res.get_json()["proposal"]
    proposal_id = proposal["id"]
    assert proposal["status"] == "pending_review"
    assert len(proposal["milestones"]) == 2
    assert len(proposal["weekly_tasks"]) == 2
    # Hallucinated assignee was sanitized to a valid real team member
    assert proposal["weekly_tasks"][1]["suggested_assignee_id"] in {lead_id, dev_id}

    # Confirm saved collections are NOT modified prior to approval
    assert db["milestones"].count_documents({"project_id": ObjectId(pid)}) == 0
    assert db["tasks"].count_documents({"project_id": ObjectId(pid)}) == 0

    # 2. Ask AI Planning Assistant to explain recommendations
    call_state["mode"] = "assistant"
    ask_res = client.post(
        f"/api/v1/milestone-agent/projects/{pid}/ai/assistant",
        json={"question": "Why did you recommend M1 first?", "proposal_id": proposal_id},
    )
    assert ask_res.status_code == 200
    assert "Phase 1" in ask_res.get_json()["answer"]

    # 3. User approves the staged proposal -> milestones, weekly plan, and tasks written to MongoDB
    approve_res = client.post(
        f"/api/v1/milestone-agent/projects/{pid}/ai/proposals/{proposal_id}/approve",
        json={},
    )
    assert approve_res.status_code == 200
    applied = approve_res.get_json()["applied"]
    assert len(applied["created_milestones"]) == 2
    assert len(applied["created_tasks"]) == 2
    assert db["milestones"].count_documents({"project_id": {"$in": [pid, ObjectId(pid)]}}) == 2
    assert db["tasks"].count_documents({"project_id": {"$in": [pid, ObjectId(pid)]}}) == 2

    # 4. Update first task to Completed -> verify dynamic progress tracking (50%)
    t1_id = applied["created_tasks"][0]["id"]
    t2_id = applied["created_tasks"][1]["id"]
    upd = client.patch(
        f"/api/v1/milestone-agent/projects/{pid}/tasks/{t1_id}",
        json={"status": "Completed"},
    )
    assert upd.status_code == 200
    assert upd.get_json()["progress"]["overall_completion_pct"] == 50.0

    # 5. Simulate T2 becoming overdue -> sync deadlines marks it Delayed -> run Adaptive Planning
    db["tasks"].update_one(
        {"_id": ObjectId(t2_id)},
        {"$set": {"due_date": (today - timedelta(days=2)).isoformat()}},
    )
    client.post(f"/api/v1/milestone-agent/projects/{pid}/deadlines/sync")

    call_state["mode"] = "adaptive"
    adapt_res = client.post(
        f"/api/v1/milestone-agent/projects/{pid}/ai/adaptive-plan",
        json={},
    )
    assert adapt_res.status_code == 201
    adapt_prop = adapt_res.get_json()["proposal"]
    assert adapt_prop["status"] == "pending_review"
    assert len(adapt_prop["schedule_changes"]) == 1
    assert len(adapt_prop["task_redistributions"]) == 1

    # Before approval, T2 is still Delayed
    assert db["tasks"].find_one({"_id": ObjectId(t2_id)})["status"] == "Delayed"

    # Approve adaptive recommendations -> task is rescheduled, reassigned, and recovered
    adapt_approve = client.post(
        f"/api/v1/milestone-agent/projects/{pid}/ai/proposals/{adapt_prop['id']}/approve",
        json={},
    )
    assert adapt_approve.status_code == 200
    updated_t2 = db["tasks"].find_one({"_id": ObjectId(t2_id)})
    assert updated_t2["status"] == "In Progress"
    assert updated_t2["week_number"] == 2
    assert str(updated_t2["assigned_to"]) == dev_id

    # 6. Test reject/discard proposal leaves DB untouched
    call_state["mode"] = "plan"
    extra_plan = client.post(
        f"/api/v1/milestone-agent/projects/{pid}/ai/plan",
        json={"title": "Discardable Plan", "duration_weeks": 2, "mode": "weekly"},
    )
    extra_id = extra_plan.get_json()["proposal"]["id"]
    rej_res = client.post(
        f"/api/v1/milestone-agent/projects/{pid}/ai/proposals/{extra_id}/reject"
    )
    assert rej_res.status_code == 200
    assert rej_res.get_json()["proposal"]["status"] == "rejected"
    assert db["milestones"].count_documents({"project_id": {"$in": [pid, ObjectId(pid)]}}) == 2


def test_focused_milestone_workflow_project_team_solo_fallback_and_no_duplicates(
    mongo_ai_db, monkeypatch
):
    today = datetime.now(timezone.utc).date()
    student_oid = ObjectId()
    mongo_ai_db["users"].insert_one(
        {
            "_id": student_oid,
            "id": str(student_oid),
            "student_id": str(student_oid),
            "name": "Solo Student",
            "email": "solo@gmail.com",
            "password_hash": "hash",
            "role": "student",
            "is_verified": True,
            "technical_skills": [
                {"name": "Python", "category": "Programming Languages", "proficiency": "Intermediate"},
                {"name": "React", "category": "Frameworks & Libraries", "proficiency": "Intermediate"},
            ],
        }
    )

    import threading
    import time as _time_mod

    sleep_delays = []
    _real_sleep = _time_mod.sleep
    _main_thread = threading.main_thread()

    def _record_main_sleep(d):
        if threading.current_thread() is _main_thread:
            sleep_delays.append(d)
        else:
            _real_sleep(d)

    monkeypatch.setattr("services.planning_agent_service.time.sleep", _record_main_sleep)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    monkeypatch.setenv("GEMINI_RETRY_ATTEMPTS", "3")
    monkeypatch.setenv("GEMINI_BACKOFF_BASE_SECONDS", "0.1")

    class _Http503(Exception):
        code = 503

    def _mock_interactions(**kwargs):
        if kwargs["model"] == "gemini-3.8-flash":
            raise _Http503("503 Service Unavailable")
        prompt_text = kwargs.get("input", "")
        if "Adaptive Project Planning Agent" in prompt_text:
            # Intentionally try to reschedule T1 (already Completed) alongside delayed T2
            return SimpleNamespace(
                id="inter-adapt",
                status="completed",
                output_text=json.dumps(
                    {
                        "progress_assessment": "T1 completed; T2 delayed.",
                        "deadline_risks": [
                            {
                                "severity": "High",
                                "entity_type": "task",
                                "title": "Build React Timeline View",
                                "risk_reason": "Missed initial due date",
                                "mitigation": "Shift to Week 2 and reassign to Priya Frontend.",
                            }
                        ],
                        "schedule_changes": [
                            {
                                "task_id": "__T1__",
                                "new_week_number": 3,
                                "new_start_date": (today + timedelta(days=14)).isoformat(),
                                "new_due_date": (today + timedelta(days=17)).isoformat(),
                                "reason": "Should be ignored because T1 is Completed.",
                            },
                            {
                                "task_id": "__T2__",
                                "new_week_number": 2,
                                "new_start_date": (today + timedelta(days=7)).isoformat(),
                                "new_due_date": (today + timedelta(days=11)).isoformat(),
                                "reason": "Move delayed UI task to Week 2.",
                            },
                        ],
                        "task_redistributions": [],
                        "updated_weekly_guidance": ["Finish React timeline in Week 2."],
                    }
                ),
            )

        payload = {
            "executive_summary": "Focused 4-week milestone & weekly execution plan.",
            "workload_notes": "Balanced across Python backend and React frontend skills.",
            "milestones": [
                {
                    "key": "M1",
                    "title": "Phase 1: Backend REST & MongoDB",
                    "description": "Core API endpoints and persistence",
                    "deliverables": ["Flask API", "MongoDB Collections"],
                    "completion_criteria": "All endpoints return valid JSON and pass pytest.",
                    "start_date": today.isoformat(),
                    "deadline": (today + timedelta(days=13)).isoformat(),
                    "priority": "High",
                    "why_recommended": "Establishes persistent backend storage.",
                },
                {
                    "key": "M2",
                    "title": "Phase 2: Frontend Timeline UI",
                    "description": "Interactive React workspace",
                    "deliverables": ["React Dashboard", "PDF Export UI"],
                    "completion_criteria": "End-to-end tasks and reports work cleanly.",
                    "start_date": (today + timedelta(days=14)).isoformat(),
                    "deadline": (today + timedelta(days=27)).isoformat(),
                    "priority": "Medium",
                    "why_recommended": "Delivers user workflow.",
                },
            ],
            "weekly_tasks": [
                {
                    "key": "T1",
                    "title": "Implement Flask Milestone Endpoints",
                    "description": "Build CRUD endpoints with MongoDB",
                    "milestone_key": "M1",
                    "week_number": 1,
                    "duration_days": 4,
                    "estimated_hours": 10,
                    "start_date": today.isoformat(),
                    "due_date": (today + timedelta(days=3)).isoformat(),
                    "priority": "High",
                    "dependencies": [],
                    "suggested_assignee_id": str(student_oid),
                    "why_recommended": "Matches Solo Student Python skill.",
                },
                {
                    "key": "T2",
                    "title": "Build React Timeline View",
                    "description": "Render milestones and deliverables",
                    "milestone_key": "M2",
                    "week_number": 3,
                    "duration_days": 4,
                    "estimated_hours": 10,
                    "start_date": (today + timedelta(days=14)).isoformat(),
                    "due_date": (today + timedelta(days=18)).isoformat(),
                    "priority": "Medium",
                    "dependencies": ["T1"],
                    "suggested_assignee_id": str(student_oid),
                    "why_recommended": "Depends on T1 backend API.",
                },
            ],
        }
        return SimpleNamespace(id="inter-fb", status="completed", output_text=json.dumps(payload))

    # Replace placeholders dynamically in adaptive response using task IDs in prompt
    def _mock_interactions_smart(**kwargs):
        res = _mock_interactions(**kwargs)
        if res.id == "inter-adapt":
            prompt_text = kwargs.get("input", "")
            tasks = list(mongo_ai_db["tasks"].find({}))
            t1_doc = next(t for t in tasks if "Flask" in t["title"])
            t2_doc = next(t for t in tasks if "React" in t["title"])
            txt = res.output_text.replace("__T1__", str(t1_doc["_id"])).replace("__T2__", str(t2_doc["_id"]))
            res.output_text = txt
        return res

    fake_client = SimpleNamespace(
        interactions=SimpleNamespace(create=_mock_interactions_smart),
        models=SimpleNamespace(
            list=lambda: [SimpleNamespace(name="models/gemini-3.5-flash", supported_actions=["generateContent"])],
            get=lambda model: SimpleNamespace(name=f"models/{model}", supported_actions=["generateContent"]),
        ),
    )
    monkeypatch.setattr("services.planning_agent_service.get_planning_gemini_client", lambda: fake_client)

    flask_app.config["TESTING"] = True
    with flask_app.test_client() as c:
        with c.session_transaction() as sess:
            sess["user_id"] = str(student_oid)

        # 1. Create Project with Project Details (solo 1-member team initially)
        proj_res = c.post(
            "/api/v1/milestone-agent/projects",
            json={
                "title": "Focused Milestone Tracker",
                "description": "Strictly focused project timeline planner.",
                "objectives": "Milestones\nWeekly Plans\nPDF Reports",
                "expected_outcome": "Working planner tested end to end.",
                "technology_stack": "React, Flask, MongoDB",
                "start_date": today.isoformat(),
                "total_weeks": 4,
            },
        )
        assert proj_res.status_code == 201
        pid = proj_res.get_json()["project_id"]
        assert len(proj_res.get_json()["project"]["members"]) == 1

        # 2. Update Team Details (add second member with React skills) without duplicating `users`
        team_res = c.put(
            f"/api/v1/milestone-agent/projects/{pid}/team",
            json={
                "team_members": [
                    {
                        "id": str(student_oid),
                        "name": "Solo Student",
                        "role": "Lead",
                        "skills": ["Python", "Flask", "MongoDB"],
                        "responsibility": "Backend APIs",
                    },
                    {
                        "id": "member-priya",
                        "name": "Priya Frontend",
                        "role": "Frontend Dev",
                        "skills": ["React", "Tailwind CSS"],
                        "responsibility": "Dashboard UI",
                    },
                ]
            },
        )
        assert team_res.status_code == 200
        assert len(team_res.get_json()["members"]) == 2
        assert mongo_ai_db["users"].count_documents({}) == 1

        # 3. Generate plan via Gemini (triggers 503 x3 backoff then verified fallback)
        plan_res = c.post(
            f"/api/v1/milestone-agent/projects/{pid}/ai/plan",
            json={"duration_weeks": 4, "mode": "full"},
        )
        assert plan_res.status_code == 201
        assert plan_res.get_json()["model_used"] == "gemini-3.5-flash"
        assert plan_res.get_json()["fallback_used"] is True
        assert sleep_delays == [0.1, 0.2, 0.4]
        prop_id = plan_res.get_json()["proposal"]["id"]

        # 4. Approve plan -> persists deliverables + completion_criteria + tasks cleanly
        app_res = c.post(f"/api/v1/milestone-agent/projects/{pid}/ai/proposals/{prop_id}/approve", json={})
        assert app_res.status_code == 200
        m1 = app_res.get_json()["applied"]["created_milestones"][0]
        assert m1["deliverables"] == ["Flask API", "MongoDB Collections"]
        assert "pytest" in m1["completion_criteria"]

        # 5. Manual task reassignment & status update -> verify progress (50%)
        tasks = app_res.get_json()["applied"]["created_tasks"]
        t1_id = tasks[0]["id"]
        t2_id = tasks[1]["id"]
        reassign = c.patch(
            f"/api/v1/milestone-agent/projects/{pid}/tasks/{t2_id}",
            json={"assigned_to": "member-priya"},
        )
        assert reassign.status_code == 200
        assert reassign.get_json()["task"]["assigned_member"]["name"] == "Priya Frontend"

        done = c.patch(
            f"/api/v1/milestone-agent/projects/{pid}/tasks/{t1_id}",
            json={"status": "Completed"},
        )
        assert done.status_code == 200
        assert done.get_json()["progress"]["overall_completion_pct"] == 50.0
        completed_ts = done.get_json()["task"]["completed_at"]

        # 6. Retry / Regenerate plan -> must NOT duplicate existing milestones or completed T1!
        regen_res = c.post(
            f"/api/v1/milestone-agent/projects/{pid}/ai/plan",
            json={"duration_weeks": 4, "mode": "weekly"},
        )
        assert regen_res.status_code == 201
        regen_id = regen_res.get_json()["proposal"]["id"]
        c.post(f"/api/v1/milestone-agent/projects/{pid}/ai/proposals/{regen_id}/approve", json={})
        assert mongo_ai_db["milestones"].count_documents({"project_id": pid}) == 2
        assert mongo_ai_db["tasks"].count_documents({"project_id": pid}) == 2

        # 7. Simulate T2 overdue -> sync -> Adaptive schedule suggestion -> Completed T1 is preserved!
        mongo_ai_db["tasks"].update_one(
            {"_id": ObjectId(t2_id)},
            {"$set": {"due_date": (today - timedelta(days=2)).isoformat()}},
        )
        sync_res = c.post(f"/api/v1/milestone-agent/projects/{pid}/deadlines/sync")
        assert sync_res.status_code == 200
        assert len(sync_res.get_json()["overdue_tasks"]) == 1

        adapt_res = c.post(f"/api/v1/milestone-agent/projects/{pid}/ai/adaptive-plan", json={})
        assert adapt_res.status_code == 201
        adapt_prop = adapt_res.get_json()["proposal"]
        # Completed T1 must be excluded from adaptive schedule changes!
        assert all(sc["task_id"] != t1_id for sc in adapt_prop["schedule_changes"])

        c.post(f"/api/v1/milestone-agent/projects/{pid}/ai/proposals/{adapt_prop['id']}/approve", json={})
        t1_doc = mongo_ai_db["tasks"].find_one({"_id": ObjectId(t1_id)})
        t1_ts = t1_doc["completed_at"].isoformat() if hasattr(t1_doc["completed_at"], "isoformat") else str(t1_doc["completed_at"])
        assert t1_ts == completed_ts
        assert mongo_ai_db["tasks"].find_one({"_id": ObjectId(t2_id)})["week_number"] == 2

        # 8. Generate weekly report & PDF
        rep_res = c.post(
            f"/api/v1/milestone-agent/projects/{pid}/reports/generate",
            json={"week_number": 1},
        )
        assert rep_res.status_code == 201
        rep_id = rep_res.get_json()["report"]["id"]
        pdf_res = c.get(f"/api/v1/milestone-agent/projects/{pid}/reports/{rep_id}/pdf")
        assert pdf_res.status_code == 200
        assert pdf_res.data.startswith(b"%PDF-")

    # 9. Simulate app restart (fresh test client & session) -> verify full MongoDB persistence
    with flask_app.test_client() as fresh_client:
        with fresh_client.session_transaction() as sess:
            sess["user_id"] = str(student_oid)
        ov_res = fresh_client.get(f"/api/v1/milestone-agent/projects/{pid}/overview")
        assert ov_res.status_code == 200
        ov = ov_res.get_json()
        assert ov["project"]["expected_outcome"] == "Working planner tested end to end."
        assert len(ov["project"]["members"]) == 2
        assert len(ov["milestones"]) == 2
        assert len(ov["reports"]) == 1

