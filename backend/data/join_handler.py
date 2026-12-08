"""Joining two tables on a shared column, and stacking tables with the same columns.

Rule-based. Joins work on typed tables, so that keys compare as what they are; stacking works on
the files as read and types the result once.
"""

import re
from pathlib import PurePath

import pandas as pd

from backend.data.schema import column_type, typed

# A join larger than this is refused: on Windows the sandbox has no memory limit.
MAX_ROWS = 5_000_000
GROWTH = 10  # ...or this many times the larger table

NO_PREVIEW = {
    "key": None,
    "left_matched": 0,
    "left_unmatched": 0,
    "right_matched": 0,
    "right_unmatched": 0,
    "left_repeated": 0,
    "right_repeated": 0,
    "rows": {"inner": 0, "left": 0, "outer": 0},
    "warnings": [],
}


def detect_join_key(left: pd.DataFrame, right: pd.DataFrame) -> list[dict]:
    """Columns of the same name (capitals ignored) and type that share values, the best first:
    most overlap, then one that identifies rows on a side, then the most distinct values."""
    names = {name.lower(): name for name in right.columns}
    found = []
    for column in left.columns:
        other = names.get(column.lower())
        if other is None:
            continue
        kind = column_type(left[column])
        if kind == "boolean" or kind != column_type(right[other]):
            continue
        a, b = left[column].dropna(), right[other].dropna()
        ours, theirs = pd.Index(a.unique()), pd.Index(b.unique())
        shared = len(ours.intersection(theirs))
        if not shared:
            continue
        unique = len(ours) == len(a) or len(theirs) == len(b)
        candidate = {
            "column": column,
            "right_column": other,
            "overlap": shared / min(len(ours), len(theirs)),
            "left_distinct": len(ours),
            "right_distinct": len(theirs),
        }
        found.append(((candidate["overlap"], unique, max(len(ours), len(theirs))), candidate))
    return [candidate for _, candidate in sorted(found, key=lambda f: f[0], reverse=True)]


def preview_join(left: pd.DataFrame, right: pd.DataFrame, key: str, right_key: str) -> dict:
    """What a join would do, counted from how often each value occurs; nothing is merged."""
    ours, theirs = left[key].dropna().value_counts(), right[right_key].dropna().value_counts()
    shared = ours.index.intersection(theirs.index)
    a, b = ours[shared], theirs[shared]
    matched, other = int(a.sum()), int(b.sum())
    inner = int((a.astype("int64") * b.astype("int64")).sum())
    rows = {
        "inner": inner,
        "left": inner + len(left) - matched,
        "outer": inner + len(left) - matched + len(right) - other,
    }
    left_repeated, right_repeated = int(a[b > 1].sum()), int(b[a > 1].sum())
    warnings = []
    if left_repeated:
        warnings.append(
            f"{left_repeated:,} rows of the first table match more than one row of the second and "
            "will appear more than once, so totals of its columns will be too high."
        )
    numbers = [c for c in right.columns if c != right_key and column_type(right[c]) == "numeric"]
    if right_repeated and numbers:
        warnings.append(
            f"{right_repeated:,} rows of the second table are used more than once, so do not add "
            "up its numeric columns in the result."
        )
    reason = None
    if rows["outer"] > min(MAX_ROWS, GROWTH * max(len(left), len(right))):
        reason = f"This join would give up to {rows['outer']:,} rows, more than Prism will build."
    return {
        "reason": reason,
        "left_rows": len(left),
        "right_rows": len(right),
        "left_matched": matched,
        "left_unmatched": len(left) - matched,
        "right_matched": other,
        "right_unmatched": len(right) - other,
        "left_repeated": left_repeated,
        "right_repeated": right_repeated,
        "rows": rows,
        "warnings": warnings,
    }


def join_tables(
    left: pd.DataFrame,
    right: pd.DataFrame,
    key: str,
    mode: str,
    right_key: str,
    right_name: str,
) -> tuple[pd.DataFrame, dict[str, str]]:
    """The joined table, and the right table's columns that had to be renamed. A row whose key is
    empty matches nothing (pandas on its own would match empty to empty)."""
    suffix = re.sub(r"\W+", "_", PurePath(right_name).stem).strip("_") or "2"
    taken = {name.lower() for name in left.columns}
    renamed = {}
    for name in right.columns:
        if name == right_key or name.lower() not in taken:
            continue
        new = f"{name}_{suffix}"
        while new.lower() in taken:
            new += "_2"
        renamed[name] = new
        taken.add(new.lower())
    right = right.rename(columns={**renamed, right_key: key})
    has_ours, has_theirs = left[key].notna(), right[key].notna()
    parts = [left[has_ours].merge(right[has_theirs], how=mode, on=key, sort=False)]
    if mode in ("left", "outer"):
        parts.append(left[~has_ours])
    if mode == "outer":
        parts.append(right[~has_theirs])
    columns = parts[0].columns
    parts = [part for part in parts if len(part)] or parts[:1]
    return pd.concat(parts, ignore_index=True).reindex(columns=columns), renamed


def stack_files(
    frames: dict[str, pd.DataFrame], on_mismatch: str
) -> tuple[pd.DataFrame | None, list[dict]]:
    """The tables one under another with a `source_file` column, and how their columns differ.
    With "ask" and a column missing from some file, nothing is stacked: the user decides."""
    spelling: dict[str, str] = {}
    for frame in frames.values():
        for column in frame.columns:
            spelling.setdefault(column.lower(), column)
    if "source_file" in spelling:
        raise ValueError("A column named source_file already exists.")
    frames = {
        name: frame.rename(columns={c: spelling[c.lower()] for c in frame.columns})
        for name, frame in frames.items()
    }
    differences = []
    for column in spelling.values():
        missing = [name for name, frame in frames.items() if column not in frame.columns]
        types = {n: column_type(f[column]) for n, f in frames.items() if column in f.columns}
        mixed = len(set(types.values())) > 1
        if missing or mixed:
            differences.append(
                {"column": column, "missing_from": missing, "types": types if mixed else {}}
            )
    if on_mismatch == "ask" and any(d["missing_from"] for d in differences):
        return None, differences
    columns = list(spelling.values())
    if on_mismatch == "drop":
        columns = [c for c in columns if all(c in f.columns for f in frames.values())]
        if not columns:
            raise ValueError("The files have no column in common.")
    parts = [
        frame.reindex(columns=columns).astype(object).assign(source_file=name)
        for name, frame in frames.items()
    ]
    return typed(pd.concat(parts, ignore_index=True).infer_objects()), differences
