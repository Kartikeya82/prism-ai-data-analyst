"""Picks the engine for a tool from what each engine says it can run.

With DuckDB and pandas only, the pick is by tool name. Routing on file metadata, memory and
location (Stage 2) will extend `pick`; nothing switches engines silently.
"""

from backend.engines.base import ExecutionEngine
from backend.engines.duckdb_engine import DuckDBEngine
from backend.engines.pandas_engine import PandasEngine
from backend.execution.sandbox import ExecutionError

ENGINES: tuple[ExecutionEngine, ...] = (DuckDBEngine(), PandasEngine())


def pick(tool: str) -> tuple[ExecutionEngine, str]:
    """The first engine that can run `tool`, and the interface method that runs it."""
    for engine in ENGINES:
        for operation, tools in engine.get_capabilities()["operations"].items():
            if tool in tools:
                return engine, operation
    raise ExecutionError(f"No engine can run {tool}.")


def run(tool: str, arguments: dict, dataset: dict) -> dict:
    engine, operation = pick(tool)
    if operation == "execute_sql":
        return engine.execute_sql(arguments["query"], dataset)
    return getattr(engine, operation)(dataset, {**arguments, "tool": tool})
