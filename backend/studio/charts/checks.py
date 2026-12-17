"""Checks on the new charts: what a tile can be held to without trusting its own query.

Each check that applies is one of the existing kinds (the parts add up to the total over the same rows;
a count is not above the rows) or the independent recount: the tile's numbers worked out again in pandas
from Prism's typed reading of the file, on a path that shares no code with the SQL. A chart whose checks
pass and whose recount agreed is "Verified".
"""

import numpy as np
import pandas as pd

from backend.studio import semantics
from backend.studio.invariants import (
    RECOUNT,
    Check,
    _by_group,
    _group_names,
    _same,
    breakdown_matches_total,
    count_within_rows,
    load_frame,
    mask,
    shares_within_bounds,
)
from backend.studio.spec import ADDITIVE, Spec, Tile
from backend.studio.state import UNKNOWN, Condition, DashboardState

JOIN = "\x1f"


def _recountable(spec: Spec, conditions: list[Condition], fields: list[str]) -> bool:
    kinds = {c.name: c.type for c in spec.dataset.columns}
    for c in conditions:  # category values are compared as text, which only text columns agree on
        if not (c.start or c.end or c.grain) and kinds.get(c.field) != "categorical":
            return False
    return all(kinds.get(f) in ("categorical", "datetime") for f in fields)


def _labels(spec: Spec, frame: pd.DataFrame, dimension, state: DashboardState) -> pd.Series:
    grain = semantics.grain_of(dimension, state)
    column = frame[dimension.field]
    names = _group_names(spec, column, grain) if grain else column.astype("string")
    return names.fillna(UNKNOWN).astype(object)


def _frame(record, version, spec, conditions) -> pd.DataFrame | None:
    frame = load_frame(record, version) if record is not None else None
    return None if frame is None else frame[mask(frame, spec, conditions)]


def _verdict(wrong: list[str], count: int) -> Check:
    detail = (
        f"Recounted {count} value{'s' if count != 1 else ''} in pandas: all match."
        if not wrong
        else "The recount disagrees: " + "; ".join(wrong[:3]) + "."
    )
    return Check(RECOUNT, not wrong, detail)


def _grid_recount(spec, tile, conditions, state, shown, record, version) -> Check | None:
    dims = {d.id: d for d in spec.dimensions}
    group, split = dims[tile.dimension], dims[tile.series]
    if not _recountable(spec, conditions, [group.field, split.field]):
        return None
    frame = _frame(record, version, spec, conditions)
    if frame is None:
        return None
    parts = {m.id: m for m in spec.measures}
    measure = parts[tile.measure]
    key = _labels(spec, frame, group, state) + JOIN + _labels(spec, frame, split, state)
    counted = _by_group(frame, key, measure, parts, False)
    rows = shown.get("categories") or shown.get("row_labels") or []
    columns = [s["label"] for s in shown["series"]] if "series" in shown else shown["column_labels"]
    values = (
        [s["values"] for s in shown["series"]]  # stacked: by series, then by group
        if "series" in shown
        else [list(col) for col in zip(*shown["cells"])] if shown["cells"] else []
    )
    wrong, count = [], 0
    for j, column in enumerate(columns):
        for i, row in enumerate(rows):
            again = counted.get(f"{row}{JOIN}{column}")
            again = None if again is None or pd.isna(again) else float(again)
            if again is None and measure.op in ADDITIVE and "series" in shown:
                again = 0.0
            shown_value = values[j][i]
            count += 1
            if not _same(None if shown_value is None else float(shown_value), again):
                wrong.append(f"{row} / {column}: {shown_value} against {again}")
    return _verdict(wrong, count)


def _points_recount(spec, tile, conditions, state, shown, record, version) -> Check | None:
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    if not _recountable(spec, conditions, [dimension.field]):
        return None
    frame = _frame(record, version, spec, conditions)
    if frame is None:
        return None
    parts = {m.id: m for m in spec.measures}
    labels = _labels(spec, frame, dimension, state)
    x, y = (_by_group(frame, labels, parts[i], parts, False) for i in tile.measures)
    wrong = []
    for label, a, b in shown["points"]:
        for name, got, again in (("x", a, x.get(label)), ("y", b, y.get(label))):
            again = None if again is None or pd.isna(again) else float(again)
            if not _same(float(got), again):
                wrong.append(f"{label} {name}: {got} against {again}")
    return _verdict(wrong, 2 * len(shown["points"]))


def _histogram_recount(spec, tile, conditions, state, shown, record, version) -> Check | None:
    frame = _frame(record, version, spec, conditions)
    if frame is None:
        return None
    values = frame[tile.field].dropna().to_numpy(dtype=float)
    edges = [shown["bins"][0]["low"]] + [b["high"] for b in shown["bins"]]
    counted = np.histogram(values, bins=edges)[0]
    wrong = [
        f"{b['label']}: {b['count']} against {c}"
        for b, c in zip(shown["bins"], counted)
        if b["count"] != c
    ]
    if len(values) != shown["count"]:
        wrong.append(f"{shown['count']} values counted against {len(values)}")
    return _verdict(wrong, len(shown["bins"]))


def run(spec, tile, conditions, state, shown, ask, record, version) -> list[Check]:
    """The checks that apply to a tile with its own query. Each may cost one more query."""
    found: list[Check | None] = []
    parts = {m.id: m for m in spec.measures}
    if tile.kind in ("stacked_bar", "stacked_bar_100", "stacked_area"):
        measure = parts[tile.measure]
        total = ask(semantics.total_sql(spec, measure.id, conditions))["rows"][0]
        found.append(
            breakdown_matches_total(
                [(r[0], r[1]) for r in shown["rows"]], total[0], shown["cut_off"]
            )
        )
        if measure.op == "count":
            found.append(count_within_rows(shown["totals"], total[2]))
        found.append(_grid_recount(spec, tile, conditions, state, shown, record, version))
    elif tile.kind in ("matrix", "heatmap"):
        measure = parts[tile.measure]
        if measure.op in ADDITIVE and shown["cells"]:
            total = ask(semantics.total_sql(spec, measure.id, conditions))["rows"][0]
            sums = [
                (label, sum(v or 0 for v in line))
                for label, line in zip(shown["row_labels"], shown["cells"])
            ]
            found.append(breakdown_matches_total(sums, total[0], shown["cut_off"]))
        found.append(_grid_recount(spec, tile, conditions, state, shown, record, version))
    elif tile.kind == "histogram":
        if shown.get("bins"):
            added = sum(b["count"] for b in shown["bins"])
            found.append(
                Check(
                    "Bins add up to the values counted",
                    added == shown["count"],
                    f"The {len(shown['bins'])} bins hold {added:,}; the column has {shown['count']:,} values.",
                )
            )
            found.append(_histogram_recount(spec, tile, conditions, state, shown, record, version))
    elif tile.kind == "scatter" and shown["points"]:
        found.append(_points_recount(spec, tile, conditions, state, shown, record, version))
    return [c for c in found if c is not None]


def extra(tile: Tile, shown: dict) -> list[Check]:
    """Checks that come with the kind of tile, beside the ones every grouped tile has."""
    if tile.kind in ("pie", "donut") and shown.get("shares"):
        return [c for c in [shares_within_bounds(shown["shares"])] if c is not None]
    return []
