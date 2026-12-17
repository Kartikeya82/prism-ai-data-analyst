"""Pie and donut: the parts of a whole, at most 8 slices.

The measure must add up (a sum or a count) and no slice may be negative, or the shares mean nothing.
A dimension that keeps its top N (N up to 8) gives a pie of those slices; the shares are then of the
slices shown, and the tile says so. More than 8 slices is refused, by the spec when the dimension keeps
more than 8 and by the tile when the data turns out to have more.
"""

from backend.studio import semantics
from backend.studio.charts import common
from backend.studio.formats import format_value
from backend.studio.spec import Format, Spec, Tile
from backend.studio.state import DashboardState

KINDS = ("pie", "donut")
MAX_SLICES = 8
SHARE = Format(kind="percent")


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = common.problems_of_references(tile, measures, dimensions)
    found += common.measure_problems(tile, measures, 1, additive=True, why="shows parts of a whole")
    found += common.dimension_problems(tile, dimensions)
    found += common.only_here(tile)
    dimension = dimensions.get(tile.dimension)
    if dimension is not None and dimension.top is not None and dimension.top > MAX_SLICES:
        found.append(
            f"Tile '{tile.id}' would draw {dimension.top} slices; a pie or donut shows at most "
            f"{MAX_SLICES}. Keep the top {MAX_SLICES} or fewer, or use a bar chart."
        )
    return found


def over_limit(distinct: int, top: int | None) -> bool:
    """Whether a dimension with `distinct` values, keeping `top`, would give more slices than a pie takes."""
    return min(distinct, top or distinct) > MAX_SLICES


def shape(spec: Spec, tile: Tile, output: dict, state: DashboardState, ask, conditions) -> dict:
    result = semantics.shape(spec, tile.model_copy(update={"kind": "bar"}), output, state)
    rows = result["rows"]
    if len(rows) > MAX_SLICES:
        raise semantics.NotAvailable(
            f"This would be a pie of {len(rows)} slices; a pie or donut shows at most {MAX_SLICES}. "
            f"Keep the top {MAX_SLICES} of '{next(d for d in spec.dimensions if d.id == tile.dimension).field}', or use a bar chart."
        )
    values = [v for _, v in rows]
    if any(v is None or v < 0 for v in values):
        raise semantics.NotAvailable(
            "A pie shows parts of a whole, and one of these parts is negative or missing."
        )
    whole = sum(values)
    if values and whole == 0:
        raise semantics.NotAvailable("The parts add up to zero, so they have no shares.")
    shares = [v / whole for v in values] if values else []
    result["shares"] = shares
    result["share_display"] = [format_value(s, SHARE) for s in shares]
    if result["cut_off"]:
        result["notes"] = ["The shares are of the slices shown, not of every group."]
    return result
