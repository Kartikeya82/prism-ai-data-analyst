"""Looking inside a database: its tables and their columns. Nothing is stored, so no password is."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal

import psycopg
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.data import connections
from backend.execution import sandbox

PREVIEW_ROWS = 100

router = APIRouter()


class ConnectionRequest(BaseModel):
    kind: Literal["sqlite", "postgres"]
    target: str  # a file path, or a PostgreSQL connection string


class TableRequest(BaseModel):
    path: str
    table: str


def _describe(connection: connections.Connection) -> list[dict]:
    with closing(connection):
        return [
            {"name": table, "columns": connections.get_schema(connection, table)}
            for table in connections.list_tables(connection)
        ]


def _open_failure(error: Exception, path: str) -> HTTPException:
    if isinstance(error, FileNotFoundError):
        return HTTPException(404, f"There is no file at {path}")
    return HTTPException(422, f"Could not open {Path(path).name} as a SQLite database: {error}")


def describe_table(path: str, table: str) -> dict:
    """One SQLite table as the workspace shows it. The whole table is read, in the sandbox."""
    name = Path(path).name
    try:
        with closing(connections.connect_sqlite(path)) as connection:
            tables = connections.list_tables(connection)
    except (FileNotFoundError, sqlite3.Error) as error:
        raise _open_failure(error, path) from None
    if table not in tables:
        raise HTTPException(404, f"There is no table named {table} in {name}.")
    file = str(Path(path).resolve())
    try:
        found = sandbox.run(connections.describe_sqlite_table, file, table, PREVIEW_ROWS)["result"]
    except sandbox.ExecutionError as error:
        reason = str(error).removeprefix("ValueError: ")
        raise HTTPException(422, f"Could not read {table}: {reason}") from None
    return {
        "name": table,
        "database": {"path": file, "name": name, "table": table, "left_out": found["left_out"]},
        "schema": found["schema"],
        "preview": found["preview"],
    }


@router.post("/connections/sqlite/table")
def open_table(request: TableRequest):
    return describe_table(request.path, request.table)


@router.post("/connections")
def inspect(request: ConnectionRequest):
    if request.kind == "sqlite":
        name = Path(request.target).name
        try:
            tables = _describe(connections.connect_sqlite(request.target))
        except (FileNotFoundError, sqlite3.Error) as error:
            raise _open_failure(error, request.target) from None
    else:
        try:
            connection = connections.connect_postgres(request.target)
            name = connection.info.dbname
            tables = _describe(connection)
        except psycopg.ProgrammingError:
            # This message can quote the connection string, password included.
            raise HTTPException(422, "That is not a PostgreSQL connection string.") from None
        except psycopg.Error as error:
            raise HTTPException(422, f"Could not connect to PostgreSQL: {error}") from None
    return {"kind": request.kind, "name": name, "tables": tables}
