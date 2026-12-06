"""Outliers in numeric columns, computed with numpy."""

import numpy as np
import pandas as pd

from backend.analytics.eda.describe import numbers
from backend.data.schema import column_type

THRESHOLDS = {"iqr": 1.5, "zscore": 3.0}
SAMPLE = 10


def detect_outliers(
    frame: pd.DataFrame, method: str = "iqr", columns: list[str] | None = None
) -> dict:
    """{column: `ColumnOutliers`} for the named columns, or every numeric one."""
    threshold = THRESHOLDS[method]
    numeric = [name for name in frame.columns if column_type(frame[name]) == "numeric"]
    for name in columns or []:
        if name not in numeric:
            raise ValueError(f"'{name}' is not a numeric column.")
    found = {}
    for name in columns or numeric:
        positions = np.flatnonzero(_outlying(numbers(frame[name]), method, threshold))
        found[name] = {
            "method": method,
            "threshold": threshold,
            "outlier_count": len(positions),
            "outlier_indices_sample": positions[:SAMPLE].tolist(),
        }
    return found


def _outlying(values: np.ndarray, method: str, threshold: float) -> np.ndarray:
    """True for each outlying row. A comparison with NaN is False, so nulls never are."""
    present = values[~np.isnan(values)]
    # Rounding can give equal values a tiny spread, so they are ruled out first.
    if present.min() == present.max():
        return np.zeros(len(values), dtype=bool)
    if method == "zscore":
        return np.abs(values - present.mean()) / present.std() > threshold
    low, high = np.percentile(present, [25, 75])
    reach = threshold * (high - low)
    return (values < low - reach) | (values > high + reach)
