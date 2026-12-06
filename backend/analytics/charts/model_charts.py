"""Charts of how a model fits: residuals, a normal Q-Q plot and the spread of the residuals.
Every k-th point is drawn above MAX_POINTS, so the same data always draws the same figure."""

import math

import numpy as np
from scipy import stats

from backend.analytics.charts.plotly_charts import MAX_POINTS, _chart


def _every(n: int) -> slice:
    return slice(None, None, max(1, math.ceil(n / MAX_POINTS)))


def standardised(residuals: np.ndarray, parameters: int) -> np.ndarray:
    """Residuals divided by the residual standard error (n minus the parameters fitted)."""
    return residuals / np.sqrt((residuals**2).sum() / (len(residuals) - parameters))


def _points(x, y, name: str = "rows") -> dict:
    return {
        "type": "scatter",
        "mode": "markers",
        "name": name,
        "x": x.tolist(),
        "y": y.tolist(),
        "marker": {"size": 4, "opacity": 0.5},
    }


def _line(x: list[float], y: list[float], name: str) -> dict:
    return {"type": "scatter", "mode": "lines", "name": name, "x": x, "y": y}


def residuals_chart(fitted: np.ndarray, residuals: np.ndarray) -> dict:
    s = _every(len(fitted))
    data = [
        _points(fitted[s], residuals[s]),
        _line([float(fitted.min()), float(fitted.max())], [0.0, 0.0], "zero"),
    ]
    return _chart("residuals", "Residuals against fitted values", data, "Fitted value", "Residual")


def qq_chart(residuals: np.ndarray, parameters: int) -> dict:
    z = np.sort(standardised(residuals, parameters))
    theory = stats.norm.ppf((np.arange(1, len(z) + 1) - 0.5) / len(z))
    s = _every(len(z))
    ends = [float(theory.min()), float(theory.max())]
    data = [_points(theory[s], z[s]), _line(ends, ends, "if normal")]
    return _chart(
        "qq",
        "Normal Q-Q plot of the residuals",
        data,
        "Expected from a normal distribution",
        "Standardised residual",
    )


def scale_location_chart(fitted: np.ndarray, residuals: np.ndarray, parameters: int) -> dict:
    s = _every(len(fitted))
    spread = np.sqrt(np.abs(standardised(residuals, parameters)))
    return _chart(
        "scale_location",
        "Spread of the residuals",
        [_points(fitted[s], spread[s])],
        "Fitted value",
        "Square root of |standardised residual|",
    )


def linear_charts(fitted: np.ndarray, residuals: np.ndarray, predictors: int) -> list[dict]:
    parameters = predictors + 1
    return [
        residuals_chart(fitted, residuals),
        qq_chart(residuals, parameters),
        scale_location_chart(fitted, residuals, parameters),
    ]


def comparison_chart(models: list[dict], metric: str) -> dict:
    """Cross-validation score of each model, with its standard deviation as the error bar."""
    bars = {
        "type": "bar",
        "name": metric,
        "x": [m["name"] for m in models],
        "y": [m["cv_mean"] for m in models],
        "error_y": {"type": "data", "array": [m["cv_std"] for m in models]},
    }
    label = "Accuracy (higher is better)" if metric == "accuracy" else "RMSE (lower is better)"
    return _chart("comparison", f"Cross-validation {metric} by model", [bars], "Model", label)
