"""Running one read-only query on a table of the user's, in a locked-down in-memory DuckDB."""

import re
from pathlib import Path

import duckdb
import pandas as pd

from backend.data.schema import typed_table

TABLE = "data"


class UnsafeQuery(ValueError):
    pass


def check_select(query: str) -> None:
    statements = duckdb.extract_statements(query)
    if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
        raise UnsafeQuery("Only a single SELECT query can be run.")


def run_sql(query: str, file_path: str) -> pd.DataFrame:
    """The result of `query` on the file, which the query sees as the table `data`."""
    check_select(query)
    # Read by Prism's own reader, so the query sees exactly what the schema describes.
    return run_frame(query, typed_table(Path(file_path)))


def lookup_alias(alias: str) -> str:
    """A linked table's name in SQL; it is written into a statement, so only a plain one is accepted."""
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", alias) or alias == TABLE:
        raise UnsafeQuery(f"'{alias}' is not a name a linked table can have.")
    return alias


def prefixed(frame: pd.DataFrame, alias: str) -> pd.DataFrame:
    """A linked table's rows with each column named `alias.column`, so that none can clash with a column of the
    main table and a query names a lookup column as "alias.column"."""
    return frame.rename(columns={c: f"{alias}.{c}" for c in frame.columns})


def run_frame(
    query: str, frame: pd.DataFrame, lookups: dict[str, pd.DataFrame] | None = None
) -> pd.DataFrame:
    """The result of `query` on `frame`, which the query sees as the table `data`, and on each linked table
    in `lookups` (alias -> rows), which it sees as a table of that name with columns "alias.column".
    """
    check_select(query)
    config = {
        # Few threads: each reserves address space, which the sandbox's memory limit counts.
        "threads": 4,
        "async_threads": 4,
        "autoload_known_extensions": False,
        "autoinstall_known_extensions": False,
        "python_enable_replacements": False,
    }
    with duckdb.connect(":memory:", config=config) as connection:
        connection.register("source", frame)
        connection.execute(f"CREATE TABLE {TABLE} AS SELECT * FROM source")
        connection.unregister("source")
        for alias, rows in (lookups or {}).items():
            connection.register("lookup_rows", prefixed(rows, lookup_alias(alias)))
            connection.execute(f'CREATE TABLE "{alias}" AS SELECT * FROM lookup_rows')
            connection.unregister("lookup_rows")
        # From here on the query cannot reach files or the network, nor switch that back on.
        connection.execute("SET enable_external_access = false")
        connection.execute("SET lock_configuration = true")
        return connection.execute(query).df()
