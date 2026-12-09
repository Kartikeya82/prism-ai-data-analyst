from pathlib import Path

import pytest

from backend.data.schema import detect_schema
from orchestration import graph
from orchestration.response import findings
from orchestration.routing import route
from tests.test_orchestration import SQL, ask, model, session  # noqa: F401  (fixtures)

SCHEMA = detect_schema(Path(__file__).parent.parent / "data" / "retail_sales.csv")


@pytest.mark.parametrize(
    "question, expected",
    [
        ("perform EDA on this dataset", ("run_full_eda", {})),
        ("Run a full EDA", ("run_full_eda", {})),
        ("exploratory data analysis", ("run_full_eda", {})),
        ("describe the dataset", ("describe_dataset", {})),
        ("summary statistics", ("describe_dataset", {})),
        ("what columns are most correlated?", ("compute_correlation_matrix", {})),
        ("show the correlation matrix", ("compute_correlation_matrix", {})),
        ("find outliers", ("detect_outliers", {})),
        ("outliers in revenue", ("detect_outliers", {"columns": ["revenue"]})),
        ("show me the distribution of revenue", ("analyse_distribution", {"column": "revenue"})),
        ("distribution of Units Sold", ("analyse_distribution", {"column": "units_sold"})),
        ("value counts of region", ("analyse_categorical", {"column": "region"})),
        (
            "correlation between units_sold and revenue",
            ("compute_correlation", {"x": "units_sold", "y": "revenue"}),
        ),
    ],
)
def test_fixed_questions_are_routed(question, expected):
    assert route(question, SCHEMA) == expected


@pytest.mark.parametrize(
    "question",
    [
        "show me revenue by region",
        "outliers in revenue for the North region",
        "distribution of revenue by region",
        "distribution of region",  # not numeric
        "distribution of nonsense",
        "value counts of revenue",  # not categorical
        "correlation between revenue and revenue",
        "correlation between region and revenue",
        "perform EDA on this dataset and then plot sales",
        "what are the top 5 correlated columns",
        "and the outliers?",  # a follow-up
        "why did you use Spearman?",
        "describe the dataset for 2024",
    ],
)
def test_anything_else_goes_to_the_model(question):
    assert route(question, SCHEMA) is None


def test_a_routed_question_makes_no_model_call(model, session):  # noqa: F811
    body = ask(session, "perform EDA on this dataset").json()
    assert body["tool"] == "run_full_eda" and body["validation"] == "pass"
    assert body["finding_by_rule"] is True and model.calls == []


def test_the_zscore_words_still_choose_the_method_on_a_routed_question(
    model, session
):  # noqa: F811
    assert ask(session, "find outliers").json()["arguments"] == {"method": "iqr"}


def test_a_repeated_question_reuses_the_plan_but_runs_the_query_again(model, session):  # noqa: F811
    first = ask(session, "show me revenue by region please").json()
    again = ask(session, "Show me  revenue by region please").json()
    plans = [tier for tier, _, _ in model.calls].count("light")
    assert plans == 1  # the second time, the plan came from memory
    assert [tier for tier, _, _ in model.calls].count("reasoning") == 1  # and so did the finding
    assert again["result"] == first["result"] and again["validation"] == "pass"


def test_a_different_schema_or_history_misses_the_cache(model, session):  # noqa: F811
    ask(session, "show me totals please")  # names no column, so earlier turns matter
    ask(session, "something else entirely")
    ask(session, "show me totals please")  # the history now differs
    assert [tier for tier, _, _ in model.calls].count("light") == 3
    assert len(graph.PLANS) == 3
    ask(session, "revenue by region")
    ask(session, "revenue by region and then it")  # a follow-up word: not shared
    assert len(graph.PLANS) == 5


def test_a_single_value_sql_result_is_worded_by_rule_and_the_rest_by_the_model(
    model, session
):  # noqa: F811
    model.sql = "SELECT SUM(revenue) AS total FROM data"
    one = ask(session, "total revenue please").json()
    assert one["finding_by_rule"] is True and one["finding"].startswith("total: ")
    model.sql = SQL
    many = ask(session, "revenue by region please").json()
    assert many["finding_by_model"] is True


def test_written_findings_state_only_what_the_output_has():
    out = {"x": "a", "y": "b", "r": 0.91234, "n": 49500, "method": "spearman"}
    sentence = findings.finding("compute_correlation", out)
    assert sentence == "a and b: Spearman r = 0.912 over 49,500 rows."
    assert not {"significant", "causes", "because"} & set(sentence.lower().split())
    assert findings.finding("run_sql_query", {}) is None


@pytest.mark.parametrize(
    "question",
    [
        "any missing values?",
        "are there missing values in the data",
        "show duplicates",
        "do we have duplicate rows",
        "check for null values",
    ],
)
def test_missing_and_duplicate_questions_go_to_the_data_quality_check(question):
    assert route(question, {"columns": [], "row_count": 1})[0] == "detect_issues"


def test_a_scatter_plot_request_goes_to_the_correlation_tool_with_its_scatter():
    schema = {
        "columns": [
            {"name": "units_sold", "type": "numeric"},
            {"name": "revenue", "type": "numeric"},
            {"name": "region", "type": "categorical"},
        ],
        "row_count": 5,
    }
    want = ("compute_correlation", {"x": "units_sold", "y": "revenue"})
    assert route("scatter plot of units sold vs revenue", schema) == want
    assert route("show me a scatter plot of units_sold against revenue", schema) == want
    assert route("scatter plot of revenue vs region", schema) is None  # not two numbers


@pytest.mark.parametrize(
    "question",
    [
        "generate a report",
        "Generate a report for this",
        "make a full report on this data",
        "create a detailed report of the dataset",
        "give me a report",
        "show me a report about my file",
    ],
)
def test_a_request_for_a_report_runs_the_full_eda(question):
    assert route(question, SCHEMA) == ("run_full_eda", {})


@pytest.mark.parametrize(
    "question", ["generate a report on revenue", "write a report on revenue by region", "report"]
)
def test_a_report_about_something_specific_is_left_to_the_model(question):
    assert route(question, SCHEMA) is None
