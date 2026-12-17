"""The chart catalogue beyond bar, line, table and number (Studio plan, Week 11): stacked and 100%
stacked bars, area and stacked area, combo, pie and donut, histogram, matrix and heatmap, scatter, and
conditional formatting of tables and matrices.

One module per chart type holds its spec rules (`problems`) and its data shaping (`shape`); a chart with
a query of its own also has `sql`. The rest of Studio asks this package instead of knowing the charts:
semantics.tile_sql, runner.finish_tile, planner.plan and spec.problems each call one function here.
"""

from backend.studio.charts import (
    area,
    box_plot,
    bullet,
    checks,
    combo,
    common,
    formatting,
    funnel,
    gauge,
    histogram,
    matrix,
    pie,
    sankey,
    scatter,
    small_multiples,
    stacked,
    treemap,
    waterfall,
)
from backend.studio.spec import CHART_KINDS, Spec, Tile
from backend.studio.state import Condition, DashboardState

_MODULES = {
    kind: module
    for module in (
        stacked, area, combo, pie, histogram, matrix, scatter,
        waterfall, funnel, treemap, small_multiples, gauge, box_plot, bullet, sankey,
    )  # fmt: skip
    for kind in module.KINDS
}
assert set(_MODULES) == set(CHART_KINDS)
# Charts whose numbers are not "a measure for each group of one dimension", so each sends its own query
# (the others share queries with bars, lines and tables that group the same way).
OWN_QUERY = tuple(k for k, m in _MODULES.items() if hasattr(m, "sql"))


def own_query(tile: Tile) -> bool:
    return tile.kind in OWN_QUERY


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    """What is wrong with a new chart's tile, as sentences (Spec rules refuse an invalid chart)."""
    return _MODULES[tile.kind].problems(spec, tile, measures, dimensions) + formatting.problems(
        tile, measures
    )


def plain_problems(tile: Tile) -> list[str]:
    """Settings a number, bar, line or table tile cannot have: another chart's, and rules a table may only."""
    found = []
    if tile.series is not None:
        found.append(f"Tile '{tile.id}' is not split into series, so it cannot have one.")
    if tile.field is not None:
        found.append(f"Tile '{tile.id}' bins a number column, which only a histogram does.")
    found += common.only_here(tile, field=True)
    return found + formatting.problems(tile, {})


def sql(spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState) -> str:
    return _MODULES[tile.kind].sql(spec, tile, conditions, state)


def shape(
    spec: Spec, tile: Tile, output: dict, state: DashboardState, ask, conditions: list[Condition]
) -> dict:
    """The fields a finished chart tile carries. `ask` runs one more query (the histogram's bins)."""
    result = _MODULES[tile.kind].shape(spec, tile, output, state, ask, conditions)
    if tile.studio_only:  # said on the tile, so nobody looks for it in the Power BI export
        result["notes"] = [
            *result.get("notes", []),
            "This chart is only in Studio: the Power BI export leaves it out.",
        ]
    return result


def extra_queries(
    spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState
) -> list[str]:
    """Queries a tile sends after its first, in the shape they will have, for the Spark support check."""
    module = _MODULES.get(tile.kind)
    return (
        module.extra_queries(spec, tile, conditions, state)
        if hasattr(module, "extra_queries")
        else []
    )


def _waterfall(spec, tile, dims, text) -> str:
    a, b = (waterfall.period_label(p) for p in tile.periods)
    return (
        f"{text(spec, tile.measure)} over {a}, then for each {dims[tile.dimension].field} its change "
        f"between {a} and {b}, ending at the total over {b}"
    )


def _funnel(spec, tile, dims, text) -> str:
    return (
        f"{text(spec, tile.measure)} for each of the stages {', '.join(tile.stages)} "
        f"({dims[tile.dimension].field}), in the order given; shares are of the first stage and of the one before"
    )


def _treemap(spec, tile, dims, text) -> str:
    return (
        f"{text(spec, tile.measure)} for each {dims[tile.dimension].field}; the groups beyond the largest "
        f"{treemap.MAX_NAMED} are added up as '{treemap.OTHER}'"
    )


def _gauge(spec, tile, dims, text) -> str:
    goal = f"{tile.target:g}" if tile.target is not None else text(spec, tile.measures[1])
    return f"{text(spec, tile.measure_ids[0])} over every row, against the target {goal}"


def _bullet(spec, tile, dims, text) -> str:
    goal = f"{tile.target:g}" if tile.target is not None else text(spec, tile.measures[1])
    return (
        f"{text(spec, tile.measure_ids[0])} for each {dims[tile.dimension].field}, "
        f"against the target {goal}"
    )


def _box_plot(spec, tile, dims, text) -> str:
    return (
        f"The spread of {tile.field} for each {dims[tile.dimension].field}: lowest, quartiles (linear "
        "interpolation), median, highest and average; whiskers reach the lowest and highest value"
    )


def _panels(spec, tile, dims, text) -> str:
    return (
        f"{text(spec, tile.measure)} for each {dims[tile.dimension].field}, one panel for each "
        f"{dims[tile.series].field}, on shared axes"
    )


def _sankey(spec, tile, dims, text) -> str:
    return (
        f"{text(spec, tile.measure)} flowing from each {dims[tile.dimension].field} to each "
        f"{dims[tile.series].field}"
    )


WORDED = {
    "waterfall": _waterfall,
    "funnel": _funnel,
    "treemap": _treemap,
    "gauge": _gauge,
    "bullet": _bullet,
    "box_plot": _box_plot,
    "small_multiples": _panels,
    "sankey": _sankey,
}


def method(spec: Spec, tile: Tile, state: DashboardState, shown: dict, base: str) -> str:
    """How the tile's numbers are worked out, in words. `base` is the sentence for a tile of one
    dimension, which stands for a chart that is worked out no differently."""
    from backend.studio import state as states
    from backend.studio.runner import _measure_text

    dims = {d.id: d for d in spec.dimensions}
    filters = states.describe(spec, state, tile.id)
    end = f". Filtered to {'; '.join(filters)}." if filters else "."
    if tile.kind == "histogram":
        text = f"Number of {tile.field} values in each bin"
        if "bin_width" in shown:
            text += (
                f", bins of width {shown['bin_width']:g} (Sturges' rule for the number of bins, "
                "rounded up to a width of 1, 2, 2.5, 5 or 10 times a power of ten)"
            )
        return text + end
    if tile.kind in WORDED:
        return WORDED[tile.kind](spec, tile, dims, _measure_text) + end
    if tile.kind == "scatter":
        x, y = (_measure_text(spec, i) for i in tile.measures)
        text = f"{x} across and {y} up, one point for each {dims[tile.dimension].field}"
        sample = (
            " (a sample, kept in the order of a hash of the label)" if shown.get("sampled") else ""
        )
        return text + sample + end
    if tile.series:
        return (
            f"{_measure_text(spec, tile.measure)}, for each {dims[tile.dimension].field} "
            f"and each {dims[tile.series].field}" + end
        )
    return base


SERIES_LIMITS = {"small_multiples": small_multiples.MAX_PANELS, "sankey": sankey.MAX_NODES}


def profile_problems(spec: Spec, profile: dict) -> list[str]:
    """What the data's own columns rule out for a pie or a stack, which the spec alone cannot see (it does
    not know how many values a column has). A tile that would break the limit when run is refused here
    when a change is proposed, instead of drawing as n/a."""
    found = []
    distinct = {c["name"]: c.get("distinct") for c in profile["columns"]}
    dims = {d.id: d for d in spec.dimensions}
    for tile in spec.tiles:
        dimension = dims.get(tile.dimension)
        if tile.kind in ("pie", "donut") and dimension and not dimension.grain:
            n = distinct.get(dimension.field)
            if n and pie.over_limit(n, dimension.top):
                found.append(
                    f"Tile '{tile.title or tile.id}' would draw {min(n, dimension.top or n)} slices; "
                    f"a pie or donut shows at most {pie.MAX_SLICES}. Keep the top {pie.MAX_SLICES} "
                    "of the column, or use a bar chart."
                )
        if tile.kind == "waterfall" and dimension and not dimension.grain:
            n = distinct.get(dimension.field)
            if n and n > waterfall.MAX_STEPS:
                found.append(
                    f"Tile '{tile.title or tile.id}' would have {n} steps; a waterfall shows at most "
                    f"{waterfall.MAX_STEPS}. Break it down by a column with fewer values."
                )
        series = dims.get(tile.series)
        if series and not series.grain and tile.kind != "matrix" and tile.kind != "heatmap":
            n = distinct.get(series.field)
            limit = SERIES_LIMITS.get(tile.kind, common.MAX_SERIES)
            if n and n > limit:
                found.append(
                    f"Tile '{tile.title or tile.id}' would have {n} series; it shows at most "
                    f"{limit}. Split by a column with fewer values."
                )
    return found


def apply_styles(tile: Tile, shown: dict) -> None:
    formatting.apply(tile, shown)
