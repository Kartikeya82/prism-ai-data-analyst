"""Live tool-calling check for each tier. Skipped when the provider's key is missing."""

import os

import pytest

from orchestration.llm.provider import MissingApiKey, complete, provider_for

SQL_TOOL = {
    "type": "function",
    "function": {
        "name": "run_sql_query",
        "description": "Run a SQL query on the sales dataset (columns: region, revenue).",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
}


def _needs_key(tier):
    _, _, key_env = provider_for(tier)
    if not os.getenv(key_env):
        pytest.skip(f"{key_env} not set")


def test_tier2_returns_tool_call():
    """Only the tool-selection tier calls tools."""
    _needs_key("light")
    result = complete(
        [{"role": "user", "content": "show me total revenue by region"}], [SQL_TOOL], "light"
    )
    call = result["tool_calls"][0]
    assert call["name"] == "run_sql_query"
    assert "query" in call["arguments"]


def test_tier3_writes_a_sentence():
    """The explanation tier gets no tools, so a model without tool calling (Phi-4) can serve it."""
    _needs_key("reasoning")
    result = complete(
        [{"role": "user", "content": "In one short sentence: West has revenue 10 and East 5."}],
        [],
        "reasoning",
    )
    assert (result["content"] or "").strip() and result["tool_calls"] == []


@pytest.mark.parametrize(
    "provider, base_url, key_env",
    [
        ("groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY"),
        ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY"),
        ("openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    ],
)
def test_provider_selected_from_env(monkeypatch, provider, base_url, key_env):
    monkeypatch.setenv("LLM_TIER2_PROVIDER", provider)
    monkeypatch.setenv("LLM_TIER2_MODEL", "some-model:free")
    assert provider_for("light") == ("some-model:free", base_url, key_env)


def test_missing_key_is_named(monkeypatch):
    _, _, key_env = provider_for("light")
    monkeypatch.delenv(key_env, raising=False)
    with pytest.raises(MissingApiKey, match=key_env):
        complete([], [], "light")


def test_paid_openrouter_model_refused(monkeypatch):
    monkeypatch.setenv("LLM_TIER2_PROVIDER", "openrouter")
    monkeypatch.setenv("LLM_TIER2_MODEL", "openai/gpt-oss-120b")
    with pytest.raises(ValueError, match=":free"):
        provider_for("light")


def test_azure_builds_its_address_from_the_endpoint(monkeypatch):
    monkeypatch.setenv("LLM_TIER3_PROVIDER", "azure")
    monkeypatch.setenv("LLM_TIER3_MODEL", "Phi-4")
    monkeypatch.setenv("AZURE_PHI4_ENDPOINT", "https://demo.services.ai.azure.com/api/projects/p1")
    assert provider_for("reasoning") == (
        "Phi-4",
        "https://demo.services.ai.azure.com/openai/v1/",
        "AZURE_PHI4_KEY",
    )


def test_azure_without_an_endpoint_says_what_to_set(monkeypatch):
    monkeypatch.setenv("LLM_TIER3_PROVIDER", "azure")
    monkeypatch.setenv("AZURE_PHI4_ENDPOINT", "")
    with pytest.raises(MissingApiKey, match="AZURE_PHI4_ENDPOINT"):
        provider_for("reasoning")
