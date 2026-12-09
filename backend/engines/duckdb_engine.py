"""DuckDB: runs SQL questions on Prism's typed reading of the file (user's choice, Phase 1)."""

import duckdb

from backend.engines.base import ExecutionEngine, run_tool
from backend.execution.sandbox import ExecutionError


class DuckDBEngine(ExecutionEngine):
    name = "duckdb"

    def profile(self, dataset: dict, options: dict) -> dict:
        raise ExecutionError("Profiling runs on the pandas engine.")

    def execute_sql(self, query: str, dataset: dict) -> dict:
        try:
            return run_tool("run_sql_query", {"query": query}, dataset)
        except duckdb.Error as error:
            # Same text as before, so the answer shows the same message.
            raise ExecutionError(str(error)) from None

    def transform(self, dataset: dict, operations: dict) -> dict:
        raise ExecutionError("Data preparation runs on the pandas engine.")

    def train_model(self, dataset: dict, config: dict) -> dict:
        raise ExecutionError("Models are trained on the pandas engine.")

    def get_capabilities(self) -> dict:
        return {"engine": self.name, "operations": {"execute_sql": frozenset({"run_sql_query"})}}
