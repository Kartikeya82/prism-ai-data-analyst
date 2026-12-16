"""Saved dashboards, in Prism's own SQLite file (.prism/prism.db). Config history, undo and the edit
lock arrive in Week 4; this is save and load."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4

from backend.db import sqlite


def _connect() -> sqlite3.Connection:
    connection = sqlite.connect()
    connection.execute(
        "CREATE TABLE IF NOT EXISTS studio_dashboards (id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL, "
        "spec TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    return connection


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create(dataset_id: str, spec: dict) -> str:
    dashboard_id = uuid4().hex
    with closing(_connect()) as connection, connection:
        connection.execute(
            "INSERT INTO studio_dashboards VALUES (?, ?, ?, ?, ?)",
            (dashboard_id, dataset_id, json.dumps(spec), _now(), _now()),
        )
    return dashboard_id


def load(dashboard_id: str) -> dict | None:
    """{"id", "dataset_id", "spec"} or None."""
    with closing(_connect()) as connection:
        row = connection.execute(
            "SELECT * FROM studio_dashboards WHERE id = ?", (dashboard_id,)
        ).fetchone()
    return None if row is None else {**dict(row), "spec": json.loads(row["spec"])}


def save(dashboard_id: str, spec: dict) -> None:
    with closing(_connect()) as connection, connection:
        connection.execute(
            "UPDATE studio_dashboards SET spec = ?, updated_at = ? WHERE id = ?",
            (json.dumps(spec), _now(), dashboard_id),
        )
