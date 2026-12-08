"""Simple SUM, AVG and COUNT queries are recomputed with pandas; everything else says it was not."""

import numpy as np
import pandas as pd
import pytest

from backend.data.duckdb_runner import run_frame
from backend.data.schema import typed
from backend.execution import sandbox
from orchestration.tools import sql_tool
from orchestration.validation.sql_recount import recount
from tests.test_orchestration import ask, model, session  # noqa: F401 (fixtures)

FRAME = typed(
    pd.DataFrame(
        {
            "region": ["West", "East", "West", "East", None, "North", "North"],
            "revenue": [10.5, 20.0, np.nan, 5.25, 7.0, np.nan, np.nan],
            "units": [1, 2, 3, 2, 5, 6, 6],
            "day": pd.to_datetime(["2024-01-01"] * 7),
            "paid": pd.array([True, False, True, None, True, False, True], dtype="boolean"),
        }
    )
)


def checked(query):
    return recount(query, FRAME, run_frame(query, FRAME))


@pytest.mark.parametrize(
    "query",
    [
        "SELECT SUM(revenue) FROM data",
        "SELECT region, SUM(revenue) AS total FROM data GROUP BY region ORDER BY total DESC",
        "SELECT region, AVG(units), COUNT(*), COUNT(revenue) FROM data GROUP BY region",
        "SELECT COUNT(DISTINCT region) FROM data",
        'SELECT "REGION", sum(Units) FROM data GROUP BY region',
        "SELECT SUM(units) FROM data WHERE region <> 'West'",
        "SELECT AVG(revenue) FROM data WHERE units > 1 AND revenue IS NOT NULL",
        "SELECT region, SUM(units) FROM data GROUP BY region ORDER BY 2 DESC LIMIT 2",
        "SELECT SUM(revenue), COUNT(*) FROM data WHERE units < 0",
        "SELECT COUNT(*) FROM data WHERE paid = true",
        "SELECT region, SUM(units) FROM data WHERE paid <> true GROUP BY region",
    ],
)
def test_a_correct_result_passes(query):
    verdict = checked(query)
    assert verdict["status"] == "pass" and verdict["checked_values"], verdict


@pytest.mark.parametrize(
    "query",
    [
        "SELECT * FROM data",
        "SELECT region FROM data",
        "SELECT MAX(revenue) FROM data",
        "SELECT SUM(revenue) / COUNT(*) FROM data",
        "SELECT SUM(revenue * units) FROM data",
        "SELECT SUM(revenue) FILTER (WHERE units > 1) FROM data",
        "WITH data AS (SELECT 1 AS revenue) SELECT SUM(revenue) FROM data",
        "SELECT SUM(revenue) FROM data UNION SELECT SUM(units) FROM data",
        "SELECT SUM(a.units) FROM data a JOIN data b ON a.units = b.units",
        "SELECT region, SUM(units) FROM data GROUP BY ROLLUP (region)",
        "SELECT region, SUM(units) FROM data GROUP BY region HAVING SUM(units) > 3",
        "SELECT SUM(units) FROM data WHERE region = 'West' OR units > 1",
        "SELECT SUM(units) FROM data WHERE region LIKE 'W%'",
        "SELECT SUM(units) FROM data WHERE day > '2023-01-01'",
        "SELECT SUM(units) FROM (SELECT * FROM data) AS data",
        "SELECT DISTINCT SUM(units) FROM data",
        "SELECT SUM(units) FROM data LIMIT 1 OFFSET 1",
        "SELECT day, SUM(units) FROM data GROUP BY day",
        "SELECT SUM(units) FROM data GROUP BY region",
    ],
)
def test_anything_else_is_not_recounted(query):
    assert recount(query, FRAME, run_frame(query, FRAME)) is None


def test_a_tampered_result_is_reported():
    query = "SELECT region, SUM(revenue) AS total FROM data GROUP BY region"
    output = run_frame(query, FRAME)
    output.loc[output["region"] == "West", "total"] += 1
    verdict = recount(query, FRAME, output)
    assert verdict["status"] == "fail"
    assert [d["value"] for d in verdict["discrepancies"]] == ["West.total"]


def test_a_missing_row_is_reported():
    query = "SELECT region, COUNT(*) FROM data GROUP BY region"
    assert recount(query, FRAME, run_frame(query, FRAME).iloc[1:])["status"] == "fail"


def test_a_tampered_answer_shows_a_warning_not_a_tick(model, session, monkeypatch):
    def tampered(query, frame):
        output = run_frame(query, frame)
        output["total"] = output["total"] + 1
        return output

    monkeypatch.setattr(sql_tool, "run_frame", tampered)
    # In this process, so that the stand-in above is what runs.
    monkeypatch.setattr(sandbox, "run", lambda fn, *args: {"result": fn(*args)})

    body = ask(session).json()

    assert body["validation"] == "fail" and body["checks"]["discrepancies"]
    assert "did not match" in body["validation_note"] and "did not match" in body["finding"]
    assert body["method_citation"].startswith("I ran a SQL GROUP BY query")


def test_an_answer_says_whether_it_was_recounted(model, session):
    body = ask(session).json()
    assert body["validation"] == "pass" and body["checks"]["checked"] > 0
    assert "recomputed" in body["validation_note"]

    model.sql = "SELECT MAX(revenue) AS top FROM data"
    body = ask(session, "largest revenue").json()
    assert body["validation"] == "pass" and body["checks"] is None
    assert body["validation_note"].startswith("Not recounted")
