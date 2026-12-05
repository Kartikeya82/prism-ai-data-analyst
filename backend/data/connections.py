"""Read-only connections to the user's own databases."""

import sqlite3
from pathlib import Path
from typing import TypedDict

import psycopg

Connection = sqlite3.Connection | psycopg.Connection


class ColumnInfo(TypedDict):
    name: str
    type: str  # the database's own name for the type


def connect_sqlite(path: str) -> sqlite3.Connection:
    file = Path(path).resolve()
    if not file.is_file():
        raise FileNotFoundError(path)
    connection = sqlite3.connect(file.as_uri() + "?mode=ro", uri=True)
    connection.execute("PRAGMA query_only = ON")
    return connection


def connect_postgres(dsn: str) -> psycopg.Connection:
    connection = psycopg.connect(dsn, connect_timeout=5)
    connection.read_only = True
    return connection


def list_tables(connection: Connection) -> list[str]:
    """Tables and views. PostgreSQL names are given as schema.table."""
    if isinstance(connection, sqlite3.Connection):
        query = (
            "SELECT name FROM sqlite_schema WHERE type IN ('table', 'view') "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    else:
        query = (
            "SELECT table_schema || '.' || table_name FROM information_schema.tables "
            "WHERE table_schema NOT IN ('pg_catalog', 'information_schema') ORDER BY 1"
        )
    return [row[0] for row in connection.execute(query).fetchall()]


def get_schema(connection: Connection, table: str) -> list[ColumnInfo]:
    if isinstance(connection, sqlite3.Connection):
        rows = connection.execute("SELECT name, type FROM pragma_table_info(?)", (table,))
    else:
        rows = connection.execute(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position",
            table.split(".", 1),
        )
    return [{"name": name, "type": kind} for name, kind in rows.fetchall()]
