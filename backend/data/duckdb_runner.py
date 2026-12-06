"""Running one read-only query on a table of the user's, in a locked-down in-memory DuckDB."""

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


def run_frame(query: str, frame: pd.DataFrame) -> pd.DataFrame:
    """The result of `query` on `frame`, which the query sees as the table `data`."""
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
        # From here on the query cannot reach files or the network, nor switch that back on.
        connection.execute("SET enable_external_access = false")
        connection.execute("SET lock_configuration = true")
        return connection.execute(query).df()
