"""Checks joins and stacks by another route than the one that built them: plain Python sets and
counters for the join counts, and totals of the inputs against totals of the result."""

from collections import Counter

import pandas as pd
from pandas.api import types

from backend.analytics.validation.verifier import _verdict

CLOSE = 1e-6  # absolute; totals are also compared relatively


def merged(verdicts: list[dict]) -> dict:
    checked = [name for v in verdicts for name in v["checked_values"]]
    differ = [d for v in verdicts for d in v["discrepancies"]]
    status = "fail" if differ else "pass" if checked else "warn"
    return {"status": status, "checked_values": checked, "discrepancies": differ}


def _values(series: pd.Series) -> list:
    return [v for v, empty in zip(series.tolist(), series.isna()) if not empty]


def verify_keys(left: pd.DataFrame, right: pd.DataFrame, candidates: list[dict]) -> dict:
    checks = []
    for c in candidates:
        ours, theirs = set(_values(left[c["column"]])), set(_values(right[c["right_column"]]))
        name = c["column"]
        checks.append((f"{name}.left_distinct", c["left_distinct"], len(ours)))
        checks.append((f"{name}.right_distinct", c["right_distinct"], len(theirs)))
        overlap = len(ours & theirs) / min(len(ours), len(theirs))
        checks.append((f"{name}.overlap", c["overlap"], overlap, CLOSE))
    return _verdict(checks)


def verify_preview(left, right, key: str, right_key: str, preview: dict) -> dict:
    ours, theirs = Counter(_values(left[key])), Counter(_values(right[right_key]))
    matched = sum(n for v, n in ours.items() if v in theirs)
    other = sum(n for v, n in theirs.items() if v in ours)
    inner = sum(n * theirs[v] for v, n in ours.items())
    rows = {
        "inner": inner,
        "left": inner + len(left) - matched,
        "outer": inner + len(left) - matched + len(right) - other,
    }
    return _verdict(
        [
            ("left_matched", preview["left_matched"], matched),
            ("left_unmatched", preview["left_unmatched"], len(left) - matched),
            ("right_matched", preview["right_matched"], other),
            ("right_unmatched", preview["right_unmatched"], len(right) - other),
            (
                "left_repeated",
                preview["left_repeated"],
                sum(n for v, n in ours.items() if theirs[v] > 1),
            ),
            (
                "right_repeated",
                preview["right_repeated"],
                sum(n for v, n in theirs.items() if ours[v] > 1),
            ),
            *[(f"rows.{mode}", preview["rows"][mode], rows[mode]) for mode in rows],
        ]
    )


def _numeric(series: pd.Series) -> bool:
    return types.is_numeric_dtype(series) and not types.is_bool_dtype(series)


def verify_join(left, right, key, right_key, mode, joined, renamed: dict) -> dict:
    """The row count, and for each numeric column the total it must have: every input row's value
    times the number of rows of the result it appears in."""
    ours, theirs = Counter(_values(left[key])), Counter(_values(right[right_key]))
    # How many result rows each input row appears in.
    left_times = [theirs[v] for v in left[key].tolist()]
    right_times = [ours[v] for v in right[right_key].tolist()]
    if mode in ("left", "outer"):
        left_times = [max(n, 1) for n in left_times]
    only_right = right_times.count(0)
    if mode == "outer":
        right_times = [max(n, 1) for n in right_times]
    rows = sum(left_times) + (only_right if mode == "outer" else 0)
    checks = [("joined.rows", len(joined), rows)]
    sides = [(left, left_times, {}, key), (right, right_times, renamed, right_key)]
    for frame, times, names, own_key in sides:
        for column in frame.columns:
            if column == own_key or not _numeric(frame[column]):
                continue
            name = names.get(column, column)
            expected = float((frame[column].fillna(0).astype(float) * times).sum())
            got = float(joined[name].fillna(0).astype(float).sum())
            checks.append((f"joined.{name}.total", got, expected, CLOSE))
    return _verdict(checks)


def verify_stack(frames: dict[str, pd.DataFrame], on_mismatch: str, stacked) -> dict:
    checks = [("stacked.rows", len(stacked), sum(len(f) for f in frames.values()))]
    spellings = {c.lower() for f in frames.values() for c in f.columns}
    if on_mismatch == "drop":
        spellings = set.intersection(*[{c.lower() for c in f.columns} for f in frames.values()])
    found = sorted(c.lower() for c in stacked.columns)
    checks.append(("stacked.columns", found, sorted([*spellings, "source_file"])))
    for name, frame in frames.items():
        part = stacked[stacked["source_file"] == name]
        checks.append((f"{name}.rows", len(part), len(frame)))
        own = {c.lower(): c for c in frame.columns}
        for column in stacked.columns:
            source = own.get(column.lower())
            if source is None:
                # A file without the column must have only gaps there.
                if column != "source_file":
                    checks.append((f"{name}.{column}.empty", int(part[column].notna().sum()), 0))
                continue
            present = int(frame[source].notna().sum())
            checks.append((f"{name}.{column}.values", int(part[column].notna().sum()), present))
            if _numeric(stacked[column]):
                expected = float(pd.to_numeric(frame[source]).astype(float).sum())
                got = float(part[column].astype(float).sum())
                checks.append((f"{name}.{column}.total", got, expected, CLOSE))
    return _verdict(checks)
