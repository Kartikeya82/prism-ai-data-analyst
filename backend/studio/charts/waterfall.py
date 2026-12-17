"""Waterfall: how one measure changed between two periods, group by group.

The chart starts at the measure's total over the first period, adds one step for each group of a
dimension (the group's value in the second period minus its value in the first), and ends at the total over
the second period. The steps must add up from the start to the end, so the measure must add up (a sum or a
count), the dimension is a category (not a date grouping) and keeps every group.

The two periods are declared on the tile (whole days, both ends counting). Filters apply as everywhere:
a date range on the same column narrows both periods. One query: each group's value in each period, with
the period written as a CASE inside the aggregate, so a row is counted in the period it falls in and in no other.
"""

from datetime import date

from backend.studio import semantics
from backend.studio.charts import common
from backend.studio.formats import format_value
from backend.studio.spec import Spec, Tile
from backend.studio.state import UNKNOWN, Condition, DashboardState

KINDS = ("waterfall",)
MAX_STEPS = 30


def date_field(spec: Spec, tile: Tile) -> str | None:
    return tile.date or spec.main_date


def period_label(period) -> str:
    return period.label or f"{period.start} to {period.end}"


def _days(tile: Tile) -> list[tuple[date, date] | str]:
    out = []
    for p in tile.periods:
        try:
            out.append((date.fromisoformat(p.start), date.fromisoformat(p.end)))
        except ValueError:
            out.append(f"'{p.start}' to '{p.end}'")
    return out


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = common.problems_of_references(tile, measures, dimensions)
    found += common.measure_problems(
        tile, measures, 1, additive=True, why="adds up one step for each group"
    )
    found += common.dimension_problems(tile, dimensions)
    found += common.only_here(tile, periods=True)
    if len(tile.periods) != 2:
        found.append(
            f"Tile '{tile.id}' is a waterfall, so it needs exactly two periods to compare "
            f"(it has {len(tile.periods)}), each with a start and an end day."
        )
    else:
        days = _days(tile)
        for p, d in zip(tile.periods, days):
            if isinstance(d, str):
                found.append(
                    f"Tile '{tile.id}' has a period {d}, which is not a date (YYYY-MM-DD)."
                )
            elif d[1] < d[0]:
                found.append(
                    f"Tile '{tile.id}' has a period that ends before it starts ({p.start})."
                )
        if all(isinstance(d, tuple) and d[0] <= d[1] for d in days):
            (a0, a1), (b0, b1) = days
            if a0 <= b1 and b0 <= a1:
                found.append(
                    f"Tile '{tile.id}' has periods that overlap; a row would count in both, so the "
                    "steps would not mean a change."
                )
    kinds = {c.name: c.type for c in spec.dataset.columns}
    if kinds.get(date_field(spec, tile)) != "datetime":
        found.append(
            f"Tile '{tile.id}' compares periods of a date column, but has none: set the tile's "
            "date or the dashboard's main date."
        )
    dimension = dimensions.get(tile.dimension)
    if dimension is not None and dimension.grain:
        found.append(
            f"Tile '{tile.id}' needs a category to break the change down by, not a date grouping: "
            f"'{dimension.id}' groups dates, and the two periods hold different dates."
        )
    if dimension is not None and dimension.top is not None:
        found.append(
            f"Tile '{tile.id}' keeps every group so that the steps add up to the end total, so its "
            f"dimension cannot keep only the top {dimension.top}."
        )
    return found


def _day_range(spec: Spec, tile: Tile, period) -> str:
    day = f"CAST({semantics._local(spec, date_field(spec, tile))} AS DATE)"
    return f"{day} >= {semantics._day(period.start)} AND {day} <= {semantics._day(period.end)}"


def sql(spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState) -> str:
    measure = next(m for m in spec.measures if m.id == tile.measure)
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    first, second = (_day_range(spec, tile, p) for p in tile.periods)
    columns = (
        f"{semantics._aggregate(spec, measure, first)} AS v0, "
        f"{semantics._aggregate(spec, measure, second)} AS v1"
    )
    where = semantics._where(spec, conditions)
    either = f"(({first}) OR ({second}))"
    where += f" AND {either}" if where else f" WHERE {either}"
    label = (
        f"COALESCE(CAST({semantics._name(dimension.field)} AS STRING), {semantics._text(UNKNOWN)})"
    )
    return f"SELECT {label} AS label, {columns} FROM {semantics.source(spec)}{where} GROUP BY 1 ORDER BY label ASC NULLS LAST"


def _signed(measure, value: float) -> str:
    text = format_value(value, measure.format)
    return "+" + text if value > 0 else text


def shape(spec: Spec, tile: Tile, output: dict, state: DashboardState, ask, conditions) -> dict:
    measure = next(m for m in spec.measures if m.id == tile.measure)
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    what = f"'{common.title_of(tile)}'"
    common.refuse_if_cut(output, what)
    rows = output["rows"]
    if len(rows) > MAX_STEPS:
        raise semantics.NotAvailable(
            f"{what} would have {len(rows)} steps; a waterfall shows at most {MAX_STEPS}. "
            f"Filter the data, or break it down by a column with fewer values than '{dimension.field}'."
        )
    before = {r[0]: r[1] or 0 for r in rows}
    after = {r[0]: r[2] or 0 for r in rows}
    change = {label: after[label] - before[label] for label in before}
    sort = semantics.sort_name(dimension, None, True)
    labels = common.ordered(list(change), change, sort)
    start, end = sum(before.values()), sum(after.values())
    names = [period_label(p) for p in tile.periods]
    steps = [
        {"label": names[0], "value": start, "display": common.show(measure, start), "kind": "start"}
    ]
    steps += [
        {"label": l, "value": change[l], "display": _signed(measure, change[l]), "kind": "step"}
        for l in labels
    ]
    steps.append(
        {"label": names[1], "value": end, "display": common.show(measure, end), "kind": "end"}
    )
    result = {
        "steps": steps,
        "cut_off": False,
        "notes": [
            f"Each step is the group's value in {names[1]} minus its value in {names[0]}. "
            "A date filter on the same column narrows both periods."
        ],
    }
    if not rows:
        result["is_empty"] = True
    return result
