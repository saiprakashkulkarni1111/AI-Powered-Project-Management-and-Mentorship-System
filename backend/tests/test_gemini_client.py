import importlib
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import httpx
import pytest
from google.genai import errors
from pydantic import BaseModel

from services.agents import gemini_client


class AgentOutput(BaseModel):
    result: str


def mock_genai_client(monkeypatch, response=None, side_effect=None):
    client = MagicMock()
    client.__enter__.return_value = client
    client.__exit__.return_value = False
    client.models.generate_content.return_value = response
    client.models.generate_content.side_effect = side_effect
    client_factory = Mock(return_value=client)
    monkeypatch.setattr(gemini_client.genai, "Client", client_factory)
    return client_factory, client


@pytest.mark.parametrize(
    ("environment_model", "model_override", "expected_model"),
    [
        (None, None, "gemini-3.5-flash-lite"),
        ("configured-model", None, "configured-model"),
        ("configured-model", "override-model", "override-model"),
    ],
)
def test_structured_agent_uses_configured_model(
    monkeypatch, environment_model, model_override, expected_model
):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    if environment_model is None:
        monkeypatch.delenv("GEMINI_MODEL", raising=False)
    else:
        monkeypatch.setenv("GEMINI_MODEL", environment_model)

    response = Mock(parsed=AgentOutput(result="structured response"), text=None)
    client_factory, client = mock_genai_client(monkeypatch, response=response)

    result = gemini_client.run_structured_agent(
        "Return a structured response.",
        {"prompt": "test"},
        AgentOutput,
        model_override=model_override,
    )

    assert result == {"result": "structured response"}
    client_factory.assert_called_once()
    assert client_factory.call_args.kwargs["api_key"] == "test-api-key"
    http_options = client_factory.call_args.kwargs["http_options"]
    assert http_options.timeout == gemini_client.REQUEST_TIMEOUT_MS
    assert http_options.retry_options.attempts == 3
    call = client.models.generate_content.call_args
    assert call.kwargs["model"] == expected_model
    assert call.kwargs["config"]["response_mime_type"] == "application/json"
    assert call.kwargs["config"]["response_json_schema"] == AgentOutput.model_json_schema()
    assert "Return a structured response." in call.kwargs["config"]["system_instruction"]
    assert json.dumps(AgentOutput.model_json_schema()) in call.kwargs["config"]["system_instruction"]
    assert "Context:" in call.kwargs["contents"]
    assert json.dumps({"prompt": "test"}) in call.kwargs["contents"]


def test_structured_agent_requires_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    client_factory = Mock()
    monkeypatch.setattr(gemini_client.genai, "Client", client_factory)

    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        gemini_client.run_structured_agent("Prompt.", {}, AgentOutput)

    client_factory.assert_not_called()


def test_audio_transcription_sends_audio_and_trims_text(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    response = Mock(
        text="  Help me plan the next milestone.  ",
        usage_metadata=SimpleNamespace(
            prompt_token_count=9,
            candidates_token_count=6,
            total_token_count=15,
        ),
    )
    client_factory, client = mock_genai_client(monkeypatch, response=response)

    transcript = gemini_client.transcribe_audio(b"fake audio", "audio/webm")

    assert transcript == "Help me plan the next milestone."
    assert transcript.usage_entry == {
        "agent_name": "voice_transcription",
        "prompt_tokens": 9,
        "output_tokens": 6,
        "total_tokens": 15,
        "last_model": gemini_client.DEFAULT_MODEL,
    }
    client_factory.assert_called_once()
    contents = client.models.generate_content.call_args.kwargs["contents"]
    audio_part = contents[1]
    assert audio_part.inline_data.mime_type == "audio/webm"
    assert audio_part.inline_data.data == b"fake audio"
    assert "Transcribe the spoken words" in contents[0]


def test_audio_transcription_requires_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    client_factory = Mock()
    monkeypatch.setattr(gemini_client.genai, "Client", client_factory)

    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        gemini_client.transcribe_audio(b"fake audio", "audio/webm")

    client_factory.assert_not_called()


def test_structured_agent_parses_json_text_when_sdk_did_not_parse(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    response = Mock(parsed=None, text='{"result":"from text"}')
    _, client = mock_genai_client(monkeypatch, response=response)

    result = gemini_client.run_structured_agent("Prompt.", {}, AgentOutput)

    assert result == {"result": "from text"}
    client.models.generate_content.assert_called_once()


def test_structured_agent_returns_google_usage_metadata(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    response = Mock(
        parsed=AgentOutput(result="tracked response"),
        text=None,
        usage_metadata=SimpleNamespace(
            prompt_token_count=37,
            candidates_token_count=12,
            total_token_count=49,
        ),
    )
    mock_genai_client(monkeypatch, response=response)

    result = gemini_client.run_structured_agent(
        "Prompt.",
        {},
        AgentOutput,
        agent_name="mentor_checkin",
    )

    assert result == {"result": "tracked response"}
    assert result.usage_entries == [
        {
            "agent_name": "mentor_checkin",
            "prompt_tokens": 37,
            "output_tokens": 12,
            "total_tokens": 49,
            "last_model": gemini_client.DEFAULT_MODEL,
        }
    ]
    assert result.usage["calls_count"] == 1


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (Mock(parsed=None, text="not JSON"), "invalid JSON"),
        (Mock(parsed=None, text=None), "empty structured response"),
        (Mock(parsed={"other": "field"}, text=None), "required schema"),
    ],
)
def test_structured_agent_rejects_invalid_responses(
    monkeypatch, response, message
):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    mock_genai_client(monkeypatch, response=response)

    with pytest.raises(RuntimeError, match=message):
        gemini_client.run_structured_agent("Prompt.", {}, AgentOutput)


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (429, "rate limit exceeded"),
        (503, "HTTP 503"),
    ],
)
def test_structured_agent_reports_api_failures(monkeypatch, status, message):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    api_error = errors.APIError(
        code=status,
        response_json={"error": {"message": "provider error"}},
    )
    mock_genai_client(monkeypatch, side_effect=api_error)

    with pytest.raises(RuntimeError, match=message):
        gemini_client.run_structured_agent("Prompt.", {}, AgentOutput)


def test_structured_agent_falls_back_after_transient_api_failure(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    transient_error = errors.APIError(
        code=504,
        response_json={"error": {"message": "gateway timeout"}},
    )
    client = MagicMock()
    client.__enter__.return_value = client
    client.__exit__.return_value = False
    client.models.generate_content.side_effect = [
        transient_error,
        Mock(parsed=AgentOutput(result="fallback response"), text=None),
    ]
    monkeypatch.setattr(
        gemini_client.genai,
        "Client",
        Mock(return_value=client),
    )

    result = gemini_client.run_structured_agent(
        "Return a structured response.",
        {"prompt": "test"},
        AgentOutput,
    )

    assert result == {"result": "fallback response"}
    models = [
        call.kwargs["model"]
        for call in client.models.generate_content.call_args_list
    ]
    assert models == ["gemini-3.8-flash", "gemini-3.5-flash-lite"]


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (httpx.ReadTimeout("timed out"), "timed out"),
        (httpx.ConnectError("connection failed"), "connect"),
    ],
)
def test_structured_agent_reports_transport_failures(monkeypatch, error, message):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key")
    mock_genai_client(monkeypatch, side_effect=error)

    with pytest.raises(RuntimeError, match=message):
        gemini_client.run_structured_agent("Prompt.", {}, AgentOutput)


@pytest.mark.parametrize(
    ("module_name", "function_name", "args", "runner_result", "expected"),
    [
        (
            "services.agents.documentation_agent",
            "generate_document",
            ({"doc_type": "synopsis"},),
            {"title": "Synopsis"},
            {"title": "Synopsis"},
        ),
        (
            "services.agents.feasibility_scope_agent",
            "assess_feasibility",
            ({"title": "Project"},),
            {"feasibility_score": 80},
            {"feasibility_score": 80},
        ),
        (
            "services.agents.feasibility_scope_agent",
            "define_scope",
            ({"title": "Project"},),
            {"objective": "Build a prototype"},
            {"objective": "Build a prototype"},
        ),
        (
            "services.agents.mentor_checkin_agent",
            "respond_to_checkin",
            ({"checkin": "weekly"},),
            {"mentor_reply": "Keep going."},
            {"mentor_reply": "Keep going."},
        ),
        (
            "services.agents.milestone_planner_agent",
            "plan_milestones",
            ({"duration": 1},),
            {"weeks": []},
            {"weeks": []},
        ),
        (
            "services.agents.risk_assessment_agent",
            "assess_risks",
            ({"title": "Project"},),
            {"risks": []},
            {"risks": []},
        ),
        (
            "services.agents.skill_assessment_agent",
            "generate_questions",
            ("Python", 1),
            {"questions": [{"q": "Question"}]},
            [{"q": "Question"}],
        ),
        (
            "services.agents.tech_stack_agent",
            "recommend_technology",
            ({"title": "Project"},),
            {"recommendations": []},
            {"recommendations": []},
        ),
    ],
)
def test_agent_wrappers_remain_connected_to_shared_client(
    monkeypatch, module_name, function_name, args, runner_result, expected
):
    module = importlib.import_module(module_name)
    runner = Mock(return_value=runner_result)
    monkeypatch.setattr(module, "run_structured_agent", runner)

    result = getattr(module, function_name)(*args)

    assert result == expected
    runner.assert_called_once()


def test_risk_output_schema_rejects_invalid_severity_and_extra_fields():
    from services.agents.models import ProjectRisk

    with pytest.raises(ValueError):
        ProjectRisk(
            title="Data access",
            category="Data",
            severity="critical",
            probability=0.7,
            early_warning_sign="No approval",
            mitigation_steps=["Request access"],
            fallback_plan="Use open data",
        )

    with pytest.raises(ValueError):
        ProjectRisk(
            title="Data access",
            category="Data",
            severity="high",
            probability=0.7,
            early_warning_sign="No approval",
            mitigation_steps=["Request access"],
            fallback_plan="Use open data",
            unsupported="not allowed",
        )
