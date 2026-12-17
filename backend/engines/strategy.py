"""Picks the engine for a tool, and says why.

DuckDB and pandas are the defaults and are chosen by tool name. Spark is chosen in two cases only:
the person asked for it, or the pandas load of a Parquet file would not fit the memory budget and
Spark is ready. A choice that cannot be honoured says so; nothing switches engines silently.
"""

import copy
import json
from collections import OrderedDict
from dataclasses import dataclass, field, replace
from pathlib import Path

from backend.analytics.ml import memory
from backend.engines import metadata, spark_status
from backend.engines.base import ExecutionEngine
from backend.engines.duckdb_engine import DuckDBEngine
from backend.engines.pandas_engine import PandasEngine
from backend.engines.spark_engine import SparkEngine
from backend.execution.sandbox import ExecutionError

ENGINES: tuple[ExecutionEngine, ...] = (DuckDBEngine(), PandasEngine())
SPARK = SparkEngine()


@dataclass
class Choice:
    engine: ExecutionEngine
    operation: str
    reason: str
    facts: dict = field(default_factory=dict)
    on_disk: bool = False  # DuckDB reads the Parquet file where it is, without loading it

    @property
    def label(self) -> str:
        """The engine name shown to people: duckdb, pandas, spark-local or spark-cluster."""
        return self.engine.label


def _default(tool: str) -> tuple[ExecutionEngine, str]:
    for engine in ENGINES:
        for operation, tools in engine.get_capabilities()["operations"].items():
            if tool in tools:
                return engine, operation
    raise ExecutionError(f"No engine can run {tool}.")


def _spark_operation(tool: str) -> str | None:
    for operation, tools in SPARK.get_capabilities()["operations"].items():
        if tool in tools:
            return operation
    return None


def _file_facts(dataset: dict | None) -> dict:
    """Format, size and (Parquet) rows of the file, or {} for a database table or a missing file."""
    if not dataset or "dataset_id" not in dataset:
        return {}
    from pathlib import Path

    from backend.data import registry

    record = registry.get(dataset["dataset_id"])
    if record is None or not Path(record["path"]).exists():
        return {}
    try:
        return metadata.read(record["path"])
    except (OSError, ValueError) as error:  # an S3 object that cannot be reached
        raise ExecutionError(f"The file's details could not be read: {error}") from None


def _over_budget(facts: dict) -> bool:
    if facts.get("format") != "parquet" or not facts.get("rows"):
        return False
    return memory.estimate(facts["rows"], len(facts["columns"])) > memory.budget()


def pick(tool: str, dataset: dict | None = None, prefer: str = "auto") -> Choice:
    """The engine that will run `tool` on `dataset`, the interface method, and the reason.

    prefer is "auto", "spark" (the person asked for Spark) or "duckdb" (the person switched a
    Spark dashboard back; a file only the cluster can read still goes to the cluster, which is
    an error here).
    """
    engine, operation = _default(tool)
    facts = _file_facts(dataset)
    spark_operation = _spark_operation(tool)
    if facts.get("location") == "s3":  # in the S3 store: only the cluster can read it
        if prefer == "duckdb":
            raise ExecutionError(
                "This file is in the S3 store, which only the Spark cluster reads, so it cannot "
                "be run on DuckDB."
            )
        if spark_operation is None:
            raise ExecutionError(
                "This file is in the S3 store, which only the Spark cluster reads, and the cluster "
                "runs only SQL questions. Use a local file for other analyses."
            )
        ready = spark_status.status()
        if ready["state"] == "missing":
            raise ExecutionError(f"This file needs the Spark cluster. {ready['reason']}")
        return Choice(
            SPARK,
            spark_operation,
            "the file is in the S3 store, which only the Spark cluster reads",
            facts,
        )
    if prefer == "duckdb":
        return Choice(
            engine,
            operation,
            "you switched to DuckDB",
            facts,
            on_disk=(operation == "execute_sql" and _over_budget(facts)),
        )
    if prefer == "spark":
        if spark_operation is None:
            return Choice(
                engine,
                operation,
                f"Spark does not run {tool.replace('_', ' ')}, so {engine.name} did.",
            )
        ready = spark_status.status()
        if ready["state"] == "missing":
            raise ExecutionError(f"Spark was asked for, but it cannot run here. {ready['reason']}")
        return Choice(SPARK, spark_operation, "you asked for Spark", facts)
    if operation == "execute_sql" and _over_budget(facts):
        # DuckDB reads a Parquet file straight from disk, one column at a time, so a file bigger
        # than memory is no problem for SQL; on one computer it is several times faster than Spark.
        return Choice(
            engine,
            operation,
            "DuckDB reads this Parquet file straight from disk, so it does not need to fit in "
            "memory. Tick Run on Spark to use Spark instead",
            facts,
            on_disk=True,
        )
    if spark_operation and _over_budget(facts) and spark_status.available():
        need = memory.estimate(facts["rows"], len(facts["columns"])) / 2**20
        return Choice(
            SPARK,
            spark_operation,
            f"the file would need about {need:,.0f} MB in pandas, more than the "
            f"{memory.budget() / 2**20:,.0f} MB this run may use",
            facts,
        )
    return Choice(engine, operation, "the default engine for this kind of question", facts)


RESULTS: OrderedDict = OrderedDict()  # (file, tool, arguments, engine) -> what it gave
RESULTS_KEPT = 32


def _remembered_key(tool: str, arguments: dict, dataset: dict, choice: Choice) -> tuple | None:
    """What identifies an answer: the same file as it is on disk now, the same tool and arguments,
    the same engine. None when it must be run again (a database table can change; so can
    random())."""
    from backend.data import registry

    record = registry.get(dataset["dataset_id"]) if dataset and "dataset_id" in dataset else None
    if record is None:
        return None
    if tool == "run_sql_query":
        query = arguments["query"]
        if "random" in query.lower() or "now()" in query.lower():
            return None
        asked = " ".join(query.split())
    else:
        asked = json.dumps(arguments, sort_keys=True, default=str)
    try:
        stat = Path(record["path"]).stat()
        linked = []  # a linked table's file is part of the question
        for alias, found in sorted((dataset.get("lookups") or {}).items()):
            there = registry.get(found)
            seen = Path(there["path"]).stat()
            linked.append((alias, there["path"], seen.st_size, seen.st_mtime_ns))
    except (OSError, TypeError):
        return None
    return (record["path"], stat.st_size, stat.st_mtime_ns, tool, asked, choice.label, *linked)


def run(tool: str, arguments: dict, dataset: dict, prefer: str = "auto") -> tuple[dict, Choice]:
    choice = pick(tool, dataset, prefer)
    engine = choice.engine
    try:
        key = _remembered_key(tool, arguments, dataset, choice)
        if key in RESULTS:
            RESULTS.move_to_end(key)
            again = replace(
                choice,
                reason=f"{choice.reason}. Same question on the same unchanged file as earlier: "
                "the result was kept",
            )
            return copy.deepcopy(RESULTS[key]), again
        if choice.operation == "execute_sql":
            read = engine.execute_sql_on_disk if choice.on_disk else engine.execute_sql
            output = read(arguments["query"], dataset)
        else:
            output = getattr(engine, choice.operation)(dataset, {**arguments, "tool": tool})
        if key is not None:
            RESULTS[key] = copy.deepcopy(output)
            if len(RESULTS) > RESULTS_KEPT:
                RESULTS.popitem(last=False)
        return output, choice
    except Exception as error:
        error.choice = choice  # so that a failure still says which engine tried
        raise
