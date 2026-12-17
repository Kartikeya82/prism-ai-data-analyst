"""Bullet (Studio only): for each group of a dimension, a bar for the actual and a mark for the target, the
way a gauge compares one number. The target is a second measure (its value in each group) or a fixed number
on the tile. Beside each bar is how much of its target the group reached. Power BI has no bullet visual, so the
Power BI export leaves this chart out.

Its numbers are those of a table with the same measures and dimension, which is how they are checked.
"""

from backend.studio import semantics
from backend.studio.charts import common, gauge
from backend.studio.formats import format_value
from backend.studio.spec import Format, Spec, Tile
from backend.studio.state import DashboardState

KINDS = ("bullet",)
SHARE = Format(kind="percent")


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = common.problems_of_references(tile, measures, dimensions)
    if tile.target is not None or tile.measures:
        found += common.measure_problems(tile, measures, gauge.count_for(tile), additive=False)
    elif not tile.measure:
        found += common.measure_problems(tile, measures, 1, additive=False)
    found += gauge.target_problems(tile, measures)
    found += common.dimension_problems(tile, dimensions)
    found += common.only_here(tile, target=True)
    return found


def shape(spec: Spec, tile: Tile, output: dict, state: DashboardState, ask, conditions) -> dict:
    parts = {m.id: m for m in spec.measures}
    actual = parts[tile.measure_ids[0]]
    result = semantics.shape(spec, tile.model_copy(update={"kind": "table"}), output, state)
    rows = result.get("rows") or []
    if tile.target is None:
        goals = [r[2] for r in rows]
        target_measure = parts[tile.measures[1]]
    else:
        goals = [tile.target] * len(rows)
        target_measure = actual
    reach = [r[1] / g if r[1] is not None and g else None for r, g in zip(rows, goals)]
    result.update(
        targets=goals,
        target_display=[common.show(target_measure, g) for g in goals],
        reach=reach,
        reach_display=[format_value(x, SHARE) if x is not None else "n/a" for x in reach],
        actual_name=actual.id,
        target_name=tile.measures[1] if tile.target is None else "fixed target",
    )
    return result
