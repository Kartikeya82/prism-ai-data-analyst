"""Forecasting and time series tests (plan v3, Priority 3).

The interface was agreed before the computation. A model supplies at most the column names; the
period, how repeated dates are combined and how far ahead to look come from the user's words by
rule, and the method is chosen by rule. Figures are checked by
`backend/analytics/validation/timeseries_verifier.py`.
"""

from typing import Literal, NotRequired, TypedDict

import numpy as np
import pandas as pd

from backend.analytics.charts import forecast_charts
from backend.analytics.charts.plotly_charts import Chart
from backend.analytics.ml import sampling
from backend.analytics.timeseries import checks, forecast
from backend.analytics.timeseries.series import FREQUENCIES, label, prepare_series
from backend.analytics.validation import timeseries_verifier as verifier
from backend.data.schema import column_type
from backend.execution import sandbox
from orchestration.tools.eda_tools import (
    _TEXT,
    SourceInput,
    ValidationResult,
    _kinds,
    _load,
    _locate,
    _spec,
)

How = Literal["sum", "mean"]


class SeriesInput(SourceInput, total=False):
    value_col: str
    date_col: str  # the table's only date column when absent
    frequency: str  # "h", "D", "W", "M", "Q" or "Y"; set by rule from the question
    how: How  # how rows of one period are combined; "sum" unless the question asks for an average


class ForecastInput(SeriesInput, total=False):
    ahead: list  # [count, unit], e.g. [1, "quarter"]; set by rule from the question


class TimeSeriesCheck(TypedDict):
    date_column: str
    value_column: str
    frequency: str  # "day", "month", ...
    code: str
    season_length: int | None
    n_periods: int
    start: str
    end: str
    aggregated: bool
    how: How
    rows_used: int
    rows_missing: int  # no date or no value
    gap_count: int
    gaps: list[str]
    partial_left_out: list[str]  # first or last periods the data only partly covers
    valid: bool
    reason: str | None


class SeriesOutput(TypedDict):
    series: TimeSeriesCheck
    validation: ValidationResult
    charts: list[Chart]


class ForecastPoint(TypedDict):
    date: str  # the period's first day
    value: float
    lower: float
    upper: float


class Backtest(TypedDict):
    holdout: int
    mae: float
    mape: float | None
    naive_mae: float
    beats_naive: bool
    predicted: list[float]


class ForecastOutput(SeriesOutput):
    method: Literal["holt_winters", "arima"]
    seasonal: bool
    order: list[int] | None  # ARIMA's (p, d, q)
    why: str
    rule_inputs: dict
    periods: int
    forecast: list[ForecastPoint]
    interval: float
    backtest: Backtest | None
    warnings: list[str]


class StationarityOutput(SeriesOutput):
    test: Literal["adf"]
    statistic: float
    p_value: float
    lags: int
    n: int
    critical_values: dict[str, float]
    persistence: float  # the effect size: 1 is a random walk, 0 no memory
    stationary: bool
    verdict: str


class AutocorrelationOutput(SeriesOutput):
    test: Literal["ljung_box"]
    statistic: float
    p_value: float
    lags: int
    n: int
    acf: list[float]
    r1: float  # the effect size
    autocorrelated: bool
    verdict: str


class TrendOutput(SeriesOutput):
    test: Literal["mann_kendall"]
    s: int
    z: float
    p_value: float
    tau: float  # the effect size, with the slope
    sens_slope: float  # change per period
    n: int
    significant: bool
    direction: Literal["rising", "falling", "none"]
    verdict: str
    note: NotRequired[str]


def _run(function, args: SeriesInput, *extra) -> dict:
    given = {**args, "_kinds": _kinds(args)}  # the stored column types, for a file too big to load
    return sandbox.run(function, _locate(args), given, *extra, timeout=180)["result"]


def detect_time_series(args: SeriesInput) -> SeriesOutput:
    """Whether two columns form a time series: its period, gaps and how rows were combined."""
    return _run(_detect, args)


def forecast_values(args: ForecastInput) -> ForecastOutput:
    """Forecasts a column over time with a 95% range, and tests the method on held-back periods."""
    return _run(_forecast, args)


def test_stationarity(args: SeriesInput) -> StationarityOutput:
    """Augmented Dickey-Fuller: does the level drift, or return to where it was?"""
    return _run(_stationarity, args)


def test_autocorrelation(args: SeriesInput) -> AutocorrelationOutput:
    """Ljung-Box: do values depend on the ones before them?"""
    return _run(_autocorrelation, args)


def test_trend(args: SeriesInput) -> TrendOutput:
    """Mann-Kendall with Sen's slope: is there a steady rise or fall?"""
    return _run(_trend, args)


def _read(source: dict, args: dict) -> tuple[pd.Series, dict, dict]:
    """The series, what was done to make it, and the check of that."""
    frame, loaded = sampling.recent(source, args, args.get("_kinds"), _load)
    date_col = args.get("date_col")
    if not date_col:
        dates = [name for name in frame.columns if column_type(frame[name]) == "datetime"]
        if len(dates) != 1:
            raise ValueError(
                "The table has no date column." if not dates else "Name the date column to use."
            )
        date_col = dates[0]
    series, info = prepare_series(
        frame, date_col, args["value_col"], args.get("frequency"), args.get("how", "sum")
    )
    if loaded["loaded"] == "recent":
        info["loaded"] = loaded  # the most recent rows only: said in the answer
    return series, info, verifier.verify_series(frame, info, series)


def _usable(source: dict, args: dict) -> tuple[pd.Series, dict, dict]:
    series, info, verdict = _read(source, args)
    if not info["valid"]:
        raise ValueError(info["reason"])
    return series, info, verdict


def _merged(*verdicts: dict) -> dict:
    checked = [name for v in verdicts for name in v["checked_values"]]
    differ = [d for v in verdicts for d in v["discrepancies"]]
    status = "fail" if differ else "pass" if checked else "warn"
    return {"status": status, "checked_values": checked, "discrepancies": differ}


def _charted(chart: dict, series: pd.Series, ahead=None) -> dict:
    return {**chart, "validation": verifier.verify_series_chart(chart, series, ahead)}


def _history(series: pd.Series) -> tuple[list[str], list[float]]:
    return [label(p) for p in series.index], [float(v) for v in series]


def _detect(source: dict, args: dict) -> SeriesOutput:
    series, info, verdict = _read(source, args)
    chart = forecast_charts.series_chart(*_history(series), args["value_col"])
    return {"series": info, "validation": verdict, "charts": [_charted(chart, series)]}


def _horizon(args: dict, info: dict, seasonal: bool) -> tuple[int, list[str]]:
    """How many periods ahead: what was asked, else one season, else 3; at most half the data."""
    if args.get("ahead"):
        count, unit = args["ahead"]
        days = {word: length for word, _, length in FREQUENCIES.values()}
        wanted = max(1, round(count * days[unit] / days[info["frequency"]]))
    else:
        wanted = info["season_length"] if seasonal else 3
    most = info["n_periods"] // 2
    if wanted <= most:
        return wanted, []
    note = (
        f"{wanted} {info['frequency']}s were asked for; only {most} are forecast, half the length "
        "of the data."
    )
    return most, [note]


def _forecast(source: dict, args: dict) -> ForecastOutput:
    series, info, verdict = _usable(source, args)
    y = series.to_numpy(float)
    plan = forecast.choose(y, info["season_length"])
    periods, warnings = _horizon(args, info, plan["seasonal"])
    fitted = forecast.fit(y, plan, periods)
    tested = forecast.backtest(y, plan, periods)
    future = pd.period_range(series.index[-1] + 1, periods=periods, freq=info["code"])
    ahead = [
        {"date": label(p), "value": float(v), "lower": float(lo), "upper": float(hi)}
        for p, v, lo, hi in zip(future, fitted["values"], fitted["lower"], fitted["upper"])
    ]
    if tested is None:
        warnings.append("The data is too short to test the method on held-back periods.")
    elif not tested["beats_naive"]:
        warnings.append(
            f"Tested on the last {tested['holdout']} {info['frequency']}"
            f"{'s' if tested['holdout'] != 1 else ''}, the method did no better than "
            "repeating earlier values, so treat this forecast with caution."
        )
    chart = forecast_charts.plot_forecast(_history(series), ahead, args["value_col"])
    return {
        "series": info,
        "method": plan["method"],
        "seasonal": plan["seasonal"],
        "order": fitted["model"].get("order"),
        "why": plan["why"],
        "rule_inputs": plan["inputs"],
        "periods": periods,
        "forecast": ahead,
        "interval": forecast.LEVEL,
        "backtest": tested,
        "warnings": warnings,
        "validation": _merged(
            verdict,
            verifier.verify_forecast(
                y, plan["method"], fitted["model"], [r["value"] for r in ahead], tested
            ),
        ),
        "charts": [_charted(chart, series, ahead)],
    }


def _stationarity(source: dict, args: dict) -> StationarityOutput:
    series, info, verdict = _usable(source, args)
    y = series.to_numpy(float)
    out = checks.adf(y)
    name = args["value_col"]
    said = (
        f"{name} looks stationary: it returns towards a steady level."
        if out["stationary"]
        else f"There is no evidence that {name} is stationary: its level may drift."
    )
    chart = forecast_charts.series_chart(*_history(series), name)
    return {
        **out,
        "test": "adf",
        "series": info,
        "verdict": said,
        "validation": _merged(verdict, verifier.verify_adf(y, out)),
        "charts": [_charted(chart, series)],
    }


def _autocorrelation(source: dict, args: dict) -> AutocorrelationOutput:
    series, info, verdict = _usable(source, args)
    y = series.to_numpy(float)
    out = checks.ljung_box(y, info["season_length"])
    name = args["value_col"]
    said = (
        f"{name} is autocorrelated: a {info['frequency']} depends on the ones before it."
        if out["autocorrelated"]
        else f"There is no evidence that {name} depends on its earlier values."
    )
    return {
        **out,
        "test": "ljung_box",
        "series": info,
        "verdict": said,
        "validation": _merged(verdict, verifier.verify_ljung_box(y, out)),
        "charts": [_charted_acf(out, name)],
    }


def _charted_acf(out: dict, name: str) -> dict:
    chart = forecast_charts.acf_chart(out["acf"], name)
    drawn = chart["figure"]["data"][0]["y"]
    same = bool(np.allclose(drawn, out["acf"]))
    verdict = {
        "status": "pass" if same else "fail",
        "checked_values": ["chart.autocorrelations"],
        "discrepancies": (
            []
            if same
            else [{"value": "chart.autocorrelations", "tool": drawn, "verifier": out["acf"]}]
        ),
    }
    return {**chart, "validation": verdict}


def _trend(source: dict, args: dict) -> TrendOutput:
    series, info, verdict = _usable(source, args)
    y = series.to_numpy(float)
    out = checks.mann_kendall(y)
    name = args["value_col"]
    said = (
        f"{name} has a {out['direction']} trend."
        if out["significant"]
        else f"There is no evidence of a steady rise or fall in {name}."
    )
    t = np.arange(len(y))
    start = float(np.median(y - out["sens_slope"] * t))
    line = [float(start + out["sens_slope"] * i) for i in t] if out["significant"] else None
    chart = forecast_charts.series_chart(*_history(series), name, line)
    return {
        **out,
        "test": "mann_kendall",
        "series": info,
        "verdict": said,
        "validation": _merged(verdict, verifier.verify_mann_kendall(y, out)),
        "charts": [_charted(chart, series)],
    }


# The names start with "test_" because the plan names them so; they are not tests.
for _tool in (test_stationarity, test_autocorrelation, test_trend):
    _tool.__test__ = False


def _series_spec(name: str, description: str) -> dict:
    return _spec(name, description, ("value_col",), value_col=_TEXT, date_col=_TEXT)


SPECS = [
    _series_spec("forecast_values", "Forecast a numeric column over time (the future)."),
    _series_spec("test_stationarity", "Whether a numeric column over time is stationary."),
    _series_spec("test_autocorrelation", "Whether a column over time depends on earlier values."),
    _series_spec("test_trend", "Whether a numeric column rises or falls steadily over time."),
    _series_spec("detect_time_series", "The period and gaps of a numeric column over time."),
]
