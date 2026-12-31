"""Configuration errors must precede any CSV processing, paid work or streaming response."""
import asyncio

import pytest
from fastapi import HTTPException

from routers import pipeline
from services import agents


@pytest.fixture
def no_anthropic(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "  ")
    monkeypatch.delenv("CLAUDE_API_KEY", raising=False)
    monkeypatch.setattr("dotenv.dotenv_values", lambda path: {})


@pytest.mark.parametrize("route", ["upload", "stream", "json"])
def test_missing_anthropic_key_stops_before_reading_input(no_anthropic, route):
    with pytest.raises(HTTPException) as error:
        if route == "json":
            pipeline.run_pipeline_json(None, None)
        elif route == "upload":
            asyncio.run(pipeline.run_pipeline_upload(None, None))
        else:
            asyncio.run(pipeline.run_pipeline_stream(None, None))
    assert error.value.status_code == 500
    assert "ANTHROPIC_API_KEY" in error.value.detail


def test_key_alias_and_openai_requirement(no_anthropic, monkeypatch):
    monkeypatch.setattr("dotenv.dotenv_values", lambda path: {"CLAUDE_API_KEY": "test"})
    pipeline._require_model_keys()
    monkeypatch.setattr(agents.settings, "openai_api_key", " ")
    assert agents.missing_model_keys() == ["OPENAI_API_KEY"]


def test_preflight_follows_configured_models(no_anthropic, monkeypatch):
    monkeypatch.setattr(agents, "AGENT_MODELS", {"analysis": "local:model", "email_judge": "openai:gpt-6-luna"})
    pipeline._require_model_keys()
    monkeypatch.setitem(agents.AGENT_MODELS, "analysis_judge", "anthropic:claude-haiku-5-5")
    assert "ANTHROPIC_API_KEY" in agents.missing_model_keys()[0]
