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


def test_a_bare_request_for_a_graph_gets_a_suggestion():
    from orchestration.suggest import suggest

    schema = {
        "columns": [
            {"name": "order_date", "type": "datetime"},
            {"name": "region", "type": "categorical"},
            {"name": "units", "type": "numeric"},
            {"name": "revenue", "type": "numeric"},
        ]
    }
    assert suggest("generate a graph", schema) == "show total revenue by order_date"
    assert suggest("hey generate a sales graph", schema) == "show total revenue by order_date"
    schema["columns"].pop(0)
    assert suggest("plot something", schema) == "show total revenue by region"
    assert suggest("what is the total revenue", schema) is None


def test_an_unreadable_graph_request_asks_for_the_columns():
    from orchestration.suggest import graph_question

    schema = {
        "columns": [
            {"name": "order_date", "type": "datetime"},
            {"name": "revenue", "type": "numeric"},
        ]
    }
    asked = graph_question("generate a graph", schema)
    assert "revenue" in asked and "order_date" in asked and asked.startswith("Which columns")
    assert graph_question("what is the total revenue", schema) is None


@pytest.mark.parametrize(
    "question",
    [
        "generate a bar graph",
        "make a pie chart",
        "show me a line graph",
        "plot",
        "bar chart?",
        "a chart",
    ],
)
def test_a_request_to_draw_with_nothing_named_is_a_bare_graph(question):
    from orchestration.suggest import is_bare_graph

    assert is_bare_graph(question)


@pytest.mark.parametrize(
    "question",
    [
        "bar chart of revenue by region",
        "plot revenue against units",
        "show total revenue by region",
        "what is the chart type",
    ],
)
def test_a_graph_request_that_names_something_is_not_bare(question):
    from orchestration.suggest import is_bare_graph

    assert not is_bare_graph(question)


def test_a_bare_graph_request_is_asked_about_and_the_model_is_never_called(store, monkeypatch):
    from orchestration import graph

    def model(*_):
        raise AssertionError("the model must not be asked to guess a column")

    monkeypatch.setattr(graph, "run", model)
    made = client.post(
        "/datasets/upload", files={"file": ("d.csv", b"revenue,region\n1,a\n2,b\n3,a\n")}
    )
    session = client.post("/sessions", json={"dataset_id": made.json()["dataset_id"]}).json()[
        "session_id"
    ]
    got = client.post(f"/sessions/{session}/message", json={"message": "generate a bar graph"})
    assert got.status_code == 422
    assert got.json()["suggestion"] == "show total revenue by region"
    assert got.json()["detail"].startswith("Which columns should the graph use?")
