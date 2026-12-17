"""run_sql_query: one read-only query on an uploaded file or a SQLite table, run in the sandbox."""

import json
from pathlib import Path
from typing import NotRequired, TypedDict

import duckdb
import pandas as pd

from backend.data import registry
from backend.data.connections import read_sqlite_table
from backend.data.duckdb_runner import check_select, lookup_alias, run_frame
from backend.data.schema import typed, typed_table
from backend.execution import sandbox
from orchestration.validation.sql_recount import recount

MAX_ROWS = 1000


class SqlQueryInput(TypedDict):
    query: str
    # The source: an uploaded dataset, or a SQLite database file and one of its tables.
    dataset_id: NotRequired[str]
    database: NotRequired[str]
    table: NotRequired[str]
    lookups: NotRequired[dict[str, str]]  # Studio: alias -> dataset id of a linked table


class SqlQueryOutput(TypedDict):
    rows: list
    columns: list
    row_count: int
    recount: NotRequired[dict | None]  # a ValidationResult, or None if not recounted


# What the model is told. It supplies the query only; it never sees or chooses the source.
SPEC = {
    "type": "function",
    "function": {
        "name": "run_sql_query",
        "description": "Run one read-only DuckDB SELECT on the table named data.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
}


def query_file(query: str, path: str, lookups: dict[str, str] | None = None) -> SqlQueryOutput:
    """`lookups` (Studio, linked tables): alias -> the path of a lookup file, which the query sees as a table
    of that name. The same reader is used for them, so a key is typed as it is in the main file."""
    check_select(query)
    # Read by Prism's own reader, so the query sees exactly what the schema describes.
    if lookups:
        rows = {alias: typed_table(Path(file)) for alias, file in lookups.items()}
        result = run_frame(query, typed_table(Path(path)), rows)
        return {
            **_output(result),
            "recount": None,
        }  # a join is not one of the shapes that is recounted
    return _run(query, typed_table(Path(path)))


def _quoted(text: str) -> str:
    return text.replace("'", "''")


def query_parquet_on_disk(
    query: str, path: str, memory_bytes: int, lookups: dict[str, str] | None = None
) -> SqlQueryOutput:
    """For a Parquet file too big to load: DuckDB reads only the columns and row groups the query
    needs, straight from disk, and spills to disk past the memory limit. The pandas recount is not
    done (it would need the whole file in memory), so the answer is not recounted."""
    check_select(query)
    scratch = Path(path).parent / ".prism-duckdb-tmp"
    connection = duckdb.connect()
    try:
        connection.execute(f"SET memory_limit='{max(memory_bytes, 512 * 2**20) // 2**20}MB'")
        # These statements cannot take parameters; both paths come from the registry, not the person.
        connection.execute(f"SET temp_directory = '{_quoted(scratch.as_posix())}'")
        connection.execute(
            f"CREATE VIEW data AS SELECT * FROM read_parquet('{_quoted(Path(path).as_posix())}')"
        )
        allowed = [Path(path).as_posix()]
        for alias, file in (
            lookups or {}
        ).items():  # linked tables: a view with "alias.column" names
            columns = [
                row[0]
                for row in connection.execute(
                    f"DESCRIBE SELECT * FROM read_parquet('{_quoted(Path(file).as_posix())}')"
                ).fetchall()
            ]
            renamed = ", ".join(
                f'"{c.replace(chr(34), chr(34) * 2)}" AS "{lookup_alias(alias)}.{c.replace(chr(34), chr(34) * 2)}"'
                for c in columns
            )
            connection.execute(
                f'CREATE VIEW "{alias}" AS SELECT {renamed} '
                f"FROM read_parquet('{_quoted(Path(file).as_posix())}')"
            )
            allowed.append(Path(file).as_posix())
        # From here the query can read only these files and write only the spill folder.
        listed = ", ".join(f"'{_quoted(a)}'" for a in allowed)
        connection.execute(f"SET allowed_paths = [{listed}]")
        connection.execute(f"SET allowed_directories = ['{_quoted(scratch.as_posix())}']")
        connection.execute("SET enable_external_access = false")
        result = connection.execute(query).df()
    finally:
        connection.close()
    return {**_output(result), "recount": None}


def query_table(query: str, database: str, table: str) -> SqlQueryOutput:
    frame, _ = read_sqlite_table(database, table)
    return _run(query, typed(frame))


def _run(query: str, frame: pd.DataFrame) -> SqlQueryOutput:
    result = run_frame(query, frame)
    return {**_output(result), "recount": recount(query, frame, result)}


def _output(frame: pd.DataFrame) -> SqlQueryOutput:
    shown = frame.head(MAX_ROWS).to_json(
        orient="split", index=False, date_format="iso", double_precision=15, default_handler=str
    )
    return {
        "rows": json.loads(shown)["data"],
        "columns": [str(name) for name in frame.columns],
        "row_count": len(frame),
    }


def run_sql_query(args: SqlQueryInput) -> SqlQueryOutput:
    check_select(args["query"])  # refused here, before a process is started
    if "database" in args:
        return sandbox.run(query_table, args["query"], args["database"], args["table"])["result"]
    record = registry.get(args["dataset_id"])
    if record is None:
        raise LookupError("unknown dataset")
    if args.get("lookups"):
        return sandbox.run(
            query_file, args["query"], record["path"], lookup_paths(args["lookups"])
        )["result"]
    return sandbox.run(query_file, args["query"], record["path"])["result"]


def lookup_paths(lookups: dict[str, str]) -> dict[str, str]:
    """alias -> file path, for the linked tables a Studio query reads. An unknown dataset is an error."""
    found = {}
    for alias, dataset_id in lookups.items():
        record = registry.get(dataset_id)
        if record is None:
            raise LookupError(f"the linked table '{alias}' is not in Prism any more")
        found[lookup_alias(alias)] = record["path"]
    return found
