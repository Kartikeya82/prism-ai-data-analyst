"""Cleaned versions of a dataset. Each is a dataset of its own in the registry; this keeps what
links them: the parent, the steps that were applied and the row counts either side."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import PurePath
from typing import TypedDict

from backend.data import registry
from backend.data.schema import SUFFIXES
from backend.db import sqlite


class VersionRecord(TypedDict):
    id: str
    parent_id: str
    root_id: str
    number: int  # the upload is 1, its first cleaning 2, and so on
    steps: list[dict]
    rows_before: int
    rows_after: int
    created_at: str


def _connect() -> sqlite3.Connection:
    connection = sqlite.connect()
    connection.execute(
        "CREATE TABLE IF NOT EXISTS versions (id TEXT PRIMARY KEY, parent_id TEXT NOT NULL, "
        "root_id TEXT NOT NULL, number INTEGER NOT NULL, steps TEXT NOT NULL, "
        "rows_before INTEGER NOT NULL, rows_after INTEGER NOT NULL, created_at TEXT NOT NULL)"
    )
    return connection


def _record(row: sqlite3.Row) -> VersionRecord:
    return {**dict(row), "steps": json.loads(row["steps"])}


def get(dataset_id: str) -> VersionRecord | None:
    with closing(_connect()) as connection:
        row = connection.execute("SELECT * FROM versions WHERE id = ?", (dataset_id,)).fetchone()
    return _record(row) if row else None


def stem_of(name: str) -> str:
    """A dataset's name without its file extension. Not every name has one: a sheet or a database
    table may hold a dot of its own."""
    suffix = PurePath(name).suffix
    return name[: -len(suffix)] if suffix.lower() in SUFFIXES else name


def next_name(parent_id: str) -> tuple[int, str]:
    """The number and file name of the next version made from `parent_id`: name_v2.parquet."""
    parent = get(parent_id)
    root_id = parent["root_id"] if parent else parent_id
    with closing(_connect()) as connection:
        found = connection.execute(
            "SELECT MAX(number) FROM versions WHERE root_id = ?", (root_id,)
        ).fetchone()[0]
    number = (found or 1) + 1
    root = registry.get(root_id)
    stem = stem_of(root["name"]) if root else "dataset"
    return number, f"{stem}_v{number}.parquet"


def add(new_id: str, parent_id: str, steps: list[dict], rows_before: int, rows_after: int) -> None:
    parent = get(parent_id)
    number, _ = next_name(parent_id)
    with closing(_connect()) as connection, connection:
        connection.execute(
            "INSERT INTO versions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                new_id,
                parent_id,
                parent["root_id"] if parent else parent_id,
                number,
                json.dumps(steps),
                rows_before,
                rows_after,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            ),
        )


def history(dataset_id: str) -> list[VersionRecord]:
    """Every cleaning that led to this dataset, the first first."""
    chain = []
    while record := get(dataset_id):
        chain.append(record)
        dataset_id = record["parent_id"]
    return chain[::-1]
