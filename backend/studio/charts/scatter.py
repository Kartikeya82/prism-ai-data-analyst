"""Scatter: one point per group of a dimension, placed by two measures (x first, then y). The points are
aggregates (the total of each product, say), never raw rows.

The engines return at most 1,000 groups, so a scatter has at most 1,000 points (the plan said 5,000; see
docs/studio-week11.md). When there are more groups, the points kept are those whose labels come first
when ordered by their MD5 hash: the same sample every time, on both engines, and unrelated to the
order of the labels or the size of the values. The tile says it is a sample.
"""

from backend.studio import semantics
from backend.studio.charts import common
from backend.studio.spec import Spec, Tile
from backend.studio.state import UNKNOWN, Condition, DashboardState

KINDS = ("scatter",)
MAX_POINTS = common.ENGINE_ROWS


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = common.problems_of_references(tile, measures, dimensions)
    found += common.measure_problems(tile, measures, 2, additive=False)
    found += common.dimension_problems(tile, dimensions)
    found += common.only_here(tile)
    if tile.dimension in dimensions and dimensions[tile.dimension].top is not None:
        found.append(
            f"Tile '{tile.id}' is a scatter of every group, so its dimension cannot keep only the top N."
        )
    return found


def sql(spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState) -> str:
    parts = {m.id: m for m in spec.measures}
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    grain = semantics.grain_of(dimension, state)
    shown = (
        semantics._group(spec, dimension.field, grain)
        if grain
        else f"CAST({semantics._name(dimension.field)} AS STRING)"
    )
    label = f"COALESCE({shown}, {semantics._text(UNKNOWN)})"
    columns = ", ".join(
        f"{semantics._aggregate(spec, parts[i])} AS v{n}" for n, i in enumerate(tile.measures)
    )
    return (
        f"SELECT {label} AS label, {columns} FROM {semantics.source(spec)}{semantics._where(spec, conditions)} "
        f"GROUP BY 1 ORDER BY md5({label}) ASC NULLS LAST"
    )


def shape(spec: Spec, tile: Tile, output: dict, state: DashboardState, ask, conditions) -> dict:
    parts = {m.id: m for m in spec.measures}
    x, y = (parts[i] for i in tile.measures)
    rows = output["rows"]
    sampled = output["row_count"] > len(rows)
    points = [row for row in rows if row[1] is not None and row[2] is not None]
    left = len(rows) - len(points)
    notes = []
    if sampled:
        notes.append(
            f"The data has more than {MAX_POINTS:,} groups, so this shows a sample of "
            f"{len(rows):,} points. The sample is the same every time."
        )
    if left:
        notes.append(
            f"{left:,} groups have no value for one of the two measures and are not drawn."
        )
    result = {
        "points": [[label, a, b] for label, a, b in points],
        "x_display": [common.show(x, a) for _, a, _ in points],
        "y_display": [common.show(y, b) for _, _, b in points],
        "x_title": x.id,
        "y_title": y.id,
        "sampled": sampled,
        "cut_off": sampled,
    }
    if not rows:
        result["is_empty"] = True
    if notes:
        result["notes"] = notes
    return result
