"""Read-only connections to the user's own databases."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import TypedDict

import pandas as pd
import psycopg

from backend.data.schema import describe, preview_rows, tidy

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


def read_sqlite_table(path: str, table: str) -> tuple[pd.DataFrame, list[str]]:
    """The whole table, and the names of the columns left out because they hold binary data."""
    with closing(connect_sqlite(path)) as connection:
        # Only a name the database itself lists goes into the query, and then quoted.
        if table not in list_tables(connection):
            raise LookupError(f"There is no table named {table} in {Path(path).name}.")
        quoted = '"' + table.replace('"', '""') + '"'
        frame = pd.read_sql_query(f"SELECT * FROM {quoted}", connection)
    binary = [
        bool(frame.iloc[:, i].map(lambda value: isinstance(value, bytes)).any())
        for i in range(frame.shape[1])
    ]
    if all(binary):
        raise ValueError("Every column in this table holds binary data.")
    left_out = [str(name) for name, is_binary in zip(frame.columns, binary) if is_binary]
    return tidy(frame.iloc[:, [i for i, is_binary in enumerate(binary) if not is_binary]]), left_out


def describe_sqlite_table(path: str, table: str, preview: int) -> dict:
    """What the workspace shows about a table: its schema, first rows and left-out columns."""
    frame, left_out = read_sqlite_table(path, table)
    return {
        "schema": describe(frame, Path(path).stat().st_size),
        "preview": preview_rows(frame.head(preview)),
        "left_out": left_out,
    }
