"""Chooses a forecasting method by rule and runs it.

Holt-Winters (statsmodels ETS) for a strong season or a short series; ARIMA for a long one, with
one difference unless the series is already stationary. The plan named Prophet for seasonal data;
it does not run on Windows as installed (docs/v3-amendments.md).
"""

import warnings

import numpy as np
import pandas as pd
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.exponential_smoothing.ets import ETSModel
from statsmodels.tsa.seasonal import STL
from statsmodels.tsa.stattools import adfuller

from backend.analytics.timeseries.checks import most_lags

STRONG_SEASON = 0.6
REPEATS = 0.6  # correlation between values one season apart
LONG = 50
LEVEL = 0.95


def seasonal_strength(y: np.ndarray, season: int | None) -> tuple[float, bool] | None:
    """How much of what is left after the trend is the season, from 0 to 1 (STL), and whether one
    season really looks like the one before once a straight-line trend is taken out. The first
    alone is high on pure noise when only two or three seasons are seen."""
    if not season or len(y) < 2 * season:
        return None
    parts = STL(y, period=season, robust=True).fit()
    spread = np.var(parts.resid + parts.seasonal)
    strength = float(max(0.0, 1 - np.var(parts.resid) / spread)) if spread > 0 else 0.0
    t = np.arange(len(y))
    rest = y - np.polyval(np.polyfit(t, y, 1), t)
    repeats = np.corrcoef(rest[season:], rest[:-season])[0, 1] > REPEATS
    return strength, bool(repeats)


def choose(y: np.ndarray, season: int | None) -> dict:
    strength, repeats = seasonal_strength(y, season) or (None, False)
    inputs = {"n": len(y), "season_length": season, "seasonal_strength": strength, "adf_p": None}
    if repeats and strength >= STRONG_SEASON:
        why = f"the data has a strong season of {season} periods (strength {strength:.2f})"
        return {"method": "holt_winters", "seasonal": True, "d": 0, "why": why, "inputs": inputs}
    if len(y) < LONG:
        why = f"the series is short ({len(y)} periods) and shows no strong season"
        return {"method": "holt_winters", "seasonal": False, "d": 0, "why": why, "inputs": inputs}
    p = float(adfuller(y, maxlag=most_lags(len(y)), autolag="AIC", result_object=False)[1])
    inputs["adf_p"] = p
    stationary = p < 0.05
    why = (
        f"the series is long ({len(y)} periods), shows no strong season and "
        + ("is stationary" if stationary else "is not stationary, so changes are modelled")
        + f" (ADF p={p:.3f})"
    )
    return {
        "method": "arima",
        "seasonal": False,
        "d": 0 if stationary else 1,
        "why": why,
        "inputs": inputs,
    }


def fit(y: np.ndarray, plan: dict, steps: int) -> dict:
    """The forecast with its 95% range, and the fitted values a check needs to repeat it."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # convergence chatter; the back-test judges the fit
        if plan["method"] == "holt_winters":
            season = plan["inputs"]["season_length"] if plan["seasonal"] else None
            result = ETSModel(
                pd.Series(y),
                error="add",
                trend="add",
                damped_trend=True,
                seasonal="add" if season else None,
                seasonal_periods=season,
                # With a season, estimating every starting value runs away on two or three
                # years of data; they are set from the first seasons instead.
                initialization_method="heuristic" if season else "estimated",
            ).fit(disp=False, maxiter=1000)
            ahead = result.get_prediction(start=len(y), end=len(y) + steps - 1)
            frame = ahead.summary_frame(alpha=1 - LEVEL)
            values, lower, upper = frame["mean"], frame["pi_lower"], frame["pi_upper"]
            parameters = dict(zip(result.model.param_names, map(float, result.params)))
            if season:  # the starting values are not among the fitted ones
                parameters["initial_level"] = float(result.model.initial_level)
                parameters["initial_trend"] = float(result.model.initial_trend)
                # Listed oldest first here, newest first among fitted ones: kept the same way.
                for i, value in enumerate(result.model.initial_seasonal[::-1]):
                    parameters[f"initial_seasonal.{i}"] = float(value)
            model = {"parameters": parameters, "season": season}
        else:
            d = plan["d"]
            best = min(
                (
                    ARIMA(y, order=(p, d, q), trend="c" if d == 0 else "t").fit()
                    for p in range(3)
                    for q in range(3)
                ),
                key=lambda r: r.aic,
            )
            ahead = best.get_forecast(steps)
            values, interval = ahead.predicted_mean, ahead.conf_int(alpha=1 - LEVEL)
            lower, upper = interval[:, 0], interval[:, 1]
            model = {
                "parameters": dict(zip(best.model.param_names, map(float, best.params))),
                "order": list(best.model.order),
                "residuals": np.asarray(best.resid, float),
            }
    return {
        "values": np.asarray(values, float),
        "lower": np.asarray(lower, float),
        "upper": np.asarray(upper, float),
        "model": model,
    }


def backtest(y: np.ndarray, plan: dict, steps: int) -> dict | None:
    """Forecasts the last periods from the ones before them, against simply repeating the last
    value (or the last season). None when too little is left to fit on."""
    hold = min(steps, max(1, len(y) // 4))
    train, actual = y[:-hold], y[-hold:]
    season = plan["inputs"]["season_length"] if plan["seasonal"] else 1
    if len(train) < max(8, 2 * season if plan["seasonal"] else 0):
        return None
    predicted = fit(train, plan, hold)["values"]
    naive = np.array([train[-season + i % season] for i in range(hold)])
    mae = float(np.mean(np.abs(actual - predicted)))
    naive_mae = float(np.mean(np.abs(actual - naive)))
    return {
        "holdout": hold,
        "mae": mae,
        "mape": (
            float(np.mean(np.abs((actual - predicted) / actual)) * 100)
            if np.all(actual != 0)
            else None
        ),
        "naive_mae": naive_mae,
        "beats_naive": mae < naive_mae,
        "predicted": predicted.tolist(),
    }
