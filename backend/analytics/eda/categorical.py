"""One categorical or yes/no column: how often each value appears."""

import numpy as np
import pandas as pd

from backend.data.schema import column_type

TOP = 10
HIGH_CARDINALITY = 50


def analyse_categorical(frame: pd.DataFrame, column: str, top_n: int = TOP) -> dict:
    """The shape of `CategoricalOutput`, without its validation."""
    if column not in frame.columns:
        raise ValueError(f"There is no column named '{column}'.")
    if column_type(frame[column]) not in ("categorical", "boolean"):
        raise ValueError(f"'{column}' is not a categorical or yes/no column.")
    present = np.array([str(value) for value in frame[column].dropna()], dtype=object)
    values, counts = np.unique(present, return_counts=True) if len(present) else ([], [])
    # Most frequent first; equal counts in alphabetical order, so every run gives the same list.
    ranked = sorted(zip(values, counts), key=lambda item: (-item[1], item[0]))
    shown = [
        {"value": str(value), "count": int(count), "percent": 100 * int(count) / len(present)}
        for value, count in ranked[:top_n]
    ]
    return {
        "column": column,
        "n": len(present),
        "null_count": len(frame) - len(present),
        "cardinality": len(ranked),
        "high_cardinality": len(ranked) > HIGH_CARDINALITY,
        "values": shown,
        "other_count": len(present) - sum(item["count"] for item in shown),
    }
