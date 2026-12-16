"""Studio Week 3: the interaction contract, run against both benchmark datasets.

The state transitions come from interaction_contract.json, which the page's tests read too. The
numbers a state produces are checked against pandas on the raw file."""

import json
from pathlib import Path

import pandas as pd
import pytest

from backend.studio import state as states
from backend.studio.spec import SpecError, parse
from tests.studio.helpers import BASE, full_spec, kpi, make_dashboard, run, try_save

CASES = json.loads((Path(__file__).parent / "interaction_contract.json").read_text())["cases"]


def close(a, b) -> bool:
    return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))


def done(result: dict, tile_id: str) -> dict:
    tile = result["tiles"][tile_id]
    assert tile["status"] == "done", tile
    return tile


def total(frame: pd.DataFrame) -> float:
    return float(frame["amount"].sum())


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_the_contract_rules(case):
    start = states.DashboardState.model_validate(case["start"])
    got = states.apply(start, case["action"])
    assert got.model_dump(exclude_none=True, exclude_defaults=True) == case["expect"]
    assert (
        start.model_dump(exclude_none=True, exclude_defaults=True) == case["start"]
    )  # not changed in place


def test_an_unknown_action_is_refused():
    with pytest.raises(states.StateError):
        states.apply(states.DashboardState(), {"type": "shake"})


# --- the numbers each rule gives, on both datasets -----------------------------------------------


def test_a_single_a_multiple_and_a_cross_tile_selection(dashboard):
    frame = dashboard["frame"]
    clean = states.DashboardState()
    one = states.apply(clean, {"type": "click", "tile": "regions", "value": "North"})
    two = states.apply(one, {"type": "toggle", "tile": "regions", "value": "West"})
    for picked, regions in ((one, ["North"]), (two, ["North", "West"])):
        got = run(dashboard, picked.model_dump(exclude_none=True))
        assert close(done(got, "total")["value"], total(frame[frame["region"].isin(regions)]))
        assert done(got, "regions")["highlight"] == regions
    february = {"start": "2026-02-01", "end": "2026-02-28"}
    cross = states.apply(one, {"type": "set_filter", "filter": "when", "value": february})
    got = run(dashboard, cross.model_dump(exclude_none=True))
    days = frame["order_date"].dt.normalize().between("2026-02-01", "2026-02-28")
    assert close(done(got, "total")["value"], total(frame[(frame["region"] == "North") & days]))


def test_clearing_one_tile_and_clearing_all_restore_the_numbers(dashboard):
    frame = dashboard["frame"]
    start = states.DashboardState.model_validate(
        {"filters": {"region": ["East"]}, "selections": {"regions": ["North"]}}
    )
    only_selection_gone = states.apply(start, {"type": "clear_tile", "tile": "regions"})
    got = run(dashboard, only_selection_gone.model_dump(exclude_none=True))
    assert close(done(got, "total")["value"], total(frame[frame["region"] == "East"]))
    everything = states.apply(start, {"type": "clear_all"})
    got = run(dashboard, everything.model_dump(exclude_none=True))
    assert close(done(got, "total")["value"], total(frame))


# --- a date filter belongs to the date field it is on -------------------------------------------


def two_date_tiles(studio, applies_to=None):
    measures = [{"id": "rows", "op": "count"}]
    tiles = [
        {
            "id": "ordered",
            "kind": "kpi",
            "measure": "rows",
            "date": "order_date",
            "title": "Ordered",
        },
        {
            "id": "shipped",
            "kind": "kpi",
            "measure": "rows",
            "date": "shipment_date",
            "title": "Shipped",
        },
    ]
    filter_ = {"id": "when", "field": "order_date", "kind": "date"}
    if applies_to is not None:
        filter_["applies_to"] = applies_to
    return make_dashboard(studio, tiles, measures, filters=[filter_])


STATE = {"filters": {"when": {"start": "2026-02-01", "end": "2026-02-28"}}}


def test_a_date_filter_does_not_filter_a_tile_that_uses_another_date_field(studio):
    got = run(two_date_tiles(studio), STATE)
    frame = studio["frame"]
    days = frame["order_date"].dt.normalize().between("2026-02-01", "2026-02-28")
    assert done(got, "ordered")["value"] == int(days.sum())
    assert done(got, "shipped")["value"] == len(frame)  # untouched


def test_a_date_filter_bound_to_a_tile_filters_it_on_the_filters_own_field(studio):
    got = run(two_date_tiles(studio, applies_to=["ordered", "shipped"]), STATE)
    frame = studio["frame"]
    days = frame["order_date"].dt.normalize().between("2026-02-01", "2026-02-28")
    assert done(got, "ordered")["value"] == done(got, "shipped")["value"] == int(days.sum())


def test_a_filter_bound_to_one_tile_leaves_the_other_alone(studio):
    got = run(two_date_tiles(studio, applies_to=["shipped"]), STATE)
    frame = studio["frame"]
    days = frame["order_date"].dt.normalize().between("2026-02-01", "2026-02-28")
    assert done(got, "shipped")["value"] == int(days.sum())
    assert done(got, "ordered")["value"] == len(frame)


# --- nothing to show ----------------------------------------------------------------------------


def test_an_empty_result_says_so_and_lists_the_filters_that_caused_it(dashboard):
    state = {
        "filters": {"region": ["North"], "when": {"start": "1990-01-01", "end": "1990-01-31"}},
        "selections": {},
    }
    got = run(dashboard, state)
    for tile_id in ("total", "regions", "count"):
        empty = done(got, tile_id)["empty"]
        assert empty["message"] == "No data for this selection"
        assert empty["active"] == ["region: North", "order_date: 1990-01-01 to 1990-01-31"]


def test_a_selection_is_listed_for_the_other_tiles_but_not_for_its_own(dashboard):
    state = {"filters": {"when": {"start": "2100-01-01"}}, "selections": {"regions": ["North"]}}
    got = run(dashboard, state)
    assert "Revenue by region: North" in done(got, "total")["empty"]["active"]
    assert all("Revenue by region" not in a for a in done(got, "regions")["empty"]["active"])


def test_a_tile_with_data_has_no_empty_message(dashboard):
    assert "empty" not in done(run(dashboard), "total")


# --- the filter bar's choices -------------------------------------------------------------------


def test_the_filter_bars_choices(dashboard):
    client, frame = dashboard["client"], dashboard["frame"]
    got = client.get(f"{BASE}/dashboards/{dashboard['id']}/filters/region/options").json()
    want = sorted(
        set(frame["region"].dropna().astype(str))
        | ({"Unknown"} if frame["region"].isna().any() else set())
    )
    assert got["values"] == want and got["truncated"] is False
    dates = client.get(f"{BASE}/dashboards/{dashboard['id']}/filters/when/options").json()
    assert dates["min"] == str(frame["order_date"].min().date())
    assert dates["max"] == str(frame["order_date"].max().date())
    assert (
        client.get(f"{BASE}/dashboards/{dashboard['id']}/filters/ghost/options").status_code == 404
    )


def test_a_long_list_of_choices_is_cut_and_says_so(studio):
    dashboard = make_dashboard(
        studio,
        [kpi("n", "rows")],
        [{"id": "rows", "op": "count"}],
        filters=[{"id": "product", "field": "product", "kind": "category"}],
    )
    got = (
        studio["client"].get(f"{BASE}/dashboards/{dashboard['id']}/filters/product/options").json()
    )
    assert len(got["values"]) == min(studio["frame"]["product"].nunique(), 500)
    assert got["truncated"] is (studio["frame"]["product"].nunique() > 500)


# --- layout -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "layout, words",
    [
        (
            [
                {"tile": "a", "x": 0, "y": 0, "w": 4, "h": 2},
                {"tile": "b", "x": 3, "y": 1, "w": 4, "h": 2},
            ],
            "overlap",
        ),
        ([{"tile": "a", "x": 10, "y": 0, "w": 4, "h": 2}], "past the right edge"),
    ],
)
def test_a_layout_that_overlaps_or_leaves_the_grid_is_refused(studio, layout, words):
    tiles = [kpi("a", "rows"), kpi("b", "rows")]
    refused = try_save(studio, tiles, [{"id": "rows", "op": "count"}], layout=layout)
    assert refused.status_code == 422 and words in refused.json()["detail"]


def test_the_state_is_one_plain_object():
    start = states.DashboardState.model_validate(
        {"filters": {"region": ["North"]}, "selections": {"regions": ["North"]}, "grain": "month"}
    )
    assert states.DashboardState.model_validate_json(start.model_dump_json()) == start
