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


TOP_FEATURES = 15
BEESWARM_FEATURES = 10
FORCE_BARS = 8


def _bars(names: list[str], values: list[float], name: str) -> dict:
    """A horizontal bar chart with the largest bar at the top."""
    return {"type": "bar", "orientation": "h", "name": name, "x": values[::-1], "y": names[::-1]}


def importance_chart(items: list[dict], method: str) -> dict:
    top = items[:TOP_FEATURES]
    data = [_bars([i["feature"] for i in top], [i["value"] for i in top], "importance")]
    return _chart(
        "importance", f"Feature importance ({method})", data, "Share of the total importance", ""
    )


def shap_bar_chart(items: list[dict], output: str) -> dict:
    top = items[:TOP_FEATURES]
    data = [_bars([i["feature"] for i in top], [i["value"] for i in top], "mean |SHAP|")]
    return _chart(
        "shap_bar",
        f"Average effect on {output} (mean |SHAP|)",
        data,
        "Mean absolute SHAP value",
        "",
    )


def jitter(i: int) -> float:
    """A fixed offset from the row number, so that the same data draws the same swarm."""
    return ((i * 37) % 11 - 5) / 25


def shap_beeswarm_chart(
    order: list[int], names: list[str], values: np.ndarray, sample: np.ndarray, output: str
) -> dict:
    """values and sample: (rows, columns). One dot per row and column, the top columns first,
    coloured by the column's value from lowest (0) to highest (1)."""
    x, y, colour = [], [], []
    top = order[:BEESWARM_FEATURES]
    for place, j in enumerate(top):
        column = sample[:, j]
        span = column.max() - column.min()
        shade = (column - column.min()) / span if span else np.zeros(len(column))
        for i in range(len(column)):
            x.append(float(values[i, j]))
            y.append(len(top) - 1 - place + jitter(i))
            colour.append(float(shade[i]))
    data = [
        {
            "type": "scatter",
            "mode": "markers",
            "name": "rows",
            "x": x,
            "y": y,
            "marker": {
                "size": 5,
                "opacity": 0.7,
                "color": colour,
                "colorscale": "Viridis",
                "showscale": True,
                "colorbar": {"title": {"text": "Column value"}},
            },
        }
    ]
    chart = _chart(
        "shap_beeswarm",
        f"How each column moves {output} (SHAP, one dot per row)",
        data,
        "SHAP value",
        "",
    )
    chart["figure"]["layout"]["yaxis"].update(
        tickmode="array", tickvals=list(range(len(top))), ticktext=[names[j] for j in top][::-1]
    )
    return chart


def shap_force_chart(
    names: list[str], contribution: np.ndarray, base: float, output: float, label: str
) -> dict:
    """What moved one row's prediction away from the average: its largest contributions."""
    order = np.argsort(-np.abs(contribution), kind="stable")[:FORCE_BARS]
    data = [
        _bars([names[j] for j in order], [float(contribution[j]) for j in order], "contribution")
    ]
    title = f"One row: average {base:.3g} to {output:.3g} ({label})"
    return _chart(
        "shap_force", title, data, "SHAP value (push towards a higher or lower output)", ""
    )


def confusion_chart(matrix: list[list[int]], classes: list[str]) -> dict:
    data = [
        {
            "type": "heatmap",
            "x": classes,
            "y": classes,
            "z": matrix,
            "text": matrix,
            "texttemplate": "%{text}",
            "showscale": False,
        }
    ]
    chart = _chart("confusion", "Confusion matrix (held-out rows)", data, "Predicted", "Actual")
    chart["figure"]["layout"]["yaxis"]["autorange"] = "reversed"
    return chart


def roc_points(truth: np.ndarray, scores: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """False and true positive rates at every distinct score, highest first, from (0, 0)."""
    order = np.argsort(-scores, kind="stable")
    truth, scores = truth[order], scores[order]
    last = np.r_[np.flatnonzero(np.diff(scores)), len(scores) - 1]
    tps = np.cumsum(truth)[last]
    fps = 1 + last - tps
    return np.r_[0, fps / fps[-1]], np.r_[0, tps / tps[-1]]


def roc_chart(truth: np.ndarray, scores: np.ndarray, auc: float) -> dict:
    fpr, tpr = roc_points(truth, scores)
    data = [
        _line(fpr.tolist(), tpr.tolist(), f"model (AUC {auc:.3f})"),
        _line([0, 1], [0, 1], "guessing"),
    ]
    return _chart(
        "roc", "ROC curve (held-out rows)", data, "False positive rate", "True positive rate"
    )


def actual_vs_predicted_chart(actual: np.ndarray, predicted: np.ndarray) -> dict:
    ends = [float(min(actual.min(), predicted.min())), float(max(actual.max(), predicted.max()))]
    data = [_points(predicted, actual), _line(ends, ends, "perfect")]
    return _chart(
        "actual_vs_predicted",
        "Actual against predicted (held-out rows)",
        data,
        "Predicted",
        "Actual",
    )


def clusters_chart(coords: np.ndarray, labels: np.ndarray, k: int, explained: list[float]) -> dict:
    """The rows on their first two principal components, one colour per cluster."""
    data = [
        _points(coords[labels == c, 0], coords[labels == c, 1], f"Cluster {c + 1}")
        for c in range(k)
    ]
    return _chart(
        "clusters",
        "Clusters on the first two principal components",
        data,
        f"Component 1 ({explained[0]:.0%} of the variation)",
        f"Component 2 ({explained[1]:.0%} of the variation)",
    )


def silhouette_chart(scores: list[dict], best: int) -> dict:
    """Silhouette score for each number of clusters tried; higher is better separated."""
    line = {
        "type": "scatter",
        "mode": "lines+markers",
        "name": "silhouette",
        "x": [s["k"] for s in scores],
        "y": [s["silhouette"] for s in scores],
    }
    return _chart(
        "silhouette",
        f"Silhouette score by number of clusters (best: {best})",
        [line],
        "Number of clusters",
        "Silhouette score (higher is better)",
    )
