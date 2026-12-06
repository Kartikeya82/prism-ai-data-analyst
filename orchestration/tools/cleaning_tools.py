"""Data cleaning tools. The interface was agreed before any computation was written.

detect_issues and propose_cleaning_plan only read. apply_cleaning_plan writes a new version of a
loaded file and is never offered to a model: only the approval button of the screen reaches it,
with the steps the user ticked. Every choice here is a rule; no model decides what is cleaned.
"""

from pathlib import Path
from typing import Literal, TypedDict

import pandas as pd

from backend.analytics.cleaning import applier, detector, planner
from backend.analytics.validation import verifier
from backend.data import registry
from backend.data.connections import read_sqlite_table
from backend.data.schema import ColumnType, DatasetSchema, detect_schema, read_table, typed
from backend.execution import sandbox
from orchestration.tools.eda_tools import SourceInput, ValidationResult, _spec

StepKind = Literal[
    "drop_duplicates",
    "drop_column",
    "cast_numeric",
    "cast_datetime",
    "impute_median",
    "impute_mode",
    # Week 11, proposed by transform_tools.py
    "one_hot",
    "label",
    "standard",
    "minmax",
    "datetime_parts",
    "log",
    "squared",
    "interaction",
]

DATABASE_REFUSAL = (
    "Cleaning makes a new version of a loaded file; a database table is only read, never "
    "changed. Export it to CSV and load that."
)


class Fill(TypedDict):
    value: float | str | bool  # the median of numbers; the most frequent value otherwise
    count: int  # rows holding the most frequent value; 0 for a median


class ColumnIssue(TypedDict):
    column: str
    type: ColumnType
    null_count: int
    null_percent: float
    high_null: bool  # more than 50 % missing
    suggested_type: Literal["numeric", "datetime"] | None  # text that is at least 95 % this
    unparsed_count: int  # values of such a column that do not convert
    examples: list[str]  # up to 3 of them
    fill: Fill | None  # None if nothing is missing, or for dates, which are never filled


class DetectIssuesOutput(TypedDict):
    """Duplicates are rows identical to an earlier one in every column. Read from the file as it
    is, before types are applied. All counts are verified with pandas except unparsed_count."""

    row_count: int
    duplicate_rows: int
    columns: list[ColumnIssue]  # every column, in table order
    validation: ValidationResult


class TransformationStep(TypedDict):
    """One proposed change. parameters hold the figures the citation states."""

    id: str  # "s1", "s2", ... in the order the steps run
    kind: StepKind
    column: str | None  # None for drop_duplicates
    parameters: dict
    citation: str  # one line: what is done and the rule that chose it
    default_on: bool  # False where the loss is the user's to accept (dropping a column)


class CleaningPlanOutput(TypedDict):
    issues: DetectIssuesOutput
    steps: list[TransformationStep]
    flagged: list[str]  # problems reported and left alone


class AppliedStep(TransformationStep):
    """The step as run, with figures recomputed on the data as it then stood."""

    rows_before: int
    rows_after: int


class ApplyCleaningInput(TypedDict):
    dataset_id: str
    steps: list[TransformationStep]  # the approved ones; the server's own copy, never the browser's
    target: str  # where to write the new version (Parquet)


class ApplyCleaningOutput(TypedDict):
    rows_before: int
    rows_after: int
    applied: list[AppliedStep]
    schema: DatasetSchema  # of the file written, read back
    validation: ValidationResult


def detect_issues(args: SourceInput) -> DetectIssuesOutput:
    """Duplicates, missing values and text columns that are almost all numbers or dates.
    Verified against pandas: row, duplicate and missing counts, and the values that would fill gaps.
    """
    return sandbox.run(_detect, _locate(args))["result"]


def propose_cleaning_plan(args: SourceInput) -> CleaningPlanOutput:
    """The steps to fix what detect_issues finds. A column over 50 % missing is proposed for
    dropping, switched off. A text column that is at least 95 % numbers or dates is converted
    (never one with leading zeros, such as 007); a numeric column's gaps get the median, a text or
    yes/no column's the most frequent value. Dates are only reported. A converted column is
    filled in a second round. Refused for a database table, which is never changed."""
    if "database" in args:
        raise sandbox.ExecutionError(DATABASE_REFUSAL)
    return sandbox.run(_propose, _locate(args))["result"]


def apply_cleaning_plan(args: ApplyCleaningInput) -> ApplyCleaningOutput:
    """Runs the steps in a fixed order (drop columns, convert, drop duplicates, fill), writes the
    result to `target` and reads it back. Verified by replaying every step with pandas and
    comparing counts, imputed values and the whole table, then the file against the table."""
    record = registry.get(args["dataset_id"])
    if record is None:
        raise LookupError("unknown dataset")
    return sandbox.run(_apply, record["path"], args["steps"], args["target"])["result"]


def _locate(args: SourceInput) -> dict:
    if "database" in args:
        return {"database": args["database"], "table": args["table"]}
    record = registry.get(args["dataset_id"])
    if record is None:
        raise LookupError("unknown dataset")
    return {"path": record["path"]}


def _raw(source: dict) -> pd.DataFrame:
    if "database" in source:
        return read_sqlite_table(source["database"], source["table"])[0]
    return read_table(Path(source["path"]))


def _issues(frame: pd.DataFrame) -> DetectIssuesOutput:
    found = detector.detect(frame)
    return {**found, "validation": verifier.verify_issues(frame, found)}


def _detect(source: dict) -> DetectIssuesOutput:
    return _issues(_raw(source))


def _propose(source: dict) -> CleaningPlanOutput:
    issues = _issues(_raw(source))
    steps, flagged = planner.plan(issues)
    return {"issues": issues, "steps": steps, "flagged": flagged}


def _apply(path: str, steps: list[dict], target: str) -> ApplyCleaningOutput:
    before = read_table(Path(path))
    cleaned, applied = applier.apply_cleaning_plan(before, steps)
    after = typed(cleaned.copy())
    after.to_parquet(target, index=False)
    schema = detect_schema(Path(target))
    verdicts = [
        verifier.verify_cleaning(before, applied, after),
        verifier.verify_saved(after, schema),
    ]
    checked = [name for v in verdicts for name in v["checked_values"]]
    differ = [d for v in verdicts for d in v["discrepancies"]]
    return {
        "rows_before": len(before),
        "rows_after": len(after),
        "applied": applied,
        "schema": schema,
        "validation": {
            "status": "fail" if differ else "pass" if checked else "warn",
            "checked_values": checked,
            "discrepancies": differ,
        },
    }


# What the model is told: no arguments. The source is the session's, and no step is ever chosen by it.
SPECS = [
    _spec(
        "detect_issues",
        "Duplicate rows, missing values and badly typed columns: a data quality check.",
    ),
    _spec(
        "propose_cleaning_plan", "A proposed plan to clean the dataset, for the user to approve."
    ),
]
