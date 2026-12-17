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

from backend.studio.spec import DERIVED, Measure, Spec, Tile, field_kinds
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


def shares_add_up(values: list[float | None], cut_off: bool = False) -> Check | None:
    """Shares of a total that every group is part of add up to 100%."""
    if cut_off or not values or any(v is None for v in values):
        return None
    added = sum(values)
    return Check("Shares add up to 100%", _same(added, 1.0), f"The shares add up to {added:.4%}.")


def running_ends_at_total(
    values: list[float | None], total: float | None, cut_off: bool = False
) -> Check | None:
    """A running total over every group ends at the total of all of them."""
    known = [v for v in values if v is not None]
    if cut_off or not known or total is None:
        return None
    return Check(
        "Running total ends at the total",
        _same(known[-1], total),
        f"The running total ends at {known[-1]:,.2f}; the total is {total:,.2f}.",
    )


def ranks_are_consistent(ranks: list[float | None], ties: str) -> Check | None:
    """Ranks start at 1 and follow the stated tie rule: with "skip" a rank is 1 plus the number of groups
    ranked above it, with "dense" it is 1 plus the number of ranks above it."""
    known = sorted(int(r) for r in ranks if r is not None)
    if not known:
        return None
    shown = sorted(set(known))
    wanted = [
        1 + sum(1 for r in known if r < rank) if ties == "skip" else n + 1
        for n, rank in enumerate(shown)
    ]
    return Check(
        "Ranks follow the tie rule",
        shown == wanted,
        f"{len(known)} groups hold {len(shown)} different ranks (tie rule: {ties}).",
    )


def join_keeps_rows(joined_rows: int, rows: int) -> Check:
    """A linked table must add columns, not rows: with every row of the main table once, the totals with and
    without the join agree. It fails when a lookup now holds a key twice (its data changed after the link
    was accepted), which would count some rows twice."""
    return Check(
        "Linked tables keep every row once",
        joined_rows == rows,
        f"The main table has {rows:,} rows; with its linked tables joined on it has {joined_rows:,}.",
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


def _readable(record: dict) -> bool:
    path = Path(record.get("path") or "")
    return (
        path.suffix != ".s3" and path.is_file() and path.stat().st_size <= RECOUNT_MB * 1024 * 1024
    )


def joined(main: pd.DataFrame, joins: list, frames: list[pd.DataFrame]) -> pd.DataFrame:
    """The main rows with each linked table's columns, as `alias.column`: every lookup left-joined on its key
    in pandas (a main row with no match, or no key, gets missing values; a lookup row with no key is never
    matched, as in SQL). A lookup that holds a key twice is an error, not a silent repeat of rows.
    """
    out = main
    for (alias, main_column, key, _), rows in zip(joins, frames):
        rows = rows[rows[key].notna()].rename(columns={c: f"{alias}.{c}" for c in rows.columns})
        out = out.merge(
            rows, how="left", left_on=main_column, right_on=f"{alias}.{key}", validate="many_to_one"
        )
    return out


def load_frame(record: dict, version: str) -> pd.DataFrame | None:
    """The file as Prism reads it, once per version. None when it is not a local file that fits. A record
    that carries `joins` (links.with_joins) gives the main table with its linked tables joined into one.
    """
    from backend.data import registry
    from backend.data.schema import typed_table

    if not _readable(record):
        return None
    joins = record.get("joins") or []
    if any(lookup is None or not _readable(lookup) for *_, lookup in joins):
        return None
    key = (
        record["id"],
        version,
        *((a, lk["id"], registry.version_id(lk)) for a, _, _, lk in joins),
    )
    with _frame_lock:
        if key not in _frames:
            _frames.clear()  # one dataset's frame at a time
            frame = typed_table(Path(record["path"]))
            _frames[key] = (
                joined(frame, joins, [typed_table(Path(lk["path"])) for *_, lk in joins])
                if joins
                else frame
            )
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
    kinds = field_kinds(spec)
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


# --- calculations, again in pandas ---------------------------------------------------------------------

_MONTHS_IN = {"year": 12, "quarter": 3, "month": 1}
_BACK = {"yoy": {"year": 1, "quarter": 4, "month": 12}, "mom": {"month": 1}}


def _total(frame: pd.DataFrame, measure: Measure, parts: dict) -> float | None:
    """One measure over every row of `frame`, as SQL defines it (no rows: sums and counts are 0)."""
    counted = _by_group(frame, pd.Series("all", index=frame.index), measure, parts, False)
    if counted.empty:
        return 0.0 if measure.op in ("sum", "count", "distinct_count") else None
    value = counted.iloc[0]
    return None if pd.isna(value) else float(value)


def _period(label: str, grain: str) -> pd.Period:
    return pd.Period(label.replace("-Q", "Q") if grain == "quarter" else label, grain[0].upper())


def _named(period: pd.Period, grain: str) -> str:
    if grain == "year":
        return str(period.year)
    if grain == "quarter":
        return f"{period.year}-Q{period.quarter}"
    return period.strftime("%Y-%m")


def _ranked_order(base: pd.Series, dimension, grain) -> pd.Series:
    """The groups in the order a running total adds them: by date, or by the dimension's value sort."""
    if grain:
        return base[base.index != UNKNOWN].sort_index()
    table = base.rename("v").rename_axis("label").reset_index()
    up = (dimension.sort or "value_desc") == "value_asc"
    table = table.sort_values(["v", "label"], ascending=[up, True], na_position="last")
    return table.set_index("label")["v"]


def _compared(spec, frame, base, measure, grain) -> pd.Series:
    """Year-on-year, month-on-month or previous period for every group: the group a year or a period
    earlier must exist and have data in all of its months."""
    local = _local(spec, frame[spec.main_date])
    labels = _group_names(spec, frame[spec.main_date], grain).fillna(UNKNOWN).astype(object)
    months = local.dt.to_period("M").groupby(labels).nunique()
    back = _BACK.get(measure.op, {}).get(grain, 1)
    out = {}
    for label in base.index:
        out[label] = float("nan")
        if label == UNKNOWN or (measure.op == "mom" and grain != "month"):
            continue
        before = _named(_period(label, grain) - back, grain)
        if before not in base.index or months.get(before, 0) < _MONTHS_IN[grain]:
            continue
        now, then = base[label], base[before]
        if measure.op == "previous_period":
            out[label] = then
        elif pd.notna(now) and pd.notna(then) and then != 0:
            out[label] = (now - then) / abs(then)
    return pd.Series(out, dtype="float64")


def _calculated(
    full: pd.DataFrame,
    frame: pd.DataFrame,
    labels: pd.Series,
    measure: Measure,
    parts: dict,
    spec: Spec,
    dimension,
    grain,
    conditions: list[Condition],
) -> pd.Series:
    """A calculation (see calculations.py) for every group, worked out from the base measure's groups."""
    base = _by_group(frame, labels, parts[measure.of], parts, False)
    if measure.op == "percent_of_total":
        kept = [c for c in conditions if measure.total == "all_rows" or c.field != dimension.field]
        whole = _total(full[mask(full, spec, kept)], parts[measure.of], parts)
        return base / whole if whole else base * float("nan")
    if measure.op == "rank":
        method = "min" if measure.ties == "skip" else "dense"
        return base.round(9).rank(ascending=False, method=method)
    if measure.op == "ytd":
        known = base[base.index != UNKNOWN].sort_index()
        done = known.groupby(known.index.str[:4]).cumsum()
        return done.reindex(base.index)
    if measure.op == "running_total":
        return _ranked_order(base, dimension, grain).cumsum().reindex(base.index)
    return _compared(spec, frame, base, measure, grain)


def _calculated_one(
    full: pd.DataFrame, measure: Measure, parts: dict, spec: Spec, conditions: list[Condition]
) -> float | None:
    """A one-number comparison or year to date, worked out from the days of the date range."""
    window = [c for c in conditions if c.field == spec.main_date and c.start and c.end]
    others = [c for c in conditions if c.field != spec.main_date or not (c.start or c.end)]
    part = full[mask(full, spec, others)]
    day = _local(spec, part[spec.main_date]).dt.normalize()
    start, end = pd.Timestamp(window[0].start), pd.Timestamp(window[0].end)
    base = parts[measure.of]

    def over(a: pd.Timestamp, b: pd.Timestamp) -> pd.DataFrame:
        return part[(day >= a) & (day <= b)]

    if measure.op == "ytd":
        rows = over(pd.Timestamp(year=end.year, month=1, day=1), end)
        return _total(rows, base, parts) if len(rows) else None
    if measure.op == "previous_period":
        length = pd.Timedelta(days=(end - start).days + 1)
        a, b = start - length, start - pd.Timedelta(days=1)
    else:
        step = pd.DateOffset(years=1) if measure.op == "yoy" else pd.DateOffset(months=1)
        a, b = start - step, end - step
        if end.is_month_end:  # a range to the end of a month looks back to the end of a month
            b = b + pd.offsets.MonthEnd(0)
    before = over(a, b)
    have = _local(spec, before[spec.main_date]).dt.to_period("M").nunique()
    if have < len(pd.period_range(a, b, freq="M")):
        return None
    now, then = _total(over(start, end), base, parts), _total(before, base, parts)
    if measure.op == "previous_period":
        return then
    if now is None or then is None or then == 0:
        return None
    return (now - then) / abs(then)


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
    full, frame = frame, frame[mask(frame, spec, conditions)]
    first = parts[tile.measure_ids[0]]
    if tile.kind == "kpi" and first.op in DERIVED:
        again = _calculated_one(full, first, parts, spec, conditions)
        value = shown["value"]
        ok = _same(None if value is None else float(value), again)
        return Check(
            RECOUNT,
            ok,
            (
                "Recounted 1 value in pandas: it matches."
                if ok
                else f"The recount disagrees: {value} against {again}."
            ),
        )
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
        if parts[measure_id].op in ("ytd", "running_total", "rank") and shown.get("engine_cut"):
            continue  # n/a in the tile: worked out over every group, which the engine cut
        if parts[measure_id].op in DERIVED:
            counted = _calculated(
                full, frame, labels, parts[measure_id], parts, spec, dimension, grain, conditions
            )
        else:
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
