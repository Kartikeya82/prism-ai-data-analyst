"""Stacked bar, 100% stacked bar and stacked area: one measure split by a dimension (the groups along
the axis) and a series (the parts of each stack).

A stack is a sum of parts, so the measure must be one that adds up (a sum or a count). A group with no
rows for a series has nothing in that part: zero, not missing. In a 100% stack each part is shown as its
share of its group; a group whose total is zero has no shares.
"""

from backend.studio import semantics
from backend.studio.charts import common
from backend.studio.spec import Spec, Tile
from backend.studio.state import Condition, DashboardState

KINDS = ("stacked_bar", "stacked_bar_100", "stacked_area")
WORDS = {
    "stacked_bar": "a stacked bar",
    "stacked_bar_100": "a 100% stacked bar",
    "stacked_area": "a stacked area",
}


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = common.problems_of_references(tile, measures, dimensions)
    found += common.measure_problems(
        tile, measures, 1, additive=True, why=f"is {WORDS[tile.kind]}, which stacks its parts"
    )
    found += common.dimension_problems(tile, dimensions, series=True)
    found += common.only_here(tile)
    dimension = dimensions.get(tile.dimension)
    if tile.kind == "stacked_area" and dimension is not None and dimension.grain is None:
        found.append(
            f"Tile '{tile.id}' is a stacked area, but dimension '{dimension.id}' is not grouped "
            "by year, quarter or month."
        )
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
    categories, series, cells, cut = common.grid(spec, tile, output, state, measure, what)
    totals = [sum(cells.get((c, s)) or 0 for s in series) for c in categories]
    percent = tile.kind == "stacked_bar_100"
    parts = []
    for s in series:
        values = [cells.get((c, s)) or 0 for c in categories]
        part = {
            "label": s,
            "values": values,
            "display": [common.show(measure, v) for v in values],
        }
        if percent:
            part["shares"] = [v / t if t else None for v, t in zip(values, totals)]
        parts.append(part)
    result = {
        "categories": categories,
        "series": parts,
        "totals": totals,
        "rows": [[c, t] for c, t in zip(categories, totals)],
        "display": [common.show(measure, t) for t in totals],
        "cut_off": cut,
    }
    if not output["rows"]:
        result["is_empty"] = True
    if cut:
        result["notes"] = [
            f"Showing the top {len(categories)} groups of the measure, in the order of the "
            "dimension's sort rule."
        ]
    return result
