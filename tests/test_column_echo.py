"""A warning when a column the user named is not in what ran, by rule and with no model call."""

import pytest

from orchestration import graph
from orchestration.response.echo import warning
from tests.test_orchestration import ask, model, session  # noqa: F401 (fixtures)

COLUMNS = ["id", "date", "region", "revenue", "units_sold", "unit_price", "price", "category"]


def sql(question, query):
    return warning(question, COLUMNS, "run_sql_query", {"query": query}, "model")


def test_asking_about_revenue_and_getting_quantity_warns():
    said = sql("total revenue by region", "SELECT region, SUM(units_sold) FROM data GROUP BY 1")
    assert "revenue" in said and "units_sold" in said


@pytest.mark.parametrize(
    "question, query",
    [
        ("total revenue by region", "SELECT region, SUM(Revenue) FROM data GROUP BY region"),
        ("revenue of all regions", "SELECT region, SUM(revenue) FROM data GROUP BY region"),
        ("average unit price", "SELECT AVG(unit_price) FROM data"),
        ("revenue by date", "SELECT SUM(revenue) FROM data"),
        ("show revenue and region", "SELECT * FROM data"),
        ("units sold excluding revenue", "SELECT SUM(units_sold) FROM data"),
        ("how many orders per region", "SELECT region, COUNT(*) FROM data GROUP BY region"),
        ("number of categories", "SELECT COUNT(DISTINCT category) FROM data"),
        ("how many revenue entries", "SELECT COUNT(*) FROM data"),
        ("revenue in 2024", "SELEC"),
    ],
)
def test_no_false_warning(question, query):
    assert sql(question, query) is None


def test_tools():
    chose = lambda tool, arguments: warning("look at revenue", COLUMNS, tool, arguments, "model")
    assert "revenue" in chose("analyse_distribution", {"column": "units_sold"})
    assert chose("analyse_distribution", {"column": "revenue"}) is None
    assert chose("run_full_eda", {"method": "iqr"}) is None  # uses every column
    assert chose("compare_models", {"target": "units_sold"}) is None  # features not limited
    assert chose("run_regression", {"target": "units_sold", "features": ["price"]}) is not None


def test_a_rule_route_is_not_checked():
    arguments = {"column": "units_sold"}
    assert warning("revenue", COLUMNS, "analyse_distribution", arguments, "rule") is None


def test_the_answer_carries_the_warning(model, session):
    model.sql = 'SELECT "region", SUM("units_sold") AS total FROM data GROUP BY "region"'
    body = ask(session).json()  # "show me total revenue by region"
    assert "revenue" in body["warning"] and body["validation"] == "pass"
    assert [tier for tier, _, _ in model.calls] == ["light", "reasoning"]

    model.sql = 'SELECT "region", SUM("revenue") AS total FROM data GROUP BY "region"'
    assert ask(session, "total revenue per region please").json()["warning"] is None


def test_a_table_too_wide_for_the_model_is_warned_about():
    columns = [
        {"name": f"measurement_{i:03}", "type": "numeric", "null_count": 0} for i in range(200)
    ]
    schema = {"columns": columns, "row_count": 1, "file_size": 1}

    assert "has 200 columns" in graph.too_wide(schema, "model")
    assert graph.too_wide(schema, "rule") is None
    assert graph.too_wide({**schema, "columns": columns[:5]}, "model") is None
