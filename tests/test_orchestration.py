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
        self.tool = None  # (name, arguments) to call an analysis instead of SQL
        self.finding = "West leads."
        self.fail = {}  # tier -> exception

    def __call__(self, messages, tools, tier):
        self.calls.append((tier, messages, tools))
        if tier in self.fail:
            raise self.fail[tier]
        if tier == "light":
            name, arguments = self.tool or ("run_sql_query", {"query": self.sql})
            call = {"name": name, "arguments": arguments}
            return {"content": None, "tool_calls": [call] if self.tool or self.sql else []}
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
    assert 0 <= body["seconds"] < 60  # how long the whole answer took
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


def test_at_most_20_rows_reach_the_model(model, session):
    model.sql = "SELECT * FROM data"
    result = ask(session).json()["result"]
    assert result["row_count"] == 50000 and len(result["rows"]) == 1000
    payload = json.loads(model.calls[1][1][1]["content"])
    assert payload["rows_sent"] == len(payload["rows"]) == 20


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
    assert body["validation"] == "warn" and body["finding"] == "It ran and returned no rows."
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


def test_the_planner_is_offered_every_tool_and_no_source_or_method(model, session):
    ask(session)
    offered = model.calls[0][2]
    assert [t["function"]["name"] for t in offered] == list(graph.offered(QUESTION))
    assert len(offered) == 8
    properties = {p for t in offered for p in t["function"]["parameters"]["properties"]}
    assert properties == {"query", "columns", "x", "y", "column"}
    assert len(json.dumps(offered)) < 2500  # each question pays for these


def test_most_correlated_columns(model, session):
    model.tool = ("compute_correlation_matrix", {})

    body = ask(session, "what columns are most correlated?").json()

    assert validate_response(body) == []
    assert body["validation"] == "pass" and body["tool"] == "compute_correlation_matrix"
    assert body["method_citation"].startswith("I used Spearman correlation for every pair")
    assert "D'Agostino-Pearson" in body["method_citation"]
    assert "derived again" in body["validation_note"]
    assert body["checks"]["checked"] > 0 and body["checks"]["discrepancies"] == []
    (matrix,) = body["tables"]
    columns = matrix["columns"][1:]
    expected = pd.read_csv(CSV)[columns].corr(method="spearman").to_numpy()
    assert [row[1:] for row in matrix["rows"]] == [
        pytest.approx(list(r), rel=1e-9) for r in expected
    ]
    assert "corr(method=" in body["code"]


@pytest.mark.parametrize(
    "tool, arguments",
    [
        ("describe_dataset", {}),
        ("detect_outliers", {"columns": ["revenue"]}),
        ("compute_correlation", {"x": "units_sold", "y": "revenue"}),
        ("analyse_distribution", {"column": "revenue"}),
        ("analyse_categorical", {"column": "region"}),
    ],
)
def test_every_analysis_is_reachable(model, session, tool, arguments):
    model.tool = (tool, arguments)
    body = ask(session, "tell me about it").json()
    assert validate_response(body) == []
    assert body["validation"] == "pass" and body["result"]["row_count"] > 0
    assert body["tool"] == tool and "import pandas" in body["code"]
    assert [tier for tier, _, _ in model.calls] == ["light"]  # the finding is written by rule
    assert body["finding_by_rule"] is True and body["finding_by_model"] is False


@pytest.mark.parametrize(
    "question, method", [("find outliers", "iqr"), ("outliers by Z-score please", "zscore")]
)
def test_the_users_words_choose_the_outlier_method(model, session, question, method):
    model.tool = ("detect_outliers", {"method": "zscore" if method == "iqr" else "iqr"})
    body = ask(session, question).json()
    assert body["arguments"] == {"method": method}


def test_a_model_cannot_choose_the_source(model, session):
    model.tool = ("describe_dataset", {"dataset_id": "other", "database": "x.db", "table": "t"})
    body = ask(session).json()
    assert body["validation"] == "pass" and body["arguments"] == {}


@pytest.mark.parametrize("tool", [("drop_everything", {}), ("analyse_distribution", {})])
def test_unknown_tool_or_missing_argument(model, session, tool):
    model.tool = tool
    assert ask(session).status_code == 422


def test_an_analysis_of_the_wrong_column_fails_plainly(model, session):
    model.tool = ("analyse_distribution", {"column": "region"})
    body = ask(session).json()
    assert body["validation"] == "fail" and body["result"] is None
    assert body["finding"] == "The analysis could not be run: 'region' is not a numeric column."
    assert validate_response(body) == []


def test_history_names_the_tool(model, session):
    model.tool = ("analyse_categorical", {"column": "region"})
    ask(session, "first")
    ask(session, "second")
    planner = [messages for tier, messages, _ in model.calls if tier == "light"][-1]
    assert planner[2]["content"] == 'Tool used: analyse_categorical {"column": "region"}'


def test_distribution_of_revenue(model, session):
    body = ask(session, "show me the distribution of revenue").json()

    assert model.calls == []  # a fixed meaning: routed by rule, finding written by rule

    assert validate_response(body) == [] and body["validation"] == "pass"
    assert [chart["kind"] for chart in body["charts"]] == ["histogram", "box"]
    histogram = body["charts"][0]["figure"]
    assert histogram["layout"]["xaxis"]["title"]["text"] == "revenue"
    assert histogram["layout"]["yaxis"]["title"]["text"] == "Count"
    assert sum(histogram["data"][0]["y"]) == 50000
    assert "charts" in body["validation_note"]
    assert len(json.dumps(body)) < 150_000


def test_why_this_method_is_answered_from_the_last_answer_without_the_model(model, session):
    model.tool = ("compute_correlation_matrix", {})
    first = ask(session, "what columns are most correlated?").json()
    calls = len(model.calls)

    body = ask(session, "why did you apply Pearson test for correlation?").json()

    assert len(model.calls) == calls  # no model call
    assert validate_response(body) == []
    assert first["method_citation"] in body["finding"] and body["finding_by_model"] is False
    assert body["method_citation"] == first["method_citation"]
    assert body["result"] is None and body["charts"] == [] and body["sections"] is None


def test_why_about_a_method_goes_to_the_model_and_why_about_the_data_is_refused(model, session):
    assert ask(session, "why did you use Spearman?").status_code == 200  # nothing to explain yet
    assert len(model.calls) == 2
    assert ask(session, "why is revenue lower in the north?").status_code == 422
    assert len(model.calls) == 2  # a cause is never asked of a model


@pytest.mark.parametrize("question", ["why spearson coeff?", "why pearson coefficient used?"])
def test_why_after_a_full_eda_explains_the_correlation_method(model, session, question):
    ask(session, "perform EDA on this dataset")

    body = ask(session, question).json()

    assert model.calls == []
    assert "Spearman correlation for every pair because" in body["finding"]
    assert body["finding_by_rule"] is False and body["sections"] is None


@pytest.mark.parametrize("question", ["you used spearman or pearson", "was it Spearman?"])
def test_a_bare_method_name_asks_about_the_last_answer(model, session, question):
    ask(session, "what columns are most correlated?")

    body = ask(session, question).json()

    assert model.calls == [] and "Spearman correlation" in body["finding"]


def test_a_method_name_with_a_column_is_still_a_data_question(model, session):
    ask(session, "what columns are most correlated?")
    model.tool = ("compute_correlation", {"x": "units_sold", "y": "revenue"})

    body = ask(session, "pearson correlation of units_sold and revenue").json()

    assert body["tool"] == "compute_correlation"


@pytest.mark.parametrize("question", ["which correlation it used", "what test did you run?"])
def test_which_method_questions_are_answered_from_the_last_answer(model, session, question):
    ask(session, "do EDA")

    body = ask(session, question).json()

    assert model.calls == [] and "Spearman correlation" in body["finding"]
    assert body["sections"] is None


def test_data_preparation_tools_are_offered_only_for_such_questions():
    ordinary, prep = graph.offered("total revenue by region"), graph.offered(
        "fix the missing values"
    )
    assert len(ordinary) == 8 and len(prep) == 13
    assert "create_features" not in ordinary and "create_features" in prep
    assert len(json.dumps(list(ordinary.values()))) < 2500
    assert "encode_categorical" in graph.prompt_for(
        "encode this"
    ) and "encode_categorical" not in graph.prompt_for(QUESTION)
