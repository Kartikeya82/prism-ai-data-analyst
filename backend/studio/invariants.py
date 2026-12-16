"""Independent checks on a tile's numbers. A check that cannot apply returns None, not a pass.

A tile whose checks all pass is "Query checked". It is "Verified" only when the independent recount
also ran and agreed: the tile's numbers worked out again in pandas, on a path that shares no code
with the SQL. A tile with no check is "Spec checked" and a tile with a failed check is "Check failed".
"""

import math
import os
import threading
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from backend.studio.spec import Measure, Spec, Tile
from backend.studio.state import UNKNOWN, Condition, DashboardState

RECOUNT = "Independent recount"
RECOUNT_MB = float(
    os.environ.get("PRISM_STUDIO_RECOUNT_MB", "200")
)  # larger files are not recounted


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


def _same(a: float | None, b: float | None) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6)


def breakdown_matches_total(rows: list, total: float, cut_off: bool = False) -> Check | None:
    """The bars add up to the total over the same rows, Unknown included."""
    if cut_off:  # the result was cut at the row limit, so the sum is not the whole breakdown
        return None
    added = sum(value for _, value in rows)
    ok = _same(added, total)
    return Check(
        "Breakdown adds up to the total",
        ok,
        f"The {len(rows)} groups add up to {added:,.2f}; the total is {total:,.2f}.",
    )


def filtered_within_unfiltered(filtered: float, unfiltered: float, lowest: float) -> Check | None:
    """With a filter on, a measure whose rows are never negative cannot go up."""
    if lowest < 0:  # refunds make a filtered sum able to exceed the unfiltered one
        return None
    ok = filtered <= unfiltered or _same(filtered, unfiltered)
    return Check(
        "Filtering does not add",
        ok,
        f"Filtered {filtered:,.2f}; unfiltered {unfiltered:,.2f}.",
    )


def count_within_rows(counts: list[float], rows: int) -> Check | None:
    """A count cannot be larger than the number of rows it was counted over."""
    if not counts:
        return None
    most = max(counts)
    return Check(
        "Count does not exceed the rows",
        most <= rows,
        f"The largest count is {most:,.0f}; the rows that pass are {rows:,}.",
    )


def shares_within_bounds(shares: list[float | None]) -> Check | None:
    """A share of a whole is between 0 and 100%. (No v1 tile is a share; pies and shares use this.)"""
    known = [s for s in shares if s is not None]
    if not known:
        return None
    low, high = min(known), max(known)
    return Check(
        "Shares are between 0% and 100%",
        low >= 0 and high <= 1 + 1e-9,
        f"The shares run from {low:.1%} to {high:.1%}.",
    )


def level(checks: list[Check]) -> str:
    if any(not c.ok for c in checks):
        return "Check failed"
    if any(c.name == RECOUNT for c in checks):
        return "Verified"
    return "Query checked" if checks else "Spec checked"


# --- the independent recount ----------------------------------------------------------------------

_frames: dict[tuple, pd.DataFrame] = {}
_frame_lock = threading.Lock()


def load_frame(record: dict, version: str) -> pd.DataFrame | None:
    """The file as Prism reads it, once per version. None when it is not a local file that fits."""
    from backend.data.schema import typed_table

    path = Path(record.get("path") or "")
    if path.suffix == ".s3" or not path.is_file() or path.stat().st_size > RECOUNT_MB * 1024 * 1024:
        return None
    key = (record["id"], version)
    with _frame_lock:
        if key not in _frames:
            _frames.clear()  # one dataset's frame at a time
            _frames[key] = typed_table(path)
        return _frames[key]


def _local(spec: Spec, column: pd.Series) -> pd.Series:
    if spec.timezone == "UTC":
        return column
    return column.dt.tz_localize("UTC").dt.tz_convert(spec.timezone).dt.tz_localize(None)


def _group_names(spec: Spec, column: pd.Series, grain: str) -> pd.Series:
    local = _local(spec, column)
    if grain == "year":
        return local.dt.year.astype("Int64").astype("string")
    if grain == "quarter":
        quarter = local.dt.quarter.astype("Int64").astype("string")
        return local.dt.year.astype("Int64").astype("string") + "-Q" + quarter
    return local.dt.strftime("%Y-%m").astype("string")


def mask(frame: pd.DataFrame, spec: Spec, conditions: list[Condition]) -> pd.Series:
    keep = pd.Series(True, index=frame.index)
    for c in conditions:
        column = frame[c.field]
        if c.start or c.end:
            day = _local(spec, column).dt.normalize()
            if c.start:
                keep &= (day >= pd.Timestamp(c.start)).fillna(False)
            if c.end:
                keep &= (day <= pd.Timestamp(c.end)).fillna(False)
            continue
        names = _group_names(spec, column, c.grain) if c.grain else column.astype("string")
        wanted = names.isin([v for v in c.values if v != UNKNOWN])
        keep &= wanted | (column.isna() if UNKNOWN in c.values else False)
    return keep


def _by_group(
    frame: pd.DataFrame, labels: pd.Series, measure: Measure, parts: dict, raw: bool
) -> pd.Series:
    """The measure for every group, as SQL defines it: no rows -> 0 for sums and counts."""
    if measure.op == "ratio":
        top = _by_group(frame, labels, parts[measure.numerator], parts, True)
        bottom = _by_group(frame, labels, parts[measure.denominator], parts, True)
        return (top / bottom.where(bottom != 0)).astype("float64")
    column = frame[measure.field] if measure.field else None
    grouped = column.groupby(labels) if column is not None else None
    if measure.op == "sum":
        return grouped.sum(min_count=1 if raw else 0)
    if measure.op == "average":
        return grouped.mean()
    if measure.op == "count":
        return grouped.count() if grouped is not None else labels.groupby(labels).size()
    if measure.op == "distinct_count":
        return grouped.nunique()
    return grouped.min() if measure.op == "min" else grouped.max()


def _recountable(spec: Spec, tile: Tile, conditions: list[Condition]) -> bool:
    kinds = {c.name: c.type for c in spec.dataset.columns}
    parts = {m.id: m for m in spec.measures}
    if any(parts[i].op == "growth" for i in tile.measure_ids):
        return False
    for c in conditions:  # category values are compared as text, which only text columns agree on
        if not (c.start or c.end or c.grain) and kinds.get(c.field) != "categorical":
            return False
    if tile.kind == "kpi":
        return True
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    return kinds.get(dimension.field) == "categorical" or kinds.get(dimension.field) == "datetime"


def recount(
    record: dict,
    version: str,
    spec: Spec,
    tile: Tile,
    conditions: list[Condition],
    state: DashboardState,
    shown: dict,
) -> Check | None:
    """The tile's numbers again, with pandas. None when this tile or file cannot be recounted."""
    from backend.studio import semantics

    has_numbers = "value" in shown if tile.kind == "kpi" else shown.get("rows") is not None
    if not has_numbers or not _recountable(spec, tile, conditions):
        return None
    frame = load_frame(record, version)
    if frame is None:
        return None
    parts = {m.id: m for m in spec.measures}
    frame = frame[mask(frame, spec, conditions)]
    if tile.kind == "kpi":
        labels = pd.Series("all", index=frame.index)
        rows = [["all", shown["value"]]]
    else:
        dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
        grain = semantics.grain_of(dimension, state)
        column = frame[dimension.field]
        names = _group_names(spec, column, grain) if grain else column.astype("string")
        labels = names.fillna(UNKNOWN).astype(object)
        rows = shown["rows"]
    wrong = []
    for n, measure_id in enumerate(tile.measure_ids):
        counted = _by_group(frame, labels, parts[measure_id], parts, False)
        for row in rows:
            label, value = row[0], (row[n + 1] if tile.kind != "kpi" else row[1])
            if tile.kind == "kpi" and counted.empty:  # no row passes: sums and counts are zero
                again = 0 if parts[measure_id].op in ("sum", "count", "distinct_count") else None
            else:
                again = counted.get(label)
                again = None if again is None or pd.isna(again) else float(again)
            if not _same(None if value is None else float(value), again):
                wrong.append(f"{label}: {value} against {again}")
        if (
            tile.kind != "kpi"
            and not shown["cut_off"]
            and set(counted.index) != {r[0] for r in rows}
        ):
            wrong.append("the groups differ")
    detail = (
        f"Recounted {len(rows)} value{'s' if len(rows) != 1 else ''} in pandas: all match."
        if not wrong
        else "The recount disagrees: " + "; ".join(wrong[:3]) + "."
    )
    return Check(RECOUNT, not wrong, detail)
