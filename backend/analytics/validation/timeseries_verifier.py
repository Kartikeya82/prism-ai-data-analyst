"""Checks the time series figures by another route: the series is rebuilt row by row, forecasts
are repeated from the fitted values with the models' own recursions, and each test statistic is
computed again with numpy or scipy.

Not cross-checked: the fitted values of a model, the 95% ranges, and the ADF lag choice and
p-value table, which come from statsmodels alone.
"""

import math
from collections import defaultdict

import numpy as np
import pandas as pd
from scipy import stats

from backend.analytics.validation.verifier import _verdict

CLOSE = 1e-6


def verify_series(frame, info: dict, series: pd.Series) -> dict:
    """Adds up (or averages) the rows of every period in plain Python."""
    data = frame[[info["date_column"], info["value_column"]]].dropna()
    groups = defaultdict(list)
    for date, value in zip(data.iloc[:, 0], data.iloc[:, 1].astype(float)):
        groups[pd.Period(date, freq=info["code"])].append(value)
    totals = {
        period: math.fsum(values) / (len(values) if info["how"] == "mean" else 1)
        for period, values in groups.items()
    }
    kept = [totals.get(period, math.nan) for period in series.index]
    wrong = int(np.sum(~np.isclose(series.to_numpy(), kept, rtol=1e-9, atol=CLOSE)))
    # Every period between the ends has either a value or is counted as a gap.
    between = [p for p in totals if series.index[0] <= p <= series.index[-1]]
    expected = (series.index[-1] - series.index[0]).n + 1
    return _verdict(
        [
            ("series.values_differing", wrong, 0),
            ("series.periods", len(series), len(between)),
            ("series.gaps", info["gap_count"], expected - len(between)),
        ]
    )


def replay_holt_winters(y: np.ndarray, model: dict, steps: int) -> np.ndarray:
    p, season = model["parameters"], model["season"]
    alpha, beta, phi = p["smoothing_level"], p["smoothing_trend"], p["damping_trend"]
    gamma = p.get("smoothing_seasonal", 0.0)
    level, trend = p["initial_level"], p["initial_trend"]
    # statsmodels lists the starting season newest first.
    cycle = [p[f"initial_seasonal.{i}"] for i in range(season - 1, -1, -1)] if season else [0.0]
    for value in y:
        error = value - (level + phi * trend + cycle[0])
        level, trend = level + phi * trend + alpha * error, phi * trend + beta * error
        cycle = cycle[1:] + [cycle[0] + gamma * error]
    damped = np.cumsum(phi ** np.arange(1, steps + 1))
    return np.array([level + damped[h] * trend + cycle[h % len(cycle)] for h in range(steps)])


def replay_arima(y: np.ndarray, model: dict, steps: int) -> np.ndarray:
    p, d, q = model["order"]
    found = model["parameters"]
    mean = found.get("const", found.get("x1", 0.0))
    z = list(np.diff(y, d) - mean)
    errors = list(model["residuals"][d:])
    ar = [found[f"ar.L{i}"] for i in range(1, p + 1)]
    ma = [found[f"ma.L{i}"] for i in range(1, q + 1)]
    for _ in range(steps):
        z.append(
            sum(c * z[-i - 1] for i, c in enumerate(ar))
            + sum(c * errors[-i - 1] for i, c in enumerate(ma))
        )
        errors.append(0.0)
    ahead = np.array(z[-steps:]) + mean
    return y[-1] + np.cumsum(ahead) if d else ahead


def verify_forecast(y: np.ndarray, method: str, model: dict, values, tested) -> dict:
    steps = len(values)
    if method == "holt_winters":
        again = replay_holt_winters(y, model, steps)
        tolerance = CLOSE * max(1.0, float(np.abs(y).max()))
    else:
        again = replay_arima(y, model, steps)
        # The recursion starts from the filter's residuals, so it agrees closely, not exactly.
        tolerance = 0.02 * float(np.std(np.diff(y, model["order"][1])))
    checks = [
        (f"forecast.{i + 1}", float(ours), float(theirs), tolerance)
        for i, (ours, theirs) in enumerate(zip(values, again))
    ]
    if tested:
        actual = pd.Series(y[-tested["holdout"] :])
        predicted = pd.Series(tested["predicted"])
        checks.append(("backtest.mae", tested["mae"], float((actual - predicted).abs().mean())))
        season = model.get("season") or 1
        before = pd.Series(y[: -tested["holdout"]])
        naive = [before.iloc[-season + i % season] for i in range(tested["holdout"])]
        checks.append(
            ("backtest.naive_mae", tested["naive_mae"], float((actual - naive).abs().mean()))
        )
    return _verdict(checks)


def verify_adf(y: np.ndarray, out: dict) -> dict:
    """The same regression by least squares: change = constant + level + earlier changes. The
    series is rescaled first, which changes neither figure and keeps large values exact."""
    y = (y - y.mean()) / y.std()
    change, lags = np.diff(y), out["lags"]
    columns = [np.ones(len(change) - lags), y[lags:-1]]
    columns += [change[lags - i : len(change) - i] for i in range(1, lags + 1)]
    x, target = np.column_stack(columns), change[lags:]
    beta = np.linalg.lstsq(x, target, rcond=None)[0]
    residual = target - x @ beta
    variance = residual @ residual / (len(target) - x.shape[1])
    error = math.sqrt(variance * np.linalg.pinv(x.T @ x)[1, 1])
    return _verdict(
        [
            ("adf.statistic", out["statistic"], float(beta[1] / error), CLOSE),
            ("adf.persistence", out["persistence"], float(1 + beta[1]), CLOSE),
            ("adf.stationary", out["stationary"], bool(out["p_value"] < 0.05)),
        ]
    )


def verify_ljung_box(y: np.ndarray, out: dict) -> dict:
    n, centred = len(y), y - y.mean()
    spread = centred @ centred
    correlations = [float(centred[k:] @ centred[:-k] / spread) for k in range(1, out["lags"] + 1)]
    q = n * (n + 2) * sum(r * r / (n - k) for k, r in enumerate(correlations, 1))
    p = float(stats.chi2.sf(q, out["lags"]))
    return _verdict(
        [
            ("ljung_box.r1", out["r1"], correlations[0], CLOSE),
            ("ljung_box.statistic", out["statistic"], float(q), CLOSE),
            ("ljung_box.p_value", out["p_value"], p, CLOSE),
        ]
    )


def verify_mann_kendall(y: np.ndarray, out: dict) -> dict:
    t = np.arange(len(y))
    tau = float(stats.kendalltau(t, y).statistic)
    n = len(y)
    counts = pd.Series(y).value_counts()
    variance = (n * (n - 1) * (2 * n + 5) - (counts * (counts - 1) * (2 * counts + 5)).sum()) / 18
    pairs = n * (n - 1) / 2
    s = round(tau * math.sqrt(pairs * (pairs - (counts * (counts - 1) / 2).sum())))
    z = (abs(s) - 1) / math.sqrt(variance) if s else 0.0
    slope = float(stats.theilslopes(y, t).slope)
    return _verdict(
        [
            ("mann_kendall.s", out["s"], int(s)),
            ("mann_kendall.tau", out["tau"], tau, CLOSE),
            ("mann_kendall.p_value", out["p_value"], float(2 * stats.norm.sf(z)), CLOSE),
            ("mann_kendall.sens_slope", out["sens_slope"], slope, CLOSE),
        ]
    )


def verify_series_chart(chart: dict, series: pd.Series, ahead: list[dict] | None = None) -> dict:
    """The lines drawn are the series, and the forecast beside it."""
    data = chart["figure"]["data"]
    history = data[1] if ahead is not None else data[0]
    checks = [
        ("chart.points", len(history["y"]), len(series)),
        ("chart.total", float(sum(history["y"])), float(series.sum()), CLOSE),
    ]
    if ahead is not None:
        checks.append(("chart.forecast", data[2]["y"], [r["value"] for r in ahead]))
        checks.append(
            (
                "chart.range",
                data[0]["y"],
                [r["upper"] for r in ahead] + [r["lower"] for r in reversed(ahead)],
            )
        )
    return _verdict(checks)
