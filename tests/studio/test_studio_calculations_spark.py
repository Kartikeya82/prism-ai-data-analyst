"""Studio Week 10 on Spark: every calculation gives the same tiles on local Spark and on DuckDB, on both
benchmark datasets. The calculations are worked out in Python from the rows both engines return, so the
only thing that could differ is the SQL's rows; this is the evidence that it does not. The tests skip
where Spark cannot run."""

import pytest

from backend.engines import spark_status
from tests.studio.helpers import kpi, make_dashboard
from tests.studio.test_studio_spark import go, same

if not spark_status.available():
    pytest.skip(spark_status.status()["reason"], allow_module_level=True)

MEASURES = [
    {"id": "total", "op": "sum", "field": "amount"},
    {"id": "rows", "op": "count"},
    {"id": "mean", "op": "average", "field": "amount"},
    {"id": "yoy", "op": "yoy", "of": "total"},
    {"id": "mom", "op": "mom", "of": "total"},
    {"id": "before", "op": "previous_period", "of": "total"},
    {"id": "yoy_mean", "op": "yoy", "of": "mean"},
    {"id": "ytd", "op": "ytd", "of": "total"},
    {"id": "share", "op": "percent_of_total", "of": "total", "total": "all_rows"},
    {"id": "share_rows", "op": "percent_of_total", "of": "rows", "total": "ignore_dimension"},
    {"id": "cum", "op": "running_total", "of": "total"},
    {"id": "rnk", "op": "rank", "of": "total", "ties": "skip"},
    {"id": "rnk_dense", "op": "rank", "of": "rows", "ties": "dense"},
]
DIMENSIONS = [
    {"id": "by_month", "field": "order_date", "grain": "month"},
    {"id": "by_region", "field": "region"},
    {"id": "by_status", "field": "status"},
]
TILES = [
    *[kpi(f"k_{m}", m) for m in ("yoy", "mom", "before", "yoy_mean", "ytd")],
    *[
        {"id": f"m_{m}", "kind": "line", "measure": m, "dimension": "by_month", "title": m}
        for m in ("yoy", "mom", "before", "yoy_mean", "ytd", "cum", "rnk")
    ],
    *[
        {"id": f"r_{m}", "kind": "bar", "measure": m, "dimension": "by_region", "title": m}
        for m in ("share", "share_rows", "cum", "rnk", "rnk_dense")
    ],
    {
        "id": "grid",
        "kind": "table",
        "measures": ["total", "share", "rnk", "cum"],
        "dimension": "by_status",
        "title": "grid",
    },
]
FILTERS = [
    {"id": "when", "field": "order_date", "kind": "date"},
    {"id": "region", "field": "region", "kind": "category"},
]
STATES = {
    "plain": {},
    "ranged": {"filters": {"when": {"start": "2026-03-01", "end": "2026-05-31"}}},
    "year": {"grain": "year"},
    "quarter": {"grain": "quarter"},
    "filtered": {
        "filters": {
            "region": ["North", "South"],
            "when": {"start": "2025-06-01", "end": "2026-03-31"},
        }
    },
    "selected": {"selections": {"r_share": ["North"]}, "grain": "month"},
}


@pytest.fixture
def full(studio):
    return make_dashboard(
        studio, TILES, MEASURES, DIMENSIONS, main_date="order_date", filters=FILTERS
    )


@pytest.mark.parametrize("name", list(STATES))
def test_every_calculation_gives_the_same_numbers_on_spark_and_duckdb(full, name):
    _, duck = go(full, STATES[name], "duckdb")
    started, spark = go(full, STATES[name], "spark")
    assert started.status_code == 200, started.text
    assert spark["engine"] == "spark-local" and duck["engine"] == "duckdb"
    assert set(spark["tiles"]) == set(duck["tiles"])
    for tile_id, want in duck["tiles"].items():
        got = spark["tiles"][tile_id]
        assert got["status"] == want["status"] == "done", (tile_id, got.get("error"), want)
        for key in ("value", "display", "rows", "columns", "note", "reasons", "notes"):
            assert same(got.get(key), want.get(key)), (
                name,
                tile_id,
                key,
                got.get(key),
                want.get(key),
            )
        assert got["level"] == want["level"], (name, tile_id, got["level"], want["level"])


def test_the_queries_of_every_calculation_stay_inside_the_spark_subset(full):
    from backend.studio import runner
    from backend.studio import state as states
    from backend.studio.spec import parse

    spec = parse(full["spec"])
    for state in STATES.values():
        assert runner.unsupported_on_spark(spec, states.parse(spec, state), None) == []
