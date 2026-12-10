"""Timed runs of Prism's engines on files of three sizes, written to a JSON file and to MLflow.

    python -m benchmarks.run --make           # make the 10 MB and 1 GB files once (about 2 minutes)
    python -m benchmarks.run                  # time everything that fits the file (about an hour)
    python -m benchmarks.run --sizes small    # one size
    python -m benchmarks.run --engines duckdb pandas   # skip Spark

Every operation goes through `strategy.run`, the same path an answer takes, so what is timed is what
a person waits for: the engine's choice, the file read, the sandbox, the tool. The model's own time
is not in it (benchmarks/answers.py measures whole answers). The result cache is emptied before each
run. Results that are refused or fail are recorded as such, with the reason.

Numbers depend on the machine; the file records it. The baseline in benchmarks/baseline.json is the
one a later run is compared with (benchmarks/guard.py).
"""

import argparse
import json
import os
import platform
import statistics
import sys
import tempfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.data import registry  # noqa: E402
from backend.data.register import parquet_schema  # noqa: E402
from backend.db import sqlite  # noqa: E402
from orchestration.tracking import mlflow_logger  # noqa: E402

REAL_STORE = mlflow_logger.STORE  # read before the registry is pointed at a temporary folder
FOLDER = Path(os.environ.get("PRISM_BENCH_DIR", "D:/prism-big"))
ROWS = {"small": 2_300_000, "medium": 230_000_000}  # about 10 MB and 1 GB as Parquet
FILES = {
    "small": FOLDER / "bench_10mb.parquet",
    "medium": FOLDER / "bench_1gb.parquet",
    "large": FOLDER / "orders_15gb.parquet",
}
REPEATS = {"small": 3, "medium": 3, "large": 1}
EXPERIMENT = "prism-benchmarks"

# (name, tool, arguments, engines it is timed on). "default" is what Prism chooses; "spark" is the
# person ticking Run on Spark. A tool Spark does not run falls back to the default and says so.
GROUP = (
    'SELECT "region", COUNT(*) AS n, SUM("amount") AS total, AVG("amount") AS mean '
    'FROM data GROUP BY "region" ORDER BY total DESC'
)
FILTER = 'SELECT AVG("amount") AS mean FROM data WHERE "qty" >= 5 AND "region" = \'east\''
OPERATIONS = [
    ("sql_group_by", "run_sql_query", {"query": GROUP}, ("default", "spark")),
    ("sql_filtered_average", "run_sql_query", {"query": FILTER}, ("default", "spark")),
    ("describe", "describe_dataset", {}, ("default",)),
    ("correlation_matrix", "compute_correlation_matrix", {}, ("default",)),
    (
        "classifier",
        "train_classifier",
        {"target": "region", "model": "Random forest"},
        ("default", "spark"),
    ),
]
# Not timed: on 230 million rows and up, Spark's classifier trains on every row (hours), and pandas
# cannot load the file at all.
SKIP = {
    ("medium", "classifier"),
    ("large", "describe"),
    ("large", "correlation_matrix"),
    ("large", "classifier"),
}


def machine() -> dict:
    import psutil

    return {
        "cpu_count": os.cpu_count(),
        "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "spark_cores": os.environ.get("PRISM_SPARK_CORES", "2"),
        "spark_memory": os.environ.get("PRISM_SPARK_MEMORY", "2g"),
    }


def make() -> None:
    from scripts.make_big_parquet import write

    for size, rows in ROWS.items():
        if FILES[size].exists():
            print(f"{size}: exists, {FILES[size].stat().st_size / 2**20:,.0f} MB")
            continue
        began = time.perf_counter()
        write(FILES[size], rows)
        print(
            f"{size}: {FILES[size].stat().st_size / 2**20:,.0f} MB in "
            f"{time.perf_counter() - began:.0f} s"
        )


def register(path: Path) -> str:
    dataset_id = uuid.uuid4().hex
    registry.add(dataset_id, path.name, path, parquet_schema(path))
    return dataset_id


def once(tool: str, arguments: dict, dataset_id: str, prefer: str) -> dict:
    from backend.engines import strategy

    strategy.RESULTS.clear()
    began = time.perf_counter()
    try:
        _, choice = strategy.run(tool, arguments, {"dataset_id": dataset_id}, prefer)
    except Exception as error:
        tried = getattr(error, "choice", None)
        return {
            "seconds": round(time.perf_counter() - began, 2),
            "engine": tried.label if tried else None,
            "error": " ".join(str(error).split())[:160],
        }
    return {
        "seconds": round(time.perf_counter() - began, 2),
        "engine": choice.label,
        "reason": choice.reason,
    }


def measure(sizes: list[str], engines: set[str], only: set[str]) -> list[dict]:
    rows = []
    spark_ready = None
    for size in sizes:
        path = FILES[size]
        if not path.exists():
            print(f"{size}: {path} is missing; run with --make", flush=True)
            continue
        dataset_id = register(path)
        megabytes = round(path.stat().st_size / 2**20)
        for name, tool, arguments, wanted in OPERATIONS:
            if (size, name) in SKIP or (only and name not in only):
                continue
            for which in wanted:
                if which == "spark" and "spark" not in engines:
                    continue
                if which == "default" and not engines - {"spark"}:
                    continue
                if which == "spark" and spark_ready is None:
                    began = time.perf_counter()
                    first = once(
                        "run_sql_query",
                        {"query": "SELECT 1 AS one FROM data LIMIT 1"},
                        dataset_id,
                        "spark",
                    )
                    spark_ready = {"start_seconds": round(time.perf_counter() - began, 1), **first}
                    print(f"spark start: {spark_ready}", flush=True)
                runs = [
                    once(tool, arguments, dataset_id, "spark" if which == "spark" else "auto")
                    for _ in range(1 if name == "classifier" else REPEATS[size])
                ]
                good = [r["seconds"] for r in runs if "error" not in r]
                row = {
                    "size": size,
                    "megabytes": megabytes,
                    "operation": name,
                    "asked": which,
                    "engine": runs[0]["engine"],
                    "first_seconds": runs[0]["seconds"],
                    "median_seconds": round(statistics.median(good), 2) if good else None,
                    "runs": [r["seconds"] for r in runs],
                    "error": runs[0].get("error"),
                    "reason": runs[0].get("reason"),
                }
                rows.append(row)
                print(
                    f"{size:6} {name:22} {which:8} -> {row['engine']}: first "
                    f"{row['first_seconds']} s, median {row['median_seconds']} s"
                    + (f"  [{row['error']}]" if row["error"] else ""),
                    flush=True,
                )
    if spark_ready:
        rows.append({"operation": "spark_session_start", **spark_ready})
    return rows


def log(rows: list[dict], info: dict) -> None:
    from mlflow import MlflowClient

    REAL_STORE.mkdir(parents=True, exist_ok=True)
    client = MlflowClient(tracking_uri=mlflow_logger.uri(REAL_STORE))
    found = client.get_experiment_by_name(EXPERIMENT)
    experiment = (
        found.experiment_id
        if found
        else client.create_experiment(EXPERIMENT, (REAL_STORE / "artifacts").resolve().as_uri())
    )
    run = client.create_run(experiment, tags={"mlflow.runName": time.strftime("%Y-%m-%d %H:%M")})
    for key, value in info.items():
        client.log_param(run.info.run_id, key, value)
    for row in rows:
        if row.get("median_seconds") is not None and "size" in row:
            label = f"{row['size']}.{row['operation']}.{row['engine']}"
            client.log_metric(run.info.run_id, label.replace(" ", "_"), row["median_seconds"])
    client.set_terminated(run.info.run_id)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--make", action="store_true")
    parser.add_argument("--sizes", nargs="+", default=["small", "medium", "large"], choices=FILES)
    parser.add_argument("--engines", nargs="+", default=["duckdb", "pandas", "spark"])
    parser.add_argument("--operations", nargs="+", choices=[o[0] for o in OPERATIONS])
    parser.add_argument("--out", default=str(ROOT / "benchmarks" / "baseline.json"))
    args = parser.parse_args()
    if args.make:
        make()
        return
    sqlite.STORE = Path(tempfile.mkdtemp(prefix="prism-bench-"))
    rows = measure(args.sizes, set(args.engines), set(args.operations or []))
    info = {**machine(), "date": time.strftime("%Y-%m-%d")}
    Path(args.out).write_text(json.dumps({"machine": info, "results": rows}, indent=2) + "\n")
    log(rows, info)
    print(f"written to {args.out} and to MLflow experiment {EXPERIMENT}")


if __name__ == "__main__":
    main()
