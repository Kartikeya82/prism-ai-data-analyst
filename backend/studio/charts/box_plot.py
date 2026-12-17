"""Box plot (Studio only): the spread of a number column for each group of a dimension.

For each group: how many values, the lowest, the first quartile, the median, the third quartile, the highest
and the average. The quartiles interpolate linearly between the two nearest values (the way numpy, DuckDB's
quantile_cont and Spark's percentile_cont all do). The whiskers reach the lowest and the highest value, so no
value is hidden as an outlier. Missing values are not counted. At most 12 boxes; more is refused with the way
out. Power BI has no box plot, so the Power BI export leaves this chart out.
"""

from backend.studio import semantics
from backend.studio.charts import common
from backend.studio.formats import format_value
from backend.studio.spec import Format, Spec, Tile
from backend.studio.state import UNKNOWN, Condition, DashboardState

KINDS = ("box_plot",)
MAX_BOXES = 12
STATS = ("min", "q1", "median", "q3", "max", "mean")


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = common.problems_of_references(tile, measures, dimensions)
    kinds = {c.name: c.type for c in spec.dataset.columns}
    if tile.field is None:
        found.append(f"Tile '{tile.id}' is a box plot, so it needs the number column to summarise.")
    elif tile.field not in kinds:
        found.append(
            f"Tile '{tile.id}' uses the column '{tile.field}', which the dataset does not have."
        )
    elif kinds[tile.field] != "numeric":
        found.append(f"Tile '{tile.id}' summarises '{tile.field}', which is not a number column.")
    if tile.measure or tile.measures:
        found.append(f"Tile '{tile.id}' is a box plot, which takes no measure, only a column.")
    found += common.dimension_problems(tile, dimensions)
    found += common.only_here(tile, field=True)
    dimension = dimensions.get(tile.dimension)
    if dimension is not None and dimension.top is not None:
        found.append(
            f"Tile '{tile.id}' draws a box for every group, so its dimension cannot keep only the top {dimension.top}."
        )
    return found


def sql(spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState) -> str:
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    grain = semantics.grain_of(dimension, state)
    shown = (
        semantics._group(spec, dimension.field, grain)
        if grain
        else f"CAST({semantics._name(dimension.field)} AS STRING)"
    )
    x = semantics._name(tile.field)

    def quantile(p: str) -> str:
        return f"percentile_cont({p}) WITHIN GROUP (ORDER BY {x})"

    return (
        f"SELECT COALESCE({shown}, {semantics._text(UNKNOWN)}) AS label, COUNT({x}) AS n, MIN({x}) AS lo, "
        f"{quantile('0.25')} AS q1, {quantile('0.5')} AS med, {quantile('0.75')} AS q3, "
        f"MAX({x}) AS hi, AVG({x}) AS mean FROM {semantics.source(spec)}{semantics._where(spec, conditions)} "
        "GROUP BY 1 ORDER BY label ASC NULLS LAST"
    )


def shape(spec: Spec, tile: Tile, output: dict, state: DashboardState, ask, conditions) -> dict:
    what = f"'{common.title_of(tile)}'"
    common.refuse_if_cut(output, what)
    rows = [r for r in output["rows"] if r[1]]  # a group with no values has no box
    if len(rows) > MAX_BOXES:
        raise semantics.NotAvailable(
            f"{what} would have {len(rows)} boxes; a box plot shows at most {MAX_BOXES}. "
            "Filter the data, or group by a column with fewer values."
        )
    plain = Format()
    boxes = [
        {
            "label": r[0],
            "n": r[1],
            **dict(zip(STATS, (r[2], r[3], r[4], r[5], r[6], r[7]))),
            "display": {
                k: format_value(v, plain)
                for k, v in zip(STATS, (r[2], r[3], r[4], r[5], r[6], r[7]))
            },
        }
        for r in rows
    ]
    result = {"boxes": boxes, "field": tile.field, "cut_off": False}
    if not rows:
        result["is_empty"] = True
    return result
