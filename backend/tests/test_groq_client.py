from unittest.mock import Mock

import pytest
from pydantic import BaseModel

from services.agents import gemini_client


class AgentOutput(BaseModel):
    result: str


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

    client = Mock()
    client.models.generate_content.return_value = Mock(
        parsed=AgentOutput(result="structured response"),
        text=None,
    )
    monkeypatch.setattr(gemini_client.genai, "Client", Mock(return_value=client))

    result = gemini_client.run_structured_agent(
        "Return a structured response.",
        {"prompt": "test"},
        AgentOutput,
        model_override=model_override,
    )

    assert result == {"result": "structured response"}
    call = client.models.generate_content.call_args
    assert call.kwargs["model"] == expected_model
    assert call.kwargs["config"]["response_mime_type"] == "application/json"
    assert call.kwargs["config"]["response_json_schema"] == AgentOutput.model_json_schema()
