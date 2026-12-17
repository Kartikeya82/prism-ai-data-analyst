"""Gauge: one number against a target. The actual is a measure over every row that passes the filters; the
target is either a second measure (its total over the same rows) or a fixed number on the tile. The gauge
shows the actual, the target and how much of the target the actual is. Its dial runs from 0 (or the actual,
if that is below zero) to 1.25 times the larger of the two.

A bullet (bullet.py) is the same comparison for each group of a dimension.
"""

from backend.studio import semantics
from backend.studio.charts import common
from backend.studio.formats import format_value
from backend.studio.spec import Format, Spec, Tile
from backend.studio.state import Condition, DashboardState

KINDS = ("gauge",)
SHARE = Format(kind="percent")
HEADROOM = 1.25


def target_problems(tile: Tile, measures: dict) -> list[str]:
    """The target of a gauge or a bullet: a fixed number above zero, or a second measure."""
    found = []
    if tile.target is None and not tile.measures:
        found.append(
            f"Tile '{tile.id}' needs a target: a fixed number in 'target', or a second measure "
            "in 'measures' (the actual first, the target second)."
        )
    elif tile.target is not None and tile.target <= 0:
        found.append(f"Tile '{tile.id}' has a target of {tile.target:g}; it must be above zero.")
    if len(tile.measures) == 2 and tile.measures[0] == tile.measures[1]:
        found.append(f"Tile '{tile.id}' compares the same measure with itself.")
    return found


def count_for(tile: Tile) -> int:
    return 1 if tile.target is not None else 2


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = common.problems_of_references(tile, measures, dimensions)
    if tile.target is not None or tile.measures:
        found += common.measure_problems(tile, measures, count_for(tile), additive=False)
    elif not tile.measure:
        found += common.measure_problems(tile, measures, 1, additive=False)
    found += target_problems(tile, measures)
    found += common.only_here(tile, target=True)
    if tile.dimension is not None or tile.series is not None:
        found.append(
            f"Tile '{tile.id}' is a gauge, which shows one number and takes no dimension or series."
        )
    return found


def sql(spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState) -> str:
    parts = {m.id: m for m in spec.measures}
    columns = ", ".join(
        f"{semantics._aggregate(spec, parts[i])} AS v{n}" for n, i in enumerate(tile.measure_ids)
    )
    return f"SELECT {columns}, COUNT(*) AS matched FROM {semantics.source(spec)}{semantics._where(spec, conditions)}"


def target_of(tile: Tile, values: list) -> float | None:
    return tile.target if tile.target is not None else (values[1] if len(values) > 1 else None)


def shape(spec: Spec, tile: Tile, output: dict, state: DashboardState, ask, conditions) -> dict:
    parts = {m.id: m for m in spec.measures}
    actual_measure = parts[tile.measure_ids[0]]
    row = output["rows"][0]
    matched = row[-1]
    actual = row[0]
    target = target_of(tile, row[:-1])
    if not matched:
        return {"is_empty": True, "cut_off": False, "value": None, "display": "n/a"}
    if actual is None:
        raise semantics.NotAvailable("There is no value to put on the gauge.")
    if target is None or target <= 0:
        raise semantics.NotAvailable(
            "The target is zero or missing, so the gauge has nothing to compare with."
        )
    target_measure = parts[tile.measures[1]] if tile.target is None else actual_measure
    reach = actual / target
    low = min(0, actual)
    return {
        "value": actual,
        "display": common.show(actual_measure, actual),
        "target": target,
        "target_display": common.show(target_measure, target),
        "target_name": tile.measures[1] if tile.target is None else "fixed target",
        "reach": reach,
        "reach_display": format_value(reach, SHARE),
        "axis": [low, max(actual, target) * HEADROOM],
        "cut_off": False,
    }
