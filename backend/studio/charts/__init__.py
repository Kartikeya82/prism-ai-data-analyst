"""The chart catalogue beyond bar, line, table and number (Studio plan, Week 11): stacked and 100%
stacked bars, area and stacked area, combo, pie and donut, histogram, matrix and heatmap, scatter, and
conditional formatting of tables and matrices.

One module per chart type holds its spec rules (`problems`) and its data shaping (`shape`); a chart with
a query of its own also has `sql`. The rest of Studio asks this package instead of knowing the charts:
semantics.tile_sql, runner.finish_tile, planner.plan and spec.problems each call one function here.
"""

from backend.studio.charts import (
    area,
    checks,
    combo,
    common,
    formatting,
    histogram,
    matrix,
    pie,
    scatter,
    stacked,
)
from backend.studio.spec import CHART_KINDS, Spec, Tile
from backend.studio.state import Condition, DashboardState

_MODULES = {
    kind: module
    for module in (stacked, area, combo, pie, histogram, matrix, scatter)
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
    return found + formatting.problems(tile, {})


def sql(spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState) -> str:
    return _MODULES[tile.kind].sql(spec, tile, conditions, state)


def shape(
    spec: Spec, tile: Tile, output: dict, state: DashboardState, ask, conditions: list[Condition]
) -> dict:
    """The fields a finished chart tile carries. `ask` runs one more query (the histogram's bins)."""
    return _MODULES[tile.kind].shape(spec, tile, output, state, ask, conditions)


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
        series = dims.get(tile.series)
        if series and not series.grain and tile.kind != "matrix" and tile.kind != "heatmap":
            n = distinct.get(series.field)
            if n and n > common.MAX_SERIES:
                found.append(
                    f"Tile '{tile.title or tile.id}' would have {n} series; it shows at most "
                    f"{common.MAX_SERIES}. Split by a column with fewer values."
                )
    return found


def apply_styles(tile: Tile, shown: dict) -> None:
    formatting.apply(tile, shown)
