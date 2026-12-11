"""Gemini factory: every agent calls Gemini at LLM_LOCATION with retries (offline)."""

from app import config
from app.agent_repo.models import gemini


def test_gemini_uses_llm_location_and_retries():
    model = gemini()
    assert model.model == config.DEFAULT_LLM_MODEL
    assert model.client_kwargs["location"] == config.LLM_LOCATION
    assert model.retry_options.attempts == 5
    assert gemini("gemini-other").model == "gemini-other"


def test_client_is_built_for_llm_location():
    assert gemini().api_client._api_client.location == config.LLM_LOCATION
