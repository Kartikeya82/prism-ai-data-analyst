"""run_sql_query: one read-only query on an uploaded file, run in the sandbox."""

import json
from typing import TypedDict

from backend.data import registry
from backend.data.duckdb_runner import check_select, run_sql
from backend.execution import sandbox

MAX_ROWS = 1000


class SqlQueryInput(TypedDict):
    query: str
    dataset_id: str


class SqlQueryOutput(TypedDict):
    rows: list
    columns: list
    row_count: int


# What the model is told. It supplies the query only; it never sees or chooses a dataset_id.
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


def query_file(query: str, path: str) -> SqlQueryOutput:
    frame = run_sql(query, path)
    shown = frame.head(MAX_ROWS).to_json(
        orient="split", index=False, date_format="iso", double_precision=15, default_handler=str
    )
    return {
        "rows": json.loads(shown)["data"],
        "columns": [str(name) for name in frame.columns],
        "row_count": len(frame),
    }


def run_sql_query(args: SqlQueryInput) -> SqlQueryOutput:
    record = registry.get(args["dataset_id"])
    if record is None:
        raise LookupError("unknown dataset")
    check_select(args["query"])  # refused here, before a process is started
    return sandbox.run(query_file, args["query"], record["path"])["result"]
