import pytest

from services.agents import pipeline_orchestrator
from services.agents.usage_tracker import AgentResult


def project_payload(duration=2):
    return {
        "title": "Campus energy study",
        "problem_statement": "Forecast campus energy demand.",
        "domain": "Sustainability",
        "target_duration_weeks": duration,
        "team_size": 2,
        "student_skills": ["Python"],
    }


def test_project_pipeline_returns_all_agent_outputs_and_normalizes_milestones(
    monkeypatch,
):
    monkeypatch.setattr(
        pipeline_orchestrator,
        "assess_feasibility",
        lambda _context: {"feasibility_score": 80},
    )
    monkeypatch.setattr(
        pipeline_orchestrator,
        "define_scope",
        lambda _context: {"objective": "Build a usable prototype"},
    )
    monkeypatch.setattr(
        pipeline_orchestrator,
        "recommend_technology",
        lambda _context: {"recommendations": []},
    )
    monkeypatch.setattr(
        pipeline_orchestrator,
        "plan_milestones",
        lambda _context: {
            "weeks": [
                {"week_number": 9, "phase_name": f"Phase {week}", "status": "adjusted"}
                for week in range(1, 3)
            ]
        },
    )
    monkeypatch.setattr(
        pipeline_orchestrator,
        "assess_risks",
        lambda _context: {"risks": [{"title": "Data availability"}]},
    )

    result = pipeline_orchestrator.generate_project_plan(project_payload())

    assert result["feasibility"]["objective"] == "Build a usable prototype"
    assert result["risk_assessment"]["risks"][0]["title"] == "Data availability"
    assert [week["week_number"] for week in result["timeline"]["weeks"]] == [1, 2]
    assert [week["status"] for week in result["timeline"]["weeks"]] == [
        "pending",
        "pending",
    ]


def test_project_pipeline_rejects_a_plan_with_the_wrong_duration(monkeypatch):
    monkeypatch.setattr(
        pipeline_orchestrator,
        "assess_feasibility",
        lambda _context: {},
    )
    monkeypatch.setattr(
        pipeline_orchestrator, "define_scope", lambda _context: {}
    )
    monkeypatch.setattr(
        pipeline_orchestrator,
        "recommend_technology",
        lambda _context: {},
    )
    monkeypatch.setattr(
        pipeline_orchestrator,
        "plan_milestones",
        lambda _context: {"weeks": [{"week_number": 1}]},
    )
    monkeypatch.setattr(
        pipeline_orchestrator, "assess_risks", lambda _context: {"risks": []}
    )

    with pytest.raises(RuntimeError, match="requested number of weeks"):
        pipeline_orchestrator.generate_project_plan(project_payload(duration=2))


def test_project_pipeline_aggregates_usage_from_each_agent(monkeypatch):
    def result(payload, agent_name):
        return AgentResult(
            payload,
            [
                {
                    "agent_name": agent_name,
                    "prompt_tokens": 10,
                    "output_tokens": 4,
                    "total_tokens": 14,
                    "last_model": "gemini-test",
                }
            ],
        )

    monkeypatch.setattr(
        pipeline_orchestrator,
        "assess_feasibility",
        lambda _context: result({"feasibility_score": 80}, "feasibility"),
    )
    monkeypatch.setattr(
        pipeline_orchestrator,
        "define_scope",
        lambda _context: result({"objective": "Build a prototype"}, "scope"),
    )
    monkeypatch.setattr(
        pipeline_orchestrator,
        "recommend_technology",
        lambda _context: result({"recommendations": []}, "technology"),
    )
    monkeypatch.setattr(
        pipeline_orchestrator,
        "plan_milestones",
        lambda _context: result(
            {
                "weeks": [
                    {"week_number": week, "phase_name": f"Phase {week}"}
                    for week in range(1, 3)
                ]
            },
            "milestone_planner",
        ),
    )
    monkeypatch.setattr(
        pipeline_orchestrator,
        "assess_risks",
        lambda _context: result({"risks": []}, "risk_assessment"),
    )

    plan = pipeline_orchestrator.generate_project_plan(project_payload())

    assert plan.usage["prompt_tokens"] == 50
    assert plan.usage["output_tokens"] == 20
    assert plan.usage["total_tokens"] == 70
    assert plan.usage["calls_count"] == 5
    assert {entry["agent_name"] for entry in plan.usage_entries} == {
        "feasibility",
        "scope",
        "technology",
        "milestone_planner",
        "risk_assessment",
    }
