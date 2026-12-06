"""Finding what is wrong with a table: duplicates, missing values and text that should be numbers
or dates. Rules only, no model. Works on the table as read from the file, before typing, since a
text column that is mostly numbers is not yet a numeric column."""

import numpy as np
import pandas as pd

from backend.data.schema import column_type

HIGH_NULL = 0.5  # more than this share missing: the column is flagged, never filled
CAST_PERCENT = 95  # at least this share of the values must parse for a cast to be proposed
EXAMPLES = 3


def strings(column: pd.Series) -> pd.Series:
    """The non-missing values as stripped text, without empty ones."""
    text = column.dropna().astype(str).str.strip()
    return text[text != ""]


def parse_numbers(column: pd.Series) -> pd.Series:
    """The column as numbers, in the same positions; what is not a number becomes missing."""
    text = column.map(lambda v: v if pd.isna(v) else str(v).strip())
    return pd.to_numeric(text, errors="coerce")


def parse_dates(column: pd.Series) -> pd.Series:
    """As parse_numbers, for dates. Times with an offset become UTC, as in the typed reading."""
    text = column.map(lambda v: v if pd.isna(v) else str(v).strip())
    parsed = pd.to_datetime(text, format="mixed", errors="coerce", utc=True)
    return parsed.dt.tz_localize(None)


def duplicate_mask(frame: pd.DataFrame) -> list[bool]:
    """True for each row identical to an earlier one in every column (missing equals missing)."""
    cells = frame.astype(object).where(frame.notna(), None)
    seen: set = set()
    mask = []
    for row in cells.itertuples(index=False, name=None):
        mask.append(row in seen)
        seen.add(row)
    return mask


def _python(value):
    return value.item() if hasattr(value, "item") else value


def _cast(column: pd.Series) -> tuple[str, int, list[str]] | None:
    """("numeric" or "datetime", values that do not parse, examples) for a text column that is
    almost entirely numbers or dates; None otherwise. Identifiers with leading zeros are left."""
    text = strings(column)
    if len(text) < 2 or text.str.match(r"[+-]?0\d").any():
        return None
    numbers = pd.to_numeric(text, errors="coerce").notna()
    # A date has a digit and something other than digits in it; "May" or "20240101" do not count.
    dates = (
        pd.to_datetime(text, format="mixed", errors="coerce", utc=True).notna()
        & text.str.contains(r"\d")
        & text.str.contains(r"\D")
    )
    for kind, good in (("numeric", numbers), ("datetime", dates)):
        bad = ~good
        if 0 < bad.sum() and bad.sum() * 100 <= (100 - CAST_PERCENT) * len(text):
            return kind, int(bad.sum()), text[bad].unique()[:EXAMPLES].tolist()
    return None


def _fill(column: pd.Series, kind: str) -> dict | None:
    """The value that would fill the gaps: the median for numbers, the most frequent otherwise
    (ties go to the first in alphabetical order)."""
    if kind == "numeric":
        values = parse_numbers(column).dropna()
        return (
            {"value": float(np.median(values.to_numpy(float))), "count": 0} if len(values) else None
        )
    present = column.dropna().tolist()
    if not present:
        return None
    counts: dict = {}
    for value in present:
        counts[value] = counts.get(value, 0) + 1
    value = min(counts, key=lambda v: (-counts[v], str(v)))
    return {"value": _python(value), "count": counts[value]}


def detect(frame: pd.DataFrame) -> dict:
    rows = len(frame)
    columns = []
    for name in frame.columns:
        column = frame[name]
        kind = column_type(column)
        nulls = int(np.count_nonzero(column.isna().to_numpy()))
        cast = _cast(column) if kind == "categorical" else None
        columns.append(
            {
                "column": name,
                "type": kind,
                "null_count": nulls,
                "null_percent": 100 * nulls / rows if rows else 0.0,
                "high_null": nulls > HIGH_NULL * rows,
                "suggested_type": cast[0] if cast else None,
                "unparsed_count": cast[1] if cast else 0,
                "examples": cast[2] if cast else [],
                "fill": _fill(column, kind) if nulls and kind != "datetime" else None,
            }
        )
    return {"row_count": rows, "duplicate_rows": sum(duplicate_mask(frame)), "columns": columns}
