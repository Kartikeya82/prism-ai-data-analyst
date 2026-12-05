"""The question flow with a stand-in model; the query itself really runs."""

import json
from pathlib import Path

import httpx
import openai
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.db import sqlite
from backend.main import app
from orchestration import graph
from orchestration.llm.provider import MissingApiKey
from orchestration.response.validator import validate_response
from orchestration.tools.sql_tool import query_file

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"
QUESTION = "show me total revenue by region"
SQL = 'SELECT "region", SUM("revenue") AS total FROM data GROUP BY "region" ORDER BY total DESC'
client = TestClient(app, base_url="http://localhost")


class Model:
    def __init__(self):
        self.calls = []
        self.sql = SQL
        self.finding = "West leads."
        self.fail = {}  # tier -> exception

    def __call__(self, messages, tools, tier):
        self.calls.append((tier, messages, tools))
        if tier in self.fail:
            raise self.fail[tier]
        if tier == "light":
            call = {"name": "run_sql_query", "arguments": {"query": self.sql}}
            return {"content": None, "tool_calls": [call] if self.sql else []}
        return {"content": self.finding, "tool_calls": []}


@pytest.fixture
def model(monkeypatch):
    fake = Model()
    monkeypatch.setattr(graph, "complete", fake)
    return fake


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    upload = client.post("/datasets/upload", files={"file": (CSV.name, CSV.read_bytes())})
    dataset_id = upload.json()["dataset_id"]
    created = client.post("/sessions", json={"dataset_id": dataset_id})
    assert created.status_code == 201
    return created.json()["session_id"], dataset_id


def ask(session, message=QUESTION, **kwargs):
    return client.post(f"/sessions/{session[0]}/message", json={"message": message}, **kwargs)


def test_answers_revenue_by_region(model, session):
    body = ask(session).json()

    assert validate_response(body) == []
    assert body["validation"] == "pass" and body["finding"] == "West leads."
    assert body["finding_by_model"] is True
    assert (
        body["method_citation"]
        == "I ran a SQL GROUP BY query using DuckDB directly on your local file."
    )
    assert body["code"] == SQL
    expected = pd.read_csv(CSV).groupby("region")["revenue"].sum().to_dict()
    assert dict(body["result"]["rows"]) == pytest.approx(expected, rel=1e-9)


def test_models_never_see_the_dataset_id_or_path(model, session, tmp_path):
    ask(session)
    sent = json.dumps([[messages, tools] for _, messages, tools in model.calls])
    assert session[1] not in sent and tmp_path.name not in sent
    assert [tier for tier, _, _ in model.calls] == ["light", "reasoning"]


def test_at_most_50_rows_reach_the_model(model, session):
    model.sql = "SELECT * FROM data"
    result = ask(session).json()["result"]
    assert result["row_count"] == 50000 and len(result["rows"]) == 1000
    payload = json.loads(model.calls[1][1][1]["content"])
    assert payload["rows_sent"] == len(payload["rows"]) == 50


@pytest.mark.parametrize("sql", ["DROP TABLE data", "SELECT nope FROM data", "SELEC"])
def test_bad_query_fails_without_a_finding_call(model, session, sql):
    model.sql = sql
    body = ask(session).json()
    assert body["validation"] == "fail" and body["result"] is None and body["code"] == sql
    assert validate_response(body) == []
    assert [tier for tier, _, _ in model.calls] == ["light"]


def test_empty_result_warns(model, session):
    model.sql = "SELECT * FROM data WHERE revenue < 0"
    body = ask(session).json()
    assert body["validation"] == "warn" and body["finding"] == "The query ran and returned no rows."
    assert body["method_citation"] == "I ran a SQL query using DuckDB directly on your local file."


def rate_limited():
    request = httpx.Request("POST", "http://model")
    return openai.RateLimitError(
        "sk-secret", response=httpx.Response(429, request=request), body=None
    )


def test_finding_failure_keeps_the_result(model, session):
    model.fail["reasoning"] = rate_limited()
    body = ask(session).json()
    assert body["validation"] == "pass" and body["result"]["row_count"] == 4
    assert "rate limit" in body["finding"] and "secret" not in body["finding"]
    assert body["finding_by_model"] is False


@pytest.mark.parametrize(
    "error, status",
    [
        (rate_limited(), 429),
        (MissingApiKey("GROQ_API_KEY is not set."), 503),
        (openai.APIConnectionError(request=httpx.Request("POST", "http://model")), 502),
    ],
)
def test_planner_failures(model, session, error, status):
    model.fail["light"] = error
    response = ask(session)
    assert response.status_code == status and "secret" not in response.text


def test_no_query_from_the_model(model, session):
    model.sql = None
    assert ask(session).status_code == 422


def test_request_errors(model, session):
    assert ask(session, "   ").status_code == 422
    assert ask(("nope", None)).status_code == 404
    assert client.post("/sessions", json={"dataset_id": "nope"}).status_code == 404
    assert ask(session, headers={"Origin": "http://evil.example"}).status_code == 403
    assert model.calls == []


def test_history_keeps_the_last_three_turns(model, session):
    for i in range(5):
        ask(session, f"question {i}")
    planner = [messages for tier, messages, _ in model.calls if tier == "light"][-1]
    assert [m["content"] for m in planner if m["role"] == "user"] == [
        f"question {i}" for i in (1, 2, 3, 4)
    ]


def test_schema_prompt_fits_the_limit():
    columns = [
        {"name": f"column_number_{i}", "type": "numeric", "null_count": 1} for i in range(300)
    ]
    text = graph.schema_prompt({"columns": columns, "row_count": 10, "file_size": 1})
    body = json.loads(text)
    assert len(text) <= 2000
    assert body["omitted_columns"] + len(body["columns"]) == 300
    assert body["columns"][0] == ["column_number_0", "numeric", 10.0]


def test_rows_are_capped():
    output = query_file("SELECT * FROM data", str(CSV))
    assert len(output["rows"]) == 1000 and output["row_count"] == 50000
