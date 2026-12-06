"""Independent checks of the EDA figures: pandas and scipy against the numpy that produced them.

Nothing here is shared with the code being checked, including its constants.
"""

import math

import numpy as np
import pandas as pd
from scipy import stats

# Prism's name for each statistic, and the name pandas describe() gives it.
DESCRIBED = {
    "mean": "mean",
    "median": "50%",
    "std": "std",
    "min": "min",
    "max": "max",
    "p25": "25%",
    "p75": "75%",
}


def verify_describe(frame: pd.DataFrame, output: dict) -> dict:
    checks = []
    for name in _numeric(frame):
        column, found = frame[name], output["columns"].get(name, {})
        if found.get("type") != "numeric":
            checks.append((f"{name}.type", found.get("type"), "numeric"))
        described = column.astype(float).describe()
        checks.append((f"{name}.null_count", found.get("null_count"), len(column) - column.count()))
        for ours, theirs in DESCRIBED.items():
            value = float(described[theirs])
            checks.append(
                (f"{name}.{ours}", found.get(ours), value if np.isfinite(value) else None)
            )
    return _verdict(checks)


def verify_outliers(
    frame: pd.DataFrame, found: dict, method: str, columns: list[str] | None = None
) -> dict:
    checks = []
    for name in columns or _numeric(frame):
        positions = _positions(frame[name], method)
        ours = found.get(name, {})
        checks.append((f"{name}.outlier_count", ours.get("outlier_count"), len(positions)))
        checks.append(
            (f"{name}.outlier_indices_sample", ours.get("outlier_indices_sample"), positions[:10])
        )
    return _verdict(checks)


def _numeric(frame: pd.DataFrame) -> list[str]:
    return [
        name
        for name in frame.columns
        if pd.api.types.is_numeric_dtype(frame[name])
        and not pd.api.types.is_bool_dtype(frame[name])
        and frame[name].count()
    ]


def _positions(column: pd.Series, method: str) -> list[int]:
    values = column.astype(float)
    if values.nunique() < 2:
        return []
    if method == "zscore":
        scores = stats.zscore(values.to_numpy(), ddof=0, nan_policy="omit")
        outlying = np.abs(scores) > 3
    else:
        described = values.describe()
        reach = 1.5 * (described["75%"] - described["25%"])
        outlying = (values < described["25%"] - reach) | (values > described["75%"] + reach)
    return np.flatnonzero(outlying).tolist()


def _same(ours, theirs) -> bool:
    if isinstance(ours, float) and isinstance(theirs, float):
        return math.isclose(ours, theirs, rel_tol=1e-9, abs_tol=1e-12)
    return ours == theirs


def _verdict(checks: list[tuple]) -> dict:
    """The shape of `ValidationResult`, from (name, our value, the verifier's value)."""
    discrepancies = [
        {"value": name, "tool": ours, "verifier": theirs}
        for name, ours, theirs in checks
        if not _same(ours, theirs)
    ]
    status = "fail" if discrepancies else "pass" if checks else "warn"
    return {
        "status": status,
        "checked_values": [name for name, _, _ in checks],
        "discrepancies": discrepancies,
    }
