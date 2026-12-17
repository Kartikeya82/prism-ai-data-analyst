"""Treemap: the parts of a whole as rectangles whose areas are the groups' values.

The measure must add up (a sum or a count) and no part may be negative. At most 30 groups are drawn by name,
the largest first; every group beyond them is grouped as "Other", whose value is exactly the sum of the groups
it holds (and the tile says how many). The dimension therefore cannot keep a top N of its own. The whole
result must fit in the engine's 1,000-group answer, or the tile says so.
"""

from backend.studio import semantics
from backend.studio.charts import common
from backend.studio.formats import format_value
from backend.studio.spec import Format, Spec, Tile
from backend.studio.state import Condition, DashboardState

KINDS = ("treemap",)
MAX_NAMED = 30
OTHER = "Other"
SHARE = Format(kind="percent")


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = common.problems_of_references(tile, measures, dimensions)
    found += common.measure_problems(tile, measures, 1, additive=True, why="shows parts of a whole")
    found += common.dimension_problems(tile, dimensions)
    found += common.only_here(tile)
    dimension = dimensions.get(tile.dimension)
    if dimension is not None and dimension.top is not None:
        found.append(
            f"Tile '{tile.id}' groups the groups beyond {MAX_NAMED} as '{OTHER}' itself, so its "
            f"dimension cannot keep only the top {dimension.top}."
        )
    return found


def sql(spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState) -> str:
    measure = next(m for m in spec.measures if m.id == tile.measure)
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    grain = semantics.grain_of(dimension, state)
    return semantics.grouped_sql(
        spec, dimension, grain, [measure], conditions, "v0 DESC NULLS LAST, label ASC NULLS LAST"
    )


def shape(spec: Spec, tile: Tile, output: dict, state: DashboardState, ask, conditions) -> dict:
    measure = next(m for m in spec.measures if m.id == tile.measure)
    what = f"'{common.title_of(tile)}'"
    common.refuse_if_cut(output, what)
    rows = [[r[0], r[1]] for r in output["rows"]]
    if any(v is None or v < 0 for _, v in rows):
        raise semantics.NotAvailable(
            "A treemap shows parts of a whole, and one of these parts is negative or missing."
        )
    whole = sum(v for _, v in rows)
    if rows and whole == 0:
        raise semantics.NotAvailable("The parts add up to zero, so they have no shares.")
    named, rest = rows[:MAX_NAMED], rows[MAX_NAMED:]
    parts = [{"label": l, "value": v} for l, v in named]
    other = None
    if rest:
        label = OTHER if OTHER not in {l for l, _ in named} else f"{OTHER} (grouped)"
        other = {"label": label, "value": sum(v for _, v in rest), "groups": len(rest)}
        parts.append(other)
    for p in parts:
        p["display"] = common.show(measure, p["value"])
        p["share"] = p["value"] / whole if whole else None
        p["share_display"] = format_value(p["share"], SHARE) if whole else "n/a"
    result = {"tree": parts, "cut_off": False}
    if not rows:
        result["is_empty"] = True
    if other:
        result["notes"] = [
            f"The {len(rest):,} smallest groups are grouped as '{other['label']}'; its value is "
            f"the sum of theirs."
        ]
    return result
