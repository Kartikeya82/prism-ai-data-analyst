"""From a tile and its conditions to one read-only query on the table `data` (what DuckDB runs), and
from the query's rows back to the numbers a tile shows.

Names and values are quoted here and nowhere else. Missing values are shown as "Unknown". A number
that cannot be worked out is None with a reason, never infinity and never a guess.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from backend.studio import calculations
from backend.studio.calculations import previous_label as _before
from backend.studio.formats import format_value
from backend.studio.spec import (
    ADDITIVE,
    COMPARES,
    DERIVED,
    TIME_OPS,
    VALUE_OPS,
    Dimension,
    Format,
    Grain,
    Measure,
    Spec,
    Tile,
    relationship_of,
    used_tables,
)
from backend.studio.state import UNKNOWN, Condition, DashboardState

MAX_TABLE_ROWS = 500


class NotAvailable(Exception):
    """A tile whose number cannot be worked out for this state; the reason is for the person."""


# --- pieces of SQL ------------------------------------------------------------------------------


def _name(column: str) -> str:
    return '"' + column.replace('"', '""') + '"'


def _text(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _day(value: str) -> str:
    return (
        f"DATE '{date.fromisoformat(value).isoformat()}'"  # parsed, so only a real date is written
    )


def _local(spec: Spec, column: str) -> str:
    """A date column as it reads in the spec's time zone. The data holds UTC."""
    if spec.timezone == "UTC":
        return _name(column)
    return f"timezone({_text(spec.timezone)}, timezone('UTC', {_name(column)}))"


def _group(spec: Spec, field: str, grain: Grain) -> str:
    """The name of the year, quarter or month a date falls in: 2026, 2026-Q1, 2026-02.

    Written with year(), quarter() and month() only, which DuckDB and Spark both read the same way.
    """
    local = _local(spec, field)
    if grain == "year":
        return f"CAST(year({local}) AS STRING)"
    if grain == "quarter":
        return f"(CAST(year({local}) AS STRING) || '-Q' || CAST(quarter({local}) AS STRING))"
    month = f"month({local})"
    return (
        f"(CAST(year({local}) AS STRING) || '-' || "
        f"CASE WHEN {month} < 10 THEN '0' ELSE '' END || CAST({month} AS STRING))"
    )


def _where(spec: Spec, conditions: list[Condition]) -> str:
    parts = []
    for c in conditions:
        if c.start or c.end:  # days, so that a time of day cannot push a row out of its date
            day = f"CAST({_local(spec, c.field)} AS DATE)"
            if c.start:
                parts.append(f"{day} >= {_day(c.start)}")
            if c.end:
                parts.append(f"{day} <= {_day(c.end)}")
            continue
        column = _name(c.field)
        shown = _group(spec, c.field, c.grain) if c.grain else f"CAST({column} AS STRING)"
        listed = ", ".join(_text(v) for v in c.values if v != UNKNOWN)
        options = []
        if UNKNOWN in c.values:
            options.append(f"{column} IS NULL")
        if listed:
            options.append(f"{shown} IN ({listed})")
        parts.append("(" + " OR ".join(options) + ")")
    return " WHERE " + " AND ".join(parts) if parts else ""


def source(spec: Spec) -> str:
    """What a query reads: the table `data`, with each linked table the dashboard uses joined on. The join
    is a LEFT JOIN from the main table on the accepted key, so no main row is lost (a row with no match
    has a missing value, shown as Unknown) and, because a link is accepted only when the lookup holds each
    key once, none is repeated. A linked table's columns are named `alias.column`."""
    text = "data"
    for table in used_tables(spec):
        link = relationship_of(spec, table)
        text += (
            f" LEFT JOIN {_name(table.alias)} ON {_name(link.main_column)} = "  # quoted: `order` is a name too
            f"{_name(table.alias + '.' + link.column)}"
        )
    return text


def _measures(spec: Spec) -> dict[str, Measure]:
    return {m.id: m for m in spec.measures}


def _raw(measure: Measure, where: str | None = None) -> str:
    """The aggregate with no default for an empty set (so that "no rows" stays distinguishable)."""
    field = _name(measure.field) if measure.field else "*"
    if (
        where
    ):  # CASE inside the aggregate: the same result as FILTER, and Spark runs it the same way
        field = f"CASE WHEN {where} THEN {_name(measure.field) if measure.field else '1'} END"
    return {
        "sum": f"SUM({field})",
        "average": f"AVG({field})",
        "count": f"COUNT({field})",
        "distinct_count": f"COUNT(DISTINCT {field})",
        "min": f"MIN({field})",
        "max": f"MAX({field})",
    }[measure.op]


def _aggregate(spec: Spec, measure: Measure, where: str | None = None) -> str:
    """What one group (or the whole table) shows for the measure."""
    if measure.op in DERIVED:  # worked out afterwards, from the base measure's values
        return _aggregate(spec, _measures(spec)[measure.of], where)
    if measure.op == "ratio":
        parts = _measures(spec)
        top = _raw(parts[measure.numerator], where)
        bottom = _raw(parts[measure.denominator], where)
        return (
            f"CASE WHEN ({bottom}) IS NULL OR ({bottom}) = 0 THEN NULL "
            f"ELSE CAST(({top}) AS DOUBLE) / ({bottom}) END"
        )
    raw = _raw(measure, where)
    return f"COALESCE({raw}, 0)" if measure.op in ADDITIVE else raw


def _lowest(measure: Measure) -> str:
    """The smallest value a row adds: below zero means a filter can raise a sum."""
    if measure.op == "sum":
        return f"COALESCE(MIN({_name(measure.field)}), 0)"
    return "0"


def rows_sql(spec: Spec, joined: bool) -> str:
    """How many rows the main table has, with or without its linked tables joined on: the two must agree."""
    return f"SELECT COUNT(*) AS n FROM {source(spec) if joined else 'data'}"


def total_sql(spec: Spec, measure_id: str, conditions: list[Condition]) -> str:
    """One row: the measure over every row that passes, the lowest row value, and how many rows passed."""
    measure = _measures(spec)[measure_id]
    return (
        f"SELECT {_aggregate(spec, measure)} AS value, {_lowest(measure)} AS lowest, "
        f"COUNT(*) AS matched FROM {source(spec)}{_where(spec, conditions)}"
    )


# --- tiles --------------------------------------------------------------------------------------


def grain_of(dimension: Dimension, state: DashboardState) -> Grain | None:
    return (state.grain or dimension.grain) if dimension.grain else None


def has_value(measure: Measure) -> bool:
    """Whether a tile showing this measure can be sorted by its value. A comparison with an earlier period
    must follow the dates."""
    return measure.op not in TIME_OPS


def sort_name(dimension: Dimension, grain: Grain | None, has_value: bool) -> str:
    sort = dimension.sort or ("label_asc" if grain else "value_desc")
    if sort.startswith("value") and not has_value:
        sort = "label_asc"
    return sort


def _order(dimension: Dimension, grain: Grain | None, has_value: bool) -> str:
    sort = sort_name(dimension, grain, has_value)
    return {
        "value_desc": "v0 DESC NULLS LAST, label NULLS LAST",
        "value_asc": "v0 ASC NULLS LAST, label NULLS LAST",
        "label_asc": "label ASC NULLS LAST",
        "label_desc": "label DESC NULLS LAST",
    }[sort]


def _main_range(conditions: list[Condition], main_date: str, why: str) -> tuple[date, date]:
    """The days of the date range on the main date; NotAvailable, saying what is needed, if there is none."""
    ranges = [c for c in conditions if c.field == main_date and c.start and c.end]
    if not ranges:
        raise NotAvailable(f"{why}: pick a date range on '{main_date}' with a start and an end.")
    start, end = date.fromisoformat(ranges[0].start), date.fromisoformat(ranges[0].end)
    if end < start:
        raise NotAvailable("The date range ends before it starts.")
    return start, end


def _previous_period(conditions: list[Condition], main_date: str) -> tuple[date, date, date, date]:
    start, end = _main_range(conditions, main_date, "Growth compares two periods of equal length")
    length = (end - start).days + 1
    return start, end, start - timedelta(days=length), start - timedelta(days=1)


def _without_main_range(spec: Spec, conditions: list[Condition]) -> list[Condition]:
    return [c for c in conditions if c.field != spec.main_date or not (c.start or c.end)]


def _kpi_calculation_sql(spec: Spec, measure: Measure, conditions: list[Condition]) -> str:
    """One row for a one-number comparison or year to date. The date range on the main date is not a
    filter here: it names the two periods, each worked out with CASE inside the aggregate."""
    base = _measures(spec)[measure.of]
    day = f"CAST({_local(spec, spec.main_date)} AS DATE)"

    def between(a: date, b: date) -> str:
        return f"{day} >= {_day(a.isoformat())} AND {day} <= {_day(b.isoformat())}"

    if measure.op == "ytd":
        _, end = _main_range(
            conditions, spec.main_date, "Year to date counts up to the end of a period"
        )
        window = between(date(end.year, 1, 1), end)
        return (
            f"SELECT {_aggregate(spec, base, window)} AS value, "
            f"COUNT(CASE WHEN {window} THEN 1 END) AS matched "
            f"FROM {source(spec)}{_where(spec, _without_main_range(spec, conditions))}"
        )
    start, end = _main_range(
        conditions, spec.main_date, "A comparison needs two periods to compare"
    )
    before = between(*calculations.previous_range(measure.op, start, end))
    local = _local(spec, spec.main_date)
    months = f"COUNT(DISTINCT CASE WHEN {before} THEN year({local}) * 100 + month({local}) END)"
    return (
        f"SELECT {_aggregate(spec, base, between(start, end))} AS current, "
        f"{_aggregate(spec, base, before)} AS previous, {months} AS months "
        f"FROM {source(spec)}{_where(spec, _without_main_range(spec, conditions))}"
    )


def tile_sql(
    spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState | None = None
) -> str:
    state = state or DashboardState()
    from backend.studio import charts  # the charts read this module, so they are loaded late

    if charts.own_query(
        tile
    ):  # a chart with a query of its own (the other new charts group like a bar)
        return charts.sql(spec, tile, conditions, state)
    parts = _measures(spec)
    chosen = [parts[i] for i in tile.measure_ids]
    if tile.kind == "kpi":
        measure = chosen[0]
        if measure.op in COMPARES or measure.op == "ytd":
            return _kpi_calculation_sql(spec, measure, conditions)
        if measure.op != "growth":
            return total_sql(spec, measure.id, conditions)
        start, end, before_start, before_end = _previous_period(conditions, spec.main_date)
        day = f"CAST({_local(spec, spec.main_date)} AS DATE)"
        now = f"{day} >= {_day(start.isoformat())} AND {day} <= {_day(end.isoformat())}"
        then = (
            f"{day} >= {_day(before_start.isoformat())} AND {day} <= {_day(before_end.isoformat())}"
        )
        others = [c for c in conditions if c.field != spec.main_date or not (c.start or c.end)]
        return (
            f"SELECT {_aggregate(spec, parts[measure.of], now)} AS current, "
            f"{_aggregate(spec, parts[measure.of], then)} AS previous "
            f"FROM {source(spec)}{_where(spec, others)}"
        )
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    grain = grain_of(dimension, state)
    return grouped_sql(
        spec,
        dimension,
        grain,
        chosen,
        conditions,
        _order(dimension, grain, has_value(chosen[0])),
        dimension.top,
    )


def grouped_sql(
    spec: Spec,
    dimension: Dimension,
    grain: Grain | None,
    measures: list[Measure],
    conditions: list[Condition],
    order: str,
    top: int | None = None,
) -> str:
    """One row per group of the dimension, one column v0, v1... per measure."""
    shown = (
        _group(spec, dimension.field, grain)
        if grain
        else f"CAST({_name(dimension.field)} AS STRING)"
    )
    columns = ", ".join(f"{_aggregate(spec, m)} AS v{n}" for n, m in enumerate(measures))
    limit = f" LIMIT {top}" if top else ""
    return (
        f"SELECT COALESCE({shown}, {_text(UNKNOWN)}) AS label, {columns} "
        f"FROM {source(spec)}{_where(spec, conditions)} GROUP BY 1 ORDER BY {order}{limit}"
    )


def coverage_sql(
    spec: Spec, dimension: Dimension, grain: Grain, conditions: list[Condition]
) -> str:
    """For each date group, in how many different months a row falls: what tells a complete previous
    period from one with months missing."""
    local = _local(spec, dimension.field)
    return (
        f"SELECT {_group(spec, dimension.field, grain)} AS label, "
        f"COUNT(DISTINCT year({local}) * 100 + month({local})) AS months "
        f"FROM {source(spec)}{_where(spec, conditions)} GROUP BY 1"
    )


def extra_sql(
    spec: Spec, tile: Tile, conditions: list[Condition], state: DashboardState
) -> dict[str, str]:
    """The queries beyond the tile's own that its numbers need, by name: the months each group has data
    in (for comparisons) and the total a share is a share of."""
    found = {}
    parts = _measures(spec)
    dimension = next((d for d in spec.dimensions if d.id == tile.dimension), None)
    for measure_id in tile.measure_ids:
        measure = parts[measure_id]
        if measure.op in COMPARES and dimension is not None:
            grain = grain_of(dimension, state)
            if grain:
                found["coverage"] = coverage_sql(spec, dimension, grain, conditions)
        if measure.op == "percent_of_total":
            kept = [
                c for c in conditions if measure.total == "all_rows" or c.field != dimension.field
            ]
            found[f"total:{measure.id}"] = total_sql(spec, measure.of, kept)
    return found


def kpis_sql(spec: Spec, measure_ids: list[str], conditions: list[Condition]) -> str:
    """One row for several total tiles: value and lowest row value per measure, then the row count."""
    parts = _measures(spec)
    columns = ", ".join(
        f"{_aggregate(spec, parts[i])} AS value{n}, {_lowest(parts[i])} AS lowest{n}"
        for n, i in enumerate(measure_ids)
    )
    return f"SELECT {columns}, COUNT(*) AS matched FROM {source(spec)}{_where(spec, conditions)}"


# --- from rows to what a tile shows -------------------------------------------------------------


def _change(now: float | None, before: float | None, what: str) -> tuple[float | None, str | None]:
    if now is None:
        return None, "There is no value for this period."
    if before is None:
        return None, f"There is no data for the previous {what}."
    if before == 0:
        return None, f"The previous {what} was zero, so a change cannot be shown as a percentage."
    return (now - before) / abs(before), None


def _format(spec: Spec, measure: Measure) -> Format:
    """A change or a share is a fraction, so unless the spec says otherwise it is shown as a percent; a
    rank is a whole number; a previous value, year to date or running total looks like its base measure.
    """
    if measure.format != Format():
        return measure.format
    if measure.op in ("growth", "yoy", "mom", "percent_of_total"):
        return Format(kind="percent")
    if measure.op == "rank":
        return Format(kind="integer")
    if measure.op in VALUE_OPS:
        return _format(spec, _measures(spec)[measure.of])
    return measure.format


def _why_missing(measure: Measure) -> str:
    if measure.op == "ratio":
        return "The denominator is zero or missing."
    return "There are no values to work out this measure."


def _growth_by_group(
    rows: list, column: int, grain: Grain
) -> list[tuple[float | None, str | None]]:
    values = {row[0]: row[column] for row in rows}
    out = []
    for row in rows:
        before = _before(row[0], grain) if row[0] != UNKNOWN else None
        if before is None:
            out.append((None, "Rows with no date cannot be compared with a previous period."))
        else:
            out.append(_change(row[column], values.get(before), grain))
    return out


def _kpi_value(spec: Spec, measure: Measure, row: list, conditions: list[Condition]):
    """(value, reason) of a number tile, from the row its query returned."""
    if measure.op == "growth":
        return _change(row[0], row[1], "period")
    if measure.op == "ytd":
        if row[1] == 0:
            return None, "There are no rows from the start of the year to the end of the range."
        return row[0], None
    if measure.op in COMPARES:
        start, end = _main_range(conditions, spec.main_date, "")
        before = calculations.previous_range(measure.op, start, end)
        return calculations.compare_one(measure.op, row[0], row[1], row[2], *before)
    return row[0], (_why_missing(measure) if row[0] is None else None)


def _column(
    measure: Measure,
    n: int,
    rows: list,
    grain: Grain | None,
    output: dict,
    cut: bool,
) -> list[tuple[float | None, str | None]]:
    """(value, reason) for each row, for the n-th measure column of a grouped tile."""
    labels, values = [r[0] for r in rows], [r[n + 1] for r in rows]
    extra = output.get("extra", {})
    if measure.op == "growth":
        return _growth_by_group(rows, n + 1, grain)
    if measure.op in COMPARES:
        coverage = {label: months for label, months in extra.get("coverage", [])}
        return calculations.compare(measure.op, rows, n + 1, grain, coverage)
    if measure.op == "percent_of_total":
        return calculations.share(values, extra[f"total:{measure.id}"][0][0])
    if measure.op in ("ytd", "running_total", "rank"):
        if cut:
            why = "The result was cut at the row limit, so this cannot be worked out."
            return [(None, why)] * len(rows)
        if measure.op == "rank":
            return calculations.rank(values, measure.ties)
        if measure.op == "ytd":
            return calculations.year_to_date(labels, values)
        return calculations.running_in_order(labels, values, grain is not None)
    return [(v, _why_missing(measure) if v is None else None) for v in values]


def shape(
    spec: Spec,
    tile: Tile,
    output: dict,
    state: DashboardState | None = None,
    conditions: list[Condition] | None = None,
) -> dict:
    """The fields a finished tile carries, from the query's rows."""
    state = state or DashboardState()
    parts = _measures(spec)
    chosen = [parts[i] for i in tile.measure_ids]
    if tile.kind == "kpi":
        measure = chosen[0]
        row = output["rows"][0]
        value, reason = _kpi_value(spec, measure, row, conditions or [])
        return {
            "value": value,
            "display": format_value(value, _format(spec, measure)),
            **({"note": reason} if reason else {}),
            **({"is_empty": True} if measure.op not in DERIVED and row[2] == 0 else {}),
        }
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    grain = grain_of(dimension, state)
    rows = output["rows"]
    cut = output["row_count"] > len(rows)
    columns, reasons = [], []
    for n, measure in enumerate(chosen):
        pairs = _column(measure, n, rows, grain, output, cut)
        columns.append([p[0] for p in pairs])
        reasons.append([p[1] for p in pairs])
    labels = [r[0] for r in rows]
    shown = [[format_value(v, _format(spec, m)) for v in col] for m, col in zip(chosen, columns)]
    shorter = tile.kind == "table" and output["row_count"] > MAX_TABLE_ROWS
    # engine_cut: the engine cut the result at its row limit (the runner drops it with cut_off)
    result = {"cut_off": cut or shorter or dimension.top is not None, "engine_cut": cut}
    if not rows:
        result["is_empty"] = True
    if tile.kind == "table":
        kept = rows[:MAX_TABLE_ROWS]
        result.update(
            columns=[{"id": "label", "title": dimension.field}]
            + [{"id": m.id, "title": m.id} for m in chosen],
            rows=[[labels[i], *[c[i] for c in columns]] for i in range(len(kept))],
            display=[[labels[i], *[s[i] for s in shown]] for i in range(len(kept))],
        )
        notes = sorted({why for col in reasons for why in col[: len(kept)] if why})
        if output["row_count"] > MAX_TABLE_ROWS:
            notes.append(
                f"Showing the first {MAX_TABLE_ROWS} of {output['row_count']:,} rows, "
                f"in the order of the dimension's sort rule."
            )
        if notes:
            result["notes"] = notes
        return result
    result.update(
        rows=[[label, value] for label, value in zip(labels, columns[0])],
        display=shown[0],
        reasons=reasons[0],
    )
    return result


# --- the filter bar's choices -------------------------------------------------------------------

OPTIONS_LIMIT = 500


def options_sql(spec: Spec, filter_) -> str:
    """The values a category filter can take (one more than the limit, to know it was cut), or the
    first and last day of a date filter."""
    if filter_.kind == "date":
        day = f"CAST({_local(spec, filter_.field)} AS DATE)"
        return f"SELECT CAST(MIN({day}) AS STRING) AS first, CAST(MAX({day}) AS STRING) AS last FROM data"
    column = _name(filter_.field)
    return (
        f"SELECT DISTINCT COALESCE(CAST({column} AS STRING), {_text(UNKNOWN)}) AS value "
        f"FROM {source(spec)} ORDER BY value NULLS LAST LIMIT {OPTIONS_LIMIT + 1}"
    )
