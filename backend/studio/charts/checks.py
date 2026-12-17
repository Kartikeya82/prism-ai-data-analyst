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
    _total,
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


# --- Week 12: the advanced charts ----------------------------------------------------------------------------


def _number(value) -> float | None:
    return None if value is None or pd.isna(value) else float(value)


def _waterfall_checks(spec, tile, conditions, state, shown, ask, record, version) -> list:
    from backend.studio.charts.waterfall import date_field

    parts = {m.id: m for m in spec.measures}
    measure = parts[tile.measure]
    steps = shown["steps"]
    first, last, middle = steps[0], steps[-1], steps[1:-1]
    added = first["value"] + sum(s["value"] for s in middle)
    found = [
        Check(
            "Steps add up from the start to the end",
            _same(added, last["value"]),
            f"The start {first['value']:,.2f} plus {len(middle)} steps is {added:,.2f}; "
            f"the end is {last['value']:,.2f}.",
        )
    ]
    field = date_field(spec, tile)
    both = [[*conditions, Condition(field, start=p.start, end=p.end)] for p in tile.periods]
    totals = [ask(semantics.total_sql(spec, measure.id, c))["rows"][0][0] for c in both]
    found.append(
        Check(
            "Start and end match the totals over each period",
            _same(first["value"], totals[0]) and _same(last["value"], totals[1]),
            f"Start {first['value']:,.2f} against {totals[0]:,.2f}; end {last['value']:,.2f} "
            f"against {totals[1]:,.2f}, worked out by separate queries.",
        )
    )
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    if _recountable(spec, both[0] + both[1], [dimension.field]):
        frames = [_frame(record, version, spec, c) for c in both]
        if all(f is not None for f in frames):
            counted = [
                _by_group(f, _labels(spec, f, dimension, state), measure, parts, False)
                for f in frames
            ]
            wrong = []
            for step in middle:
                a, b = (float(c.get(step["label"], 0.0) or 0.0) for c in counted)
                if not _same(step["value"], b - a):
                    wrong.append(f"{step['label']}: {step['value']} against {b - a}")
            for step, c in ((first, counted[0]), (last, counted[1])):
                if not _same(step["value"], float(c.sum())):
                    wrong.append(f"{step['label']}: {step['value']} against {float(c.sum())}")
            found.append(_verdict(wrong, len(steps)))
    return found


def _funnel_checks(spec, tile, conditions, state, shown, ask, record, version) -> list:
    from backend.studio.charts.funnel import stage_condition

    parts = {m.id: m for m in spec.measures}
    measure = parts[tile.measure]
    values = [s["value"] for s in shown["stages"]]
    found: list = []
    if measure.op == "count":
        matched = ask(semantics.total_sql(spec, measure.id, conditions))["rows"][0][2]
        found.append(count_within_rows([v or 0 for v in values], matched))
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    stage_conditions = [*conditions, stage_condition(spec, tile)]
    if _recountable(spec, stage_conditions, [dimension.field]):
        frame = _frame(record, version, spec, stage_conditions)
        if frame is not None:
            counted = _by_group(
                frame, _labels(spec, frame, dimension, state), measure, parts, False
            )
            wrong = []
            for stage in shown["stages"]:
                again = _number(counted.get(stage["label"]))
                if again is None and measure.op in ADDITIVE:
                    again = 0.0
                if not _same(_number(stage["value"]), again):
                    wrong.append(f"{stage['label']}: {stage['value']} against {again}")
            found.append(_verdict(wrong, len(values)))
    return found


def _treemap_checks(spec, tile, conditions, state, shown, ask, record, version) -> list:
    parts = {m.id: m for m in spec.measures}
    measure = parts[tile.measure]
    tree = shown["tree"]
    total = ask(semantics.total_sql(spec, measure.id, conditions))["rows"][0]
    found: list = [
        breakdown_matches_total([(p["label"], p["value"]) for p in tree], total[0]),
        shares_within_bounds([p["share"] for p in tree]),
    ]
    if measure.op == "count":
        found.append(count_within_rows([p["value"] for p in tree], total[2]))
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    if tree and _recountable(spec, conditions, [dimension.field]):
        frame = _frame(record, version, spec, conditions)
        if frame is not None:
            counted = _by_group(
                frame, _labels(spec, frame, dimension, state), measure, parts, False
            )
            other = next((p for p in tree if p.get("groups")), None)
            named = [p for p in tree if p is not other]
            wrong = [
                f"{p['label']}: {p['value']} against {_number(counted.get(p['label']))}"
                for p in named
                if not _same(p["value"], _number(counted.get(p["label"])))
            ]
            held = counted[~counted.index.isin([p["label"] for p in named])]
            if other is not None:
                if not _same(other["value"], float(held.sum())):
                    wrong.append(f"{other['label']}: {other['value']} against {float(held.sum())}")
                if other["groups"] != len(held):
                    wrong.append(
                        f"{other['label']} holds {other['groups']} groups, not {len(held)}"
                    )
            elif len(held):
                wrong.append(f"{len(held)} groups are missing")
            if len(held) and named and min(p["value"] for p in named) < float(held.max()) - 1e-9:
                wrong.append("a group left in Other is larger than one named")
            found.append(_verdict(wrong, len(tree)))
            if other is not None:
                found.append(
                    Check(
                        "Other equals the sum of the groups it holds",
                        _same(other["value"], float(held.sum())) and other["groups"] == len(held),
                        f"'{other['label']}' is {other['value']:,.2f} for {other['groups']} groups; "
                        f"those groups add up to {float(held.sum()):,.2f}.",
                    )
                )
    return found


def _gauge_checks(spec, tile, conditions, state, shown, ask, record, version) -> list:
    parts = {m.id: m for m in spec.measures}
    first = parts[tile.measure_ids[0]]
    found: list = []
    if first.op == "count":
        matched = ask(semantics.total_sql(spec, first.id, conditions))["rows"][0][2]
        found.append(count_within_rows([shown["value"]], matched))
    if _recountable(spec, conditions, []):
        frame = _frame(record, version, spec, conditions)
        if frame is not None:
            wrong = []
            again = _total(frame, first, parts)
            if not _same(_number(shown["value"]), again):
                wrong.append(f"actual {shown['value']} against {again}")
            if tile.target is None:
                goal = _total(frame, parts[tile.measures[1]], parts)
                if not _same(_number(shown["target"]), goal):
                    wrong.append(f"target {shown['target']} against {goal}")
            found.append(_verdict(wrong, 2 if tile.target is None else 1))
    return found


def _box_recount(spec, tile, conditions, state, shown, record, version) -> Check | None:
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    if not _recountable(spec, conditions, [dimension.field]):
        return None
    frame = _frame(record, version, spec, conditions)
    if frame is None:
        return None
    labels = _labels(spec, frame, dimension, state)
    values = frame[tile.field].astype(float)
    wrong, count = [], 0
    boxes = {b["label"]: b for b in shown["boxes"]}
    seen = set()
    for label, group in values.groupby(labels):
        group = group.dropna().to_numpy()
        if not len(group):
            continue
        seen.add(label)
        box = boxes.get(label)
        if box is None:
            wrong.append(f"the box for {label} is missing")
            continue
        q1, med, q3 = np.percentile(group, [25, 50, 75])
        again = {
            "n": len(group),
            "min": group.min(),
            "q1": q1,
            "median": med,
            "q3": q3,
            "max": group.max(),
            "mean": group.mean(),
        }
        for name, want in again.items():
            count += 1
            if not _same(_number(box[name]), float(want)):
                wrong.append(f"{label} {name}: {box[name]} against {float(want)}")
    wrong += [f"a box for {l} that has no values" for l in boxes if l not in seen]
    return _verdict(wrong, count)


ADVANCED_CHECKS = {
    "waterfall": _waterfall_checks,
    "funnel": _funnel_checks,
    "treemap": _treemap_checks,
    "gauge": _gauge_checks,
}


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
    elif tile.kind in ("small_multiples", "sankey"):
        measure = parts[tile.measure]
        if measure.op in ADDITIVE and shown["series"]:
            total = ask(semantics.total_sql(spec, measure.id, conditions))["rows"][0]
            found.append(
                breakdown_matches_total(
                    [(r[0], r[1]) for r in shown["rows"]], total[0], shown["cut_off"]
                )
            )
            if measure.op == "count":
                found.append(count_within_rows(shown["totals"], total[2]))
        if shown["series"]:
            found.append(_grid_recount(spec, tile, conditions, state, shown, record, version))
    elif tile.kind in ADVANCED_CHECKS and not shown.get("empty"):
        found += ADVANCED_CHECKS[tile.kind](
            spec, tile, conditions, state, shown, ask, record, version
        )
    elif tile.kind == "box_plot" and shown.get("boxes"):
        found.append(_box_recount(spec, tile, conditions, state, shown, record, version))
    return [c for c in found if c is not None]


def extra(tile: Tile, shown: dict) -> list[Check]:
    """Checks that come with the kind of tile, beside the ones every grouped tile has."""
    if tile.kind in ("pie", "donut") and shown.get("shares"):
        return [c for c in [shares_within_bounds(shown["shares"])] if c is not None]
    return []
