"""Histogram: how many rows fall in each bin of a number column.

The bin width is chosen by rule, never by a model: Sturges' rule gives the number of bins,
k = ceil(log2(n)) + 1 for n values, the width is (highest - lowest) / k rounded up to the next "nice" width
(1, 2, 2.5, 5 or 10 times a power of ten), and the bins start at a multiple of that width at or below the
lowest value. A column of whole numbers is never binned finer than 1. Each bin includes its lower edge and
leaves out its upper one. The width is shown on the axis.

Two queries: the first gets the lowest and highest value and the count (what the rule needs, from the rows
that pass the filters), the second counts the rows in each bin. Each bin's count is one aggregate of one
comparison, so DuckDB and Spark give the same numbers.
"""

import math

from backend.studio import semantics
from backend.studio.spec import Spec, Tile
from backend.studio.state import Condition, DashboardState

KINDS = ("histogram",)
NICE = (1, 2, 2.5, 5, 10)


def problems(spec: Spec, tile: Tile, measures: dict, dimensions: dict) -> list[str]:
    found = []
    kinds = {c.name: c.type for c in spec.dataset.columns}
    if tile.field is None:
        found.append(f"Tile '{tile.id}' is a histogram, so it needs the number column to bin.")
    elif tile.field not in kinds:
        found.append(
            f"Tile '{tile.id}' bins the column '{tile.field}', which the dataset does not have."
        )
    elif kinds[tile.field] != "numeric":
        found.append(f"Tile '{tile.id}' bins '{tile.field}', which is not a number column.")
    if tile.measure or tile.measures or tile.dimension or tile.series:
        found.append(
            f"Tile '{tile.id}' is a histogram, which counts rows in bins of one column and takes "
            "no measure, dimension or series."
        )
    return found


def nice_width(raw: float) -> float:
    power = 10 ** math.floor(math.log10(raw))
    for step in NICE:
        if step * power >= raw * (1 - 1e-12):
            return round(step * power, 12)
    return round(10 * power, 12)


def bin_edges(low: float, high: float, n: int, whole: bool | None = None) -> list[float]:
    """The edges of the bins (one more than the bins) for n values between low and high. `whole`: every
    value is a whole number (when not known, the lowest and highest value are taken to say)."""
    bins = math.ceil(math.log2(n)) + 1 if n > 1 else 1
    if whole is None:
        whole = float(low).is_integer() and float(high).is_integer()
    width = nice_width((high - low) / bins) if high > low else 1.0
    if whole:
        width = max(width, 1.0)
    first = math.floor(low / width) * width
    edges = [round(first, 12)]
    while edges[-1] <= high:
        edges.append(round(first + len(edges) * width, 12))
    return edges


def sql(spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState) -> str:
    column = semantics._name(tile.field)
    return (
        f"SELECT MIN({column}) AS lo, MAX({column}) AS hi, COUNT({column}) AS n, COUNT(*) AS matched, "
        f"COUNT(CASE WHEN {column} % 1 <> 0 THEN 1 END) AS fractions "
        f"FROM {semantics.source(spec)}{semantics._where(spec, conditions)}"
    )


def bins_sql(spec: Spec, tile: Tile, conditions: list[Condition], edges: list[float]) -> str:
    column = semantics._name(tile.field)
    counts = ", ".join(
        f"COUNT(CASE WHEN {column} >= CAST({a!r} AS DOUBLE) AND {column} < CAST({b!r} AS DOUBLE) "
        f"THEN 1 END) AS b{n}"
        for n, (a, b) in enumerate(zip(edges, edges[1:]))
    )
    return f"SELECT {counts} FROM {semantics.source(spec)}{semantics._where(spec, conditions)}"


def extra_queries(spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState):
    """The query shape that follows the first, for the check that Spark can run it."""
    return [bins_sql(spec, tile, conditions, [0.0, 1.0, 2.0])]


def _number(value: float) -> str:
    return f"{value:,.10g}"


def bin_label(low: float, high: float) -> str:
    """How a bin is named (the Power BI export names its bins with this too)."""
    return f"{_number(low)} to {_number(high)}"


def shape(spec: Spec, tile: Tile, output: dict, state: DashboardState, ask, conditions) -> dict:
    low, high, n, matched, fractions = output["rows"][0]
    if not matched:
        return {"is_empty": True, "bins": [], "field": tile.field, "count": 0, "cut_off": False}
    if not n:
        raise semantics.NotAvailable(f"'{tile.field}' has no values in the rows that pass.")
    edges = bin_edges(low, high, n, whole=not fractions)
    counted = ask(bins_sql(spec, tile, list(conditions), edges))["rows"][0]
    bins = [
        {
            "low": a,
            "high": b,
            "count": c,
            "label": bin_label(a, b),
        }
        for a, b, c in zip(edges, edges[1:], counted)
    ]
    width = round(edges[1] - edges[0], 12)
    return {
        "bins": bins,
        "field": tile.field,
        "bin_width": width,
        "axis_title": f"{tile.field} (bin width {_number(width)})",
        "count": n,
        "missing": matched - n,
        "rows": [[b["label"], b["count"]] for b in bins],
        "display": [f"{b['count']:,}" for b in bins],
        "cut_off": False,
        "notes": [
            f"{n:,} values in {len(bins)} bins of width {_number(width)}. Each bin includes its "
            "lower edge and leaves out its upper one."
            + (f" {matched - n:,} rows have no value and are not counted." if matched > n else "")
        ],
    }
