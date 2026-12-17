"""Calculations on top of a measure (Studio plan, Week 10): the change against the same period a year
earlier, against the previous month or period, a year to date, a share of a total, a running total and
a rank.

Everything here works on rows a query has already returned, so the same SQL runs on DuckDB and Spark and
the two cannot differ: the queries only ever ask for the base measure per group (and, where a
comparison needs it, which months of each group have data). Each function returns one
`(value, reason)` pair per row: a number that cannot be worked out is None with a sentence saying why,
never infinity and never a guess.

A time comparison needs a *complete* previous period: a group whose previous group is missing, or has
data for only some of its months, is "n/a" with that reason. A group has data for a month when at least
one row falls in it.
"""

import calendar
from datetime import date, timedelta

from backend.studio.spec import Grain
from backend.studio.state import UNKNOWN

MONTHS = {"year": 12, "quarter": 3, "month": 1}  # the months a complete group holds
NO_DATE = "Rows with no date cannot be placed in a period."
Pair = tuple[float | None, str | None]


# --- the groups before ------------------------------------------------------------------------------


def previous_label(label: str, grain: Grain) -> str | None:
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


def year_before_label(label: str, grain: Grain) -> str | None:
    """The same period a year earlier: 2026 -> 2025, 2026-Q1 -> 2025-Q1, 2026-03 -> 2025-03."""
    try:
        if grain == "year":
            return str(int(label) - 1)
        year, rest = label.split("-")
        return f"{int(year) - 1}-{rest}"
    except ValueError:
        return None


def _missing(op: str, grain: Grain) -> str:
    if op == "yoy":
        return "the previous year" if grain == "year" else f"the same {grain} last year"
    return f"the previous {'month' if op == 'mom' else grain}"


def _name(op: str, grain: Grain) -> str:
    return _missing(op, grain).removeprefix("the ")


def compare(op: str, rows: list, column: int, grain: Grain, coverage: dict[str, int]) -> list[Pair]:
    """Year-on-year, month-on-month and previous period for each group of `rows`.

    `rows` are [label, value...]; `coverage` is how many months of each group have data. The change is
    (now - before) / |before|; previous period gives the previous group's own value.
    """
    values = {row[0]: row[column] for row in rows}
    out: list[Pair] = []
    for row in rows:
        label, now = row[0], row[column]
        if label == UNKNOWN:
            out.append((None, NO_DATE))
        elif op == "mom" and grain != "month":
            out.append((None, "Month on month compares months: group the dates by month."))
        else:
            before = (year_before_label if op == "yoy" else previous_label)(label, grain)
            out.append(_one(op, grain, now, before, values, coverage))
    return out


def _one(op, grain, now, before, values, coverage) -> Pair:
    if before is None or before not in values:
        return None, f"There is no data for {_missing(op, grain)}."
    have = coverage.get(before, 0)
    if have < MONTHS[grain]:
        return None, (
            f"The {_name(op, grain)} ({before}) has data for {have} of its {MONTHS[grain]} months, "
            "so it cannot be compared."
        )
    return _result(op, now, values[before], "the " + _name(op, grain))


def _result(op: str, now: float | None, before: float | None, what: str) -> Pair:
    if op == "previous_period":
        return (None, f"There is no value for {what}.") if before is None else (before, None)
    if now is None:
        return None, "There is no value for this period."
    if before is None:
        return None, f"There is no value for {what}."
    if before == 0:
        return None, f"The value for {what} was zero, so a change cannot be shown as a percentage."
    return (now - before) / abs(before), None


# --- the same comparisons for one number ------------------------------------------------------------


def shift_year(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year + years)
    except ValueError:  # 29 February in a year with no 29 February
        return day.replace(year=day.year + years, day=28)


def shift_month(day: date, months: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def previous_range(op: str, start: date, end: date) -> tuple[date, date]:
    """The days a one-number comparison looks back to: a year earlier, a month earlier, or the
    stretch of equal length just before."""
    if op in ("yoy", "mom"):
        shift = (
            (lambda day: shift_year(day, -1)) if op == "yoy" else (lambda day: shift_month(day, -1))
        )
        before_start, before_end = shift(start), shift(end)
        if (
            end.day == calendar.monthrange(end.year, end.month)[1]
        ):  # to the end of a month: a whole month
            last = calendar.monthrange(before_end.year, before_end.month)[1]
            before_end = before_end.replace(day=last)  # all of January before all of February
        return before_start, before_end
    length = (end - start).days + 1
    return start - timedelta(days=length), start - timedelta(days=1)


def months_between(start: date, end: date) -> int:
    """How many calendar months the days from `start` to `end` touch."""
    return (end.year * 12 + end.month) - (start.year * 12 + start.month) + 1


def compare_one(
    op: str, now: float | None, before: float | None, months: int, start: date, end: date
) -> Pair:
    """The one-number comparison, given the previous range's value and how many of its months have rows."""
    expected = months_between(start, end)
    if months < expected:
        return None, (
            f"The previous period ({start.isoformat()} to {end.isoformat()}) has data for "
            f"{months} of its {expected} months, so it cannot be compared."
        )
    return _result(op, now, before, "the previous period")


# --- shares, running totals, ranks -----------------------------------------------------------------


def share(values: list[float | None], total: float | None) -> list[Pair]:
    if total is None or total == 0:
        why = "The total is zero, so a share cannot be worked out."
        return [(None, why if total == 0 else "There is no total to take a share of.")] * len(
            values
        )
    return [
        (None, "There is no value for this group.") if v is None else (v / total, None)
        for v in values
    ]


def running(values: list[float | None]) -> list[float | None]:
    """Each value added to everything before it, in the order given."""
    out, added = [], 0.0
    for v in values:
        if v is None:
            out.append(None)
        else:
            added += v
            out.append(added)
    return out


def running_in_order(labels: list[str], values: list[float | None], by_date: bool) -> list[Pair]:
    """A running total. By date it follows the dates (whatever order they are shown in) and rows with no
    date have no place in it; otherwise it follows the order the rows are in."""
    if not by_date:
        return [(v, None) for v in running(values)]
    order = sorted(
        (n for n, label in enumerate(labels) if label != UNKNOWN), key=lambda n: labels[n]
    )
    totals = running([values[n] for n in order])
    out: list[Pair] = [(None, NO_DATE)] * len(labels)
    for n, total in zip(order, totals):
        out[n] = (total, None)
    return out


def year_to_date(labels: list[str], values: list[float | None]) -> list[Pair]:
    """Each group added to the groups before it in the same year, restarting every year."""
    out: list[Pair] = [(None, NO_DATE)] * len(labels)
    years = sorted({label[:4] for label in labels if label != UNKNOWN})
    for year in years:
        order = sorted(
            (n for n, label in enumerate(labels) if label != UNKNOWN and label[:4] == year),
            key=lambda n: labels[n],
        )
        for n, total in zip(order, running([values[n] for n in order])):
            out[n] = (total, None)
    return out


def rank(values: list[float | None], ties: str) -> list[Pair]:
    """1 for the highest value. Tied values share a rank: with "skip" the next rank is skipped (1, 1, 3),
    with "dense" it is not (1, 1, 2). A group with no value has no rank."""
    known = sorted({round(v, 9) for v in values if v is not None}, reverse=True)
    out: list[Pair] = []
    for v in values:
        if v is None:
            out.append((None, "There is no value to rank."))
        elif ties == "dense":
            out.append((known.index(round(v, 9)) + 1, None))
        else:
            out.append(
                (1 + sum(1 for w in values if w is not None and round(w, 9) > round(v, 9)), None)
            )
    return out
