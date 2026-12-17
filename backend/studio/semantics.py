"""From a tile and its conditions to one read-only query on the table `data` (what DuckDB runs), and
from the query's rows back to the numbers a tile shows.

Names and values are quoted here and nowhere else. Missing values are shown as "Unknown". A number
that cannot be worked out is None with a reason, never infinity and never a guess.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from backend.studio.formats import format_value
from backend.studio.spec import ADDITIVE, Dimension, Format, Grain, Measure, Spec, Tile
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
    if measure.op == "growth":  # the change is worked out from the base measure's values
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


def total_sql(spec: Spec, measure_id: str, conditions: list[Condition]) -> str:
    """One row: the measure over every row that passes, the lowest row value, and how many rows passed."""
    measure = _measures(spec)[measure_id]
    return (
        f"SELECT {_aggregate(spec, measure)} AS value, {_lowest(measure)} AS lowest, "
        f"COUNT(*) AS matched FROM data{_where(spec, conditions)}"
    )


# --- tiles --------------------------------------------------------------------------------------


def grain_of(dimension: Dimension, state: DashboardState) -> Grain | None:
    return (state.grain or dimension.grain) if dimension.grain else None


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


def _previous_period(conditions: list[Condition], main_date: str) -> tuple[date, date, date, date]:
    ranges = [c for c in conditions if c.field == main_date and c.start and c.end]
    if not ranges:
        raise NotAvailable(
            "Growth compares two periods of equal length: pick a date range on "
            f"'{main_date}' with a start and an end."
        )
    start, end = date.fromisoformat(ranges[0].start), date.fromisoformat(ranges[0].end)
    if end < start:
        raise NotAvailable("The date range ends before it starts.")
    length = (end - start).days + 1
    return start, end, start - timedelta(days=length), start - timedelta(days=1)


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
            f"FROM data{_where(spec, others)}"
        )
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    grain = grain_of(dimension, state)
    return grouped_sql(
        spec,
        dimension,
        grain,
        chosen,
        conditions,
        _order(dimension, grain, chosen[0].op != "growth"),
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
        f"FROM data{_where(spec, conditions)} GROUP BY 1 ORDER BY {order}{limit}"
    )


def kpis_sql(spec: Spec, measure_ids: list[str], conditions: list[Condition]) -> str:
    """One row for several total tiles: value and lowest row value per measure, then the row count."""
    parts = _measures(spec)
    columns = ", ".join(
        f"{_aggregate(spec, parts[i])} AS value{n}, {_lowest(parts[i])} AS lowest{n}"
        for n, i in enumerate(measure_ids)
    )
    return f"SELECT {columns}, COUNT(*) AS matched FROM data{_where(spec, conditions)}"


# --- from rows to what a tile shows -------------------------------------------------------------


def _before(label: str, grain: Grain) -> str | None:
    """The group before `label`: 2026 -> 2025, 2026-Q1 -> 2025-Q4, 2026-01 -> 2025-12."""
    try:
        if grain == "year":
            return str(int(label) - 1)
        year, rest = label.split("-")
        if grain == "quarter":
            return f"{year}-Q{int(rest[1:]) - 1}" if rest != "Q1" else f"{int(year) - 1}-Q4"
        return f"{year}-{int(rest) - 1:02d}" if rest != "01" else f"{int(year) - 1}-12"
    except ValueError:
        return None


def _change(now: float | None, before: float | None, what: str) -> tuple[float | None, str | None]:
    if now is None:
        return None, "There is no value for this period."
    if before is None:
        return None, f"There is no data for the previous {what}."
    if before == 0:
        return None, f"The previous {what} was zero, so a change cannot be shown as a percentage."
    return (now - before) / abs(before), None


def _format(measure: Measure) -> Format:
    """A growth is a fraction, so unless the spec says otherwise it is shown as a percent."""
    if measure.op == "growth" and measure.format == Format():
        return Format(kind="percent")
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


def shape(spec: Spec, tile: Tile, output: dict, state: DashboardState | None = None) -> dict:
    """The fields a finished tile carries, from the query's rows."""
    state = state or DashboardState()
    parts = _measures(spec)
    chosen = [parts[i] for i in tile.measure_ids]
    if tile.kind == "kpi":
        measure = chosen[0]
        row = output["rows"][0]
        if measure.op == "growth":
            value, reason = _change(row[0], row[1], "period")
        else:
            value = row[0]
            reason = _why_missing(measure) if value is None else None
        return {
            "value": value,
            "display": format_value(value, _format(measure)),
            **({"note": reason} if reason else {}),
            **({"is_empty": True} if measure.op != "growth" and row[2] == 0 else {}),
        }
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    grain = grain_of(dimension, state)
    rows = output["rows"]
    cut = output["row_count"] > len(rows)
    columns, reasons = [], []
    for n, measure in enumerate(chosen):
        if measure.op == "growth":
            pairs = _growth_by_group(rows, n + 1, grain)
            columns.append([p[0] for p in pairs])
            reasons.append([p[1] for p in pairs])
        else:
            columns.append([r[n + 1] for r in rows])
            reasons.append([_why_missing(measure) if r[n + 1] is None else None for r in rows])
    labels = [r[0] for r in rows]
    shown = [[format_value(v, _format(m)) for v in col] for m, col in zip(chosen, columns)]
    shorter = tile.kind == "table" and output["row_count"] > MAX_TABLE_ROWS
    result = {"cut_off": cut or shorter or dimension.top is not None}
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
        f"FROM data ORDER BY value NULLS LAST LIMIT {OPTIONS_LIMIT + 1}"
    )
