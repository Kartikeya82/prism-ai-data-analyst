"""The model menu: models a user adds are stored privately, checked before use, and never shown back."""

import pytest
from fastapi.testclient import TestClient

from backend.db import sqlite
from backend.main import app
from orchestration.llm import custom, provider

client = TestClient(app, base_url="http://localhost")
GOOD = {
    "name": "My model",
    "base_url": "https://api.example.com/v1",
    "model": "vendor/model-1",
    "api_key": "sk-secret-1234567890",
}


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")
    monkeypatch.delenv("LLM_TIER2_PROVIDER", raising=False)
    monkeypatch.setenv("LLM_TIER2_PROVIDER", "groq")


def test_the_env_models_are_listed_by_default():
    state = client.get("/models").json()
    assert [t["tier"] for t in state["tiers"]] == ["light", "reasoning"]
    assert state["tiers"][0]["source"] == ".env" and state["tiers"][0]["provider"] == "groq"
    assert state["models"] == []


def test_adding_a_model_never_sends_the_key_back():
    added = client.post("/models", json=GOOD)
    assert added.status_code == 200
    assert "sk-secret" not in added.text and added.json()["models"][0]["key_hint"] == "…7890"
    assert "sk-secret" not in client.get("/models").text
    assert (
        custom.get(added.json()["models"][0]["id"])["key"] == GOOD["api_key"]
    )  # kept for the backend only


@pytest.mark.parametrize(
    "change, message",
    [
        ({"base_url": "http://api.example.com/v1"}, "https://"),
        ({"base_url": "ftp://x.example.com"}, "https://"),
        ({"base_url": "https://user:pw@api.example.com"}, "https://"),
        ({"model": "has space"}, "no spaces"),
        ({"name": ""}, "name"),
        ({"api_key": ""}, "needs an API key"),
        ({"base_url": "https://openrouter.ai/api/v1", "model": "vendor/paid-model"}, ":free"),
    ],
)
def test_bad_models_are_refused(change, message):
    response = client.post("/models", json={**GOOD, **change})
    assert response.status_code == 422 and message in response.json()["detail"]


def test_a_model_on_this_computer_needs_no_key():
    ok = client.post(
        "/models", json={**GOOD, "base_url": "http://localhost:11434/v1", "api_key": ""}
    )
    assert ok.status_code == 200 and ok.json()["models"][0]["key_hint"] == "none"


def test_using_a_model_is_tested_first_and_a_failure_changes_nothing(monkeypatch):
    model_id = client.post("/models", json=GOOD).json()["models"][0]["id"]

    def refuse(record, tier):
        raise ValueError("This model did not call a tool, so it cannot pick Prism's tools.")

    monkeypatch.setattr(provider, "check", refuse)
    bad = client.post("/models/use", json={"tier": "light", "id": model_id})
    assert bad.status_code == 422 and "cannot pick" in bad.json()["detail"]
    assert client.get("/models").json()["tiers"][0]["source"] == ".env"

    monkeypatch.setattr(provider, "check", lambda record, tier: None)
    good = client.post("/models/use", json={"tier": "reasoning", "id": model_id}).json()
    reasoning = next(t for t in good["tiers"] if t["tier"] == "reasoning")
    assert (
        reasoning["source"] == "added"
        and reasoning["model"] == "vendor/model-1"
        and reasoning["key_set"]
    )
    assert provider.provider_for("reasoning") == (
        "vendor/model-1",
        "https://api.example.com/v1",
        f"custom:{model_id}",
    )
    assert provider.provider_for("light")[2] != f"custom:{model_id}"  # the other tier is untouched


def test_going_back_to_env_and_deleting(monkeypatch):
    monkeypatch.setattr(provider, "check", lambda record, tier: None)
    model_id = client.post("/models", json=GOOD).json()["models"][0]["id"]
    client.post("/models/use", json={"tier": "light", "id": model_id})
    back = client.post("/models/use", json={"tier": "light", "id": None}).json()
    assert back["tiers"][0]["source"] == ".env"
    client.post("/models/use", json={"tier": "light", "id": model_id})
    gone = client.delete(f"/models/{model_id}").json()
    assert (
        gone["models"] == [] and gone["tiers"][0]["source"] == ".env"
    )  # a deleted model is no longer used


def test_check_calls_the_added_model_and_reports_a_model_without_tools(monkeypatch):
    record = custom.add(**{k: GOOD[k] for k in ("name", "base_url", "model")}, key=GOOD["api_key"])
    calls = []

    def fake(model, base_url, key_env, messages, tools, tier):
        calls.append((model, base_url, bool(tools)))
        return {"content": "ok", "tool_calls": []}

    monkeypatch.setattr(provider, "_call", fake)
    provider.check(record, "reasoning")
    assert calls == [("vendor/model-1", "https://api.example.com/v1", False)]
    with pytest.raises(ValueError, match="did not call a tool"):
        provider.check(record, "light")


def test_requests_from_other_websites_are_refused():
    assert (
        client.post("/models", json=GOOD, headers={"Origin": "https://evil.example"}).status_code
        == 403
    )
