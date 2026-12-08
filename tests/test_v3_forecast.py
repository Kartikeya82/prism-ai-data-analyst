"""Plan v3 Priority 3: forecasting and time series tests, on series whose answer is known.

`test_done_when_next_quarter_is_forecast` is the plan's "Done when" check.
"""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.analytics.timeseries import checks, forecast
from backend.analytics.timeseries.series import prepare_series
from backend.analytics.validation import timeseries_verifier as verifier
from backend.data.schema import typed_table
from backend.db import sqlite
from backend.main import app
from orchestration import graph
from orchestration.response.validator import validate_response
from orchestration.routing import time_series

client = TestClient(app, base_url="http://localhost")
RNG = np.random.default_rng(1)
T = np.arange(60)
NOISE = RNG.normal(0, 1, 200)
SEASONAL = 100 + T[:36] + 15 * np.sin(2 * np.pi * T[:36] / 12) + NOISE[:36]
WALK = 100 + np.cumsum(RNG.normal(0, 1, 120))
WAVES = 50 + np.convolve(RNG.normal(0, 1, 121), [1, 0.4], "valid")
SCHEMA = {
    "columns": [
        {"name": "order_date", "type": "datetime"},
        {"name": "region", "type": "categorical"},
        {"name": "units", "type": "numeric"},
        {"name": "revenue", "type": "numeric"},
    ]
}


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path)


def monthly(values, name="revenue") -> pd.DataFrame:
    return pd.DataFrame(
        {"month": pd.date_range("2022-01-01", periods=len(values), freq="MS"), name: values}
    )


@pytest.mark.parametrize(
    "y, season, method, seasonal, d",
    [
        (SEASONAL, 12, "holt_winters", True, 0),
        (NOISE[:30] + 10, 12, "holt_winters", False, 0),
        (WAVES, 12, "arima", False, 0),
        (WALK, 12, "arima", False, 1),
    ],
)
def test_the_method_is_chosen_by_rule(y, season, method, seasonal, d):
    plan = forecast.choose(y, season)
    assert (plan["method"], plan["seasonal"], plan["d"]) == (method, seasonal, d)


@pytest.mark.parametrize("y", [SEASONAL, NOISE[:30] + 10, WAVES, WALK])
def test_each_forecast_is_repeated_by_the_check_and_tampering_is_caught(y):
    plan = forecast.choose(y, 12)
    fitted = forecast.fit(y, plan, 4)
    tested = forecast.backtest(y, plan, 4)
    values = list(fitted["values"])

    verdict = verifier.verify_forecast(y, plan["method"], fitted["model"], values, tested)
    assert verdict["status"] == "pass", verdict["discrepancies"]

    values[1] += 1 + 0.05 * abs(values[1])
    bad = verifier.verify_forecast(y, plan["method"], fitted["model"], values, tested)
    assert [d["value"] for d in bad["discrepancies"]] == ["forecast.2"]


def test_the_tests_give_the_known_verdicts_and_match_their_checks():
    noise, walk = NOISE[:100], WALK[:100]
    sticky = np.zeros(200)
    for i in range(1, 200):
        sticky[i] = 0.8 * sticky[i - 1] + NOISE[i]
    rising = 0.5 * T + NOISE[:60]

    assert checks.adf(noise)["stationary"] and not checks.adf(walk)["stationary"]
    assert checks.ljung_box(sticky, None)["autocorrelated"]
    assert not checks.ljung_box(NOISE[100:], None)["autocorrelated"]
    assert checks.mann_kendall(rising)["direction"] == "rising"
    assert checks.mann_kendall(-rising)["direction"] == "falling"
    assert checks.mann_kendall(np.round(NOISE[:60]))["direction"] == "none"  # with ties

    for out, check, y, key in [
        (checks.adf(walk), verifier.verify_adf, walk, "statistic"),
        (checks.ljung_box(sticky, None), verifier.verify_ljung_box, sticky, "statistic"),
        (checks.mann_kendall(np.round(rising)), verifier.verify_mann_kendall, None, "tau"),
    ]:
        y = np.round(rising) if y is None else y
        assert check(y, out)["status"] == "pass", check(y, out)["discrepancies"]
        assert check(y, {**out, key: out[key] * 1.01})["status"] == "fail"


def test_order_rows_are_added_up_by_month_and_part_months_left_out():
    days = pd.date_range("2022-01-15", "2024-06-09", freq="D")
    frame = pd.DataFrame({"day": days.repeat(2), "revenue": 1.0})

    series, info = prepare_series(frame, "day", "revenue")

    assert info["frequency"] == "month" and info["aggregated"] and info["valid"]
    assert info["partial_left_out"] == ["2022-01", "2024-06"]
    assert series["2022-02"] == 56.0  # 28 days, two rows each
    assert verifier.verify_series(frame, info, series)["status"] == "pass"
    assert verifier.verify_series(frame, info, series * 1.01)["status"] == "fail"


def test_gaps_are_reported_and_nothing_is_filled_in():
    frame = monthly(np.arange(20.0)).drop(index=[5, 6])

    series, info = prepare_series(frame, "month", "revenue")

    assert len(series) == 18 and info["gap_count"] == 2 and not info["valid"]
    assert "Nothing is filled in" in info["reason"]


@pytest.mark.parametrize(
    "question, tool",
    [
        ("what will next quarter look like?", "forecast_values"),
        ("forecast revenue for the next 6 months", "forecast_values"),
        ("is revenue stationary?", "test_stationarity"),
        ("is there autocorrelation in units", "test_autocorrelation"),
        ("is there a trend in revenue?", "test_trend"),
    ],
)
def test_time_questions_are_routed_by_rule(question, tool):
    found = time_series(question, SCHEMA)
    assert found[0] == tool and found[1]["date_col"] == "order_date"


@pytest.mark.parametrize(
    "question",
    [
        "total revenue by region",
        "predict revenue",
        "predict whether an order will be returned",
        "how many orders used next day delivery",
        "which product is trending",
    ],
)
def test_other_questions_are_left_alone(question):
    assert time_series(question, SCHEMA) is None


def test_what_is_missing_is_said():
    assert "split it by region" in time_series("forecast revenue by region", SCHEMA)
    no_dates = {"columns": SCHEMA["columns"][1:]}
    assert "column of dates" in time_series("forecast revenue", no_dates)
    two = {"columns": [SCHEMA["columns"][0], *({"name": n, "type": "numeric"} for n in "ab")]}
    assert "a, b" in time_series("forecast next month", two)


def test_the_words_set_period_average_and_horizon():
    assert graph.series_options("forecast average monthly revenue for the next 2 quarters") == {
        "frequency": "M",
        "how": "mean",
        "ahead": [2, "quarter"],
    }
    assert graph.series_options("what will next quarter look like?") == {"ahead": [1, "quarter"]}


def ask(frame: pd.DataFrame, question: str) -> dict:
    content = frame.to_csv(index=False).encode()
    upload = client.post("/datasets/upload", files={"file": ("sales.csv", content)}).json()
    session = client.post("/sessions", json={"dataset_id": upload["dataset_id"]}).json()
    reply = client.post(f"/sessions/{session['session_id']}/message", json={"message": question})
    assert reply.status_code == 200, reply.text
    return reply.json()


@pytest.fixture
def no_model(monkeypatch):
    def refuse(*args):
        raise AssertionError("a time series question must not call a model")

    monkeypatch.setattr(graph, "complete", refuse)


def test_done_when_next_quarter_is_forecast(no_model):
    body = ask(monthly(SEASONAL), "what will next quarter look like?")

    assert validate_response(body) == [] and body["validation"] == "pass", body["validation_note"]
    assert len(body["result"]["rows"]) == 3  # a quarter of months
    chart = body["charts"][0]
    assert chart["kind"] == "forecast"
    band = chart["figure"]["data"][0]
    assert band["name"] == "95% range" and len(band["y"]) == 6
    assert "Holt-Winters" in body["method_citation"] and "season" in body["method_citation"]
    assert "95% range" in body["finding"] and "ETSModel" in body["code"]
    assert "not cross-checked" in body["validation_note"]


@pytest.mark.parametrize(
    "question, tool",
    [
        ("is revenue stationary?", "test_stationarity"),
        ("is revenue autocorrelated?", "test_autocorrelation"),
        ("is there a trend in revenue?", "test_trend"),
        ("is revenue a time series?", "detect_time_series"),
    ],
)
def test_each_test_answers_with_figures_checked(no_model, question, tool):
    body = ask(monthly(SEASONAL), question)

    assert validate_response(body) == [] and body["validation"] == "pass", body["checks"]
    assert body["tool"] == tool
    if tool != "detect_time_series":
        assert "p<" in body["finding"] or "p=" in body["finding"]
        assert "n = 36 months)." in body["finding"]


def test_a_series_with_gaps_is_not_forecast(no_model):
    body = ask(monthly(SEASONAL).drop(index=[10]), "forecast revenue")

    assert body["validation"] == "fail" and "have no data" in body["finding"]


def test_large_values_and_few_points_pass_the_stationarity_check():
    y = 3_000_000 + 400_000 * NOISE[:24]
    out = checks.adf(y)

    assert out["lags"] <= 3
    assert verifier.verify_adf(y, out)["status"] == "pass"


def test_weeks_asked_for_are_answered_in_weeks(no_model):
    assert graph.series_options("forecast revenue for the next 2 weeks") == {
        "frequency": "W",
        "ahead": [2, "week"],
    }
    days = pd.date_range("2023-01-02", periods=700, freq="D")
    frame = pd.DataFrame({"day": days, "revenue": 100 + NOISE[:200].repeat(4)[:700]})

    body = ask(frame, "forecast revenue for the next 2 weeks")

    assert body["validation"] == "pass" and len(body["result"]["rows"]) == 2
    assert body["result"]["columns"][0] == "week"


def test_two_years_that_repeat_are_seen_as_a_season():
    month = np.arange(24) % 12
    y = 100 + np.where(month >= 9, 80.0, 0.0) + NOISE[:24]

    plan = forecast.choose(y, 12)

    assert plan["seasonal"]
    january = forecast.fit(y, plan, 3)["values"][0]
    assert abs(january - 100) < 20  # not carried on from December


@pytest.mark.parametrize("name", ["demo_orders.csv", "retail_sales.csv"])
def test_the_demo_forecasts_stay_near_a_year_earlier(name):
    """Synthetic data missed a fit that ran away on the real files."""
    frame = typed_table(Path(__file__).parent.parent / "data" / name)
    series, info = prepare_series(frame, "order_date", "revenue")
    y = series.to_numpy(float)
    plan = forecast.choose(y, info["season_length"])
    fitted = forecast.fit(y, plan, 3)

    assert plan["seasonal"]
    assert np.all(np.abs(fitted["values"] / y[-12:-9] - 1) < 0.15)
    verdict = verifier.verify_forecast(y, "holt_winters", fitted["model"], fitted["values"], None)
    assert verdict["status"] == "pass", verdict["discrepancies"]
