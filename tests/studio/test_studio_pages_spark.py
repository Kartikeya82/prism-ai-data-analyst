"""Studio v2, Week 13 on Spark: a detail page, a page filter and a tooltip give the same numbers on Spark
and DuckDB (one SQL text for both), and the hierarchy check's queries stay inside the subset Spark may run.
Local Spark is used; the tests skip where it cannot run."""

import pytest

from backend.engines import spark_status, sql_subset
from backend.studio import hierarchies
from tests.studio.helpers import BASE
from tests.studio.test_studio_pages import paged  # noqa: F401  (the fixture)
from tests.studio.test_studio_spark import go, same

if not spark_status.available():
    pytest.skip(spark_status.status()["reason"], allow_module_level=True)

STATES = {
    "a page filter": {"filters": {"second_region": ["North", "South"]}, "page": "second"},
    "a detail page": {
        "page": "details",
        "drill": {"tile": "regions", "values": ["North"], "from_page": "overview"},
    },
    "a detail page under a selection": {
        "selections": {"cats": ["C1", "C2"]},
        "page": "details",
        "drill": {"tile": "regions", "values": ["South", "Unknown"], "from_page": "overview"},
    },
}


@pytest.mark.parametrize("name", list(STATES))
def test_a_page_gives_the_same_numbers_on_spark_and_duckdb(paged, name):
    _, duck = go(paged, STATES[name], "duckdb")
    started, spark = go(paged, STATES[name], "spark")
    assert started.status_code == 200, started.text
    assert set(spark["tiles"]) == set(duck["tiles"]) and spark["tiles"]
    for tile_id, want in duck["tiles"].items():
        got = spark["tiles"][tile_id]
        assert got["status"] == want["status"] == "done", (tile_id, got.get("error"), want)
        for key in ("value", "display", "rows"):
            assert same(got.get(key), want.get(key)), (name, tile_id, key)


def test_a_tooltip_gives_the_same_numbers_on_spark_and_duckdb(paged):
    ask = lambda engine: paged["client"].post(  # noqa: E731
        f"{BASE}/dashboards/{paged['id']}/tooltip",
        json={"tile": "regions", "value": "North", "engine": engine},
    )
    duck, spark = ask("duckdb"), ask("spark")
    assert duck.status_code == spark.status_code == 200, (duck.text, spark.text)
    assert spark.json()["engine"] == "spark-local"
    for tile_id, want in duck.json()["tiles"].items():
        assert same(spark.json()["tiles"][tile_id]["value"], want["value"]), tile_id


def test_the_hierarchy_queries_are_inside_the_spark_subset():
    for sql in (
        hierarchies._breaking_sql("region", "product"),
        hierarchies._parents_sql("region", "product", ["P0001", "it's"]),
    ):
        sql_subset.check(sql, set())
