"""Which columns a model may use, and the numeric table it is given. Rules only: columns that cannot
help are left out and reported, rows with a gap are dropped and counted, nothing is filled in."""

import numpy as np
import pandas as pd

from backend.analytics.cleaning.transforms import _identifier_like
from backend.data.schema import column_type

ONE_HOT_MAX = 10  # text columns with more distinct values are left out
MAX_PREDICTORS = 30
DROPPED_ROWS_WARNING = 0.2


def select(
    frame: pd.DataFrame,
    target: str,
    features: list[str] | None = None,
    derived: frozenset = frozenset(),
) -> tuple[list[str], list[dict]]:
    """The columns that can be predictors, and the ones left out with the reason."""
    if target not in frame.columns:
        raise ValueError(f"There is no column named '{target}'.")
    wanted = features or [c for c in frame.columns if c != target]
    for name in wanted:
        if name not in frame.columns:
            raise ValueError(f"There is no column named '{name}'.")
    chosen, excluded = [], []
    for name in dict.fromkeys(wanted):
        reason = _reason(frame, name, target, derived)
        if name == target:
            reason = "it is the column to predict"
        (excluded.append({"column": name, "reason": reason}) if reason else chosen.append(name))
    if not chosen:
        raise ValueError(
            "No column can be used to predict it. "
            + "; ".join(f"{e['column']}: {e['reason']}" for e in excluded[:5])
        )
    return chosen, excluded


def _reason(frame: pd.DataFrame, name: str, target: str, derived: frozenset) -> str | None:
    column, kind = frame[name], column_type(frame[name])
    present = column.dropna()
    if name in derived:
        return f"it was made from {target} by an earlier step"
    if kind == "datetime":
        return "a date column: add date parts first"
    if present.nunique() < 2:
        return "it has one value or none"
    if kind == "numeric" and _identifier_like(name, present.to_numpy(dtype=float)):
        return "it looks like an identifier"
    if kind == "categorical":
        if present.nunique() > ONE_HOT_MAX:
            return f"a text column with more than {ONE_HOT_MAX} values: label-encode it first"
        if present.nunique() == len(present):
            return "every value is different, like an identifier"
    return None


def design(frame: pd.DataFrame, target: str, columns: list[str]) -> dict:
    """Rows with no gap in the target or a predictor; text columns as 0/1 columns, the first level
    of each left out; yes/no as 0/1. Returns X (floats), y (the target, as it is), the number of
    rows dropped, and the columns dropped from a set that always sums to 1."""
    rows = frame[[*columns, target]].dropna()
    n_dropped = len(frame) - len(rows)
    parts, dropped_first, excluded = {}, [], []
    for name in columns:
        kind = column_type(rows[name])
        if kind == "numeric":
            parts[name] = rows[name].to_numpy(dtype=float)
        elif kind == "boolean":
            parts[name] = rows[name].astype(float).to_numpy()
        else:
            values = rows[name].astype(str).to_numpy()
            levels = np.unique(values)
            for level in levels[1:]:
                parts[f"{name}_{level}"] = (values == level).astype(float)
            dropped_first.append(f"{name}_{levels[0]}")
    X = pd.DataFrame(parts, index=rows.index)
    # One-hot columns from an earlier step keep every level, which add up to the intercept.
    booleans = [c for c in columns if column_type(rows[c]) == "boolean" and "_" in c]
    groups: dict[str, list[str]] = {}
    for c in booleans:
        groups.setdefault(c.rsplit("_", 1)[0], []).append(c)
    for prefix, members in groups.items():
        if len(members) > 1 and bool(np.all(X[members].sum(axis=1) == 1)):
            X = X.drop(columns=members[0])
            dropped_first.append(members[0])
    for name in list(X.columns):
        if X[name].nunique() < 2:
            X = X.drop(columns=name)
            excluded.append({"column": name, "reason": "it has one value among the rows used"})
    if X.shape[1] > MAX_PREDICTORS:
        raise ValueError(
            f"{X.shape[1]} predictors is too many; name at most {MAX_PREDICTORS} columns."
        )
    if X.shape[1] == 0:
        raise ValueError("No predictor varies among the rows with no gaps.")
    return {
        "X": X,
        "y": rows[target],
        "n_dropped": n_dropped,
        "dropped_first": dropped_first,
        "excluded": excluded,
    }


def dropped_warning(n_dropped: int, n_total: int) -> str | None:
    if n_total and n_dropped / n_total > DROPPED_ROWS_WARNING:
        return f"{n_dropped:,} of {n_total:,} rows have a gap and were left out; clean the data first for a fuller fit."
    return None
