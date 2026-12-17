"""What the chart modules share: the checks every chart's spec passes, the query for a measure split by
two dimensions, and the ordering of groups that SQL would give (so that a chart read in Python is in
the order a bar would be).
"""

from backend.studio import semantics
from backend.studio.formats import format_value
from backend.studio.spec import (
    ADDITIVE,
    BASE_OPS,
    STUDIO_ONLY_KINDS,
    Dimension,
    Measure,
    Spec,
    Tile,
)
from backend.studio.state import UNKNOWN, Condition, DashboardState

PLAIN_OPS = (
    *BASE_OPS,
    "ratio",
)  # what a new chart can show; a change over time (growth) it cannot yet
ENGINE_ROWS = 1000  # the engines cut every result here, so no chart can hold more groups than this
MAX_SERIES = 8  # the palette has four shades; past eight stacks nobody can tell them apart


def title_of(tile: Tile) -> str:
    return tile.title or tile.id


def problems_of_references(tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    """Measures and dimensions the tile names that the spec does not define."""
    found = []
    for i in tile.measure_ids:
        if i not in measures:
            found.append(f"Tile '{tile.id}' uses the measure '{i}', which is not defined.")
    for role, ref in (("dimension", tile.dimension), ("series", tile.series)):
        if ref is not None and ref not in dimensions:
            found.append(f"Tile '{tile.id}' uses the {role} '{ref}', which is not defined.")
    return found


def measure_problems(
    tile: Tile, measures: dict, count: int, *, additive: bool, why: str = ""
) -> list[str]:
    """`count` measures in the right place (one in `measure`, several in `measures`), of kinds a chart can show."""
    found = []
    if count == 1 and tile.measures:
        found.append(f"Tile '{tile.id}' takes one measure, not a list.")
    elif count == 1 and not tile.measure:
        found.append(f"Tile '{tile.id}' needs a measure.")
    elif count > 1 and (tile.measure or len(tile.measures) != count):
        found.append(f"Tile '{tile.id}' needs exactly {count} measures, in 'measures'.")
    for i in tile.measure_ids:
        m = measures.get(i)
        if m is None:
            continue
        if m.op not in PLAIN_OPS:
            found.append(
                f"Tile '{tile.id}' uses '{i}', a change over time, which this chart cannot show yet."
            )
        elif additive and m.op not in ADDITIVE:
            found.append(
                f"Tile '{tile.id}' {why}, so its measure must add up (a sum or a count); "
                f"'{i}' is not one."
            )
    return found


def dimension_problems(tile: Tile, dimensions: dict, *, series: bool = False) -> list[str]:
    found = []
    if tile.dimension is None:
        found.append(f"Tile '{tile.id}' needs a dimension.")
    if series and tile.series is None:
        found.append(f"Tile '{tile.id}' needs a series (a second dimension).")
    if not series and tile.series is not None:
        found.append(f"Tile '{tile.id}' is not split into series, so it cannot have one.")
    if series and tile.series is not None and tile.series == tile.dimension:
        found.append(f"Tile '{tile.id}' uses the same dimension for its groups and its series.")
    elif series and tile.series in dimensions and tile.dimension in dimensions:
        if dimensions[tile.series].field == dimensions[tile.dimension].field:
            found.append(
                f"Tile '{tile.id}' splits '{dimensions[tile.dimension].field}' by itself; "
                "choose a different column for the series."
            )
    if series and tile.series in dimensions and dimensions[tile.series].top is not None:
        found.append(
            f"Tile '{tile.id}' cannot keep only the top {dimensions[tile.series].top} series; "
            "filter the data instead."
        )
    return found


def only_here(
    tile: Tile,
    *,
    field: bool = False,
    periods: bool = False,
    stages: bool = False,
    target: bool = False,
) -> list[str]:
    """Settings that belong to one other kind of tile."""
    found = []
    if tile.field is not None and not field:
        found.append(f"Tile '{tile.id}' bins a number column, which only a histogram does.")
    if tile.periods and not periods:
        found.append(f"Tile '{tile.id}' has periods, which only a waterfall has.")
    if tile.stages and not stages:
        found.append(f"Tile '{tile.id}' has stages, which only a funnel has.")
    if tile.target is not None and not target:
        found.append(f"Tile '{tile.id}' has a target, which only a gauge or a bullet has.")
    if tile.studio_only and tile.kind not in STUDIO_ONLY_KINDS:
        found.append(
            f"Tile '{tile.id}' is marked Studio-only; only a box plot, a bullet or a Sankey is."
        )
    return found


# --- the query for a measure split by two dimensions --------------------------------------------------------


def two_way_sql(
    spec: Spec,
    tile: Tile,
    conditions: list[Condition],
    state: DashboardState,
    measures: list[Measure],
) -> str:
    """One row per (group, series) with a column v0, v1... per measure. Ordered by label, then series."""
    dims = {d.id: d for d in spec.dimensions}
    group, split = dims[tile.dimension], dims[tile.series]

    def shown(d: Dimension) -> str:
        grain = semantics.grain_of(d, state)
        text = (
            semantics._group(spec, d.field, grain)
            if grain
            else f"CAST({semantics._name(d.field)} AS STRING)"
        )
        return f"COALESCE({text}, {semantics._text(UNKNOWN)})"

    columns = ", ".join(f"{semantics._aggregate(spec, m)} AS v{n}" for n, m in enumerate(measures))
    return (
        f"SELECT {shown(group)} AS label, {shown(split)} AS grp, {columns} "
        f"FROM {semantics.source(spec)}{semantics._where(spec, conditions)} GROUP BY 1, 2 "
        "ORDER BY label ASC NULLS LAST, grp ASC NULLS LAST"
    )


def primary_sql(
    spec: Spec,
    tile: Tile,
    conditions: list[Condition],
    state: DashboardState,
    measure: Measure,
) -> str:
    """The tile's first query. A dimension that keeps its top N is asked for first, on its own (ordered by
    the measure), so that the cells can then be asked for those groups only and not cut by the engine.
    """
    group = next(d for d in spec.dimensions if d.id == tile.dimension)
    if group.top is None:
        return two_way_sql(spec, tile, conditions, state, [measure])
    grain = semantics.grain_of(group, state)
    order = semantics._order(group, grain, True)
    return semantics.grouped_sql(spec, group, grain, [measure], conditions, order, group.top)


def cells_output(
    spec: Spec,
    tile: Tile,
    output: dict,
    state: DashboardState,
    conditions: list[Condition],
    ask,
    measure: Measure,
) -> dict:
    """The (group, series) rows: the output itself, or, for a dimension that keeps its top N, the second query
    for the groups the first one found."""
    group = next(d for d in spec.dimensions if d.id == tile.dimension)
    if group.top is None or not output["rows"]:
        return output
    only = Condition(
        group.field,
        tuple(row[0] for row in output["rows"]),
        grain=semantics.grain_of(group, state),
    )
    return ask(two_way_sql(spec, tile, [*conditions, only], state, [measure]))


def extra_queries(spec, tile, conditions, state, measure) -> list[str]:
    group = next(d for d in spec.dimensions if d.id == tile.dimension)
    if group.top is None:
        return []
    only = Condition(group.field, ("a", "b"), grain=semantics.grain_of(group, state))
    return [two_way_sql(spec, tile, [*conditions, only], state, [measure])]


# --- ordering and cutting groups, as the engines would ----------------------------------------------------------


def ordered(labels: list[str], totals: dict[str, float | None], sort: str) -> list[str]:
    """The labels in the dimension's sort rule. Text sorts by code point, which is what both engines do."""
    if sort == "label_asc":
        return sorted(labels)
    if sort == "label_desc":
        return sorted(labels, reverse=True)
    sign = -1 if sort == "value_desc" else 1
    return sorted(labels, key=lambda l: (totals[l] is None, sign * (totals[l] or 0), l))


def refuse_if_cut(output: dict, what: str) -> None:
    """A result the engine cut at its row limit would be a chart with missing parts."""
    if output["row_count"] > len(output["rows"]):
        raise semantics.NotAvailable(
            f"{what} would need more than {ENGINE_ROWS:,} groups. Filter the data, or split by "
            "columns with fewer values."
        )


def grid(
    spec: Spec,
    tile: Tile,
    output: dict,
    state: DashboardState,
    measure: Measure,
    what: str,
    limit: int = MAX_SERIES,
    unit: str = "series",
) -> tuple[list[str], list[str], dict, bool]:
    """Read a two-way result: the groups in the dimension's order, the series in label order, the value
    of each (group, series), and whether groups were left out by the top N.

    A sort by value orders the groups by the sum over their series, which only means something for a
    measure that adds up; for any other measure the groups go in label order.
    """
    refuse_if_cut(output, what)
    group = next(d for d in spec.dimensions if d.id == tile.dimension)
    cells = {(row[0], row[1]): row[2] for row in output["rows"]}
    labels = list(dict.fromkeys(row[0] for row in output["rows"]))
    series = sorted({row[1] for row in output["rows"]})
    if len(series) > limit:
        raise semantics.NotAvailable(
            f"{what} would have {len(series)} {unit}; it shows at most {limit}. "
            "Filter the data, or split by a column with fewer values."
        )
    totals = {l: sum(cells.get((l, g)) or 0 for g in series) for l in labels}
    sort = semantics.sort_name(group, semantics.grain_of(group, state), measure.op in ADDITIVE)
    labels = ordered(labels, totals, sort)
    return labels, series, cells, group.top is not None  # a top N was cut by the first query


def show(measure: Measure, value: float | None) -> str:
    return format_value(
        value, measure.format
    )  # a chart shows base measures only, so no calculation's format applies
