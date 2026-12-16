"""Studio Week 4, part one: the checks and their levels, the query planner, and the runner's limits.
Expected numbers come from the raw file with pandas."""

import threading
import time

import pandas as pd
import pytest

from backend.data import registry
from backend.engines import strategy
from backend.studio import invariants, runner
from backend.studio import state as states
from backend.studio.invariants import (
    Check,
    breakdown_matches_total,
    count_within_rows,
    filtered_within_unfiltered,
    level,
    shares_within_bounds,
)
from backend.studio.spec import parse
from tests.studio.helpers import BASE, kpi, make_dashboard, run

MEASURES = [
    {"id": "revenue", "op": "sum", "field": "amount"},
    {"id": "units", "op": "sum", "field": "quantity"},
    {"id": "orders", "op": "count"},
    {"id": "growth", "op": "growth", "of": "revenue"},
]


def bar(tile_id: str, measure: str, dimension: str = "by_region") -> dict:
    return {
        "id": tile_id,
        "kind": "bar",
        "measure": measure,
        "dimension": dimension,
        "title": tile_id,
    }


REGIONS = [{"id": "by_region", "field": "region"}]


def waited(client, run_id: str) -> dict:
    deadline = time.time() + 120
    while time.time() < deadline:
        got = client.get(f"{BASE}/runs/{run_id}").json()
        if got["status"] != "running":
            return got
        time.sleep(0.1)
    raise AssertionError("the run did not finish")


# --- each check passes on a right result and fails on a deliberately wrong one -------------------


def test_each_invariant_passes_when_right_and_fails_when_wrong():
    assert breakdown_matches_total([("a", 1.0), ("b", 2.0)], 3.0).ok
    assert not breakdown_matches_total([("a", 1.0), ("b", 2.0)], 4.0).ok
    assert breakdown_matches_total([("a", 1.0)], 9.0, cut_off=True) is None
    assert filtered_within_unfiltered(5, 10, 0).ok
    assert not filtered_within_unfiltered(11, 10, 0).ok
    assert filtered_within_unfiltered(11, 10, -1) is None  # refunds: a filter can raise a sum
    assert count_within_rows([3, 4], 5).ok
    assert not count_within_rows([6], 5).ok
    assert count_within_rows([], 5) is None
    assert shares_within_bounds([0.2, 0.8, None]).ok
    assert not shares_within_bounds([0.5, 1.2]).ok
    assert not shares_within_bounds([-0.1, 0.5]).ok
    assert shares_within_bounds([None]) is None


def test_levels():
    ok, bad = Check("a", True, ""), Check("b", False, "")
    recount = Check(invariants.RECOUNT, True, "")
    assert level([]) == "Spec checked"
    assert level([ok]) == "Query checked"
    assert level([ok, recount]) == "Verified"
    assert level([recount, bad]) == "Check failed"


def _inputs(dashboard):
    record = registry.get(dashboard["dataset_id"])
    version = registry.version_id(record)
    spec = parse(dashboard["spec"])
    return record, version, spec


def test_the_recount_agrees_with_a_right_result_and_fails_a_wrong_one(dashboard):
    result = run(dashboard)
    record, version, spec = _inputs(dashboard)
    state = states.DashboardState()
    assert result["tiles"]["regions"]["method"].startswith("Sum of amount, for each region")
    for tile_id in ("total", "regions"):
        tile = next(t for t in spec.tiles if t.id == tile_id)
        shown = result["tiles"][tile_id]
        assert shown["level"] == "Verified", shown["checks"]
        again = {"rows": shown.get("rows"), "value": shown.get("value"), "cut_off": False}
        right = invariants.recount(record, version, spec, tile, [], state, again)
        assert right.ok
        if tile_id == "total":
            again["value"] += 1
        else:
            again["rows"] = [[again["rows"][0][0], again["rows"][0][1] + 1], *again["rows"][1:]]
        wrong = invariants.recount(record, version, spec, tile, [], state, again)
        assert wrong is not None and not wrong.ok and "disagrees" in wrong.detail


def test_a_filtered_tile_is_recounted_with_its_filter(dashboard):
    frame = dashboard["frame"]
    region = frame["region"].dropna().iloc[0]
    result = run(dashboard, {"filters": {"region": [region]}})
    for tile_id in ("total", "regions", "count"):
        assert result["tiles"][tile_id]["level"] == "Verified", result["tiles"][tile_id]


def test_a_tile_with_no_invariant_never_shows_verified(studio):
    tiles = [
        {"id": "g", "kind": "kpi", "measure": "growth", "title": "g"},
        kpi("k", "revenue"),
    ]
    result = run(
        make_dashboard(studio, tiles, MEASURES),
        {"filters": {"when": {"start": "2025-01-01", "end": "2025-06-30"}}},
    )
    assert result["tiles"]["g"]["level"] != "Verified"
    assert result["tiles"]["g"]["checks"] == []


def test_without_a_recount_nothing_is_verified(dashboard, monkeypatch):
    monkeypatch.setattr(invariants, "RECOUNT_MB", 0)  # the file counts as too large to recount
    result = run(dashboard)
    levels = {t["level"] for t in result["tiles"].values()}
    assert "Verified" not in levels and levels <= {"Spec checked", "Query checked"}


# --- the planner ---------------------------------------------------------------------------------


def test_sales_by_region_and_profit_by_region_run_as_one_query(studio):
    frame = studio["frame"]
    tiles = [bar("sales", "revenue"), bar("units_by", "units")]
    result = run(make_dashboard(studio, tiles, MEASURES, REGIONS))
    assert result["planned"] == 1
    by = frame.assign(region=frame["region"].fillna("Unknown")).groupby("region")
    for tile_id, column in (("sales", "amount"), ("units_by", "quantity")):
        want = by[column].sum().sort_values(ascending=False, kind="stable")
        got = dict((r[0], r[1]) for r in result["tiles"][tile_id]["rows"])
        assert set(got) == set(want.index)
        for label, value in want.items():
            assert abs(got[label] - value) < 1e-6 * max(1, abs(value))
        values = [r[1] for r in result["tiles"][tile_id]["rows"]]  # each tile in its own order
        assert values == sorted(values, reverse=True)


def test_totals_with_the_same_filters_share_one_query_and_identical_tiles_one_tile(studio):
    tiles = [kpi("a", "revenue"), kpi("b", "orders"), kpi("c", "units"), kpi("d", "revenue")]
    result = run(make_dashboard(studio, tiles, MEASURES))
    assert result["planned"] == 1
    assert all(result["tiles"][t]["status"] == "done" for t in "abcd")
    assert result["tiles"]["a"]["value"] == result["tiles"]["d"]["value"]


def test_a_top_n_tile_is_not_merged(studio):
    dimensions = [*REGIONS, {"id": "top2", "field": "region", "top": 2}]
    tiles = [bar("all", "revenue"), bar("two", "units", "top2")]
    result = run(make_dashboard(studio, tiles, MEASURES, dimensions))
    assert result["planned"] == 2 and len(result["tiles"]["two"]["rows"]) == 2


def test_a_merged_result_cut_at_the_row_limit_is_asked_one_tile_at_a_time(studio):
    frame = studio["frame"]
    dimensions = [{"id": "by_product", "field": "product"}]
    tiles = [bar("a", "revenue", "by_product"), bar("b", "units", "by_product")]
    result = run(make_dashboard(studio, tiles, MEASURES, dimensions))
    for tile_id, column in (("a", "amount"), ("b", "quantity")):
        sums = (
            frame.assign(product=frame["product"].fillna("Unknown"))
            .groupby("product")[column]
            .sum()
        )
        want = sorted(sums.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
        got = [(r[0], r[1]) for r in result["tiles"][tile_id]["rows"][:5]]
        assert [g[0] for g in got] == [w[0] for w in want]


def test_the_same_query_on_the_same_data_runs_once(dashboard):
    first = run(dashboard)
    again = run(dashboard)
    assert first["queries"] > 0 and again["queries"] == 0
    assert again["tiles"]["total"]["value"] == first["tiles"]["total"]["value"]


# --- the runner's limits -------------------------------------------------------------------------


@pytest.fixture
def slow(monkeypatch):
    """The engine call made slow, recording how many run at once."""
    real = strategy.run
    seen = {"now": 0, "most": 0, "calls": 0}
    guard = threading.Lock()

    def slowly(*args, **kwargs):
        with guard:
            seen["now"] += 1
            seen["calls"] += 1
            seen["most"] = max(seen["most"], seen["now"])
        try:
            time.sleep(seen.get("delay", 0.4))
            return real(*args, **kwargs)
        finally:
            with guard:
                seen["now"] -= 1

    monkeypatch.setattr(runner.strategy, "run", slowly)
    runner._CACHE.clear()
    return seen


def test_no_more_queries_run_at_once_than_the_limit(dashboard, slow, monkeypatch):
    monkeypatch.setitem(runner.SLOTS, "duckdb", threading.BoundedSemaphore(2))
    run(dashboard)
    assert 1 <= slow["most"] <= 2


def test_a_query_over_the_time_limit_fails_its_tiles(dashboard, slow, monkeypatch):
    monkeypatch.setenv("PRISM_STUDIO_QUERY_SECONDS", "0.05")
    slow["delay"] = 1.0
    result = run(dashboard)
    assert {t["status"] for t in result["tiles"].values()} == {"failed"}
    assert "longer than" in result["tiles"]["total"]["error"]
    time.sleep(1.2)  # let the slow calls end before the next test


def test_cancelling_a_run_stops_the_queries_that_have_not_started(dashboard, slow, monkeypatch):
    monkeypatch.setitem(runner.SLOTS, "duckdb", threading.BoundedSemaphore(1))
    client = dashboard["client"]
    started = client.post(f"{BASE}/dashboards/{dashboard['id']}/run", json={"state": {}}).json()
    assert client.delete(f"{BASE}/runs/{started['run_id']}").json() == {"cancelled": True}
    got = waited(client, started["run_id"])
    assert got["status"] == "cancelled"
    assert "cancelled" in {t["status"] for t in got["tiles"].values()}
    assert client.delete(f"{BASE}/runs/{started['run_id']}").json() == {"cancelled": False}
    assert client.delete(f"{BASE}/runs/nope").status_code == 404


def test_ten_rapid_changes_leave_only_the_last_run_executing(dashboard, slow, monkeypatch):
    monkeypatch.setitem(runner.SLOTS, "duckdb", threading.BoundedSemaphore(1))
    client = dashboard["client"]
    regions = [str(r) for r in dashboard["frame"]["region"].dropna().unique()]
    ids = []
    for n in range(10):  # each change cancels the run before it, as the page does
        state = {"filters": {"region": [regions[n % len(regions)]]}}
        ids.append(
            client.post(f"{BASE}/dashboards/{dashboard['id']}/run", json={"state": state}).json()[
                "run_id"
            ]
        )
        if n:
            client.delete(f"{BASE}/runs/{ids[-2]}")
    last = waited(client, ids[-1])
    assert last["status"] == "done" and all(t["status"] == "done" for t in last["tiles"].values())
    for old in ids[:-1]:
        assert waited(client, old)["status"] in ("cancelled", "done")
    assert not runner._CANCELLED


def test_an_unfiltered_total_is_the_pandas_total(
    dashboard,
):  # the planner changed nothing for one tile
    got = run(dashboard)["tiles"]["total"]["value"]
    assert abs(got - dashboard["frame"]["amount"].sum()) < 1e-6 * abs(got)
