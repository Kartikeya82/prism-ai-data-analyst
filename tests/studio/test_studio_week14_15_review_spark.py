"""The review of Weeks 14-15 on local Spark: a linked table named like an SQL keyword runs there too, with DuckDB's
numbers. See docs/studio-review-week14-15.md."""

import pytest

from backend.engines import spark_status
from tests.studio.helpers import BASE
from tests.studio.linked import (  # noqa: F401  (fixtures)
    end,
    files,
    finished,
    linked,
    rows,
    save,
    upload,
)

pytestmark = pytest.mark.skipif(not spark_status.available(), reason="local Spark cannot run here")


def test_a_lookup_called_order_runs_on_spark_with_duckdbs_numbers(linked):
    order = upload(linked, "order.parquet", linked["frames"]["customers_unique"])
    got = linked["client"].post(
        f"{BASE}/relationships",
        json={
            "main": end(linked, "sales", "customer_id"),
            "lookup": {"dataset_id": order, "column": "customer_id"},
        },
    )
    assert got.status_code == 201, got.text
    board = save(
        linked,
        [
            {"id": "by", "kind": "bar", "measure": "revenue", "dimension": "d"},
            {"id": "total", "kind": "kpi", "measure": "revenue"},
        ],
        [{"id": "d", "field": "order.segment"}],
        [{"id": "f", "field": "order.country", "kind": "category"}],
        [{"id": "revenue", "op": "sum", "field": "amount"}],
    )
    state = {"filters": {"f": ["France", "Unknown"]}}
    on_duck = finished(board, state, "duckdb")
    on_spark = finished(board, state, "spark")
    for tile_id in ("by", "total"):
        assert on_spark[tile_id]["status"] == "done", on_spark[tile_id].get("error")
        assert on_spark[tile_id]["level"] == on_duck[tile_id]["level"] == "Verified"
    assert on_spark["total"]["engine"] == "spark-local"
    assert on_spark["total"]["value"] == pytest.approx(on_duck["total"]["value"], rel=1e-9)
    a, b = rows(on_duck["by"]), rows(on_spark["by"])
    assert set(a) == set(b) and all(a[k] == pytest.approx(b[k], rel=1e-9) for k in a)
