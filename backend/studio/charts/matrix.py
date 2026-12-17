"""Matrix and heatmap: one measure for every (row group, column group), as a grid of numbers or of
coloured cells. They read the same query; a matrix is a table of the numbers (and can carry conditional
formatting), a heatmap colours each cell by its value.

Any measure will do, since each cell is worked out over the rows of its own pair of groups; a pair with
no rows is "n/a", not zero. At most 24 columns, and the grid must fit in the engine's 1,000-row
result; a grid that does not is refused with the way out.
"""

from backend.studio.charts import common
from backend.studio.spec import Spec, Tile
from backend.studio.state import Condition, DashboardState

KINDS = ("matrix", "heatmap")
MAX_COLUMNS = 24


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = common.problems_of_references(tile, measures, dimensions)
    found += common.measure_problems(tile, measures, 1, additive=False)
    found += common.dimension_problems(tile, dimensions, series=True)
    found += common.only_here(tile)
    if tile.kind == "heatmap" and tile.rules:
        found.append(
            f"Tile '{tile.id}' is a heatmap, which colours by value itself; use a matrix for rules."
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
    rows, columns, cells, cut = common.grid(spec, tile, output, state, measure, what, MAX_COLUMNS)
    values = [[cells.get((r, c)) for c in columns] for r in rows]
    result = {
        "row_labels": rows,
        "column_labels": columns,
        "cells": values,
        "display": [[common.show(measure, v) for v in line] for line in values],
        "measure": measure.id,
        "cut_off": cut,
    }
    if not output["rows"]:
        result["is_empty"] = True
    notes = []
    if cut:
        notes.append(
            f"Showing the top {len(rows)} rows of the measure, in the order of the "
            "dimension's sort rule."
        )
    if any(v is None for line in values for v in line):
        notes.append(
            "An n/a cell is a pair of groups with no rows, or with no values to work the measure out from."
        )
    if notes:
        result["notes"] = notes
    return result
