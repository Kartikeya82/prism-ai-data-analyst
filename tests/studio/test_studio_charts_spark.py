"""Studio Week 11: every new chart gives the same values on Spark as on DuckDB (one SQL text for both
engines, never translated). Local Spark is used; the tests skip where it cannot run."""

import pytest

from backend.studio import runner
from backend.studio import state as states
from backend.studio.spec import parse
from tests.studio.helpers import make_dashboard
from tests.studio.test_studio_spark import go, same  # skips this module where Spark cannot run

MEASURES = [
    {"id": "total", "op": "sum", "field": "amount"},
    {"id": "rows", "op": "count"},
    {"id": "mean", "op": "average", "field": "amount"},
    {"id": "units", "op": "sum", "field": "quantity"},
]
DIMENSIONS = [
    {"id": "by_region", "field": "region"},
    {"id": "by_status", "field": "status"},
    {"id": "by_currency", "field": "currency"},
    {"id": "by_month", "field": "order_date", "grain": "month"},
    {"id": "by_product", "field": "product"},
    {"id": "top_products", "field": "product", "top": 4, "sort": "value_desc"},
]
FILTERS = [
    {"id": "when", "field": "order_date", "kind": "date"},
    {"id": "region", "field": "region", "kind": "category"},
]
TILES = [
    {
        "id": "sb",
        "kind": "stacked_bar",
        "measure": "total",
        "dimension": "by_region",
        "series": "by_status",
    },
    {
        "id": "sb100",
        "kind": "stacked_bar_100",
        "measure": "rows",
        "dimension": "by_region",
        "series": "by_status",
    },
    {
        "id": "sbtop",
        "kind": "stacked_bar",
        "measure": "total",
        "dimension": "top_products",
        "series": "by_currency",
    },
    {"id": "ar", "kind": "area", "measure": "total", "dimension": "by_month"},
    {
        "id": "sa",
        "kind": "stacked_area",
        "measure": "rows",
        "dimension": "by_month",
        "series": "by_status",
    },
    {"id": "co", "kind": "combo", "measures": ["total", "rows"], "dimension": "by_status"},
    {"id": "pi", "kind": "pie", "measure": "rows", "dimension": "by_status"},
    {"id": "do", "kind": "donut", "measure": "total", "dimension": "top_products"},
    {"id": "hi", "kind": "histogram", "field": "amount"},
    {"id": "hq", "kind": "histogram", "field": "quantity"},
    {
        "id": "mx",
        "kind": "matrix",
        "measure": "mean",
        "dimension": "by_region",
        "series": "by_status",
    },
    {
        "id": "mxt",
        "kind": "matrix",
        "measure": "total",
        "dimension": "top_products",
        "series": "by_currency",
        "rules": [
            {"kind": "scale", "low": "white", "high": "blue"},
            {"kind": "bars", "color": "green"},
        ],
    },
    {
        "id": "hm",
        "kind": "heatmap",
        "measure": "total",
        "dimension": "by_status",
        "series": "by_currency",
    },
    {"id": "sc", "kind": "scatter", "measures": ["total", "units"], "dimension": "by_product"},
    {
        "id": "tb",
        "kind": "table",
        "measures": ["total", "rows"],
        "dimension": "by_status",
        "rules": [
            {"kind": "threshold", "measure": "rows", "op": ">", "value": 1000, "color": "red"}
        ],
    },
]
STATES = {
    "plain": {},
    "year": {"grain": "year"},
    "filtered": {
        "filters": {
            "region": ["North", "South"],
            "when": {"start": "2026-02-01", "end": "2026-03-31"},
        }
    },
    "selected": {"selections": {"pi": ["completed"]}},
}
SKIP = {"engine", "sql"}  # what is meant to differ


def equal(a, b) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    return same(a, b)


@pytest.fixture
def full(studio):
    return make_dashboard(
        studio, [{**t, "title": t["id"]} for t in TILES], MEASURES, DIMENSIONS,
        main_date="order_date", filters=FILTERS,
    )  # fmt: skip


@pytest.mark.parametrize("name", list(STATES))
def test_every_new_chart_gives_the_same_values_on_spark_and_duckdb(full, name):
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


def test_the_new_charts_queries_all_stay_inside_the_spark_subset(full):
    spec = parse(full["spec"])
    for state in STATES.values():
        assert runner.unsupported_on_spark(spec, states.parse(spec, state), None) == []
