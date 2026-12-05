from services.agents.feasibility_scope_agent import assess_feasibility, define_scope
from services.agents.milestone_planner_agent import plan_milestones
from services.agents.risk_mitigation_agent import assess_risks
from services.agents.tech_stack_agent import recommend_technology


def generate_project_plan(payload: dict) -> dict:
    context = {
        "title": payload["title"],
        "problem_statement": payload["problem_statement"],
        "domain": payload["domain"],
        "target_duration_weeks": payload["target_duration_weeks"],
        "team_size": payload["team_size"],
        "student_skills": payload["student_skills"],
    }

    feasibility = assess_feasibility(context)
    scope = define_scope({**context, "feasibility": feasibility})
    tech_stack = recommend_technology({**context, "scope": scope})
    timeline = plan_milestones({**context, "scope": scope, "tech_stack": tech_stack})
    risk_assessment = assess_risks(
        {**context, "scope": scope, "tech_stack": tech_stack, "timeline": timeline}
    )
    if len(timeline["weeks"]) != payload["target_duration_weeks"]:
        raise RuntimeError(
            "The milestone planner did not return the requested number of weeks. Please retry."
        )
    for week_number, week in enumerate(timeline["weeks"], start=1):
        week["week_number"] = week_number
        week["status"] = "pending"
    feasibility.update(scope)

    return {
        "feasibility": feasibility,
        "tech_stack": tech_stack,
        "timeline": timeline,
        "risk_assessment": risk_assessment,
    }