"""Studio Week 12: every advanced chart gives the same values on Spark as on DuckDB (one SQL text for both
engines, never translated), including the box plot's quartiles. Local Spark is used; the tests skip where it
cannot run."""

import pytest

from backend.studio import runner
from backend.studio import state as states
from backend.studio.spec import parse
from tests.studio.helpers import make_dashboard
from tests.studio.test_studio_charts_spark import SKIP, equal
from tests.studio.test_studio_spark import go  # skips this module where Spark cannot run

MEASURES = [
    {"id": "total", "op": "sum", "field": "amount"},
    {"id": "rows", "op": "count"},
    {"id": "mean", "op": "average", "field": "amount"},
    {"id": "units", "op": "sum", "field": "quantity"},
]
DIMENSIONS = [
    {"id": "by_region", "field": "region"},
    {"id": "by_status", "field": "status"},
    {"id": "by_month", "field": "order_date", "grain": "month"},
    {"id": "by_product", "field": "product"},
    {"id": "top_products", "field": "product", "top": 4, "sort": "value_desc"},
]
FILTERS = [
    {"id": "when", "field": "order_date", "kind": "date"},
    {"id": "region", "field": "region", "kind": "category"},
]
PERIODS = [
    {"label": "H1 2025", "start": "2025-01-01", "end": "2025-06-30"},
    {"label": "H1 2026", "start": "2026-01-01", "end": "2026-06-30"},
]
TILES = [
    {"id": "wf", "kind": "waterfall", "measure": "total", "dimension": "by_region", "periods": PERIODS},
    {"id": "wfc", "kind": "waterfall", "measure": "rows", "dimension": "by_status", "periods": PERIODS},
    {"id": "fu", "kind": "funnel", "measure": "rows", "dimension": "by_region", "stages": ["West", "North", "East", "Nowhere"]},
    {"id": "fum", "kind": "funnel", "measure": "mean", "dimension": "by_status", "stages": ["completed", "cancelled"]},
    {"id": "tm", "kind": "treemap", "measure": "total", "dimension": "by_region"},
    {"id": "sm", "kind": "small_multiples", "measure": "total", "dimension": "by_month", "series": "by_region"},
    {"id": "smt", "kind": "small_multiples", "measure": "mean", "dimension": "by_status", "series": "by_region"},
    {"id": "ga", "kind": "gauge", "measure": "total", "target": 1000000},
    {"id": "gm", "kind": "gauge", "measures": ["total", "units"]},
    {"id": "bu", "kind": "bullet", "measures": ["total", "units"], "dimension": "by_region"},
    {"id": "bf", "kind": "bullet", "measure": "total", "target": 50000, "dimension": "by_status"},
    {"id": "bx", "kind": "box_plot", "field": "amount", "dimension": "by_region"},
    {"id": "bq", "kind": "box_plot", "field": "quantity", "dimension": "by_status"},
    {"id": "sk", "kind": "sankey", "measure": "rows", "dimension": "by_region", "series": "by_status"},
    {"id": "skt", "kind": "sankey", "measure": "total", "dimension": "top_products", "series": "by_status"},
]  # fmt: skip
STATES = {
    "plain": {},
    "filtered": {
        "filters": {
            "region": ["North", "South"],
            "when": {"start": "2025-03-01", "end": "2026-04-30"},
        }
    },
}


@pytest.fixture
def full(studio):
    return make_dashboard(
        studio, [{**t, "title": t["id"]} for t in TILES], MEASURES, DIMENSIONS,
        main_date="order_date", filters=FILTERS,
    )  # fmt: skip


@pytest.mark.parametrize("name", list(STATES))
def test_every_advanced_chart_gives_the_same_values_on_spark_and_duckdb(full, name):
    _, duck = go(full, STATES[name], "duckdb")
    started, spark = go(full, STATES[name], "spark")
    assert started.json()["engine"] == "spark-local"
    assert set(spark["tiles"]) == set(duck["tiles"])
    for tile_id, want in duck["tiles"].items():
        got = spark["tiles"][tile_id]
        assert got["status"] == want["status"] == "done", (tile_id, got.get("error"), want)
        left = {k: v for k, v in got.items() if k not in SKIP}
        right = {k: v for k, v in want.items() if k not in SKIP}
        assert equal(left, right), (
            name,
            tile_id,
            {k for k in left if not equal(left[k], right.get(k))},
        )
        assert got["engine"] == "spark-local"


def test_the_advanced_charts_queries_all_stay_inside_the_spark_subset(full):
    spec = parse(full["spec"])
    for state in STATES.values():
        assert runner.unsupported_on_spark(spec, states.parse(spec, state), None) == []
