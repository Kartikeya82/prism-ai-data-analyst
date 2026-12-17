"""Studio's measures and settings as DAX, by a fixed table. Nothing is inferred: a measure, tile or
setting the table does not cover blocks the export, with the reason.

    sum -> SUM            average -> AVERAGE      count (with a field) -> COUNT
    count (rows) -> COUNTROWS            distinct_count -> DISTINCTCOUNTNOBLANK
    min -> MIN            max -> MAX              ratio -> DIVIDE
    growth -> the change against the previous period of equal length, over the generated Date table

DISTINCTCOUNTNOBLANK and not DISTINCTCOUNT, because Studio's distinct count does not count missing
values and DISTINCTCOUNT counts a missing value as one.
"""

from backend.studio.powerbi import pbir_charts
from backend.studio.semantics import grain_of, sort_name
from backend.studio.spec import Format, Measure, Spec, Tile
from backend.studio.state import DashboardState

TABLE = "data"
DATE_TABLE = "Date"
SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "INR": "₹", "JPY": "¥"}


class Unmapped(Exception):
    """Something Studio shows that the export cannot reproduce; `reasons` are sentences for the person."""

    def __init__(self, reasons: list[str]):
        super().__init__(" ".join(reasons))
        self.reasons = reasons


def column(table: str, name: str) -> str:
    return f"'{table}'[{name.replace(']', ']]')}]"


def day_column(spec: Spec) -> str:
    """The data table's helper column: the main date without its time of day, which the Date table joins to."""
    return f"{spec.main_date} (day)"


def used_measures(spec: Spec) -> list[Measure]:
    """The measures some tile shows, directly or through a ratio or growth, in spec order."""
    parts = {m.id: m for m in spec.measures}
    needed: set[str] = set()

    def take(measure_id: str) -> None:
        if measure_id in needed or measure_id not in parts:
            return
        needed.add(measure_id)
        m = parts[measure_id]
        for other in (m.numerator, m.denominator, m.of):
            if other:
                take(other)

    for tile in spec.tiles:
        for measure_id in tile.measure_ids:
            take(measure_id)
    return [m for m in spec.measures if m.id in needed]


def measure_names(spec: Spec) -> dict[str, str]:
    """The name each measure has in the model: its id, with a suffix if a column already has that name."""
    taken = {c.name for c in spec.dataset.columns} | {day_column(spec) if spec.main_date else ""}
    return {m.id: (f"{m.id} (measure)" if m.id in taken else m.id) for m in spec.measures}


def needs_date_table(spec: Spec) -> bool:
    used = {m.id: m for m in used_measures(spec)}
    if any(m.op == "growth" for m in used.values()):
        return True
    if any(f.kind == "date" for f in spec.filters):
        return True
    return any(
        d.grain for d in spec.dimensions if any(d.id in (t.dimension, t.series) for t in spec.tiles)
    )


def check(spec: Spec) -> None:
    """Raise Unmapped, listing every reason, when the dashboard cannot be exported."""
    reasons: list[str] = []
    if spec.timezone != "UTC":
        reasons.append(
            f"The dashboard works in the time zone {spec.timezone}; the export groups and filters "
            "dates as they are stored (UTC)."
        )
    parts = {m.id: m for m in spec.measures}
    dims = {d.id: d for d in spec.dimensions}
    for tile in spec.tiles:
        title = tile.title or tile.id
        for measure_id in tile.measure_ids:
            if parts[measure_id].op == "growth" and tile.kind != "kpi":
                reasons.append(
                    f"'{title}' shows a change against the previous period by group; the export "
                    "supports that only as a single number."
                )
        if tile.dimension:
            dimension = dims[tile.dimension]
            if dimension.grain and dimension.field != spec.main_date:
                reasons.append(
                    f"'{title}' groups the date '{dimension.field}'; the export has one Date table, "
                    f"for the main date{f' ({spec.main_date})' if spec.main_date else ''}."
                )
            if dimension.top and (
                dimension.grain
                or sort_name(dimension, grain_of(dimension, DashboardState()), True)
                not in ("value_desc", "value_asc")
            ):
                reasons.append(
                    f"'{title}' keeps the first {dimension.top} groups in label order; the export "
                    "can keep the top or bottom groups by value only."
                )
    for f in spec.filters:
        if f.kind == "date" and f.field != spec.main_date:
            reasons.append(
                f"The date filter on '{f.field}' is not on the main date; the export has one Date table."
            )
    reasons += pbir_charts.blocked(spec)
    for measure in used_measures(spec):
        if measure.op == "growth" and not spec.main_date:
            reasons.append(
                f"'{measure.id}' is a change over time, and the dashboard has no main date."
            )
    if reasons:
        raise Unmapped(list(dict.fromkeys(reasons)))


def _escape(text: str) -> str:
    return "".join("\\" + ch for ch in text)  # every character literal: letters can be format codes


def format_string(measure: Measure, integral: frozenset = frozenset()) -> str:
    """A DAX/Excel format string for the measure's Studio format (the rules of formats.format_value).

    `integral` names the columns whose values are all whole numbers: Studio shows a plain total, lowest or
    highest of such a column with no decimals, which a format string can only do if it is told so.
    """
    fmt = measure.format
    if measure.op == "growth" and fmt == Format():
        fmt = Format(kind="percent")
    zeros = lambda n: "0" + ("." + "0" * n if n else "")  # noqa: E731
    if fmt.kind == "currency":
        symbol = _escape(SYMBOLS.get(fmt.currency or "", (fmt.currency or "") + " "))
        body = "#," + zeros(2 if fmt.places is None else fmt.places)
        return f"{symbol}{body};-{symbol}{body}"
    if fmt.kind == "percent":
        return zeros(1 if fmt.places is None else fmt.places) + "%"
    if fmt.kind == "integer":
        return "#,0"
    if fmt.kind == "decimals":
        return "#," + zeros(2 if fmt.places is None else fmt.places)
    if fmt.kind == "units":
        return "#," + zeros(0 if fmt.places is None else fmt.places) + " " + _escape(fmt.unit or "")
    if fmt.places is not None:
        return "#," + zeros(fmt.places)
    whole = measure.op in ("count", "distinct_count") or (
        measure.op in ("sum", "min", "max") and measure.field in integral
    )
    return "#,0" if whole else "#,0.00"


def dax(spec: Spec, measure: Measure) -> str:
    """The measure's DAX expression, on one line."""
    names = measure_names(spec)
    parts = {m.id: m for m in spec.measures}
    field = column(TABLE, measure.field) if measure.field else None
    if measure.op == "sum":
        return f"SUM({field})"
    if measure.op == "average":
        return f"AVERAGE({field})"
    if measure.op == "count":
        return f"COUNT({field})" if field else f"COUNTROWS('{TABLE}')"
    if measure.op == "distinct_count":
        return f"DISTINCTCOUNTNOBLANK({field})"
    if measure.op == "min":
        return f"MIN({field})"
    if measure.op == "max":
        return f"MAX({field})"
    if measure.op == "ratio":
        return f"DIVIDE([{names[measure.numerator]}], [{names[measure.denominator]}])"
    base = f"[{names[parts[measure.of].id]}]"  # growth
    date = column(DATE_TABLE, "Date")
    return (
        f"VAR _days = DATEDIFF(MIN({date}), MAX({date}), DAY) + 1 "
        f"VAR _now = {base} "
        f"VAR _before = CALCULATE({base}, DATEADD({date}, -_days, DAY)) "
        "RETURN IF(ISBLANK(_now) || ISBLANK(_before) || _before = 0, BLANK(), "
        "DIVIDE(_now - _before, ABS(_before)))"
    )


def tile_kinds() -> dict[str, str]:
    """Studio tile kind -> Power BI visual type. A kind that is not here (histogram, heatmap) blocks the export."""
    return {
        "kpi": "card",
        "bar": "clusteredBarChart",
        "line": "lineChart",
        "table": "tableEx",
        # Studio draws its stacks as columns, so these are the column versions
        "stacked_bar": "stackedColumnChart",
        "stacked_bar_100": "hundredPercentStackedColumnChart",
        "area": "areaChart",
        "stacked_area": "stackedAreaChart",
        "combo": "lineClusteredColumnComboChart",
        "pie": "pieChart",
        "donut": "donutChart",
        "matrix": "pivotTable",
        "scatter": "scatterChart",
    }


def tile_is_chart(tile: Tile) -> bool:
    return tile.kind in ("bar", "line")
