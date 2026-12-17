"""Saved dashboards, in Prism's own SQLite file (.prism/prism.db): the current spec, a history of its
last 50 versions for undo and redo, and the edit lock that keeps two windows from overwriting each
other."""

import json
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4

from backend.db import sqlite

HISTORY_KEPT = 50
LOCK_SECONDS = 30  # a window that has not checked in for this long no longer holds the lock


def _connect() -> sqlite3.Connection:
    connection = sqlite.connect()
    connection.execute(
        "CREATE TABLE IF NOT EXISTS studio_dashboards (id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL, "
        "spec TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    have = {row["name"] for row in connection.execute("PRAGMA table_info(studio_dashboards)")}
    for column, kind in (("position", "INTEGER"), ("lock_window", "TEXT"), ("lock_seen", "REAL")):
        if column not in have:  # added after Week 3; older dashboards get them empty
            connection.execute(f"ALTER TABLE studio_dashboards ADD COLUMN {column} {kind}")
    connection.execute(
        "CREATE TABLE IF NOT EXISTS studio_history (dashboard_id TEXT NOT NULL, seq INTEGER NOT NULL, "
        "spec TEXT NOT NULL, summary TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY (dashboard_id, seq))"
    )
    connection.execute(
        "CREATE TABLE IF NOT EXISTS studio_relationships (id TEXT PRIMARY KEY, main_dataset_id TEXT NOT NULL, "
        "main_column TEXT NOT NULL, lookup_dataset_id TEXT NOT NULL, lookup_column TEXT NOT NULL, "
        "status TEXT NOT NULL, cardinality TEXT, main_version TEXT NOT NULL, lookup_version TEXT NOT NULL, "
        "orphans TEXT, decided_at TEXT NOT NULL, "
        "UNIQUE (main_dataset_id, main_column, lookup_dataset_id, lookup_column))"
    )
    return connection


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _record(connection, dashboard_id: str, seq: int, spec: str, summary: str) -> None:
    connection.execute(
        "INSERT INTO studio_history VALUES (?, ?, ?, ?, ?)",
        (dashboard_id, seq, spec, summary, _now()),
    )


def create(dataset_id: str, spec: dict) -> str:
    dashboard_id = uuid4().hex
    text = json.dumps(spec)
    with closing(_connect()) as connection, connection:
        connection.execute(
            "INSERT INTO studio_dashboards (id, dataset_id, spec, created_at, updated_at, position) "
            "VALUES (?, ?, ?, ?, ?, 1)",
            (dashboard_id, dataset_id, text, _now(), _now()),
        )
        _record(connection, dashboard_id, 1, text, "Created")
    return dashboard_id


def _range(connection, dashboard_id: str) -> tuple[int, int]:
    low, high = connection.execute(
        "SELECT MIN(seq), MAX(seq) FROM studio_history WHERE dashboard_id = ?", (dashboard_id,)
    ).fetchone()
    return low or 0, high or 0


def _position(connection, row) -> int:
    """Where the dashboard is in its history. A dashboard saved before history existed gets its
    current spec as the first entry."""
    if row["position"]:
        return row["position"]
    with connection:
        _record(connection, row["id"], 1, row["spec"], "Saved before history was kept")
        connection.execute("UPDATE studio_dashboards SET position = 1 WHERE id = ?", (row["id"],))
    return 1


def load(dashboard_id: str) -> dict | None:
    """{"id", "dataset_id", "spec", "can_undo", "can_redo"} or None."""
    with closing(_connect()) as connection:
        row = connection.execute(
            "SELECT * FROM studio_dashboards WHERE id = ?", (dashboard_id,)
        ).fetchone()
        if row is None:
            return None
        position = _position(connection, row)
        low, high = _range(connection, dashboard_id)
    return {
        "id": row["id"],
        "dataset_id": row["dataset_id"],
        "spec": json.loads(row["spec"]),
        "can_undo": position > low,
        "can_redo": position < high,
    }


def save(dashboard_id: str, spec: dict, summary: str = "Saved") -> None:
    """Make `spec` the current one and add it to the history (unless it is what is already there).
    Anything that could have been redone is dropped."""
    text = json.dumps(spec)
    with closing(_connect()) as connection, connection:
        row = connection.execute(
            "SELECT * FROM studio_dashboards WHERE id = ?", (dashboard_id,)
        ).fetchone()
        position = _position(connection, row)
        if json.loads(row["spec"]) == spec:
            return
        connection.execute(
            "DELETE FROM studio_history WHERE dashboard_id = ? AND seq > ?",
            (dashboard_id, position),
        )
        position += 1
        _record(connection, dashboard_id, position, text, summary)
        connection.execute(
            "DELETE FROM studio_history WHERE dashboard_id = ? AND seq <= ?",
            (dashboard_id, position - HISTORY_KEPT),
        )
        connection.execute(
            "UPDATE studio_dashboards SET spec = ?, position = ?, updated_at = ? WHERE id = ?",
            (text, position, _now(), dashboard_id),
        )


def rewrite(dashboard_id: str, spec: dict) -> None:
    """Replace the current spec and its history entry in place (a migration to a newer spec version):
    no new step, so undo and redo still reach every other entry."""
    text = json.dumps(spec)
    with closing(_connect()) as connection, connection:
        row = connection.execute(
            "SELECT * FROM studio_dashboards WHERE id = ?", (dashboard_id,)
        ).fetchone()
        position = _position(connection, row)
        connection.execute(
            "UPDATE studio_history SET spec = ? WHERE dashboard_id = ? AND seq = ?",
            (text, dashboard_id, position),
        )
        connection.execute(
            "UPDATE studio_dashboards SET spec = ? WHERE id = ?", (text, dashboard_id)
        )


def step(dashboard_id: str, direction: int) -> bool:
    """Move one entry back (-1) or forward (+1) in the history. False when there is nowhere to go."""
    with closing(_connect()) as connection, connection:
        row = connection.execute(
            "SELECT * FROM studio_dashboards WHERE id = ?", (dashboard_id,)
        ).fetchone()
        target = _position(connection, row) + direction
        entry = connection.execute(
            "SELECT spec FROM studio_history WHERE dashboard_id = ? AND seq = ?",
            (dashboard_id, target),
        ).fetchone()
        if entry is None:
            return False
        connection.execute(
            "UPDATE studio_dashboards SET spec = ?, position = ?, updated_at = ? WHERE id = ?",
            (entry["spec"], target, _now(), dashboard_id),
        )
    return True


# --- the edit lock --------------------------------------------------------------------------------


def holder(dashboard_id: str) -> str | None:
    """The window that holds the lock, or None when nobody does (or the holder went quiet)."""
    with closing(_connect()) as connection:
        row = connection.execute(
            "SELECT lock_window, lock_seen FROM studio_dashboards WHERE id = ?", (dashboard_id,)
        ).fetchone()
    if (
        row is None
        or not row["lock_window"]
        or time.time() - (row["lock_seen"] or 0) > LOCK_SECONDS
    ):
        return None
    return row["lock_window"]


def acquire(dashboard_id: str, window: str, take_over: bool = False) -> bool:
    """Hold the lock (or renew it) for `window`. Another live window keeps it unless taken over."""
    current = holder(dashboard_id)
    if current not in (None, window) and not take_over:
        return False
    with closing(_connect()) as connection, connection:
        connection.execute(
            "UPDATE studio_dashboards SET lock_window = ?, lock_seen = ? WHERE id = ?",
            (window, time.time(), dashboard_id),
        )
    return True


def may_edit(dashboard_id: str, window: str | None) -> bool:
    current = holder(dashboard_id)
    return current is None or current == window


# --- links between datasets (Studio v2, Week 14) ---------------------------------------------------------
# A decision about one link, kept apart from any dashboard: the same link serves every dashboard on the main
# dataset. It remembers the version of each dataset it was checked on, so a changed dataset marks it stale.


def _link(row) -> dict:
    return {
        "id": row["id"],
        "status": row["status"],
        "cardinality": row["cardinality"],
        "filters": "lookup_to_main",
        "main": {
            "dataset_id": row["main_dataset_id"],
            "column": row["main_column"],
            "version": row["main_version"],
        },
        "lookup": {
            "dataset_id": row["lookup_dataset_id"],
            "column": row["lookup_column"],
            "version": row["lookup_version"],
        },
        "orphans": json.loads(row["orphans"]) if row["orphans"] else None,
        "decided_at": row["decided_at"],
    }


def save_link(
    main: dict,
    lookup: dict,
    status: str,
    versions: tuple[str, str],
    cardinality: str | None = None,
    orphans: dict | None = None,
) -> dict:
    """Record a decision ("accepted" or "rejected") about the link main.column -> lookup.column; a second
    decision about the same link replaces the first."""
    ends = (main["dataset_id"], main["column"], lookup["dataset_id"], lookup["column"])
    with closing(_connect()) as connection, connection:
        found = connection.execute(
            "SELECT id FROM studio_relationships WHERE main_dataset_id = ? AND main_column = ? "
            "AND lookup_dataset_id = ? AND lookup_column = ?",
            ends,
        ).fetchone()
        link_id = found["id"] if found else uuid4().hex
        connection.execute(
            "INSERT OR REPLACE INTO studio_relationships VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                link_id,
                *ends,
                status,
                cardinality,
                *versions,
                json.dumps(orphans) if orphans else None,
                _now(),
            ),
        )
        row = connection.execute(
            "SELECT * FROM studio_relationships WHERE id = ?", (link_id,)
        ).fetchone()
    return _link(row)


def links(dataset_id: str | None = None) -> list[dict]:
    """Every decided link, or those that have `dataset_id` at either end; oldest first."""
    with closing(_connect()) as connection:
        rows = connection.execute(
            "SELECT * FROM studio_relationships WHERE ? IS NULL OR main_dataset_id = ? "
            "OR lookup_dataset_id = ? ORDER BY decided_at, rowid",
            (dataset_id, dataset_id, dataset_id),
        ).fetchall()
    return [_link(row) for row in rows]


def delete_link(link_id: str) -> bool:
    with closing(_connect()) as connection, connection:
        return (
            connection.execute("DELETE FROM studio_relationships WHERE id = ?", (link_id,)).rowcount
            > 0
        )
