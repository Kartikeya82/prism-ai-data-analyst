"""Places where data arrives by itself, and what arrived. A source is a watched folder or a polled
API; every arrival is an ordinary dataset, so it can be asked about like an upload."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4

from backend.data.schema import DatasetSchema
from backend.db import sqlite


def _connect() -> sqlite3.Connection:
    connection = sqlite.connect()
    connection.execute(
        "CREATE TABLE IF NOT EXISTS sources (id TEXT PRIMARY KEY, kind TEXT NOT NULL, "
        "target TEXT NOT NULL, interval INTEGER, created_at TEXT NOT NULL)"
    )
    connection.execute(
        "CREATE TABLE IF NOT EXISTS source_events (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "source_id TEXT NOT NULL, dataset_id TEXT, name TEXT NOT NULL, at TEXT NOT NULL, "
        "rows INTEGER, columns TEXT, diff TEXT, error TEXT)"
    )
    return connection


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def add(kind: str, target: str, interval: int | None = None) -> dict:
    source = {"id": uuid4().hex, "kind": kind, "target": target, "interval": interval}
    with closing(_connect()) as connection, connection:
        connection.execute("INSERT INTO sources VALUES (?, ?, ?, ?, ?)", (*source.values(), _now()))
    return source


def listing() -> list[dict]:
    with closing(_connect()) as connection:
        rows = connection.execute("SELECT * FROM sources ORDER BY created_at").fetchall()
    return [dict(row) for row in rows]


def get(source_id: str) -> dict | None:
    with closing(_connect()) as connection:
        row = connection.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
    return dict(row) if row else None


def remove(source_id: str) -> None:
    """The source and its history go; the datasets that arrived stay, as they may be in a chat."""
    with closing(_connect()) as connection, connection:
        connection.execute("DELETE FROM source_events WHERE source_id = ?", (source_id,))
        connection.execute("DELETE FROM sources WHERE id = ?", (source_id,))


def events(source_id: str, limit: int = 30) -> list[dict]:
    with closing(_connect()) as connection:
        rows = connection.execute(
            "SELECT * FROM source_events WHERE source_id = ? ORDER BY id DESC LIMIT ?",
            (source_id, limit),
        ).fetchall()
    return [{**dict(row), "diff": json.loads(row["diff"]) if row["diff"] else None} for row in rows]


def _last_columns(connection: sqlite3.Connection, source_id: str) -> dict | None:
    row = connection.execute(
        "SELECT columns FROM source_events WHERE source_id = ? AND columns IS NOT NULL "
        "ORDER BY id DESC LIMIT 1",
        (source_id,),
    ).fetchone()
    return json.loads(row["columns"]) if row else None


def diff(before: dict[str, str], after: dict[str, str]) -> dict:
    """Columns added, removed and changed in type, between two arrivals."""
    return {
        "added": [c for c in after if c not in before],
        "removed": [c for c in before if c not in after],
        "changed": [
            {"column": c, "from": before[c], "to": after[c]}
            for c in after
            if c in before and before[c] != after[c]
        ],
    }


def record_arrival(
    source_id: str, name: str, dataset_id: str, schema: DatasetSchema
) -> dict | None:
    """Save an arrival with its difference from the last one; None for the first arrival."""
    columns = {c["name"]: c["type"] for c in schema["columns"]}
    with closing(_connect()) as connection, connection:
        before = _last_columns(connection, source_id)
        found = diff(before, columns) if before is not None else None
        connection.execute(
            "INSERT INTO source_events (source_id, dataset_id, name, at, rows, columns, diff) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                source_id,
                dataset_id,
                name,
                _now(),
                schema["row_count"],
                json.dumps(columns),
                json.dumps(found) if found is not None else None,
            ),
        )
    return found


def latest(source_id: str) -> dict | None:
    """The most recent event of a source, with its columns decoded."""
    with closing(_connect()) as connection:
        row = connection.execute(
            "SELECT * FROM source_events WHERE source_id = ? ORDER BY id DESC LIMIT 1", (source_id,)
        ).fetchone()
    if row is None:
        return None
    return {**dict(row), "columns": json.loads(row["columns"]) if row["columns"] else None}


def touch(event_id: int, rows: int | None = None) -> None:
    """The same thing arrived again: only the time (and row count) change."""
    with closing(_connect()) as connection, connection:
        connection.execute(
            "UPDATE source_events SET at = ?, rows = COALESCE(?, rows) WHERE id = ?",
            (_now(), rows, event_id),
        )


def record_error(source_id: str, name: str, error: str) -> None:
    with closing(_connect()) as connection, connection:
        connection.execute(
            "INSERT INTO source_events (source_id, name, at, error) VALUES (?, ?, ?, ?)",
            (source_id, name, _now(), error),
        )
