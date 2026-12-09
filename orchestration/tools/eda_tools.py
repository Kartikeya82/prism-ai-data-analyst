"""EDA tools. The interface was agreed before any computation was written.

Each tool reads one source, the session's uploaded dataset or SQLite table, with every column
converted to the type its schema shows. It runs in the sandbox and returns JSON-ready values,
together with the verdict of an independent verifier. Methods are chosen by rules, never by a model.
"""

from pathlib import Path
from typing import Literal, TypedDict

import pandas as pd

from backend.analytics.charts.plotly_charts import Chart
from backend.analytics.charts.selector import charts_for
from backend.analytics.eda import categorical, correlation, describe, distribution, outliers, report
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


class NormalityResult(TypedDict):
    """Shapiro-Wilk below 5,000 values, D'Agostino-Pearson from there. scipy computes them; the
    verifier derives them again from the published formulas."""

    test: Literal["shapiro", "dagostino"]
    statistic: float | None
    p_value: float | None
    n: int
    normal: bool  # p >= 0.05; False when the test cannot run (fewer than 3, or all equal)


class CorrelationInput(SourceInput, total=False):
    x: str  # numeric columns
    y: str


class CorrelationOutput(TypedDict):
    x: str
    y: str
    method: Literal["pearson", "spearman"]  # Pearson only if both columns pass normality
    r: float | None  # None if a column has no spread
    n: int  # rows where both have a value
    normality: dict[str, NormalityResult]
    validation: ValidationResult
    charts: list[Chart]  # chosen by rule, each checked against the data


class CorrelationMatrixInput(SourceInput, total=False):
    columns: list[str]  # default: every numeric column


class CorrelationPair(TypedDict):
    x: str
    y: str
    r: float | None
    n: int


class CorrelationMatrixOutput(TypedDict):
    method: Literal["pearson", "spearman"]  # one for the table: Pearson only if every column passes
    columns: list[str]
    matrix: list[list[float | None]]  # within [-1, 1], each cell over rows with both values
    pairs: list[CorrelationPair]  # strongest first
    normality: dict[str, NormalityResult]
    validation: ValidationResult
    charts: list[Chart]  # chosen by rule, each checked against the data


class DistributionInput(SourceInput, total=False):
    column: str  # numeric, at least 4 values


class DistributionFit(TypedDict):
    suggestion: Literal["normal", "lognormal", "uniform"] | None
    ks: dict[str, float | None]  # Kolmogorov-Smirnov distance; lognormal needs all values above 0


class DistributionOutput(TypedDict):
    column: str
    n: int
    edges: list[float]  # 30 equal-width bins, the last one closed
    counts: list[int]
    skewness: float | None  # both corrected for sample size, as pandas; None without spread
    kurtosis: float | None  # excess
    normality: NormalityResult
    fit: DistributionFit
    validation: ValidationResult
    charts: list[Chart]  # chosen by rule, each checked against the data


class CategoricalInput(SourceInput, total=False):
    column: str  # categorical or yes/no
    top_n: int  # default 10


class ValueCount(TypedDict):
    value: str
    count: int
    percent: float  # of the non-null values


class CategoricalOutput(TypedDict):
    column: str
    n: int
    null_count: int
    cardinality: int
    high_cardinality: bool  # more than 50 distinct values
    values: list[ValueCount]  # most frequent first, ties in alphabetical order
    other_count: int
    validation: ValidationResult
    charts: list[Chart]  # chosen by rule, each checked against the data


class FullEdaInput(SourceInput, total=False):
    method: OutlierMethod  # default "iqr"; set by rules in code, never by a model


class Quality(TypedDict):
    duplicate_rows: int  # rows identical to an earlier row
    high_null: list[str]  # more than 50 % missing
    high_cardinality: list[str]  # text columns with more than 50 distinct values
    constant: list[str]  # one distinct value
    validation: ValidationResult


class EdaReport(TypedDict):
    """Every EDA tool in turn, on one reading of the data. A section that does not apply is left
    out: no correlation below two numeric columns. Distributions cover the first 6 numeric
    columns and counts the first 6 categorical or yes/no columns, in table order."""

    schema: dict  # row_count, column_count, columns [{name, type, null_count}]
    describe: DescribeDatasetOutput
    outliers: DetectOutliersOutput
    correlation: CorrelationMatrixOutput | None
    distributions: list[DistributionOutput]
    categorical: list[CategoricalOutput]
    quality: Quality
    charts: list[Chart]  # the heatmap, then a histogram and box plot each, then a bar plot each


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


def run_full_eda(args: FullEdaInput) -> EdaReport:
    """The full report, in one sandbox run so that the data is read once. Every figure and chart
    is checked by the same verifiers as the single tools; the answer's validation is the worst."""
    return sandbox.run(_full, _locate(args), args.get("method", "iqr"))["result"]


def compute_correlation(args: CorrelationInput) -> CorrelationOutput:
    """Correlation of two numeric columns. Verified against scipy.stats.pearsonr or spearmanr."""
    return sandbox.run(
        _analyse,
        "compute_correlation",
        _locate(args),
        correlation.compute_correlation,
        verifier.verify_correlation,
        (args["x"], args["y"]),
    )["result"]


def compute_correlation_matrix(args: CorrelationMatrixInput) -> CorrelationMatrixOutput:
    """Correlation between every pair of numeric columns. Verified against scipy, pair by pair."""
    return sandbox.run(
        _analyse,
        "compute_correlation_matrix",
        _locate(args),
        correlation.correlation_matrix,
        verifier.verify_matrix,
        (args.get("columns"),),
    )["result"]


def analyse_distribution(args: DistributionInput) -> DistributionOutput:
    """Histogram, skewness, kurtosis, normality and closest fit of a numeric column. Verified
    with pandas and scipy.stats.kstest."""
    return sandbox.run(
        _analyse,
        "analyse_distribution",
        _locate(args),
        distribution.analyse_distribution,
        verifier.verify_distribution,
        (args["column"],),
    )["result"]


def analyse_categorical(args: CategoricalInput) -> CategoricalOutput:
    """The most frequent values of a categorical column. Verified against pandas value_counts."""
    return sandbox.run(
        _analyse,
        "analyse_categorical",
        _locate(args),
        categorical.analyse_categorical,
        verifier.verify_categorical,
        (args["column"], args.get("top_n", categorical.TOP)),
    )["result"]


def _locate(args: SourceInput) -> dict:
    """Where the data is: found here, read in the sandbox."""
    if "database" in args:
        return {"database": args["database"], "table": args["table"]}
    record = registry.get(args["dataset_id"])
    if record is None:
        raise LookupError("unknown dataset")
    return {"path": record["path"]}


def _kinds(args: dict) -> dict[str, str] | None:
    """The type stored for each column of the dataset when it was loaded (None for a database table)."""
    record = registry.get(args["dataset_id"]) if "dataset_id" in args else None
    return {c["name"]: c["type"] for c in record["schema"]["columns"]} if record else None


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


def _full(source: dict, method: str) -> EdaReport:
    return report.run_full_eda(_load(source), method)


def _analyse(tool: str, source: dict, compute, verify, arguments: tuple) -> dict:
    # Computed, checked and drawn in one process, so that the data is read once.
    frame = _load(source)
    output = compute(frame, *arguments)
    return {
        **output,
        "validation": verify(frame, output),
        "charts": charts_for(tool, frame, output),
    }


def _spec(name: str, description: str, required: tuple = (), **properties) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": list(required)},
        },
    }


_TEXT = {"type": "string"}
_NAMES = {"type": ["array", "null"], "items": _TEXT}  # the model sends null for "none named"

# What the model is told. It names columns only: never the source, and never a statistical method.
SPECS = [
    _spec(
        "run_full_eda",
        "A complete exploratory report on the whole dataset: statistics, outliers, correlation, distributions and category counts.",
    ),
    _spec("describe_dataset", "Summary statistics and missing values for every column."),
    _spec(
        "detect_outliers", "Unusual values in numeric columns (all, if none named).", columns=_NAMES
    ),
    _spec(
        "compute_correlation",
        "Relationship between two numeric columns.",
        ("x", "y"),
        x=_TEXT,
        y=_TEXT,
    ),
    _spec("compute_correlation_matrix", "Which numeric columns are correlated.", columns=_NAMES),
    _spec(
        "analyse_distribution",
        "Distribution, histogram or skew of one numeric column.",
        ("column",),
        column=_TEXT,
    ),
    _spec(
        "analyse_categorical",
        "How often each value of a categorical or yes/no column appears.",
        ("column",),
        column=_TEXT,
    ),
]
