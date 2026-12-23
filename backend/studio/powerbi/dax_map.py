"""Studio's measures and settings as DAX, by a fixed table. Nothing is inferred: a measure, tile or
setting the table does not cover blocks the export, with the reason.

    sum -> SUM            average -> AVERAGE      count (with a field) -> COUNT
    count (rows) -> COUNTROWS            distinct_count -> DISTINCTCOUNTNOBLANK
    min -> MIN            max -> MAX              ratio -> DIVIDE
    growth -> the change against the previous period of equal length, over the generated Date table
    yoy -> SAMEPERIODLASTYEAR     mom -> DATEADD by a month     previous_period -> DATEADD by the days selected
    ytd -> TOTALYTD              percent_of_total -> DIVIDE by CALCULATE with ALLSELECTED or ALL
    (those four are for one number; by date group the same measure takes another branch, chosen by
    ISINSCOPE, that stays inside the dates the report's slicers select: docs/studio-powerbi-comparisons.md)
    running_total -> CALCULATE over the Date table up to the group's last date      rank -> RANKX

DISTINCTCOUNTNOBLANK and not DISTINCTCOUNT, because Studio's distinct count does not count missing
values and DISTINCTCOUNT counts a missing value as one.
"""

from decimal import Decimal

from backend.studio import pages
from backend.studio.powerbi import pbir_charts
from backend.studio.semantics import grain_of, sort_name
from backend.studio.spec import (
    ADDITIVE,
    COMPARES,
    TIME_OPS,
    VALUE_OPS,
    Format,
    Measure,
    Spec,
    Tile,
    used_lookup_fields,
    used_tables,
)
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
    taken |= set(used_lookup_fields(spec))  # the calculated columns of the linked tables
    return {m.id: (f"{m.id} (measure)" if m.id in taken else m.id) for m in spec.measures}


def needs_date_table(spec: Spec) -> bool:
    used = {m.id: m for m in used_measures(spec)}
    if any(m.op in TIME_OPS or m.op == "running_total" for m in used.values()):
        return True
    if any(f.kind == "date" for f in pages.all_filters(spec)):
        return True
    if any(t.kind == "waterfall" for t in spec.tiles):  # its periods are cut on the day column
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
            reasons += _calculation_reasons(spec, tile, title, parts[measure_id])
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
    for table in used_tables(spec):
        if table.alias.casefold() in (TABLE.casefold(), DATE_TABLE.casefold()):
            reasons.append(
                f"The linked table '{table.alias}' has the name of a table the export makes "
                f"('{DATE_TABLE}' or '{TABLE}'), and Power BI does not tell table names apart by capitals. "
                "Rename the dataset it comes from."
            )
    for f in pages.all_filters(spec):
        if f.kind == "date" and f.field != spec.main_date:
            reasons.append(
                f"The date filter on '{f.field}' is not on the main date; the export has one Date table."
            )
    reasons += pbir_charts.blocked(spec)
    for measure in used_measures(spec):
        if measure.op in TIME_OPS and not spec.main_date:
            reasons.append(
                f"'{measure.id}' is a change over time, and the dashboard has no main date."
            )
        if len(_axes(spec, measure)) > 1:
            reasons.append(
                f"'{measure.id}' is shown over more than one dimension; the export writes one "
                "measure for it, which can only refer to one."
            )
    if reasons:
        raise Unmapped(list(dict.fromkeys(reasons)))


def _axes(spec: Spec, measure: Measure) -> list[str]:
    """The dimensions of the tiles that show this measure (a rank or a share needs to name its own)."""
    if measure.op not in ("rank", "percent_of_total"):
        return []
    return sorted({t.dimension for t in spec.tiles if measure.id in t.measure_ids and t.dimension})


def _calculation_reasons(spec: Spec, tile: Tile, title: str, measure: Measure) -> list[str]:
    """Why a share, running total or rank cannot be written as DAX that Power BI would answer as Studio does."""
    if measure.op not in ("running_total", "percent_of_total", "rank") or not tile.dimension:
        return []
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    found = []
    if measure.op == "running_total" and not dimension.grain:
        found.append(
            f"'{title}' keeps a running total in order of value; the export keeps running totals by date only."
        )
    if dimension.top:
        found.append(
            f"'{title}' keeps only the first {dimension.top} groups; Power BI's top-N filter would also cut "
            f"the total that '{measure.id}' is worked out against, so the numbers would differ."
        )
    if measure.op == "percent_of_total" and measure.total == "ignore_dimension" and dimension.grain:
        found.append(
            f"'{title}' is a share that ignores a date dimension's filters; the export can do that for categories only."
        )
    return found


def _escape(text: str) -> str:
    return "".join("\\" + ch for ch in text)  # every character literal: letters can be format codes


def format_string(
    measure: Measure, integral: frozenset = frozenset(), base: Measure | None = None
) -> str:
    """A DAX/Excel format string for the measure's Studio format (the rules of formats.format_value).

    `integral` names the columns whose values are all whole numbers: Studio shows a plain total, lowest or
    highest of such a column with no decimals, which a format string can only do if it is told so.
    """
    fmt = measure.format
    if fmt == Format():
        if measure.op in ("growth", "yoy", "mom", "percent_of_total"):
            fmt = Format(kind="percent")
        elif measure.op == "rank":
            fmt = Format(kind="integer")
        elif measure.op in VALUE_OPS and base is not None:
            return format_string(base, integral)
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
    base = f"[{names[parts[measure.of].id]}]"
    date = column(DATE_TABLE, "Date")
    if measure.op != "growth":
        return _calculation(spec, measure, base, date)
    return (
        f"VAR _days = DATEDIFF(MIN({date}), MAX({date}), DAY) + 1 "
        f"VAR _now = {base} "
        f"VAR _before = CALCULATE({base}, DATEADD({date}, -_days, DAY)) "
        "RETURN IF(ISBLANK(_now) || ISBLANK(_before) || _before = 0, BLANK(), "
        "DIVIDE(_now - _before, ABS(_before)))"
    )


def _axis(spec: Spec, measure: Measure) -> str:
    """The column a rank or a share that ignores its dimension is over: the one dimension its tiles use."""
    ids = _axes(spec, measure)
    dimension = next(d for d in spec.dimensions if d.id == ids[0])
    if dimension.grain:
        return column(DATE_TABLE, dimension.grain.capitalize())
    return column(TABLE, dimension.field)


def _in_group() -> str:
    """True when the measure is being worked out for a group of the Date table's year, quarter or month."""
    return " || ".join(
        f"ISINSCOPE({column(DATE_TABLE, level)})" for level in ("Year", "Quarter", "Month")
    )


def _grouped_calculation(measure: Measure, base: str, date: str, now: str) -> str:
    """A comparison or a year to date for one date group (a bar, line or table by year, quarter or month).

    Studio compares groups of the rows that pass the filters, and never looks outside a date filter, so
    each earlier value is worked out on the dates of the earlier period and then kept to the dates the
    report's slicers select (KEEPFILTERS of the selected dates). The group's own dates are taken without
    the slicer (ALLEXCEPT keeps the group's year, quarter and month), so a slicer that cuts the group
    does not cut the period it is shifted to. An earlier period counts only when every one of its
    months has rows that pass the filters (12 for a year, 3 for a quarter, 1 for a month).

    The selected dates are held in a variable first: ALLSELECTED written inside CALCULATE is worked out
    after the time function has removed the slicer's filter and so selects every date (seen in Power BI
    Desktop 2.161.851.0, `python -m tests.studio.powerbi.compare --only 15`).
    """
    month = column(DATE_TABLE, "Month")
    selected = "KEEPFILTERS(_selected)"
    held = f"VAR _selected = ALLSELECTED({date}) "
    exists = (
        f"ISEMPTY('{TABLE}') || ISBLANK(MAX({date}))"  # no rows in the group, or the Unknown group
    )
    if measure.op == "ytd":
        return (
            f"IF({exists}, BLANK(), {held}"
            f"RETURN CALCULATE({base}, DATESYTD({date}), {selected}))"
        )
    keep = ", ".join(f"{column(DATE_TABLE, level)}" for level in ("Year", "Quarter", "Month"))
    months = (  # how many months the group stands for (previous_period shifts by that many)
        f"VAR _n = IF(ISINSCOPE({month}), 1, IF(ISINSCOPE({column(DATE_TABLE, 'Quarter')}), 3, 12)) "
        if measure.op == "previous_period"
        else ""
    )
    shift = {
        "yoy": "SAMEPERIODLASTYEAR(_group)",
        "mom": "DATEADD(_group, -1, MONTH)",
        "previous_period": "PARALLELPERIOD(_group, -_n, MONTH)",
    }[measure.op]
    result = (
        "_before"
        if measure.op == "previous_period"
        else "IF(ISBLANK(_now) || ISBLANK(_before) || _before = 0, BLANK(), "
        "DIVIDE(_now - _before, ABS(_before)))"
    )
    body = (
        f"{held}"
        f"VAR _group = CALCULATETABLE(VALUES({date}), ALLEXCEPT('{DATE_TABLE}', {keep})) "
        f"{months}"
        f"VAR _now = {now} "
        f"VAR _before = CALCULATE({base}, {shift}, {selected}) "
        f"VAR _expected = CALCULATE(COUNTROWS(VALUES({month})), {shift}) "
        f"VAR _have = CALCULATE(COUNTROWS(FILTER(VALUES({month}), "
        f"CALCULATE(COUNTROWS('{TABLE}')) > 0)), {shift}, {selected}) "
        f"RETURN IF(_have < _expected, BLANK(), {result})"
    )
    if measure.op == "mom":  # month on month compares months only; at another grain Studio says n/a
        body = f"IF(NOT ISINSCOPE({month}), BLANK(), {body})"
    return f"IF({exists}, BLANK(), {body})"


def _calculation(spec: Spec, measure: Measure, base: str, date: str) -> str:
    """DAX for a year-on-year, month-on-month, previous period, year to date, share, running total or
    rank. One number (a card): the comparisons look back over the dates the slicer selects, and outside
    them. By date group: see _grouped_calculation."""
    # Studio's sum or count over rows with no value is 0, so a period with no value is a fall of 100% there
    additive = next(m for m in spec.measures if m.id == measure.of).op in ADDITIVE
    now = f"COALESCE({base}, 0)" if additive else base
    if measure.op in COMPARES:
        month = column(DATE_TABLE, "Month")
        shift = {
            "yoy": f"SAMEPERIODLASTYEAR({date})",
            "mom": f"DATEADD({date}, -1, MONTH)",
            "previous_period": f"DATEADD({date}, -_days, DAY)",
        }[measure.op]
        result = (
            "_before"
            if measure.op == "previous_period"
            else "IF(ISBLANK(_now) || ISBLANK(_before) || _before = 0, BLANK(), "
            "DIVIDE(_now - _before, ABS(_before)))"
        )
        # The earlier period's first and last day, by calendar arithmetic as Studio's previous_range: the
        # Date table starts on 1 January of the data's first year, so counting its months would miss the
        # months before that and give a number where Studio says n/a.
        start, end = {
            "yoy": (f"EDATE(MIN({date}), -12)", f"EDATE(MAX({date}), -12)"),
            "mom": (f"EDATE(MIN({date}), -1)", f"EDATE(MAX({date}), -1)"),
            "previous_period": (f"MIN({date}) - _days", f"MIN({date}) - 1"),
        }[measure.op]
        one_number = (
            f"VAR _days = DATEDIFF(MIN({date}), MAX({date}), DAY) + 1 "
            f"VAR _now = {now} "
            f"VAR _before = CALCULATE({base}, {shift}) "
            f"VAR _from = {start} VAR _to = {end} "
            "VAR _expected = (YEAR(_to) - YEAR(_from)) * 12 + MONTH(_to) - MONTH(_from) + 1 "
            f"VAR _have = CALCULATE(COUNTROWS(FILTER(VALUES({month}), "
            f"CALCULATE(COUNTROWS('{TABLE}')) > 0)), {shift}) "
            f"RETURN IF(NOT ISFILTERED({date}) || _have < _expected, BLANK(), {result})"
        )
        return f"IF({_in_group()}, {_grouped_calculation(measure, base, date, now)}, {one_number})"
    if measure.op == "ytd":
        one_number = f"IF(NOT ISFILTERED({date}), BLANK(), TOTALYTD({base}, {date}))"
        return f"IF({_in_group()}, {_grouped_calculation(measure, base, date, now)}, {one_number})"
    if measure.op == "percent_of_total":
        scope = "ALLSELECTED()" if measure.total == "all_rows" else f"ALL({_axis(spec, measure)})"
        return (
            f"VAR _now = COALESCE({base}, 0) "
            f"VAR _all = COALESCE(CALCULATE({base}, {scope}), 0) "
            "RETURN IF(_all = 0, BLANK(), DIVIDE(_now, _all))"
        )
    if measure.op == "running_total":
        table = f"'{DATE_TABLE}'"
        return (  # a period with no rows is not a group in Studio, so it has no running total here;
            # rows with no date sit on the blank row, which DAX would count as earlier than every date
            f"VAR _last = MAX({date}) "
            f"RETURN IF(ISBLANK(_last) || ISEMPTY('{TABLE}'), BLANK(), "
            f"CALCULATE({base}, FILTER(ALLSELECTED({table}), NOT ISBLANK({date}) && {date} <= _last)))"
        )
    ties = "Skip" if measure.ties == "skip" else "Dense"  # rank
    return (
        f"IF(ISBLANK({base}), BLANK(), "
        f"RANKX(ALLSELECTED({_axis(spec, measure)}), {base}, , DESC, {ties}))"
    )


def tile_kinds() -> dict[str, str]:
    """Studio tile kind -> Power BI visual type. A kind that is not here (heatmap) blocks the export."""
    return {
        "kpi": "card",
        "bar": "clusteredBarChart",
        "line": "lineChart",
        "table": "tableEx",
        # Studio draws its stacks as columns, so these are the column versions
        "stacked_bar": "columnChart",  # Power BI's stacked column chart (checked in Desktop)
        "stacked_bar_100": "hundredPercentStackedColumnChart",
        "area": "areaChart",
        "stacked_area": "stackedAreaChart",
        "combo": "lineClusteredColumnComboChart",
        "pie": "pieChart",
        "donut": "donutChart",
        "matrix": "pivotTable",
        "scatter": "scatterChart",
        "waterfall": "waterfallChart",
        "funnel": "funnel",
        "treemap": "treemap",
        "gauge": "gauge",
        "histogram": "clusteredColumnChart",  # a count by the bin columns (bin_columns)
    }


def _day_between(spec: Spec, period) -> str:
    """The filter arguments of a CALCULATE that keep the days of one period, both ends counting."""
    start, end = (
        f"DATE({int(p[:4])}, {int(p[5:7])}, {int(p[8:10])})" for p in (period.start, period.end)
    )
    day = column(TABLE, day_column(spec))
    return f"{day} >= {start}, {day} <= {end}"


def tile_measures(spec: Spec) -> list[tuple[str, str, str, str]]:
    """The measures the advanced charts need beyond the dashboard's own: (name, DAX, format string, tile id).
    A waterfall's change between its two periods; a gauge's fixed target; a histogram's count."""
    names = measure_names(spec)
    parts = {m.id: m for m in spec.measures}
    out = []
    for tile in spec.tiles:
        if tile.kind == "waterfall":
            base = f"[{names[tile.measure]}]"
            first, second = (f"CALCULATE({base}, {_day_between(spec, p)})" for p in tile.periods)
            text = f"VAR _a = {first} VAR _b = {second} RETURN COALESCE(_b, 0) - COALESCE(_a, 0)"
            out.append(
                (
                    pbir_charts.change_measure(tile),
                    text,
                    format_string(parts[tile.measure]),
                    tile.id,
                )
            )
        if tile.kind == "histogram":  # COUNT, not COUNTROWS: rows with no value are in no bin
            out.append(
                (
                    pbir_charts.count_measure(tile),
                    f"COUNT({column(TABLE, tile.field)})",
                    "#,0",
                    tile.id,
                )
            )
        if tile.kind == "gauge" and tile.target is not None:
            out.append(
                (
                    pbir_charts.target_measure(tile),
                    f"{tile.target:.15g}",
                    format_string(parts[tile.measure]),
                    tile.id,
                )
            )
    return out


def _number(value: float) -> str:
    """A DAX number literal that reads back as exactly `value` (never scientific notation)."""
    return format(Decimal(repr(float(value))), "f")


def bin_columns(
    field: str, bins: list[tuple[float, float, str]]
) -> list[tuple[str, str, str, str | None]]:
    """The two calculated columns of the data table that bin `field` into `bins` ((lower edge, upper edge,
    Studio's label), in order): (name, DAX, data type, sort-by column name or None). A bin holds its lower
    edge and leaves out its upper one, so the value is tested against the lower edges, highest first.
    """
    value = column(TABLE, field)

    def choose(pick) -> str:
        cases = ", ".join(
            f"_v >= {_number(low)}, {pick(low, label)}" for low, _, label in reversed(bins)
        )
        return f"VAR _v = {value} RETURN IF(ISBLANK(_v), BLANK(), SWITCH(TRUE(), {cases}))"

    def quote(text: str) -> str:
        return '"' + text.replace('"', '""') + '"'

    return [
        (
            pbir_charts.bin_label_column(field),
            choose(lambda low, label: quote(label)),
            "string",
            pbir_charts.bin_start_column(field),
        ),
        (
            pbir_charts.bin_start_column(field),
            choose(lambda low, label: _number(low)),
            "double",
            None,
        ),
    ]


def tile_is_chart(tile: Tile) -> bool:
    return tile.kind in ("bar", "line")
