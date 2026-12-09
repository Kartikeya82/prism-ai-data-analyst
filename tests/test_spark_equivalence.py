"""Stage 2 Week 5: Spark and DuckDB give the same answer to every query Prism lets Spark run,
and Prism refuses (with a reason) the ones where they could differ.

Match rules: same columns; same row count; rows compared in order when the query has ORDER BY and
as a set otherwise; numbers equal to 1e-9 relative; None equals None.
"""

import math

import numpy as np
import pandas as pd
import pytest

from backend.data.duckdb_runner import UnsafeQuery
from backend.engines import spark_engine, spark_status
from backend.engines.duckdb_engine import DuckDBEngine
from backend.execution.sandbox import ExecutionError

pytestmark = pytest.mark.spark
if not spark_status.available():
    pytest.skip(spark_status.status()["reason"], allow_module_level=True)

ALLOWED = [
    "SELECT COUNT(*) AS n FROM data",
    "SELECT region, COUNT(*) AS n FROM data GROUP BY region ORDER BY region NULLS FIRST",
    "SELECT region, SUM(amount) AS total, AVG(amount) AS mean FROM data GROUP BY region ORDER BY total DESC",
    "SELECT region, MIN(amount) AS lo, MAX(amount) AS hi FROM data GROUP BY region ORDER BY region NULLS LAST",
    "SELECT COUNT(DISTINCT region) AS regions FROM data",
    "SELECT DISTINCT region FROM data",
    "SELECT product, region, SUM(qty) AS units FROM data GROUP BY product, region ORDER BY units DESC, product, region NULLS LAST LIMIT 10",
    "SELECT * FROM data ORDER BY id LIMIT 7",
    "SELECT id, amount FROM data WHERE amount > 500 ORDER BY id LIMIT 20",
    "SELECT id FROM data WHERE region IN ('north', 'south') AND qty BETWEEN 3 AND 6 ORDER BY id LIMIT 20",
    "SELECT id FROM data WHERE product LIKE 'p1%' ORDER BY id LIMIT 20",
    "SELECT id FROM data WHERE region IS NULL ORDER BY id LIMIT 20",
    "SELECT id FROM data WHERE amount IS NOT NULL AND NOT (qty > 5) ORDER BY id LIMIT 20",
    "SELECT COUNT(amount) AS present, COUNT(*) AS rows FROM data",
    "SELECT SUM(amount) AS s FROM data WHERE region = 'nowhere'",
    "SELECT region, CASE WHEN SUM(amount) > 100000 THEN 'big' ELSE 'small' END AS size FROM data GROUP BY region ORDER BY region NULLS FIRST",
    "SELECT region, SUM(amount) AS t FROM data GROUP BY region HAVING COUNT(*) > 100 ORDER BY t DESC",
    "SELECT id, amount * qty AS value, amount + 1 AS up, qty % 3 AS rem FROM data ORDER BY id LIMIT 10",
    "SELECT id, ROUND(amount / qty, 2) AS unit FROM data WHERE qty > 0 ORDER BY id LIMIT 10",
    "SELECT id, ABS(amount - 500) AS gap FROM data WHERE amount IS NOT NULL ORDER BY id LIMIT 10",
    "SELECT UPPER(product) AS p, LENGTH(product) AS n FROM data ORDER BY id LIMIT 5",
    "SELECT id, COALESCE(region, 'none') AS r FROM data ORDER BY id LIMIT 10",
    "SELECT id, CAST(qty AS DOUBLE) / 4 AS q FROM data ORDER BY id LIMIT 10",
    "SELECT product || '-' || region AS label FROM data WHERE region IS NOT NULL ORDER BY id LIMIT 5",
    "SELECT id, ROW_NUMBER() OVER (PARTITION BY region ORDER BY id) AS k FROM data ORDER BY id LIMIT 12",
    "SELECT id, RANK() OVER (ORDER BY qty DESC, id) AS r FROM data ORDER BY id LIMIT 12",
    "SELECT id, LAG(amount) OVER (ORDER BY id) AS before FROM data ORDER BY id LIMIT 8",
    "SELECT a.region, COUNT(*) AS n FROM data a JOIN data b ON a.id = b.id GROUP BY a.region ORDER BY a.region NULLS FIRST",
]
REFUSED = [
    ("WITH t AS (SELECT * FROM data) SELECT COUNT(*) FROM t", "common table"),
    ("SELECT region FROM data UNION SELECT product FROM data", "set operations"),
    ("SELECT regexp_extract(product, 'p(.)') FROM data", "regexp_extract"),
    ("SELECT region, MEDIAN(amount) FROM data GROUP BY region", "median"),
    ("SELECT (SELECT MAX(qty) FROM data) AS m", "subquery"),
    ("SELECT * FROM read_csv('x.csv')", "table function"),
    ("SELECT id FROM data ORDER BY region", "NULLS FIRST"),
    ("SELECT region, SUM(amount) FROM data GROUP BY region ORDER BY region", "NULLS FIRST"),
    ("SELECT TRY_CAST(product AS INTEGER) FROM data", "TRY_CAST"),
    ("DELETE FROM data", "SELECT"),
]


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    rng = np.random.default_rng(7)
    n = 2000
    frame = pd.DataFrame(
        {
            "id": np.arange(n),
            "region": rng.choice(["north", "south", "east", "west", None], n),
            "product": [f"p{i}" for i in rng.integers(0, 30, n)],
            "qty": rng.integers(0, 9, n),
            "amount": np.where(rng.random(n) < 0.05, np.nan, rng.normal(500, 200, n).round(2)),
        }
    )
    path = tmp_path_factory.mktemp("eq") / "orders.parquet"
    frame.to_parquet(path)
    return path


@pytest.fixture(autouse=True)
def registered(dataset, monkeypatch):
    record = {"path": str(dataset)}
    monkeypatch.setattr(spark_engine.registry, "get", lambda _id: record)
    monkeypatch.setattr("orchestration.tools.sql_tool.registry.get", lambda _id: record)


def _same(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, float) or isinstance(b, float):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
    return a == b


def _key(row):
    return tuple("" if v is None else repr(round(v, 6) if isinstance(v, float) else v) for v in row)


@pytest.mark.parametrize("query", ALLOWED)
def test_spark_and_duckdb_agree(query):
    source = {"dataset_id": "x"}
    expected = DuckDBEngine().execute_sql(query, source)
    got = spark_engine.SparkEngine().execute_sql(query, source)
    assert got["columns"] == expected["columns"]
    assert got["row_count"] == expected["row_count"]
    rows_a, rows_b = expected["rows"], got["rows"]
    if "ORDER BY" not in query.upper():
        rows_a, rows_b = sorted(rows_a, key=_key), sorted(rows_b, key=_key)
    assert len(rows_a) == len(rows_b)
    for a, b in zip(rows_a, rows_b):
        assert all(_same(x, y) for x, y in zip(a, b)), (a, b)


@pytest.mark.parametrize("query,why", REFUSED)
def test_spark_refuses_what_it_could_answer_differently(query, why):
    with pytest.raises((ExecutionError, UnsafeQuery)) as refused:
        spark_engine.SparkEngine().execute_sql(query, {"dataset_id": "x"})
    assert why.lower() in str(refused.value).lower()
