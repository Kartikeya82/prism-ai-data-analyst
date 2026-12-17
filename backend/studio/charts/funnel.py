"""Funnel: one measure for each stage, the stages being values of a category dimension that the person
lists in order (`stages` on the tile). The width of a stage is its value; beside it the chart gives each
stage as a share of the first stage and of the stage before it.

Studio draws the stages in the order declared and never re-sorts them. A stage that is larger than the one
before it is drawn as it is and the tile says so (stages of a status column are separate groups of rows, not
a count of rows that got that far). A stage with no rows is 0 for a sum or a count and n/a for any other
measure, and is named in a note.
"""

from backend.studio import semantics
from backend.studio.charts import common
from backend.studio.formats import format_value
from backend.studio.spec import ADDITIVE, Format, Spec, Tile
from backend.studio.state import Condition, DashboardState

KINDS = ("funnel",)
SHARE = Format(kind="percent")


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = common.problems_of_references(tile, measures, dimensions)
    found += common.measure_problems(tile, measures, 1, additive=False)
    found += common.dimension_problems(tile, dimensions)
    found += common.only_here(tile, stages=True)
    if not tile.stages:
        found.append(
            f"Tile '{tile.id}' is a funnel, so it needs its stages: the values of its dimension, in order."
        )
    else:
        if len(tile.stages) < 2:
            found.append(f"Tile '{tile.id}' needs at least two stages.")
        if any(not s.strip() for s in tile.stages):
            found.append(f"Tile '{tile.id}' has a stage with an empty name.")
        for s in sorted({s for s in tile.stages if tile.stages.count(s) > 1}):
            found.append(f"Tile '{tile.id}' lists the stage '{s}' twice.")
    dimension = dimensions.get(tile.dimension)
    if dimension is not None and dimension.grain:
        found.append(
            f"Tile '{tile.id}' needs a category whose values are the stages, not a date grouping."
        )
    if dimension is not None and dimension.top is not None:
        found.append(
            f"Tile '{tile.id}' shows every stage it lists, so its dimension cannot keep only the top {dimension.top}."
        )
    return found


def stage_condition(spec: Spec, tile: Tile) -> Condition:
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    return Condition(dimension.field, values=tuple(tile.stages))


def sql(spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState) -> str:
    measure = next(m for m in spec.measures if m.id == tile.measure)
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    return semantics.grouped_sql(
        spec,
        dimension,
        None,
        [measure],
        [*conditions, stage_condition(spec, tile)],
        "label ASC NULLS LAST",
    )


def _share(value: float | None, whole: float | None) -> tuple[float | None, str]:
    if value is None or not whole:
        return None, "n/a"
    return value / whole, format_value(value / whole, SHARE)


def shape(spec: Spec, tile: Tile, output: dict, state: DashboardState, ask, conditions) -> dict:
    measure = next(m for m in spec.measures if m.id == tile.measure)
    found = {row[0]: row[1] for row in output["rows"]}
    empty = 0 if measure.op in ADDITIVE else None
    values = [found.get(s, empty) for s in tile.stages]
    stages = []
    for n, (label, value) in enumerate(zip(tile.stages, values)):
        first, first_text = _share(value, values[0])
        before, before_text = _share(value, values[n - 1]) if n else (None, "")
        stages.append(
            {
                "label": label,
                "value": value,
                "display": common.show(measure, value),
                "of_first": first,
                "of_first_display": first_text,
                "of_previous": before,
                "of_previous_display": before_text,
            }
        )
    notes = []
    missing = [s for s in tile.stages if s not in found]
    if missing:
        notes.append(
            "No rows for the stage "
            + ", ".join(f"'{s}'" for s in missing)
            + " (spelt as in the data?)."
        )
    larger = [
        f"'{b}' is larger than '{a}'"
        for (a, x), (b, y) in zip(zip(tile.stages, values), list(zip(tile.stages, values))[1:])
        if x is not None and y is not None and y > x
    ]
    if larger:
        notes.append(
            "These stages do not narrow: "
            + "; ".join(larger)
            + ". They are drawn in the order given."
        )
    result = {"stages": stages, "cut_off": False}
    if not output["rows"]:
        result["is_empty"] = True
    if notes:
        result["notes"] = notes
    return result
