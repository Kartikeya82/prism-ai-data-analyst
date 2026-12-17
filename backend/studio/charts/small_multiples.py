"""Small multiples: one small chart for each value of a dimension (the series), all on the same axes.

A measure over the groups of a dimension (along each panel's axis), repeated for each group of a second
dimension (the panels): lines if the first dimension groups a date, bars otherwise. At most 12 panels; more
is refused with the way out. The panels share one value axis so that they can be compared. A panel with no
rows for a group has 0 there for a sum or a count and n/a for any other measure.
"""

from backend.studio import semantics
from backend.studio.charts import common
from backend.studio.spec import ADDITIVE, Spec, Tile
from backend.studio.state import Condition, DashboardState

KINDS = ("small_multiples",)
MAX_PANELS = 12


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = common.problems_of_references(tile, measures, dimensions)
    found += common.measure_problems(tile, measures, 1, additive=False)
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
    group = next(d for d in spec.dimensions if d.id == tile.dimension)
    what = f"'{common.title_of(tile)}'"
    output = common.cells_output(spec, tile, output, state, conditions, ask, measure)
    categories, panels, cells, cut = common.grid(
        spec, tile, output, state, measure, what, MAX_PANELS, unit="panels"
    )
    empty = 0 if measure.op in ADDITIVE else None
    parts = []
    for panel in panels:
        values = [cells.get((c, panel), empty) for c in categories]
        parts.append(
            {"label": panel, "values": values, "display": [common.show(measure, v) for v in values]}
        )
    result = {
        "categories": categories,
        "series": parts,
        "panel_kind": "line" if semantics.grain_of(group, state) else "bar",
        "cut_off": cut,
        "measure": measure.id,
    }
    if measure.op in ADDITIVE:
        result["totals"] = [sum(cells.get((c, p)) or 0 for p in panels) for c in categories]
        result["rows"] = [[c, t] for c, t in zip(categories, result["totals"])]
    if not output["rows"]:
        result["is_empty"] = True
    if cut:
        result["notes"] = [
            f"Showing the top {len(categories)} groups of the measure, in the order of the "
            "dimension's sort rule."
        ]
    return result
