"""Reading uploaded files and detecting their columns. Rule-based; no model is involved."""

import codecs
import csv
import json
import zipfile
from pathlib import Path
from typing import Literal, TypedDict

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from pandas.api import types

ColumnType = Literal["numeric", "categorical", "datetime", "boolean"]


class ColumnSchema(TypedDict):
    name: str
    type: ColumnType
    null_count: int


class DatasetSchema(TypedDict):
    columns: list[ColumnSchema]
    row_count: int
    file_size: int  # bytes


SUFFIXES = {".csv", ".xlsx", ".parquet", ".json"}
# Compressed formats are refused if they would unpack to more than this.
MAX_EXPANDED_BYTES = 2 * 1024**3
TRUE_WORDS = ["true", "yes", "y", "t", "1"]
BOOLEAN_WORDS = [{"true", "false"}, {"yes", "no"}, {"y", "n"}, {"t", "f"}]


def read_table(path: Path, nrows: int | None = None) -> pd.DataFrame:
    """The file as a table. Raises ValueError with a message meant for the user."""
    if path.stat().st_size == 0:
        raise ValueError("The file is empty.")
    reader = {".csv": _csv, ".xlsx": _excel, ".parquet": _parquet, ".json": _json}
    try:
        frame = reader[path.suffix.lower()](path, nrows)
    except ValueError:
        raise
    except Exception as error:  # the readers raise many unrelated types
        raise ValueError(f"The file could not be parsed: {error}") from error

    # A named index (kept by some Parquet files) is a column of the user's data.
    if any(name is not None for name in frame.index.names):
        frame = frame.reset_index()
    return tidy(frame)


def tidy(frame: pd.DataFrame) -> pd.DataFrame:
    """The checks every table passes, wherever it was read from."""
    frame.columns = frame.columns.map(str)
    if frame.columns.empty:
        raise ValueError("The file has no columns.")
    # Without regard to capitals, as SQL treats names.
    if frame.columns.str.lower().duplicated().any():
        raise ValueError("Two columns have the same name.")
    frame = frame.infer_objects()
    for name in frame.columns[frame.dtypes == object]:
        if frame[name].map(lambda v: isinstance(v, (dict, list, tuple, np.ndarray, bytes))).any():
            raise ValueError(f"Column '{name}' holds nested or binary values. Flatten it first.")
    return frame


def _csv(path: Path, nrows: int | None) -> pd.DataFrame:
    with path.open("rb") as file:
        head = file.read(64 * 1024)
    utf16 = head.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))
    # cp1252 is what Excel on Windows writes when asked for plain CSV.
    for encoding in ["utf-16"] if utf16 else ["utf-8-sig", "cp1252"]:
        sample = head.decode(encoding, errors="replace")
        sample = sample[: sample.rfind("\n") + 1] or sample
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            delimiter = ","
        try:
            # Text throughout, so that identifiers such as 007 keep their zeros.
            return pd.read_csv(
                path, dtype=str, sep=delimiter, encoding=encoding, nrows=nrows, index_col=False
            )
        except UnicodeError:
            continue
    raise ValueError("The text encoding was not recognised. Save the file as UTF-8.")


def _excel(path: Path, nrows: int | None) -> pd.DataFrame:
    with zipfile.ZipFile(path) as archive:
        _check_expanded(sum(item.file_size for item in archive.infolist()))
    with pd.ExcelFile(path) as book:
        if len(book.sheet_names) > 1:
            raise ValueError(
                f"The workbook has several sheets ({', '.join(book.sheet_names)}). "
                "Save the sheet to analyse as its own .xlsx or CSV."
            )
        # Cells keep their own type: text such as 007 is not turned into a number.
        return pd.read_excel(book, dtype=object, nrows=nrows)


def sheet_count(path: Path) -> int:
    """How many sheets a workbook has. Raises ValueError if it cannot be opened."""
    try:
        with pd.ExcelFile(path) as book:
            return len(book.sheet_names)
    except Exception as error:
        raise ValueError(f"The file could not be parsed: {error}") from error


def read_sheets(path: Path) -> tuple[dict[str, pd.DataFrame], list[dict]]:
    """Every sheet of a workbook as its own table, and the sheets left out, with the reason."""
    try:
        with zipfile.ZipFile(path) as archive:
            _check_expanded(sum(item.file_size for item in archive.infolist()))
        sheets = pd.read_excel(path, sheet_name=None, dtype=object)
    except ValueError:
        raise
    except Exception as error:
        raise ValueError(f"The file could not be parsed: {error}") from error
    tables, skipped = {}, []
    for name, frame in sheets.items():
        if frame.empty:
            skipped.append({"sheet": name, "reason": "It has no data."})
            continue
        try:
            tables[name] = tidy(frame)
        except ValueError as error:
            skipped.append({"sheet": name, "reason": str(error)})
    return tables, skipped


def _parquet(path: Path, nrows: int | None) -> pd.DataFrame:
    # Opened here so that the handle is released even when the file is not Parquet.
    with path.open("rb") as handle, pq.ParquetFile(handle) as file:
        meta = file.metadata
        # A preview reads only the first rows, so only the row group they come from has to fit.
        groups = range(1 if nrows is not None and meta.num_row_groups else meta.num_row_groups)
        _check_expanded(sum(meta.row_group(i).total_byte_size for i in groups))
        if nrows is not None:
            batch = next(file.iter_batches(nrows), None)
            return (batch or file.schema_arrow.empty_table()).to_pandas()
    return pd.read_parquet(path)


def _json(path: Path, nrows: int | None) -> pd.DataFrame:
    # JSON cannot be read part-way, so the whole file is loaded even for a preview.
    frame = pd.read_json(path, dtype=False, encoding="utf-8-sig")
    return frame if nrows is None else frame.head(nrows)


def _check_expanded(size: int) -> None:
    if size > MAX_EXPANDED_BYTES:
        raise ValueError("The file expands to more than Prism can load.")


def column_type(values: pd.Series) -> ColumnType:
    present = values.dropna()
    if present.empty:
        return "categorical"
    if types.is_bool_dtype(present):
        return "boolean"
    if types.is_datetime64_any_dtype(present):
        return "datetime"
    if types.is_numeric_dtype(present):
        return "boolean" if set(present.unique()) == {0, 1} else "numeric"

    # Every rule below is of the form "all values", so distinct values are enough.
    text = pd.Series(present.astype(str).str.strip().unique(), dtype=str)
    text = text[text != ""]
    if text.empty:
        return "categorical"
    words = set(text.str.lower())
    if words == {"0", "1"} or any(words <= pair for pair in BOOLEAN_WORDS):
        return "boolean"
    if pd.to_numeric(text, errors="coerce").notna().all():
        return "categorical" if text.str.match(r"[+-]?0\d").any() else "numeric"
    # A date has a digit in it; without this, "May" or "today" would count as one.
    if text.str.contains(r"\d").all() and _all_dates(text.head(1000)) and _all_dates(text):
        return "datetime"
    return "categorical"


def _all_dates(text: pd.Series) -> bool:
    return bool(pd.to_datetime(text, format="mixed", errors="coerce", utc=True).notna().all())


def typed_table(path: Path) -> pd.DataFrame:
    """The file as its schema describes it: every column converted to its detected type."""
    return typed(read_table(path))


def typed(frame: pd.DataFrame, kinds: dict[str, str] | None = None) -> pd.DataFrame:
    """Converts every column to its detected type, in place. `kinds` gives the type of a column
    that is already known (a sample of a file is typed as the whole file was)."""
    for name in frame.columns:
        column = frame[name]
        kind = kinds[name] if kinds and name in kinds else column_type(column)
        if kind == "numeric":
            frame[name] = pd.to_numeric(column)
        elif kind == "datetime" and not types.is_datetime64_any_dtype(column):
            # The same parsing as the detection; times with an offset become UTC.
            parsed = pd.to_datetime(column.astype("string").str.strip(), format="mixed", utc=True)
            frame[name] = parsed.dt.tz_localize(None)
        elif kind == "boolean":
            if types.is_bool_dtype(column) or types.is_numeric_dtype(column):
                frame[name] = column.astype("boolean")
            else:
                text = column.astype("string").str.strip().str.lower()
                frame[name] = (
                    text.isin(TRUE_WORDS).astype("boolean").mask(text.isna() | (text == ""))
                )
        elif kind == "categorical":
            frame[name] = column.astype("string")
    return frame


def detect_schema(path: Path) -> DatasetSchema:
    return describe(read_table(path), path.stat().st_size)


def describe(frame: pd.DataFrame, file_size: int) -> DatasetSchema:
    return {
        "columns": [
            {
                "name": name,
                "type": column_type(frame[name]),
                "null_count": int(frame[name].isna().sum()),
            }
            for name in frame.columns
        ],
        "row_count": len(frame),
        "file_size": file_size,
    }


def preview_rows(frame: pd.DataFrame) -> dict:
    """The table as JSON-ready columns and rows."""
    table = json.loads(
        frame.to_json(orient="split", index=False, date_format="iso", double_precision=15)
    )
    return {"columns": table["columns"], "rows": table["data"]}
