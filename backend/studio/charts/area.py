"""Area: a line with the space under it filled, one measure over the periods of a date dimension. Its
numbers are those of a line tile of the same measure and dimension; the planner may even share their query.
"""

from backend.studio import semantics
from backend.studio.charts import common
from backend.studio.spec import Spec, Tile
from backend.studio.state import DashboardState

KINDS = ("area",)


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = common.problems_of_references(tile, measures, dimensions)
    found += common.measure_problems(tile, measures, 1, additive=False)
    found += common.dimension_problems(tile, dimensions)
    found += common.only_here(tile)
    dimension = dimensions.get(tile.dimension)
    if dimension is not None and dimension.grain is None:
        found.append(
            f"Tile '{tile.id}' is an area, but dimension '{dimension.id}' is not grouped by "
            "year, quarter or month."
        )
    return found


def shape(spec: Spec, tile: Tile, output: dict, state: DashboardState, ask, conditions) -> dict:
    return semantics.shape(spec, tile.model_copy(update={"kind": "line"}), output, state)
