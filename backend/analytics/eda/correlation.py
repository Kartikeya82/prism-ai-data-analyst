"""Correlation between numeric columns. Pearson or Spearman is chosen by a rule, never a model."""

import numpy as np
import pandas as pd

from backend.analytics.eda.describe import numbers
from backend.analytics.eda.distribution import normality, numeric_column
from backend.data.schema import column_type

MINIMUM = 3


def compute_correlation(frame: pd.DataFrame, x: str, y: str) -> dict:
    """The shape of `CorrelationOutput`, without its validation."""
    a, b = _pair(numbers(numeric_column(frame, x)), numbers(numeric_column(frame, y)))
    if len(a) < MINIMUM:
        raise ValueError(f"A correlation needs at least {MINIMUM} rows with both values.")
    tests = {x: normality(a), y: normality(b)}
    method = _method(tests)
    return {
        "x": x,
        "y": y,
        "method": method,
        "r": _r(a, b, method),
        "n": len(a),
        "normality": tests,
    }


def correlation_matrix(frame: pd.DataFrame, columns: list[str] | None = None) -> dict:
    """The shape of `CorrelationMatrixOutput`, without its validation."""
    names = columns or [name for name in frame.columns if column_type(frame[name]) == "numeric"]
    if len(set(names)) < 2:
        raise ValueError("A correlation table needs at least two numeric columns.")
    names = list(dict.fromkeys(names))
    values = {name: numbers(numeric_column(frame, name)) for name in names}
    tests = {name: normality(v[~np.isnan(v)]) for name, v in values.items()}
    # One method for the whole table, so that its figures can be compared with one another.
    method = _method(tests)
    matrix = [[None] * len(names) for _ in names]
    pairs = []
    for i, x in enumerate(names):
        for j in range(i, len(names)):
            a, b = _pair(values[x], values[names[j]])
            r = _r(a, b, method) if len(a) >= MINIMUM else None
            matrix[i][j] = matrix[j][i] = r
            if i != j:
                pairs.append({"x": x, "y": names[j], "r": r, "n": len(a)})
    pairs.sort(key=lambda p: (p["r"] is None, -abs(p["r"] or 0), p["x"], p["y"]))
    return {
        "method": method,
        "columns": names,
        "matrix": matrix,
        "pairs": pairs,
        "normality": tests,
    }


def _method(tests: dict) -> str:
    return "pearson" if all(test["normal"] for test in tests.values()) else "spearman"


def _pair(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The rows where both columns have a finite value."""
    both = np.isfinite(a) & np.isfinite(b)
    return a[both], b[both]


def _r(a: np.ndarray, b: np.ndarray, method: str) -> float | None:
    if a.min() == a.max() or b.min() == b.max():
        return None
    if method == "spearman":
        a, b = _ranks(a), _ranks(b)
    return float(np.clip(np.corrcoef(a, b)[0, 1], -1, 1))


def _ranks(values: np.ndarray) -> np.ndarray:
    """1-based ranks, tied values sharing the average of their places."""
    _, inverse, counts = np.unique(values, return_inverse=True, return_counts=True)
    return (np.cumsum(counts) - (counts - 1) / 2)[inverse]
