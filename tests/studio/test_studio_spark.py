"""Studio Week 7: a dashboard on Spark gives the same tiles as on DuckDB, a tile Spark cannot run
refuses the whole dashboard (engines are never mixed), and a Spark failure is a Failed tile with a
choice, never an automatic switch. Local Spark is used; the tests skip where it cannot run."""

import time

import pytest

from backend.engines import spark_engine, spark_status, sql_subset
from backend.execution.sandbox import ExecutionError
from tests.studio.helpers import BASE, kpi, make_dashboard

if not spark_status.available():
    pytest.skip(spark_status.status()["reason"], allow_module_level=True)

MEASURES = [
    {"id": "total", "op": "sum", "field": "amount"},
    {"id": "mean", "op": "average", "field": "amount"},
    {"id": "rows", "op": "count"},
    {"id": "priced", "op": "count", "field": "amount"},
    {"id": "products", "op": "distinct_count", "field": "product"},
    {"id": "least", "op": "min", "field": "amount"},
    {"id": "most", "op": "max", "field": "amount"},
    {"id": "units", "op": "sum", "field": "quantity"},
    {"id": "per_unit", "op": "ratio", "numerator": "total", "denominator": "units"},
    {"id": "change", "op": "growth", "of": "total"},
]
DIMENSIONS = [
    {"id": "by_region", "field": "region"},
    {"id": "top_products", "field": "product", "top": 5},
    {"id": "by_month", "field": "order_date", "grain": "month"},
    {"id": "by_status", "field": "status", "sort": "label_desc"},
]
TILES = [
    *[kpi(f"k_{m['id']}", m["id"]) for m in MEASURES],
    {"id": "regions", "kind": "bar", "measure": "total", "dimension": "by_region", "title": "r"},
    {
        "id": "ratio_bars",
        "kind": "bar",
        "measure": "per_unit",
        "dimension": "by_region",
        "title": "p",
    },
    {"id": "tops", "kind": "bar", "measure": "total", "dimension": "top_products", "title": "t"},
    {"id": "months", "kind": "line", "measure": "total", "dimension": "by_month", "title": "m"},
    {
        "id": "growth_line",
        "kind": "line",
        "measure": "change",
        "dimension": "by_month",
        "title": "g",
    },
    {"id": "status", "kind": "bar", "measure": "rows", "dimension": "by_status", "title": "s"},
    {
        "id": "grid",
        "kind": "table",
        "measures": ["total", "rows", "products"],
        "dimension": "by_region",
        "title": "grid",
    },
]
FILTERS = [
    {"id": "when", "field": "order_date", "kind": "date"},
    {"id": "region", "field": "region", "kind": "category"},
]
STATES = {
    "plain": {},
    "quarter": {"grain": "quarter"},
    "year": {"grain": "year"},
    "filtered": {
        "filters": {
            "region": ["North", "South"],
            "when": {"start": "2026-02-01", "end": "2026-03-31"},
        }
    },
    "selected": {"selections": {"regions": ["North"]}, "grain": "month"},
}


def go(dashboard: dict, state: dict, engine: str, **more) -> tuple:
    client = dashboard["client"]
    started = client.post(
        f"{BASE}/dashboards/{dashboard['id']}/run", json={"state": state, "engine": engine, **more}
    )
    if started.status_code != 200:
        return started, None
    run_id = started.json()["run_id"]
    deadline = time.time() + 300
    while time.time() < deadline:
        got = client.get(f"{BASE}/runs/{run_id}").json()
        if got["status"] != "running":
            return started, got
        time.sleep(0.3)
    raise AssertionError("the run did not finish")


def same(a, b) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        if a is None or b is None:
            return a is b
        return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


@pytest.fixture
def full(studio):
    return make_dashboard(
        studio, TILES, MEASURES, DIMENSIONS, main_date="order_date", filters=FILTERS
    )


@pytest.mark.parametrize("name", list(STATES))
def test_every_tile_gives_the_same_numbers_on_spark_and_duckdb(full, name):
    _, duck = go(full, STATES[name], "duckdb")
    started, spark = go(full, STATES[name], "spark")
    assert started.json()["engine"] == "spark-local"
    assert spark["engine"] == "spark-local" and duck["engine"] == "duckdb"
    assert set(spark["tiles"]) == set(duck["tiles"])
    for tile_id, want in duck["tiles"].items():
        got = spark["tiles"][tile_id]
        assert got["status"] == want["status"] == "done", (tile_id, got.get("error"), want)
        for key in ("value", "display", "rows", "columns", "note"):
            assert same(got.get(key), want.get(key)), (
                name,
                tile_id,
                key,
                got.get(key),
                want.get(key),
            )
        assert got["engine"] == "spark-local"
        assert not [c for c in got["checks"] if c.get("status") == "fail"], got["checks"]


def test_the_session_snapshot_and_slots_are_the_documented_ones(full):
    from backend.studio import runner

    assert runner.SLOTS["spark"]._value == 2
    _, spark = go(full, {}, "spark")
    assert {t["dataset_version"] for t in spark["tiles"].values()} == {spark["dataset_version"]}


def test_a_tile_spark_cannot_run_refuses_the_dashboard_and_nothing_is_mixed(studio):
    tiles = [
        {"id": "line", "kind": "line", "measure": "rows", "dimension": "when_by", "title": "t"},
        kpi("all", "rows"),
    ]
    dashboard = make_dashboard(
        studio,
        tiles,
        [{"id": "rows", "op": "count"}],
        [{"id": "when_by", "field": "order_date", "grain": "month"}],
        timezone="Asia/Kolkata",
    )
    refused, none = go(dashboard, {}, "spark")
    assert refused.status_code == 409 and none is None
    assert "cannot run on Spark" in refused.json()["detail"]
    assert "Switch this dashboard to DuckDB" in refused.json()["detail"]
    _, duck = go(dashboard, {}, "duckdb")  # the same dashboard is fine on DuckDB
    assert {t["status"] for t in duck["tiles"].values()} == {"done"}


def test_the_dashboards_queries_all_stay_inside_the_spark_subset(studio):
    """Every query a Studio run can send parses within the supported set, on both datasets."""
    from backend.studio import runner
    from backend.studio import state as states
    from backend.studio.spec import parse

    spec = parse(
        make_dashboard(
            studio, TILES, MEASURES, DIMENSIONS, main_date="order_date", filters=FILTERS
        )["spec"]
    )
    for state in STATES.values():
        shown = states.parse(spec, state)
        assert runner.unsupported_on_spark(spec, shown, None) == []
    from backend.studio import profile, semantics

    columns = [{"name": c.name, "type": c.type} for c in spec.dataset.columns]
    queries = [profile._stats_sql(columns), profile._values_sql("region")]
    queries += [semantics.options_sql(spec, f) for f in spec.filters]
    for sql in queries:
        sql_subset.check(sql, None)  # the profile and the filter lists run on the cluster too
    with pytest.raises(sql_subset.Unsupported):
        sql_subset.check("SELECT strftime(order_date, '%Y') FROM data", None)


def test_a_spark_failure_is_a_failed_tile_with_a_choice_and_never_switches_itself(
    full, monkeypatch
):
    def dead(self, query, dataset):
        raise ExecutionError("The Spark cluster cannot be reached.")

    real = spark_engine.SparkEngine.execute_sql
    monkeypatch.setattr(spark_engine.SparkEngine, "execute_sql", dead)
    started, got = go(full, {}, "spark")
    assert started.json()["engine"] == "spark-local" and got["engine"] == "spark-local"
    assert got["status"] == "done"
    failed = [t for t in got["tiles"].values() if t["status"] == "failed"]
    waiting = [t for t in got["tiles"].values() if t["status"] != "failed"]
    assert len(failed) >= 15 and all("cannot be reached" in t["error"] for t in failed)
    assert all(
        "date range" in (t.get("note") or "") for t in waiting
    )  # growth: no query was needed
    assert "note" not in got  # nothing was switched
    monkeypatch.setattr(spark_engine.SparkEngine, "execute_sql", real)
    # Retry is the same request again; Switch is the same request on DuckDB, with the note.
    switched, duck = go(full, {}, "duckdb", switched_from="spark-local")
    assert duck["engine"] == "duckdb" and {t["status"] for t in duck["tiles"].values()} == {"done"}
    assert "different engine" in duck["note"] and "duckdb" in duck["note"]
    assert switched.json()["note"] == duck["note"]


def test_an_unknown_engine_is_refused(full):
    refused, _ = go(full, {}, "oracle")
    assert refused.status_code == 422
