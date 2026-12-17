"""Combo: bars for one measure and a line for another over the same groups, on two axes (the line's
axis is on the right). Each measure keeps its own format. The first measure is the bars.
"""

from backend.studio import semantics
from backend.studio.charts import common
from backend.studio.spec import Spec, Tile
from backend.studio.state import DashboardState

KINDS = ("combo",)


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = common.problems_of_references(tile, measures, dimensions)
    found += common.measure_problems(tile, measures, 2, additive=False)
    found += common.dimension_problems(tile, dimensions)
    found += common.only_here(tile)
    if len(tile.measures) == 2 and tile.measures[0] == tile.measures[1]:
        found.append(f"Tile '{tile.id}' shows the same measure as bars and as a line.")
    return found


def shape(spec: Spec, tile: Tile, output: dict, state: DashboardState, ask, conditions) -> dict:
    """The numbers of a table with two columns, and which column is drawn how."""
    from backend.studio.runner import _measure_text

    result = semantics.shape(spec, tile.model_copy(update={"kind": "table"}), output, state)
    result["parts"] = [
        {"measure": tile.measures[0], "type": "bar", "axis": "left"},
        {"measure": tile.measures[1], "type": "line", "axis": "right"},
    ]
    result["names"] = [_measure_text(spec, i) for i in tile.measures]
    return result
