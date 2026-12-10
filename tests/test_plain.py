"""A plain-English reword of a rule-written finding, kept only if it states no new figure."""

import pytest

from orchestration import graph
from orchestration.response import plain

FINDING = "The strongest pair is units_sold and revenue: Spearman r = 0.896 over 5,000 rows."


@pytest.mark.parametrize(
    "question",
    [
        "Relationship between columns in plain english",
        "describe the correlation simply",
        "ELI5 this",
        "in layman terms",
    ],
)
def test_it_notices_a_request_for_plain_words(question):
    assert plain.asks_plain(question)


@pytest.mark.parametrize(
    "question",
    [
        "correlation matrix",
        "which columns are most correlated",
        "average revenue",
        "explain the best model",
    ],
)
def test_an_ordinary_question_is_left_alone(question):
    assert not plain.asks_plain(question)


def _says(monkeypatch, text):
    monkeypatch.setattr(
        plain, "complete", lambda messages, tools, tier: {"content": text, "tool_calls": []}
    )


def test_a_faithful_rewording_is_used(monkeypatch):
    _says(
        monkeypatch,
        "Units sold and revenue rise together: r = 0.896, where 1 would be a perfect match, across 5,000 rows.",
    )
    assert "rise together" in plain.reword("in plain english", FINDING)


def test_a_new_number_is_refused(monkeypatch):
    _says(monkeypatch, "Units sold and revenue move together; about 80% of the change is shared.")
    assert plain.reword("in plain english", FINDING) is None
    _says(
        monkeypatch, "They are linked: 0.9 over 5,000 rows."
    )  # a rounded figure is a different figure
    assert plain.reword("in plain english", FINDING) is None


def test_no_model_means_the_rule_sentence_stays(monkeypatch):
    def missing(*_):
        raise plain.MissingApiKey("no key")

    monkeypatch.setattr(plain, "complete", missing)
    assert plain.reword("in plain english", FINDING) is None


def test_the_model_gets_the_question_and_the_finding_only(monkeypatch):
    seen = []
    monkeypatch.setattr(
        plain,
        "complete",
        lambda m, t, tier: seen.append((m, t, tier)) or {"content": "ok", "tool_calls": []},
    )
    plain.reword("in plain english", FINDING)
    messages, tools, tier = seen[0]
    assert tools == [] and tier == "reasoning"
    assert FINDING in messages[1]["content"] and "in plain english" in messages[1]["content"]


def test_the_answer_flags_a_model_written_finding(monkeypatch):
    assert "plain.reword" in __import__("inspect").getsource(graph.explain_node)


def test_end_to_end_a_plain_question_gets_a_reworded_answer_with_the_same_figures(
    tmp_path, monkeypatch
):
    from pathlib import Path

    from fastapi.testclient import TestClient

    from backend.db import sqlite
    from backend.main import app

    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    csv = Path(__file__).parent.parent / "data" / "retail_sales.csv"
    client = TestClient(app, base_url="http://localhost")
    uploaded = client.post("/datasets/upload", files={"file": (csv.name, csv.read_bytes())})
    session = client.post("/sessions", json={"dataset_id": uploaded.json()["dataset_id"]}).json()[
        "session_id"
    ]
    url = f"/sessions/{session}/message"
    plain_first = client.post(url, json={"message": "what columns are most correlated?"}).json()
    assert plain_first["finding_by_rule"] and not plain_first["finding_by_model"]

    seen = []

    def model(messages, tools, tier):
        seen.append(messages[1]["content"])
        return {"content": "These two columns tend to rise together.", "tool_calls": []}

    monkeypatch.setattr(plain, "complete", model)
    # No rule reads the longer question, so a model picks the tool; stood in for, so no key is needed.
    picked = {"name": plain_first["tool"], "arguments": {}}
    monkeypatch.setattr(graph, "complete", lambda *_: {"content": "", "tool_calls": [picked]})
    asked = client.post(
        url, json={"message": "what columns are most correlated, in plain english?"}
    ).json()
    assert asked["finding"] == "These two columns tend to rise together."
    assert asked["finding_by_model"] and asked["validation"] == plain_first["validation"]
    assert asked["tool"] == plain_first["tool"] and asked["result"] == plain_first["result"]
    assert plain_first["finding"] in seen[0]  # the model saw the checked sentence
    assert "rows" not in seen[0].split("Finding:")[0]  # and no table


@pytest.mark.parametrize(
    "question",
    [
        "explain this simply",
        "Explain this simply.",
        "explain that",
        "explain it",
        "in plain english",
        "simplify",
        "what does this mean",
        "can you explain this in simple terms",
        "ELI5",
        "explain the results simply",
    ],
)
def test_a_follow_up_asking_for_plain_words_is_recognised(question):
    assert plain.asks_follow_up(question)


@pytest.mark.parametrize(
    "question",
    [
        "explain the best model",
        "explain the relationship between fields",
        "explain the difference in revenue by region",
        "revenue by region in plain english",
        "why did you use spearman",
        "what does revenue mean",
    ],
)
def test_a_new_question_is_not_taken_for_a_follow_up(question):
    assert not plain.asks_follow_up(question)


def test_end_to_end_explain_this_simply_rewords_the_last_answer_and_runs_nothing_again(
    tmp_path, monkeypatch
):
    from pathlib import Path

    from fastapi.testclient import TestClient

    from backend.db import sqlite
    from backend.main import app

    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    csv = Path(__file__).parent.parent / "data" / "retail_sales.csv"
    client = TestClient(app, base_url="http://localhost")
    uploaded = client.post("/datasets/upload", files={"file": (csv.name, csv.read_bytes())})
    session = client.post("/sessions", json={"dataset_id": uploaded.json()["dataset_id"]}).json()[
        "session_id"
    ]
    url = f"/sessions/{session}/message"
    first = client.post(url, json={"message": "what columns are most correlated?"}).json()
    monkeypatch.setattr(
        plain,
        "complete",
        lambda m, t, tier: {
            "content": "Units sold and revenue tend to go up together.",
            "tool_calls": [],
        },
    )
    again = client.post(url, json={"message": "explain this simply"})
    assert again.status_code == 200
    body = again.json()
    assert (
        body["finding"] == "Units sold and revenue tend to go up together."
        and body["finding_by_model"]
    )
    assert (
        body["result"] == first["result"] and body["charts"] == first["charts"]
    )  # the same tables and charts
    assert body["answer_id"] != first["answer_id"]

    monkeypatch.setattr(
        plain,
        "complete",
        lambda m, t, tier: {
            "content": "They move together about 95% of the time.",
            "tool_calls": [],
        },
    )
    kept = client.post(url, json={"message": "explain this simply"}).json()
    assert kept["finding"] == first["finding"] and "original" in kept["warning"]
