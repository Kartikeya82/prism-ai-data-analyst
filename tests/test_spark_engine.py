"""Stage 2 Week 4: a SQL question runs on local Spark and agrees with DuckDB."""

import pandas as pd
import pytest

from backend.engines import spark_engine, spark_status, strategy
from backend.execution.sandbox import ExecutionError

pytestmark = pytest.mark.spark
if not spark_status.available():
    pytest.skip(spark_status.status()["reason"], allow_module_level=True)

QUERY = "SELECT region, SUM(rev) AS t, COUNT(*) AS n FROM data GROUP BY region ORDER BY region"


@pytest.fixture
def dataset(tmp_path, monkeypatch):
    path = tmp_path / "orders.parquet"
    pd.DataFrame(
        {"region": ["n", "s", "n", "e", "s"], "rev": [1.5, 2.0, 3.0, 4.0, 5.5]}
    ).to_parquet(path)
    monkeypatch.setattr(spark_engine.registry, "get", lambda _id: {"path": str(path)})
    return {"dataset_id": "x"}, path


def test_spark_answers_like_duckdb(dataset):
    source, path = dataset
    got = spark_engine.SparkEngine().execute_sql(QUERY, source)
    expected = pd.read_parquet(path).groupby("region").agg(t=("rev", "sum"), n=("rev", "size"))
    assert got["columns"] == ["region", "t", "n"]
    assert got["rows"] == [[r, float(row.t), int(row.n)] for r, row in expected.iterrows()]
    assert got["row_count"] == 3


def test_spark_refuses_anything_but_a_select(dataset):
    with pytest.raises(Exception, match="SELECT"):
        spark_engine.SparkEngine().execute_sql("DROP TABLE data", dataset[0])


def test_asking_for_spark_picks_it_and_says_why(dataset):
    choice = strategy.pick("run_sql_query", dataset[0], prefer="spark")
    assert choice.label == "spark-local" and choice.reason == "you asked for Spark"


def test_a_csv_is_refused_by_spark(tmp_path, monkeypatch):
    csv = tmp_path / "a.csv"
    csv.write_text("a\n1\n")
    monkeypatch.setattr(spark_engine.registry, "get", lambda _id: {"path": str(csv)})
    with pytest.raises(ExecutionError, match="Parquet"):
        spark_engine.SparkEngine().execute_sql("SELECT * FROM data", {"dataset_id": "x"})


def test_an_idle_session_is_closed_and_the_next_question_starts_another(dataset):
    engine = spark_engine.SparkEngine()
    first = engine.execute_sql(QUERY, dataset[0])
    spark_engine.stop_if_idle()
    assert spark_engine._session is None and spark_status.status()["state"] == "off"
    assert engine.execute_sql(QUERY, dataset[0])["rows"] == first["rows"]


def test_a_session_in_use_is_not_closed(monkeypatch):
    class Busy:
        def stop(self):
            raise AssertionError("closed while a question was running on it")

    monkeypatch.setattr(spark_engine, "_session", Busy())
    monkeypatch.setattr(spark_engine, "_running", 1)
    spark_engine.stop_if_idle()
