"""Tools that prepare columns for models: encoding, scaling and new columns. The interface was
agreed before any computation was written.

They only propose steps, in the same form as the cleaning plan, and the user ticks the ones to
apply. apply_transformations writes a new version of the file and is never offered to a model.
Which column gets which step, and every method, is chosen by rules; the model chooses only
whether to call a tool, never its settings.
"""

from pathlib import Path
from typing import Literal, TypedDict

import pandas as pd

from backend.analytics.cleaning import transforms
from backend.analytics.validation import verifier
from backend.data import registry, versions
from backend.data.schema import detect_schema, read_table, typed
from backend.execution import sandbox
from orchestration.tools.cleaning_tools import (
    ApplyCleaningInput,
    ApplyCleaningOutput,
    TransformationStep,
)
from orchestration.tools.eda_tools import SourceInput, ValidationResult, _spec

DATABASE_REFUSAL = (
    "This makes a new version of a loaded file; a database table is only read, never changed. "
    "Export it to CSV and load that."
)


class EncodeInput(SourceInput, total=False):
    column: str  # one text column; default: every text column
    method: Literal["one_hot", "label"]  # only when the user asked; otherwise by distinct values


class ScaleInput(SourceInput, total=False):
    method: Literal["standard", "minmax"]  # default "standard"; minmax when the user says so


class FeaturesInput(SourceInput, total=False):
    log: list[str]  # columns the user asked a log of
    polynomial: list[str]  # columns the user asked a square of
    interaction: list[str]  # exactly two columns the user asked a product of
    # With none of these: date parts for every date column, and a log for each skewed column.


class TransformPlanOutput(TypedDict):
    steps: list[TransformationStep]
    flagged: list[str]  # columns left alone, and why
    validation: ValidationResult  # the figures in the steps, recomputed with pandas


def encode_categorical(args: EncodeInput) -> TransformPlanOutput:
    """One-hot columns for a text column of 10 or fewer distinct values (all of them kept), label
    codes in alphabetical order above that. A column of all-different values is proposed but switched
    off. A column with gaps or one value is reported. Verified against pandas.get_dummies and
    category codes."""
    return _plan(args, transforms.plan_encode, args.get("column"), args.get("method"))


def scale_numeric(args: ScaleInput) -> TransformPlanOutput:
    """Standardise (mean 0, standard deviation 1, population) or rescale to 0-1 every numeric column.
    Identifier-like columns and label codes are switched off. Verified: pandas mean and std, scaled
    mean 0 and std 1 (or min 0 and max 1), and that scaling can be undone."""
    coded = frozenset(
        s["column"]
        for v in (versions.history(args["dataset_id"]) if "dataset_id" in args else [])
        for s in v["steps"]
        if s["kind"] == "label"
    )
    return _plan(args, transforms.plan_scale, args.get("method", "standard"), coded)


def create_features(args: FeaturesInput) -> TransformPlanOutput:
    """Date parts, a log of skewed positive columns, and the squares and products the user names.
    Verified against pandas .dt, math.log and column arithmetic."""
    return _plan(
        args,
        transforms.plan_features,
        args.get("log"),
        args.get("polynomial"),
        args.get("interaction"),
    )


def apply_transformations(args: ApplyCleaningInput) -> ApplyCleaningOutput:
    """Runs the approved steps in order, writes the table to `target` and reads it back. Verified by
    replaying every step with pandas and comparing the table, then the file against the table."""
    record = registry.get(args["dataset_id"])
    if record is None:
        raise LookupError("unknown dataset")
    return sandbox.run(_apply, record["path"], args["steps"], args["target"])["result"]


def _plan(args: SourceInput, planner, *arguments) -> TransformPlanOutput:
    if "database" in args:
        raise sandbox.ExecutionError(DATABASE_REFUSAL)
    record = registry.get(args["dataset_id"])
    if record is None:
        raise LookupError("unknown dataset")
    return sandbox.run(_propose, record["path"], planner, arguments)["result"]


def _propose(path: str, planner, arguments: tuple) -> TransformPlanOutput:
    frame = typed(read_table(Path(path)))
    steps, flagged = planner(frame, *arguments)
    return {
        "steps": steps,
        "flagged": flagged,
        "validation": verifier.verify_transform_plan(frame, steps),
    }


def _apply(path: str, steps: list[dict], target: str) -> ApplyCleaningOutput:
    before = typed(read_table(Path(path)))
    after, applied = transforms.apply_transformations(before, steps)
    after.to_parquet(target, index=False)
    schema = detect_schema(Path(target))
    verdicts = [
        verifier.verify_transform(before, applied, after),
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


SPECS = [
    _spec(
        "encode_categorical",
        "Turn text columns into numbers a model can use (one-hot or label encoding).",
    ),
    _spec("scale_numeric", "Scale numeric columns (standardise or min-max) for modelling."),
    _spec("create_features", "Add new columns: date parts, log transforms, squares, interactions."),
]
