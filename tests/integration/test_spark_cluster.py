"""A SQL question on a Parquet file in S3 storage, answered by the Spark cluster in Docker.

Needs the cluster running (docker compose --profile spark up -d --build) and S3_ACCESS_KEY and
S3_SECRET_KEY in .env. Run it with:  pytest -m integration tests/integration/test_spark_cluster.py
"""

import os
import sys
import uuid
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
pytestmark = pytest.mark.integration

QUERY = (
    "SELECT region, COUNT(*) AS n, SUM(amount) AS total FROM data GROUP BY region ORDER BY region"
)


@pytest.fixture
def cluster(monkeypatch):
    import upload_to_s3

    upload_to_s3.load_env()
    if not os.environ.get("S3_ACCESS_KEY"):
        pytest.skip("S3_ACCESS_KEY is not set in .env")
    monkeypatch.setenv("PRISM_SPARK_REMOTE", "sc://localhost:15002")
    from backend.engines import spark_engine, spark_status

    spark_status.reset()
    monkeypatch.setattr(spark_engine, "_session", None)
    yield upload_to_s3
    spark_status.reset()


def test_the_cluster_answers_from_s3_and_matches_pandas(cluster, tmp_path, monkeypatch):
    from backend.api import datasets
    from backend.engines import spark_engine, strategy
    from backend.main import app

    rng = np.random.default_rng(3)
    frame = pd.DataFrame(
        {
            "region": rng.choice(["north", "south", "east"], 3000),
            "amount": rng.normal(100, 20, 3000).round(2),
        }
    )
    local = tmp_path / f"cluster_{uuid.uuid4().hex[:8]}.parquet"
    frame.to_parquet(local)
    url = cluster.upload(local)

    added = []
    monkeypatch.setattr(datasets.registry, "add", lambda *a: added.append(a))
    got = TestClient(app, base_url="http://localhost").post(
        "/datasets/register", json={"path": url}
    )
    assert got.status_code == 201, got.text
    assert got.json()["schema"]["row_count"] == 3000
    pointer = added[0][2]
    record = {"path": str(pointer), "schema": got.json()["schema"]}
    monkeypatch.setattr(spark_engine.registry, "get", lambda _id: record)
    monkeypatch.setattr("backend.data.registry.get", lambda _id: record)

    output, choice = strategy.run("run_sql_query", {"query": QUERY}, {"dataset_id": "x"})
    assert choice.label == "spark-cluster" and "S3" in choice.reason
    expected = frame.groupby("region").agg(n=("amount", "size"), total=("amount", "sum"))
    assert [r[0] for r in output["rows"]] == list(expected.index)
    assert [r[1] for r in output["rows"]] == expected["n"].tolist()
    assert all(abs(r[2] - t) < 1e-6 for r, t in zip(output["rows"], expected["total"]))
    pointer.unlink()


def test_a_file_in_s3_refuses_what_only_pandas_can_run(cluster, tmp_path, monkeypatch):
    from backend.engines import strategy
    from backend.execution.sandbox import ExecutionError

    pointer = tmp_path / "x.s3"
    pointer.write_text("s3://prism/none.parquet")
    monkeypatch.setattr("backend.data.registry.get", lambda _id: {"path": str(pointer)})
    monkeypatch.setattr(
        strategy.metadata, "read", lambda _p: {"location": "s3", "format": "parquet"}
    )
    with pytest.raises(ExecutionError, match="runs only SQL"):
        strategy.pick("describe_dataset", {"dataset_id": "x"})
