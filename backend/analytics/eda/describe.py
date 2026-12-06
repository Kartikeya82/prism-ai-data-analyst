"""Descriptive statistics, computed with numpy."""

import numpy as np
import pandas as pd

from backend.data.schema import column_type

STATISTICS = {
    "mean": np.mean,
    "median": np.median,
    "std": lambda values: np.std(values, ddof=1) if len(values) > 1 else np.nan,
    "min": np.min,
    "max": np.max,
    "p25": lambda values: np.percentile(values, 25),
    "p75": lambda values: np.percentile(values, 75),
}


def numbers(column: pd.Series) -> np.ndarray:
    """The column as floats, with NaN where there is no value, one entry for every row."""
    return column.to_numpy(dtype=float, na_value=np.nan)


def describe_dataset(frame: pd.DataFrame) -> dict:
    """The shape of `DescribeDatasetOutput`, without its validation."""
    return {
        "row_count": len(frame),
        "column_count": frame.shape[1],
        "columns": {name: _column(frame[name]) for name in frame.columns},
    }


def _column(column: pd.Series) -> dict:
    kind = column_type(column)
    values = numbers(column.dropna()) if kind == "numeric" else np.array([])
    found = {
        "type": kind,
        "null_count": int(column.isna().sum()),
        "unique_count": int(column.nunique()),
    }
    for name, compute in STATISTICS.items():
        result = compute(values) if len(values) else np.nan
        # JSON has no infinity or NaN.
        found[name] = float(result) if np.isfinite(result) else None
    return found
