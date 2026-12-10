"""Stage 2 Week 5: a Parquet file registered where it is, and routed to Spark when it is too big."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.api import datasets
from backend.engines import spark_status, strategy
from backend.main import app

client = TestClient(app, base_url="http://localhost")


@pytest.fixture
def parquet(tmp_path):
    path = tmp_path / "orders.parquet"
    pd.DataFrame(
        {
            "region": ["n", "s", None],
            "qty": [1, 2, 3],
            "paid": [True, False, True],
            "day": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03"]),
        }
    ).to_parquet(path)
    return path


def test_registering_reads_only_the_footer_and_does_not_copy(parquet, monkeypatch):
    added = []
    monkeypatch.setattr(datasets.registry, "add", lambda *args: added.append(args))
    got = client.post("/datasets/register", json={"path": str(parquet)})
    assert got.status_code == 201
    schema = got.json()["schema"]
    assert schema["row_count"] == 3
    assert {c["name"]: (c["type"], c["null_count"]) for c in schema["columns"]} == {
        "region": ("categorical", 1),
        "qty": ("numeric", 0),
        "paid": ("boolean", 0),
        "day": ("datetime", 0),
    }
    assert added[0][2] == parquet  # the file where it is


@pytest.mark.parametrize("bad", ["relative.parquet", "C:/nowhere/x.parquet", "C:/Windows/win.ini"])
def test_registering_refuses_a_path_that_is_not_a_parquet_file(bad):
    assert client.post("/datasets/register", json={"path": bad}).status_code == 422


def test_a_text_file_named_parquet_is_refused(tmp_path):
    fake = tmp_path / "fake.parquet"
    fake.write_text("not parquet")
    assert client.post("/datasets/register", json={"path": str(fake)}).status_code == 422


def test_sql_on_a_file_too_big_for_pandas_stays_on_duckdb_unless_spark_is_asked_for(
    parquet, monkeypatch
):
    from backend.data import registry

    monkeypatch.setattr(registry, "get", lambda _id: {"path": str(parquet)})
    monkeypatch.setattr(strategy.memory, "budget", lambda: 10)  # bytes: everything is too big
    monkeypatch.setattr(spark_status, "status", lambda: {"state": "off", "reason": None})
    choice = strategy.pick("run_sql_query", {"dataset_id": "x"})
    assert choice.label == "duckdb" and "straight from disk" in choice.reason
    asked = strategy.pick("run_sql_query", {"dataset_id": "x"}, "spark")
    assert asked.label == "spark-local" and asked.reason == "you asked for Spark"
    assert (
        strategy.pick("describe_dataset", {"dataset_id": "x"}).label == "pandas"
    )  # Spark lacks it


def test_a_file_too_big_stays_on_duckdb_when_spark_cannot_run(parquet, monkeypatch):
    from backend.data import registry

    monkeypatch.setattr(registry, "get", lambda _id: {"path": str(parquet)})
    monkeypatch.setattr(strategy.memory, "budget", lambda: 10)
    monkeypatch.setattr(spark_status, "available", lambda: False)
    assert strategy.pick("run_sql_query", {"dataset_id": "x"}).label == "duckdb"
