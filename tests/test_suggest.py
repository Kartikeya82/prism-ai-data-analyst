"""'Did you mean ...?' for a question with a typing slip."""

import pytest
from fastapi.testclient import TestClient

from backend.db import sqlite
from backend.main import app
from orchestration.suggest import suggest

client = TestClient(app, base_url="http://localhost")
SCHEMA = {
    "columns": [
        {"name": "revenue", "type": "numeric"},
        {"name": "region", "type": "categorical"},
        {"name": "returned", "type": "boolean"},
    ]
}


@pytest.mark.parametrize(
    "typed, meant",
    [
        ("hy did you use that method?", "why did you use that method"),
        ("why did u use that methd", "why did you use that method"),
        ("predict revenu", "predict revenue"),
        ("show the distribtion of revenue", "show the distribution of revenue"),
        ("clean the dataste", "clean the dataset"),
        (
            "is there a signficant difference in revenue between region",
            "is there a significant difference in revenue between region",
        ),
    ],
)
def test_a_slip_is_matched_to_what_prism_understands(typed, meant):
    assert suggest(typed, SCHEMA) == meant


@pytest.mark.parametrize(
    "question", ["why did you use that method", "banana pancakes recipe", "what is the weather", ""]
)
def test_nothing_is_suggested_for_a_correct_or_unrelated_question(question):
    assert suggest(question, SCHEMA) is None


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")


def test_the_api_returns_the_suggestion_when_the_question_cannot_be_read(store, monkeypatch):
    from orchestration import graph

    def nothing(state):
        raise graph.NoQuery

    monkeypatch.setattr(graph, "run", nothing)
    made = client.post(
        "/datasets/upload", files={"file": ("d.csv", b"revenue,region\n1,a\n2,b\n3,a\n")}
    )
    session = client.post("/sessions", json={"dataset_id": made.json()["dataset_id"]}).json()[
        "session_id"
    ]
    typo = client.post(f"/sessions/{session}/message", json={"message": "predict revenu"})
    assert typo.status_code == 422 and typo.json()["suggestion"] == "predict revenue"
    assert "Did you mean" in typo.json()["detail"]
    other = client.post(f"/sessions/{session}/message", json={"message": "banana pancakes recipe"})
    assert other.status_code == 422 and "suggestion" not in other.json()
