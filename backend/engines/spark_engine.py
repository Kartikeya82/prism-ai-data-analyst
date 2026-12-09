"""Spark in local mode: runs SQL questions on a Parquet file that would not fit in memory as a
pandas table. pyspark is imported only when a query reaches here (Spark never loads otherwise).

The query sees the file as the table `data`. Results are cut to 1,000 rows like the DuckDB path.
Training on Spark (MLlib) is Week 6.
"""

import json
import os
import threading
from pathlib import Path

from backend.data import registry
from backend.data.duckdb_runner import check_select
from backend.engines import metadata, spark_status, sql_subset
from backend.engines.base import ExecutionEngine
from backend.execution.sandbox import ExecutionError

MAX_ROWS = 1000
SECONDS = 60

_session = None
_lock = threading.Lock()


def _spark():
    """One local session per backend process, started on first use."""
    global _session
    with _lock:
        if _session is not None:
            return _session
        found = spark_status.status()
        if found["state"] == "missing":
            raise ExecutionError(found["reason"])
        java = spark_status._found["java"]
        os.environ["JAVA_HOME"] = str(Path(java).parent.parent)
        spark_status.set_state("starting")
        try:
            import pyspark
            from pyspark.sql import SparkSession

            # The pip package carries its own Spark; another install named by SPARK_HOME would be a
            # different version.
            os.environ["SPARK_HOME"] = str(Path(pyspark.__file__).parent)

            _session = (
                SparkSession.builder.master("local[2]")
                .appName("prism")
                .config("spark.driver.memory", os.environ.get("PRISM_SPARK_MEMORY", "2g"))
                .config("spark.sql.ansi.enabled", "true")
                .config("spark.sql.ansi.doubleQuotedIdentifiers", "true")
                .config("spark.sql.session.timeZone", "UTC")
                .config("spark.sql.runSQLOnFiles", "false")
                .config("spark.ui.enabled", "false")
                .getOrCreate()
            )
            _session.sparkContext.setLogLevel("ERROR")
        except Exception as error:
            spark_status.set_state("failed", f"Spark could not start: {error}")
            raise ExecutionError(f"Spark could not start: {error}") from None
        spark_status.set_state("ready")
        return _session


def _path(dataset: dict) -> Path:
    record = registry.get(dataset.get("dataset_id", ""))
    if record is None or not Path(record["path"]).exists():
        raise ExecutionError("Spark reads an uploaded Parquet file; this source is not one.")
    if Path(record["path"]).suffix.lower() != ".parquet":
        raise ExecutionError("Spark reads Parquet files only; this file is not Parquet.")
    return Path(record["path"])


class SparkEngine(ExecutionEngine):
    name = "spark"
    label = "spark-local"  # "spark-cluster" when PRISM_SPARK_REMOTE is set (Week 6)

    def profile(self, dataset: dict, options: dict) -> dict:
        raise ExecutionError("Profiling runs on the pandas engine.")

    def execute_sql(self, query: str, dataset: dict) -> dict:
        check_select(query)
        path = _path(dataset)
        try:
            sql_subset.check(query, metadata.read(path)["nullable"])
        except sql_subset.Unsupported as error:
            raise ExecutionError(
                f"Spark cannot run this query with the same result as DuckDB: {error}. "
                "Untick Run on Spark, or rephrase."
            ) from None
        spark = _spark()
        group = f"prism-{threading.get_ident()}"
        spark.sparkContext.setJobGroup(group, query[:100], interruptOnCancel=True)
        timer = threading.Timer(SECONDS, spark.sparkContext.cancelJobGroup, [group])
        timer.start()
        try:
            spark.read.parquet(path.as_posix()).createOrReplaceTempView("data")
            frame = spark.sql(query)
            table = frame.limit(MAX_ROWS + 1).toArrow()
            count = table.num_rows
            if count > MAX_ROWS:
                count = frame.count()
            shown = (
                table.slice(0, MAX_ROWS)
                .to_pandas()
                .to_json(
                    orient="split",
                    index=False,
                    date_format="iso",
                    double_precision=15,
                    default_handler=str,
                )
            )
        except Exception as error:
            reason = str(error).split("\n")[0]
            if not timer.is_alive():
                reason = f"Spark stopped the query after {SECONDS} seconds."
            raise ExecutionError(reason) from None
        finally:
            timer.cancel()
        return {
            "rows": json.loads(shown)["data"],
            "columns": [str(n) for n in table.column_names],
            "row_count": count,
            "recount": None,
        }

    def transform(self, dataset: dict, operations: dict) -> dict:
        raise ExecutionError("Data preparation runs on the pandas engine.")

    def train_model(self, dataset: dict, config: dict) -> dict:
        raise ExecutionError("Spark does not train models yet.")

    def get_capabilities(self) -> dict:
        return {"engine": self.name, "operations": {"execute_sql": frozenset({"run_sql_query"})}}
