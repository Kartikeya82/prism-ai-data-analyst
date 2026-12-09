"""Stage 2 Week 5: a Parquet file larger than the Spark heap is registered by path and queried.

The file is about 300 MB compressed (70 million rows, over 2 GB as a table) and the session gets a
512 MB heap, so Spark must stream it. Run in a fresh process, since a session's memory is fixed when
it starts. DuckDB reading the same file directly gives the figures to compare.
"""

import json
import subprocess
import sys
import time

import duckdb
import pytest
from fastapi.testclient import TestClient

from backend.engines import spark_status
from scripts.make_big_parquet import write

pytestmark = pytest.mark.spark
if not spark_status.available():
    pytest.skip(spark_status.status()["reason"], allow_module_level=True)

ROWS = 70_000_000
QUERY = "SELECT region, COUNT(*) AS n, SUM(qty) AS units, AVG(amount) AS mean FROM data GROUP BY region ORDER BY region"

CHILD = """
import json, sys, time
from backend.engines.spark_engine import SparkEngine
from backend.data import registry
registry.get = lambda _id: {"path": sys.argv[1]}
start = time.time()
out = SparkEngine().execute_sql(sys.argv[2], {"dataset_id": "x"})
print(json.dumps({"out": out, "seconds": time.time() - start}))
"""


def test_a_file_bigger_than_the_heap_is_answered_and_matches_duckdb(tmp_path, monkeypatch):
    path = tmp_path / "big.parquet"
    write(path, ROWS)
    size_mb = path.stat().st_size / 2**20
    assert size_mb > 200

    # Registered where it is: nothing is copied, only the footer is read.
    from backend.api import datasets
    from backend.main import app

    added = []
    monkeypatch.setattr(datasets.registry, "add", lambda *a: added.append(a))
    start = time.time()
    got = TestClient(app, base_url="http://localhost").post(
        "/datasets/register", json={"path": str(path)}
    )
    assert got.status_code == 201 and got.json()["schema"]["row_count"] == ROWS
    assert time.time() - start < 5
    assert added[0][2] == path

    env = {**__import__("os").environ, "PRISM_SPARK_MEMORY": "512m"}
    ran = subprocess.run(
        [sys.executable, "-c", CHILD, str(path), QUERY],
        capture_output=True,
        text=True,
        env=env,
        timeout=600,
    )
    assert ran.returncode == 0, ran.stderr[-2000:]
    answer = json.loads(next(l for l in reversed(ran.stdout.splitlines()) if l.startswith("{")))
    print(f"\n{size_mb:,.0f} MB, {ROWS:,} rows, 512 MB heap: {answer['seconds']:.0f} s")

    expected = duckdb.sql(
        f"SELECT region, COUNT(*) n, SUM(qty) units, AVG(amount) mean FROM read_parquet('{path.as_posix()}') "
        "GROUP BY region ORDER BY region"
    ).fetchall()
    rows = answer["out"]["rows"]
    assert [r[0] for r in rows] == [r[0] for r in expected]
    assert [r[1] for r in rows] == [r[1] for r in expected]
    assert [r[2] for r in rows] == [r[2] for r in expected]
    assert all(abs(r[3] - e[3]) < 1e-6 for r, e in zip(rows, expected))
