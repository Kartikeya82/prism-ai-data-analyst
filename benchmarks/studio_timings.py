"""How long Prism Studio takes on the 1 GB benchmark file (230 million rows): building the starter
dashboard, then running it cold, again (every query answered from the cache), and with a filter.

    python -m benchmarks.studio_timings              # writes benchmarks/studio_timings.json
    python -m benchmarks.studio_timings --file D:/prism-big/bench_10mb.parquet

Each run goes through `runner.execute`, the same path a person's run takes, with the engine strategy
choosing as it always does. The file is read where it is; the registry is a temporary folder.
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
from backend.engines import strategy  # noqa: E402
from backend.studio import profile, runner, starter  # noqa: E402
from backend.studio import state as states  # noqa: E402
from backend.studio.spec import parse  # noqa: E402

DEFAULT = Path(os.environ.get("PRISM_BENCH_DIR", "D:/prism-big")) / "bench_1gb.parquet"
OUT = ROOT / "benchmarks" / "studio_timings.json"
REPEATS = 3


def timed(function):
    began = time.perf_counter()
    result = function()
    return round(time.perf_counter() - began, 2), result


def main() -> None:
    import psutil

    arguments = argparse.ArgumentParser()
    arguments.add_argument("--file", type=Path, default=DEFAULT)
    path = arguments.parse_args().file
    sqlite.STORE = Path(tempfile.mkdtemp(prefix="prism-studio-bench-"))
    dataset_id = uuid.uuid4().hex
    registry.add(dataset_id, path.name, path, parquet_schema(path))
    record = registry.get(dataset_id)
    version, source = registry.version_id(record), {"dataset_id": dataset_id}
    engine = strategy.pick("run_sql_query", source).label

    seconds, data = timed(lambda: profile.build(dataset_id))
    result = {
        "file": path.name,
        "rows": record["schema"]["row_count"],
        "engine": engine,
        "profile_seconds": seconds,
    }
    dataset = {
        "dataset_id": dataset_id,
        "version": version,
        "columns": [{"name": c["name"], "type": c["type"]} for c in record["schema"]["columns"]],
    }
    spec = parse(starter.build(dataset, data))
    result["tiles"] = len(spec.tiles)

    def run(state):
        strategy.RESULTS.clear()
        return timed(lambda: runner.execute(spec, state, source, version, engine))

    cold, first = run(states.DashboardState())
    result["first_run_seconds"] = cold
    result["first_run_queries"] = first["queries"]
    result["first_run_planned"] = first["planned"]
    result["levels"] = {t["tile_id"]: t.get("level") for t in first["tiles"].values()}
    result["failed"] = [t["tile_id"] for t in first["tiles"].values() if t["status"] != "done"]
    again, second = timed(
        lambda: runner.execute(spec, states.DashboardState(), source, version, engine)
    )
    result["repeat_run_seconds"] = again
    result["repeat_run_queries"] = second["queries"]
    category = next((f for f in spec.filters if f.kind == "category"), None)
    if category:
        value = next(
            c["values"][0]
            for c in data["columns"]
            if c["name"] == category.field and c.get("values")
        )
        filtered = states.DashboardState(filters={category.id: [value]})
        runs = []
        for _ in range(REPEATS):
            runner._CACHE.clear()
            seconds, done = run(filtered)
            runs.append(seconds)
        result["filtered_run_seconds"] = {
            "runs": runs,
            "median": statistics.median(runs),
            "filter": f"{category.field} = {value}",
        }
    result["machine"] = {
        "cpu_count": os.cpu_count(),
        "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
        "platform": platform.platform(),
    }
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
