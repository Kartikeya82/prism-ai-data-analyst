"""Spark in local mode: runs SQL questions on a Parquet file that would not fit in memory as a
pandas table. pyspark is imported only when a query reaches here (Spark never loads otherwise).

The query sees the file as the table `data`. Results are cut to 1,000 rows like the DuckDB path.
Training on Spark (MLlib) is Week 6.
"""

import functools
import json
import os
import threading
import time
from pathlib import Path

from dotenv import load_dotenv

from backend.data import registry
from backend.data.duckdb_runner import check_select
from backend.engines import metadata, spark_status, sql_subset
from backend.engines.base import ExecutionEngine
from backend.execution.sandbox import ExecutionError

load_dotenv()  # the limits below are read once, so .env must already be loaded
MAX_ROWS = 1000
SECONDS = int(os.environ.get("PRISM_SPARK_SECONDS", "60"))
IDLE_SECONDS = int(os.environ.get("PRISM_SPARK_IDLE", "600"))  # 0 keeps the session until exit

_session = None
_lock = threading.Lock()
_running = 0  # questions using the session now
_idle: threading.Timer | None = None


def _spark():
    """One local session per backend process, started on first use."""
    global _session
    with _lock:
        if _session is not None:
            return _session
        found = spark_status.status()
        if found["state"] == "missing":
            raise ExecutionError(found["reason"])
        spark_status.set_state("starting")
        try:
            import pyspark
            from pyspark.sql import SparkSession

            if remote():  # Spark Connect to the cluster in Docker: a client only, no local Java
                _session = SparkSession.builder.remote(remote()).getOrCreate()
                spark_status.set_state("ready")
                return _session
            java = spark_status._found["java"]
            os.environ["JAVA_HOME"] = str(Path(java).parent.parent)
            # The pip package carries its own Spark; another install named by SPARK_HOME would be a
            # different version.
            os.environ["SPARK_HOME"] = str(Path(pyspark.__file__).parent)

            _session = (
                SparkSession.builder.master(
                    f"local[{int(os.environ.get('PRISM_SPARK_CORES', '2'))}]"
                )
                .appName("prism")
                .config("spark.driver.memory", os.environ.get("PRISM_SPARK_MEMORY", "2g"))
                .config("spark.sql.ansi.enabled", "true")
                .config("spark.sql.ansi.doubleQuotedIdentifiers", "true")
                .config("spark.sql.session.timeZone", "UTC")
                .config(
                    "spark.sql.shuffle.partitions", "8"
                )  # 200 would be a task each on small tables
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


def stop_if_idle() -> None:
    """Closes the local session and its Java process, so their memory is given back. The next Spark
    question starts a new one. A cluster's session holds nothing here and is left alone."""
    global _session
    with _lock:
        if _running or _session is None or remote():
            return
        from pyspark import SparkContext

        _session.stop()
        gateway = SparkContext._gateway
        if gateway is not None:  # stop() alone leaves the Java process, and its memory, running
            gateway.shutdown()
            if getattr(gateway, "proc", None) is not None:
                gateway.proc.stdin.close()
                gateway.proc.wait(30)
        SparkContext._gateway = SparkContext._jvm = None
        _session = None
        spark_status.set_state("off")


def _kept(method):
    """The session is not closed while a question runs on it; the idle clock starts afterwards."""

    @functools.wraps(method)
    def use(*args, **kwargs):
        global _running, _idle
        with _lock:
            _running += 1
            if _idle is not None:
                _idle.cancel()
        try:
            return method(*args, **kwargs)
        finally:
            with _lock:
                _running -= 1
                if not _running and IDLE_SECONDS and _session is not None:
                    _idle = threading.Timer(IDLE_SECONDS, stop_if_idle)
                    _idle.daemon = True
                    _idle.start()

    return use


def remote() -> str | None:
    """The Spark Connect address of the cluster (PRISM_SPARK_REMOTE), or None for local mode."""
    return os.environ.get("PRISM_SPARK_REMOTE") or None


def _path(dataset: dict) -> str:
    """Where Spark reads the file: a local path, or the s3a:// address of an object in the S3 store (which
    only the cluster can reach)."""
    record = registry.get(dataset.get("dataset_id", ""))
    if record is None or not Path(record["path"]).exists():
        raise ExecutionError("Spark reads an uploaded Parquet file; this source is not one.")
    path = Path(record["path"])
    if path.suffix == ".s3":
        if not remote():
            raise ExecutionError(
                "This file is in the S3 store, which only the Spark cluster reads: start it "
                "(docker compose --profile spark up -d) and set PRISM_SPARK_REMOTE in .env."
            )
        return path.read_text(encoding="utf-8").strip().replace("s3://", "s3a://")
    if path.suffix.lower() != ".parquet":
        raise ExecutionError("Spark reads Parquet files only; this file is not Parquet.")
    if remote():
        raise ExecutionError(
            "The Spark cluster cannot see files on this computer. Upload the file to the S3 store "
            "(scripts/upload_to_s3.py) and register its s3:// address."
        )
    return path.as_posix()


class SparkEngine(ExecutionEngine):
    name = "spark"

    @property
    def label(self) -> str:
        return "spark-cluster" if remote() else "spark-local"

    def profile(self, dataset: dict, options: dict) -> dict:
        raise ExecutionError("Profiling runs on the pandas engine.")

    @_kept
    def execute_sql(self, query: str, dataset: dict) -> dict:
        check_select(query)
        path = _path(dataset)
        lookups = dataset.get("lookups") or {}
        lookup_paths = {alias: _path({"dataset_id": found}) for alias, found in lookups.items()}
        try:
            nullable = set(metadata.read(registry.get(dataset["dataset_id"])["path"])["nullable"])
            for alias, found in lookups.items():
                nullable |= {
                    f"{alias}.{c}" for c in metadata.read(registry.get(found)["path"])["nullable"]
                }
            sql_subset.check(query, nullable, frozenset(lookups) if lookups else None)
        except sql_subset.Unsupported as error:
            raise ExecutionError(
                f"Spark cannot run this query with the same result as DuckDB: {error}. "
                "Untick Run on Spark, or rephrase."
            ) from None
        spark = _spark()
        tag = f"prism-{threading.get_ident()}-{time.time_ns()}"
        if remote():  # Spark Connect has no SparkContext: queries are stopped by tag
            spark.addTag(tag)
            stop = (spark.interruptTag, [tag])
        else:  # a tag on the local session breaks MLlib closures later, so use a job group
            spark.sparkContext.setJobGroup(tag, query[:100], interruptOnCancel=True)
            stop = (spark.sparkContext.cancelJobGroup, [tag])
        timer = threading.Timer(SECONDS, *stop)
        timer.start()
        try:
            spark.read.parquet(path).createOrReplaceTempView("data")
            for alias, where in lookup_paths.items():  # linked tables: columns named "alias.column"
                rows = spark.read.parquet(where)
                rows.toDF(*[f"{alias}.{c}" for c in rows.columns]).createOrReplaceTempView(alias)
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
            if remote():
                spark.removeTag(tag)
            else:
                spark.sparkContext.setLocalProperty("spark.jobGroup.id", None)
        return {
            "rows": json.loads(shown)["data"],
            "columns": [str(n) for n in table.column_names],
            "row_count": count,
            "recount": None,
        }

    def transform(self, dataset: dict, operations: dict) -> dict:
        raise ExecutionError("Data preparation runs on the pandas engine.")

    @_kept
    def train_model(self, dataset: dict, config: dict) -> dict:
        """train_classifier on MLlib: logistic regression and random forest, checked against
        scikit-learn on a sample (see spark_classifier.py)."""
        from backend.analytics.charts import model_charts
        from backend.analytics.ml import spark_classifier
        from backend.analytics.validation import verifier
        from backend.analytics.validation.spark_verifier import verify_spark_classifier

        if config["tool"] != "train_classifier":
            raise ExecutionError("Spark trains classifiers only; other models run on pandas.")
        if config["model"] not in spark_classifier.MODELS:
            raise ExecutionError(
                f"Spark offers {' and '.join(spark_classifier.MODELS)}; {config['model']} runs on pandas."
            )
        path = _path(dataset)
        spark = _spark()
        kinds = {
            c["name"]: c["type"] for c in registry.get(dataset["dataset_id"])["schema"]["columns"]
        }
        try:
            output, sample = spark_classifier.train(
                spark.read.parquet(path),
                config["target"],
                config.get("features"),
                config.get("task"),
                config["model"],
                kinds,
            )
        except ValueError as error:
            raise ExecutionError(str(error)) from None
        output["validation"] = verify_spark_classifier(sample, output)
        chart = model_charts.comparison_chart(output["models"], output["metric"])
        output["charts"] = [
            {**chart, "validation": verifier.verify_comparison_chart(output, chart)}
        ]
        return output

    def get_capabilities(self) -> dict:
        operations = {"execute_sql": frozenset({"run_sql_query"})}
        if not remote():  # MLlib does not run through Spark Connect (tried: the server rejects it)
            operations["train_model"] = frozenset({"train_classifier"})
        return {"engine": self.name, "operations": operations}
