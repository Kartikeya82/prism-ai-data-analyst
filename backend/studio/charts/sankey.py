"""Sankey (Studio only): the flow of a measure from the groups of one dimension (the left) to the groups of
another (the right). Each band is the measure over the rows that have both groups, so the bands leaving a left
group add up to that group's total and those reaching a right group to its total.

The measure must add up (a sum or a count) and no band may be negative. At most 12 groups on each side; more
is refused with the way out. A pair with no rows has no band. The numbers are those of a stacked bar of the
same measure, dimension and series, which is how they are checked. Power BI has no Sankey visual, so the
Power BI export leaves this chart out.
"""

from backend.studio import semantics
from backend.studio.charts import common
from backend.studio.spec import Spec, Tile
from backend.studio.state import Condition, DashboardState

KINDS = ("sankey",)
MAX_NODES = 12


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = common.problems_of_references(tile, measures, dimensions)
    found += common.measure_problems(
        tile, measures, 1, additive=True, why="draws bands that add up"
    )
    found += common.dimension_problems(tile, dimensions, series=True)
    found += common.only_here(tile)
    return found


def extra_queries(spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState):
    measure = next(m for m in spec.measures if m.id == tile.measure)
    return common.extra_queries(spec, tile, conditions, state, measure)


def sql(spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState) -> str:
    measure = next(m for m in spec.measures if m.id == tile.measure)
    return common.primary_sql(spec, tile, conditions, state, measure)


def shape(spec: Spec, tile: Tile, output: dict, state: DashboardState, ask, conditions) -> dict:
    measure = next(m for m in spec.measures if m.id == tile.measure)
    what = f"'{common.title_of(tile)}'"
    output = common.cells_output(spec, tile, output, state, conditions, ask, measure)
    left, right, cells, cut = common.grid(
        spec, tile, output, state, measure, what, MAX_NODES, unit="groups on the right"
    )
    if len(left) > MAX_NODES:
        raise semantics.NotAvailable(
            f"{what} would have {len(left)} groups on the left; it shows at most {MAX_NODES}. "
            "Keep the top few of the dimension, or filter the data."
        )
    if any((v or 0) < 0 for v in cells.values()):
        raise semantics.NotAvailable("A Sankey shows flows, and one of these is negative.")
    series = [
        {
            "label": r,
            "values": [cells.get((l, r)) or 0 for l in left],
            "display": [common.show(measure, cells.get((l, r)) or 0) for l in left],
        }
        for r in right
    ]
    totals = [sum(cells.get((l, r)) or 0 for r in right) for l in left]
    result = {
        "categories": left,
        "series": series,
        "totals": totals,
        "rows": [[l, t] for l, t in zip(left, totals)],
        "display": [common.show(measure, t) for t in totals],
        "cut_off": cut,
        "measure": measure.id,
    }
    if not output["rows"]:
        result["is_empty"] = True
    return result
