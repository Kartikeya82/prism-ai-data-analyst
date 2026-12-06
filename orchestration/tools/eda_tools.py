"""EDA tools. The interface was agreed before any computation was written.

Each tool reads one source, the session's uploaded dataset or SQLite table, with every column
converted to the type its schema shows. It runs in the sandbox and returns JSON-ready values,
together with the verdict of an independent verifier. Methods are chosen by rules, never by a model.
"""

from pathlib import Path
from typing import Literal, TypedDict

import pandas as pd

from backend.analytics.eda import describe, outliers
from backend.analytics.validation import verifier
from backend.data import registry
from backend.data.connections import read_sqlite_table
from backend.data.schema import ColumnType, typed, typed_table
from backend.execution import sandbox

OutlierMethod = Literal["iqr", "zscore"]


class ValidationResult(TypedDict):
    """The verifier's verdict on one tool output.

    status: "pass" if every checked value agrees, "fail" if any differs, "warn" if nothing could
    be checked (for example, no numeric columns).
    checked_values: what was compared, as "column.statistic", for example "revenue.std".
    discrepancies: one {"value", "tool", "verifier"} for each value that differs.
    Floats agree when math.isclose(rel_tol=1e-9, abs_tol=1e-12). Counts and row positions must be
    equal.
    """

    status: Literal["pass", "warn", "fail"]
    checked_values: list[str]
    discrepancies: list[dict]


class SourceInput(TypedDict, total=False):
    """The data: {"dataset_id"}, or {"database", "table"} for one SQLite table, as in
    SqlQueryInput. Supplied by the session, never by a model."""

    dataset_id: str
    database: str
    table: str


class ColumnStats(TypedDict):
    """One column. The seven statistics are computed over non-null values, for numeric columns
    only. Otherwise, or when the column has no values, they are None. std is None below two
    values. A figure that is not finite is None."""

    type: ColumnType
    null_count: int
    unique_count: int  # distinct non-null values
    mean: float | None
    median: float | None
    std: float | None  # sample standard deviation (divides by n - 1), as pandas describe()
    min: float | None
    max: float | None
    p25: float | None  # linear interpolation between values, as pandas describe()
    p75: float | None


class DescribeDatasetOutput(TypedDict):
    row_count: int
    column_count: int
    columns: dict[str, ColumnStats]  # every column, in table order
    validation: ValidationResult


class DetectOutliersInput(SourceInput, total=False):
    method: OutlierMethod  # default "iqr"; set by rules in code, never by a model
    columns: list[str]  # default: every numeric column; a column that is not numeric is refused


class ColumnOutliers(TypedDict):
    method: OutlierMethod
    threshold: float  # 1.5 for "iqr" (times the IQR), 3.0 for "zscore" (|z|)
    outlier_count: int
    outlier_indices_sample: list[int]  # the first 10 outliers, as 0-based row positions


class DetectOutliersOutput(TypedDict):
    columns: dict[str, ColumnOutliers]
    validation: ValidationResult


def describe_dataset(args: SourceInput) -> DescribeDatasetOutput:
    """Row count, column count and statistics for every column of the whole source.

    Computed with numpy. Verified against pandas.DataFrame.describe(): the seven statistics and
    the null count of every numeric column.
    """
    return sandbox.run(_describe, _locate(args))["result"]


def detect_outliers(args: DetectOutliersInput) -> DetectOutliersOutput:
    """Outliers in numeric columns, by one method. Null values are never outliers, but they still
    take up row positions. Positions follow the file's row order; for a SQLite table, the order
    the table is read in (SQLite promises no order without ORDER BY).

    iqr: below Q1 - 1.5 * IQR or above Q3 + 1.5 * IQR, with quartiles as in describe_dataset.
    zscore: |z| > 3, where z = (x - mean) / std and std divides by n, as scipy.stats.zscore does
    by default. A column whose values are all equal has no outliers.

    Computed with numpy. Verified against scipy.stats.zscore() (zscore) or the quartiles from
    pandas describe() (iqr): the count and the sample.
    """
    method, columns = args.get("method", "iqr"), args.get("columns")
    return sandbox.run(_outliers, _locate(args), method, columns)["result"]


def _locate(args: SourceInput) -> dict:
    """Where the data is: found here, read in the sandbox."""
    if "database" in args:
        return {"database": args["database"], "table": args["table"]}
    record = registry.get(args["dataset_id"])
    if record is None:
        raise LookupError("unknown dataset")
    return {"path": record["path"]}


def _load(source: dict) -> pd.DataFrame:
    if "database" in source:
        return typed(read_sqlite_table(source["database"], source["table"])[0])
    return typed_table(Path(source["path"]))


def _describe(source: dict) -> DescribeDatasetOutput:
    frame = _load(source)
    output = describe.describe_dataset(frame)
    return {**output, "validation": verifier.verify_describe(frame, output)}


def _outliers(source: dict, method: str, columns: list[str] | None) -> DetectOutliersOutput:
    frame = _load(source)
    found = outliers.detect_outliers(frame, method, columns)
    verdict = verifier.verify_outliers(frame, found, method, columns)
    return {"columns": found, "validation": verdict}
