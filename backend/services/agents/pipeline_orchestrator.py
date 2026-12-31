from services.agents.feasibility_scope_agent import assess_feasibility, define_scope
from services.agents.milestone_planner_agent import plan_milestones
from services.agents.risk_assessment_agent import assess_risks
from services.agents.tech_stack_agent import recommend_technology
from services.agents.usage_tracker import AgentResult


def preserve_completed_weeks(
    plan: dict, previous_weeks: list[dict], target_duration_weeks: int
) -> dict:
    weeks = plan.get("weeks")
    if not isinstance(weeks, list) or len(weeks) != target_duration_weeks:
        raise RuntimeError(
            "The milestone planner did not return the requested number of weeks. Please retry."
        )

    completed = {
        week["week_number"]: week
        for week in previous_weeks
        if week.get("status") == "completed"
        and isinstance(week.get("week_number"), int)
    }
    plan["weeks"] = [
        completed.get(week_number, {**week, "week_number": week_number})
        for week_number, week in enumerate(weeks, start=1)
    ]
    return plan


def generate_project_plan(payload: dict) -> dict:
    context = {
        "title": payload["title"],
        "problem_statement": payload["problem_statement"],
        "domain": payload["domain"],
        "target_duration_weeks": payload["target_duration_weeks"],
        "team_size": payload["team_size"],
        "student_skills": payload["student_skills"],
    }

    usage_entries = []

    def capture_usage(result):
        usage_entries.extend(getattr(result, "usage_entries", []))
        return result

    feasibility = capture_usage(assess_feasibility(context))
    scope = capture_usage(define_scope({**context, "feasibility": feasibility}))
    tech_stack = capture_usage(recommend_technology({**context, "scope": scope}))
    timeline = capture_usage(
        plan_milestones({**context, "scope": scope, "tech_stack": tech_stack})
    )
    risk_assessment = capture_usage(
        assess_risks(
            {**context, "scope": scope, "tech_stack": tech_stack, "timeline": timeline}
        )
    )
    timeline = preserve_completed_weeks(
        timeline, [], payload["target_duration_weeks"]
    )
    for week_number, week in enumerate(timeline["weeks"], start=1):
        week["week_number"] = week_number
        week["status"] = "pending"
    feasibility.update(scope)

    return AgentResult(
        {
            "feasibility": feasibility,
            "tech_stack": tech_stack,
            "timeline": timeline,
            "risk_assessment": risk_assessment,
        },
        usage_entries,
    )