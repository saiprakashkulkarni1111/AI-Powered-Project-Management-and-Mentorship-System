from types import SimpleNamespace

import mongomock

from services.agents.usage_tracker import (
    AgentResult,
    empty_token_usage,
    record_token_usage_entries,
    usage_entry_from_response,
)


def test_usage_metadata_extracts_google_token_counts_and_model():
    response = SimpleNamespace(
        usage_metadata=SimpleNamespace(
            prompt_token_count=15,
            candidates_token_count=8,
            total_token_count=23,
        )
    )

    entry = usage_entry_from_response(response, "gemini-test", "documentation")

    assert entry == {
        "agent_name": "documentation",
        "prompt_tokens": 15,
        "output_tokens": 8,
        "total_tokens": 23,
        "last_model": "gemini-test",
    }


def test_agent_result_preserves_payload_and_aggregates_usage():
    result = AgentResult(
        {"weeks": []},
        [
            {
                "agent_name": "milestone_planner",
                "prompt_tokens": 20,
                "output_tokens": 10,
                "total_tokens": 30,
                "last_model": "gemini-test",
            },
            {
                "agent_name": "risk_assessment",
                "prompt_tokens": 12,
                "output_tokens": 6,
                "total_tokens": 18,
                "last_model": "gemini-test",
            },
        ],
    )

    assert result == {"weeks": []}
    assert result.usage == {
        **empty_token_usage(),
        "prompt_tokens": 32,
        "output_tokens": 16,
        "total_tokens": 48,
        "calls_count": 2,
        "last_model": "gemini-test",
    }


def test_record_token_usage_atomically_increments_project_and_logs_calls():
    client = mongomock.MongoClient()
    db = client.aetheris
    project_id = db.projects.insert_one(
        {"token_usage": empty_token_usage()}
    ).inserted_id
    entries = [
        {
            "agent_name": "mentor_checkin",
            "prompt_tokens": 10,
            "output_tokens": 5,
            "total_tokens": 15,
            "last_model": "gemini-first",
        },
        {
            "agent_name": "milestone_planner",
            "prompt_tokens": 20,
            "output_tokens": 9,
            "total_tokens": 29,
            "last_model": "gemini-second",
        },
    ]

    usage = record_token_usage_entries(db, project_id, entries)

    assert usage["prompt_tokens"] == 30
    assert usage["output_tokens"] == 14
    assert usage["total_tokens"] == 44
    assert usage["calls_count"] == 2
    assert usage["last_model"] == "gemini-second"
    assert usage["last_updated_at"] is not None
    assert db.token_usage_logs.count_documents({"project_id": project_id}) == 2
    assert {
        entry["agent_name"]
        for entry in db.token_usage_logs.find({"project_id": project_id})
    } == {"mentor_checkin", "milestone_planner"}
    client.close()
