"""Where a dataset that is not simply an uploaded file came from: a sheet of a workbook, two tables
combined, or a sample of a database table. Answers and code say so."""

import json
import sqlite3
from contextlib import closing

from backend.data import versions
from backend.db import sqlite


def _connect() -> sqlite3.Connection:
    connection = sqlite.connect()
    connection.execute(
        "CREATE TABLE IF NOT EXISTS origins (id TEXT PRIMARY KEY, kind TEXT NOT NULL, "
        "detail TEXT NOT NULL)"
    )
    return connection


def add(dataset_id: str, kind: str, detail: dict) -> None:
    with closing(_connect()) as connection, connection:
        connection.execute(
            "INSERT INTO origins VALUES (?, ?, ?)", (dataset_id, kind, json.dumps(detail))
        )


def get(dataset_id: str) -> dict | None:
    """The origin of this dataset, or of the one its cleaned versions started from."""
    version = versions.get(dataset_id)
    root = version["root_id"] if version else dataset_id
    with closing(_connect()) as connection:
        row = connection.execute("SELECT * FROM origins WHERE id = ?", (root,)).fetchone()
    if row is None:
        return None
    return {"kind": row["kind"], "cleaned": bool(version), **json.loads(row["detail"])}


def describe(dataset_id: str) -> str | None:
    """The dataset in words, for a method citation; None for an ordinary file."""
    origin = get(dataset_id)
    if origin is None:
        return None
    kind = origin["kind"]
    if kind == "sheet":
        text = f"the sheet {origin['sheet']} of your workbook {origin['workbook']}"
    elif kind == "join":
        text = (
            f"the table made by joining {origin['left']} and {origin['right']} on "
            f"{origin['key']} ({origin['mode']} join)"
        )
    else:
        text = f"the table made by stacking {', '.join(origin['files'])}"
    return f"a cleaned version of {text}" if origin["cleaned"] else text
