"""The list of uploaded datasets."""

import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import TypedDict

from backend.data.schema import DatasetSchema
from backend.db import sqlite


class DatasetRecord(TypedDict):
    id: str
    name: str
    path: str  # absolute
    schema: DatasetSchema
    created_at: str  # ISO 8601, UTC


def _connect() -> sqlite3.Connection:
    connection = sqlite.connect()
    connection.execute(
        "CREATE TABLE IF NOT EXISTS datasets (id TEXT PRIMARY KEY, name TEXT NOT NULL, "
        "path TEXT NOT NULL, schema TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    return connection


def add(dataset_id: str, name: str, path: Path, schema: DatasetSchema) -> None:
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with closing(_connect()) as connection, connection:
        connection.execute(
            "INSERT INTO datasets VALUES (?, ?, ?, ?, ?)",
            (dataset_id, name, str(path), json.dumps(schema), created_at),
        )


def update_schema(dataset_id: str, schema: DatasetSchema) -> None:
    """A dataset whose file was replaced in place, such as a polled API's latest snapshot."""
    with closing(_connect()) as connection, connection:
        connection.execute(
            "UPDATE datasets SET schema = ? WHERE id = ?", (json.dumps(schema), dataset_id)
        )


def recent(limit: int = 50) -> list[DatasetRecord]:
    """The newest datasets whose files are still there."""
    with closing(_connect()) as connection:
        rows = connection.execute(
            "SELECT * FROM datasets ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
        ).fetchall()
    return [
        {**dict(row), "schema": json.loads(row["schema"])}
        for row in rows
        if Path(row["path"]).exists()
    ]


def get(dataset_id: str) -> DatasetRecord | None:
    with closing(_connect()) as connection:
        row = connection.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
    if row is None:
        return None
    return {**dict(row), "schema": json.loads(row["schema"])}


def version_id(record: DatasetRecord) -> str:
    """Names one state of a dataset's data: it changes when the file does, and only then. A polled
    source's file is replaced in place, so each new snapshot is a new version. A file that is not
    on this disk (the S3 store) is named by its address and row count."""
    try:
        stat = Path(record["path"]).stat()
        basis = f"{stat.st_size}:{stat.st_mtime_ns}"
    except OSError:
        basis = f"{record['path']}:{record['schema']['row_count']}"
    return hashlib.sha1(basis.encode()).hexdigest()[:12]
