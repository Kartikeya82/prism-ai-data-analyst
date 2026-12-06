"""Encoding, scaling and new columns. Which columns get which step is decided by fixed rules here;
numpy computes, and the verifier replays every step in pandas. A column with gaps is never
transformed: the user is told to clean first."""

import numpy as np
import pandas as pd

from backend.analytics.cleaning.planner import citation
from backend.data.schema import column_type

ONE_HOT_MAX = 10  # at most this many distinct values: one column each; more: label codes
SKEW_OVER = 1.0
FIRST_ROUND = "fill them first (ask to clean this dataset)"


def skewness(x: np.ndarray) -> float | None:
    """Adjusted Fisher-Pearson skewness, as pandas computes it."""
    n = len(x)
    spread = x.std(ddof=1) if n > 1 else 0.0
    if n < 3 or spread == 0:
        return None
    return float(n / ((n - 1) * (n - 2)) * np.sum(((x - x.mean()) / spread) ** 3))


def date_parts(column: pd.Series) -> dict[str, pd.array]:
    """Year, month, day, day of week (Monday = 0) and weekend flag; a missing date stays missing."""
    values = column.to_numpy(dtype="datetime64[ns]")
    gone = np.isnat(values)
    days, months = values.astype("datetime64[D]"), values.astype("datetime64[M]")
    year = values.astype("datetime64[Y]").astype(np.int64) + 1970
    month = months.astype(np.int64) % 12 + 1
    day = (days - months.astype("datetime64[D]")).astype(np.int64) + 1
    weekday = (days.astype(np.int64) + 3) % 7  # 1 January 1970 was a Thursday
    made = {
        "year": year,
        "month": month,
        "day": day,
        "day_of_week": weekday,
        "is_weekend": (weekday >= 5).astype(np.int64),
    }
    return {k: pd.arrays.IntegerArray(v.astype(np.int64), gone) for k, v in made.items()}


PARTS = ["year", "month", "day", "day_of_week", "is_weekend"]


def _new_names(frame: pd.DataFrame, names: list[str]) -> bool:
    return len(set(names)) == len(names) and not set(names) & set(frame.columns)


def _step(kind, column, parameters, default_on=True) -> tuple:
    return kind, column, parameters, default_on


def _finish(wanted: list[tuple]) -> list[dict]:
    return [
        {
            "id": f"s{i}",
            "kind": kind,
            "column": column,
            "parameters": parameters,
            "citation": citation(kind, column, parameters),
            "default_on": default_on,
        }
        for i, (kind, column, parameters, default_on) in enumerate(wanted, 1)
    ]


def _gaps(frame: pd.DataFrame, name: str) -> bool:
    return bool(frame[name].isna().any())


def plan_encode(
    frame: pd.DataFrame, column: str | None = None, method: str | None = None
) -> tuple[list[dict], list[str]]:
    wanted, flagged = [], []
    for name in [column] if column else frame.columns:
        if column_type(frame[name]) != "categorical":
            if column:
                flagged.append(f"{name}: only text columns are encoded.")
            continue
        if _gaps(frame, name):
            flagged.append(f"{name}: has missing values; {FIRST_ROUND}.")
            continue
        values = np.unique(frame[name].astype(str).to_numpy())
        k = len(values)
        if k < 2:
            flagged.append(f"{name}: has one value, so there is nothing to encode.")
            continue
        kind = {"one_hot": "one_hot", "label": "label"}.get(method or "") or (
            "one_hot" if k <= ONE_HOT_MAX else "label"
        )
        asked = method is not None
        everything_differs = k == len(frame)  # looks like an identifier: proposed, switched off
        if kind == "one_hot":
            names = [f"{name}_{v}" for v in values]
            if not _new_names(frame, names):
                flagged.append(f"{name}: a column named like its encoding exists already.")
                continue
            parameters = {"categories": values.tolist(), "new_columns": names, "asked": asked}
        else:
            parameters = {"count": k, "asked": asked}
        wanted.append(_step(kind, name, parameters, not everything_differs))
    return _finish(wanted), flagged


def _identifier_like(name: str, x: np.ndarray) -> bool:
    low = name.lower()
    named = low in ("id", "index") or low.endswith(("_id", " id"))
    return named and bool(np.all(x == np.round(x))) and len(np.unique(x)) == len(x)


def plan_scale(
    frame: pd.DataFrame, method: str = "standard", coded: frozenset = frozenset()
) -> tuple[list[dict], list[str]]:
    wanted, flagged = [], []
    for name in frame.columns:
        if column_type(frame[name]) != "numeric":
            continue
        if _gaps(frame, name):
            flagged.append(f"{name}: has missing values; {FIRST_ROUND}.")
            continue
        x = frame[name].to_numpy(dtype=float)
        if len(np.unique(x)) < 2:
            flagged.append(f"{name}: has one value, so it cannot be scaled.")
            continue
        on = not (_identifier_like(name, x) or name in coded)
        if method == "minmax":
            wanted.append(_step("minmax", name, {"min": float(x.min()), "max": float(x.max())}, on))
        else:
            wanted.append(
                _step("standard", name, {"mean": float(x.mean()), "std": float(x.std())}, on)
            )
    return _finish(wanted), flagged


def plan_features(
    frame: pd.DataFrame,
    log: list[str] | None = None,
    polynomial: list[str] | None = None,
    interaction: list[str] | None = None,
) -> tuple[list[dict], list[str]]:
    wanted, flagged = [], []

    def numeric(name: str) -> np.ndarray | None:
        if name not in frame.columns or column_type(frame[name]) != "numeric":
            flagged.append(f"{name}: is not a numeric column.")
        elif _gaps(frame, name):
            flagged.append(f"{name}: has missing values; {FIRST_ROUND}.")
        else:
            return frame[name].to_numpy(dtype=float)
        return None

    def add(kind, name, new, parameters, on=True):
        if _new_names(frame, new):
            wanted.append(_step(kind, name, parameters, on))
        else:
            flagged.append(f"{name}: a column named {', '.join(new)} exists already.")

    asked = bool(log or polynomial or interaction)
    if not asked:
        for name in frame.columns:
            kind = column_type(frame[name])
            if kind == "datetime":
                new = [f"{name}_{p}" for p in PARTS]
                add("datetime_parts", name, new, {"new_columns": new})
            elif kind == "numeric" and (x := numeric(name)) is not None:
                s = skewness(x)
                if s is not None and s > SKEW_OVER and x.min() > 0:
                    add(
                        "log",
                        name,
                        [f"{name}_log"],
                        {"skewness": s, "min": float(x.min()), "asked": False},
                    )
    for name in log or []:
        if (x := numeric(name)) is None:
            continue
        if x.min() <= 0:
            flagged.append(f"{name}: has values of zero or less, so it has no log.")
        else:
            add(
                "log",
                name,
                [f"{name}_log"],
                {"skewness": skewness(x), "min": float(x.min()), "asked": True},
            )
    for name in polynomial or []:
        if numeric(name) is not None:
            add("squared", name, [f"{name}_squared"], {"new_column": f"{name}_squared"})
    if interaction and len(interaction) == 2 and interaction[0] != interaction[1]:
        a, b = interaction
        if numeric(a) is not None and numeric(b) is not None:
            new = f"{a}_x_{b}"
            add("interaction", a, [new], {"other": b, "new_column": new})
    return _finish(wanted), flagged


def apply_transformations(
    frame: pd.DataFrame, steps: list[dict]
) -> tuple[pd.DataFrame, list[dict]]:
    """The table after the steps, in the order given, and each step as applied with its figures
    taken from the data as it then stood."""
    frame, applied = frame.copy(), []
    for step in steps:
        kind, c = step["kind"], step["column"]
        if c not in frame.columns:
            raise ValueError(f"The column {c} is not in the table.")
        if frame[c].isna().any() and kind != "datetime_parts":
            raise ValueError(f"{c} has missing values; fill them first.")
        if kind == "one_hot":
            values = np.unique(frame[c].astype(str).to_numpy())
            names = [f"{c}_{v}" for v in values]
            if not _new_names(frame.drop(columns=c), names):
                raise ValueError(f"A column named like the encoding of {c} exists already.")
            where = frame.columns.get_loc(c)
            raw = frame[c].astype(str).to_numpy()
            for i, (v, name) in enumerate(zip(values, names)):
                frame.insert(where + i, name, (raw == v).astype(np.int64))
            frame = frame.drop(columns=c)
            parameters = {
                "categories": values.tolist(),
                "new_columns": names,
                "asked": step["parameters"].get("asked", False),
            }
        elif kind == "label":
            values, codes = np.unique(frame[c].astype(str).to_numpy(), return_inverse=True)
            frame[c] = codes.astype(np.int64)
            parameters = {
                "count": len(values),
                "map": {v: i for i, v in enumerate(values.tolist())},
                "asked": step["parameters"].get("asked", False),
            }
        elif kind in ("standard", "minmax"):
            x = frame[c].to_numpy(dtype=float)
            if len(np.unique(x)) < 2:
                raise ValueError(f"{c} has one value, so it cannot be scaled.")
            if kind == "standard":
                parameters = {"mean": float(x.mean()), "std": float(x.std())}
                frame[c] = (x - parameters["mean"]) / parameters["std"]
            else:
                parameters = {"min": float(x.min()), "max": float(x.max())}
                frame[c] = (x - parameters["min"]) / (parameters["max"] - parameters["min"])
        elif kind == "datetime_parts":
            parts = date_parts(frame[c])
            names = [f"{c}_{p}" for p in PARTS]
            if not _new_names(frame, names):
                raise ValueError(f"A column named like a part of {c} exists already.")
            for p, name in zip(PARTS, names):
                frame[name] = pd.Series(parts[p], index=frame.index)
            parameters = {"new_columns": names}
        elif kind == "log":
            x = frame[c].to_numpy(dtype=float)
            if x.min() <= 0:
                raise ValueError(f"{c} has values of zero or less, so it has no log.")
            if f"{c}_log" in frame.columns:
                raise ValueError(f"A column named {c}_log exists already.")
            frame[f"{c}_log"] = np.log(x)
            parameters = {
                "skewness": skewness(x),
                "min": float(x.min()),
                "asked": step["parameters"].get("asked", False),
            }
        elif kind == "squared":
            new = f"{c}_squared"
            if new in frame.columns:
                raise ValueError(f"A column named {new} exists already.")
            frame[new] = frame[c].to_numpy(dtype=float) ** 2
            parameters = {"new_column": new}
        else:
            other = step["parameters"]["other"]
            new = f"{c}_x_{other}"
            if new in frame.columns or other not in frame.columns:
                raise ValueError(f"The interaction of {c} and {other} cannot be made.")
            frame[new] = frame[c].to_numpy(dtype=float) * frame[other].to_numpy(dtype=float)
            parameters = {"other": other, "new_column": new}
        applied.append(
            {
                **step,
                "parameters": parameters,
                "citation": citation(kind, c, parameters),
                "rows_before": len(frame),
                "rows_after": len(frame),
            }
        )
    return frame, applied
