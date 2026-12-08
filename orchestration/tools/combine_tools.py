"""Joining and stacking loaded files (plan v3, Priority 2).

Like applying a cleaning plan, these are never offered to the model: the user starts them from the
screen, sees what would happen and approves it. Each runs in the sandbox and is checked by
`backend/analytics/validation/combine_verifier.py`.
"""

from pathlib import Path
from typing import Literal, NotRequired, TypedDict

from backend.analytics.validation import combine_verifier, verifier
from backend.data import join_handler, registry
from backend.data.schema import DatasetSchema, detect_schema, read_table, typed_table
from backend.execution import sandbox
from orchestration.tools.eda_tools import ValidationResult

JoinMode = Literal["inner", "left", "outer"]
OnMismatch = Literal["ask", "drop", "fill_null"]


class JoinInput(TypedDict):
    left_id: str
    right_id: str
    key: NotRequired[str]  # the left table's column; the best candidate when absent


class JoinKeyCandidate(TypedDict):
    column: str
    right_column: str
    overlap: float  # shared distinct values over the smaller table's distinct values
    left_distinct: int
    right_distinct: int


class JoinPreview(TypedDict):
    candidates: list[JoinKeyCandidate]
    key: str | None
    reason: str | None  # why there is no key, or why this join is refused
    left_rows: int
    right_rows: int
    left_matched: int
    left_unmatched: int  # includes rows whose key is empty
    right_matched: int
    right_unmatched: int
    left_repeated: int  # left rows that match more than one right row
    right_repeated: int
    rows: dict[JoinMode, int]  # how many rows each mode would give
    warnings: list[str]
    validation: ValidationResult


class ApplyJoinInput(JoinInput):
    mode: JoinMode
    target: str  # where to write the result (Parquet)


class ApplyJoinOutput(TypedDict):
    key: str
    rows: int
    renamed: dict[str, str]  # right table's columns whose names were taken
    preview: JoinPreview
    schema: DatasetSchema  # of the file written, read back
    validation: ValidationResult


class StackInput(TypedDict):
    dataset_ids: list[str]
    on_mismatch: OnMismatch
    target: NotRequired[str]  # absent: only report what would happen


class SchemaDifference(TypedDict):
    column: str
    missing_from: list[str]
    types: dict[str, str]  # file name -> detected type, when they differ


class StackOutput(TypedDict):
    differences: list[SchemaDifference]
    rows_by_file: dict[str, int]
    rows: int
    schema: DatasetSchema | None  # None when nothing was written
    validation: ValidationResult


def preview_join(args: JoinInput) -> JoinPreview:
    """Which columns the two tables can be joined on, and how many rows would match, be left out or
    be repeated. Nothing is written. Counts are recomputed with plain Python."""
    return sandbox.run(_preview, *_pair(args), args.get("key"))["result"]


def join_tables(args: ApplyJoinInput) -> ApplyJoinOutput:
    """Joins the two tables and writes the result to `target`. Rows with an empty key never match.
    The row count and the total of every numeric column are checked against the inputs."""
    return sandbox.run(_join, *_pair(args), args.get("key"), args["mode"], args["target"])["result"]


def stack_files(args: StackInput) -> StackOutput:
    """Puts tables with the same columns under one another, adding a `source_file` column.
    A column some files lack is dropped or left empty, as the user chose."""
    records = [_record(dataset_id) for dataset_id in args["dataset_ids"]]
    names = _distinct([r["name"] for r in records])
    paths = {name: r["path"] for name, r in zip(names, records)}
    return sandbox.run(_stack, paths, args["on_mismatch"], args.get("target"))["result"]


def _record(dataset_id: str) -> registry.DatasetRecord:
    record = registry.get(dataset_id)
    if record is None:
        raise LookupError("unknown dataset")
    return record


def _distinct(names: list[str]) -> list[str]:
    """Two files may share a name; `source_file` must still tell them apart."""
    return [f"{n} ({names[:i].count(n) + 1})" if n in names[:i] else n for i, n in enumerate(names)]


def _pair(args: JoinInput) -> tuple[str, str, str]:
    left, right = _record(args["left_id"]), _record(args["right_id"])
    return left["path"], right["path"], right["name"]


def _checked_preview(left, right, key: str | None) -> JoinPreview:
    candidates = join_handler.detect_join_key(left, right)
    chosen = next((c for c in candidates if key is None or c["column"] == key), None)
    if chosen is None:
        reason = (
            "These tables share no column of the same name and type with matching values."
            if key is None
            else f"{key} cannot be used to join these tables."
        )
        return {
            **join_handler.NO_PREVIEW,
            "candidates": candidates,
            "reason": reason,
            "left_rows": len(left),
            "right_rows": len(right),
            "validation": combine_verifier.verify_keys(left, right, candidates),
        }
    counts = join_handler.preview_join(left, right, chosen["column"], chosen["right_column"])
    verdicts = [
        combine_verifier.verify_keys(left, right, candidates),
        combine_verifier.verify_preview(
            left, right, chosen["column"], chosen["right_column"], counts
        ),
    ]
    return {
        **counts,
        "candidates": candidates,
        "key": chosen["column"],
        "validation": combine_verifier.merged(verdicts),
    }


def _preview(left_path: str, right_path: str, right_name: str, key: str | None) -> JoinPreview:
    return _checked_preview(typed_table(Path(left_path)), typed_table(Path(right_path)), key)


def _join(left_path, right_path, right_name, key, mode, target) -> ApplyJoinOutput:
    left, right = typed_table(Path(left_path)), typed_table(Path(right_path))
    preview = _checked_preview(left, right, key)
    if preview["reason"]:
        raise ValueError(preview["reason"])
    key = preview["key"]
    right_key = next(c["right_column"] for c in preview["candidates"] if c["column"] == key)
    joined, renamed = join_handler.join_tables(left, right, key, mode, right_key, right_name)
    joined.to_parquet(target, index=False)
    schema = detect_schema(Path(target))
    verdicts = [
        preview["validation"],
        combine_verifier.verify_join(left, right, key, right_key, mode, joined, renamed),
        verifier.verify_saved(joined, schema),
    ]
    return {
        "key": key,
        "rows": len(joined),
        "renamed": renamed,
        "preview": preview,
        "schema": schema,
        "validation": combine_verifier.merged(verdicts),
    }


def _stack(paths: dict[str, str], on_mismatch: str, target: str | None) -> StackOutput:
    frames = {name: read_table(Path(path)) for name, path in paths.items()}
    stacked, differences = join_handler.stack_files(frames, on_mismatch)
    rows_by_file = {name: len(frame) for name, frame in frames.items()}
    out = {
        "differences": differences,
        "rows_by_file": rows_by_file,
        "rows": sum(rows_by_file.values()),
        "schema": None,
    }
    if stacked is None or target is None:
        return {**out, "validation": {"status": "warn", "checked_values": [], "discrepancies": []}}
    stacked.to_parquet(target, index=False)
    schema = detect_schema(Path(target))
    verdicts = [
        combine_verifier.verify_stack(frames, on_mismatch, stacked),
        verifier.verify_saved(stacked, schema),
    ]
    return {**out, "schema": schema, "validation": combine_verifier.merged(verdicts)}
