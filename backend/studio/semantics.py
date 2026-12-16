"""From a tile and its conditions to one read-only query on the table `data` (what DuckDB runs).

Names and values are quoted here and nowhere else. Missing values are shown as "Unknown".
"""

from datetime import date

from backend.studio.spec import Measure, Spec, Tile
from backend.studio.state import UNKNOWN, Condition


def _name(column: str) -> str:
    return '"' + column.replace('"', '""') + '"'


def _text(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _day(value: str) -> str:
    return (
        f"DATE '{date.fromisoformat(value).isoformat()}'"  # parsed, so only a real date is written
    )


def _where(conditions: list[Condition]) -> str:
    parts = []
    for c in conditions:
        column = _name(c.field)
        if c.start or c.end:  # days, so that a time of day cannot push a row out of its date
            if c.start:
                parts.append(f"CAST({column} AS DATE) >= {_day(c.start)}")
            if c.end:
                parts.append(f"CAST({column} AS DATE) <= {_day(c.end)}")
            continue
        listed = ", ".join(_text(v) for v in c.values if v != UNKNOWN)
        options = []
        if UNKNOWN in c.values:
            options.append(f"{column} IS NULL")
        if listed:
            options.append(f"CAST({column} AS VARCHAR) IN ({listed})")
        parts.append("(" + " OR ".join(options) + ")")
    return " WHERE " + " AND ".join(parts) if parts else ""


def _aggregate(measure: Measure) -> str:
    if measure.op == "sum":
        return f"COALESCE(SUM({_name(measure.field)}), 0)"
    return f"COUNT({_name(measure.field)})" if measure.field else "COUNT(*)"


def _lowest(measure: Measure) -> str:
    """The smallest value a row adds: below zero means the measure is not non-negative."""
    return f"COALESCE(MIN({_name(measure.field)}), 0)" if measure.op == "sum" else "0"


def total_sql(spec: Spec, measure_id: str, conditions: list[Condition]) -> str:
    """One row: the measure over every row that passes, and the lowest row value."""
    measure = next(m for m in spec.measures if m.id == measure_id)
    return (
        f"SELECT {_aggregate(measure)} AS value, {_lowest(measure)} AS lowest "
        f"FROM data{_where(conditions)}"
    )


def tile_sql(spec: Spec, tile: Tile, conditions: list[Condition]) -> str:
    if tile.kind == "kpi":
        return total_sql(spec, tile.measure, conditions)
    measure = next(m for m in spec.measures if m.id == tile.measure)
    field = next(d.field for d in spec.dimensions if d.id == tile.dimension)
    return (
        f"SELECT COALESCE(CAST({_name(field)} AS VARCHAR), {_text(UNKNOWN)}) AS label, "
        f"{_aggregate(measure)} AS value FROM data{_where(conditions)} "
        "GROUP BY 1 ORDER BY value DESC, label"
    )
