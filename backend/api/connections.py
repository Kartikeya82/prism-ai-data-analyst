"""Looking inside a database: its tables and their columns. Nothing is stored, so no password is."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal

import psycopg
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.data import connections

router = APIRouter()


class ConnectionRequest(BaseModel):
    kind: Literal["sqlite", "postgres"]
    target: str  # a file path, or a PostgreSQL connection string


def _describe(connection: connections.Connection) -> list[dict]:
    with closing(connection):
        return [
            {"name": table, "columns": connections.get_schema(connection, table)}
            for table in connections.list_tables(connection)
        ]


@router.post("/connections")
def inspect(request: ConnectionRequest):
    if request.kind == "sqlite":
        name = Path(request.target).name
        try:
            tables = _describe(connections.connect_sqlite(request.target))
        except FileNotFoundError:
            raise HTTPException(404, f"There is no file at {request.target}") from None
        except sqlite3.Error as error:
            raise HTTPException(
                422, f"Could not open {name} as a SQLite database: {error}"
            ) from None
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
