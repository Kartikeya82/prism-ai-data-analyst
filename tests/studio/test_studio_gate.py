"""Studio Week 1, the prototype gate. If one of these fails, the spec design is fixed before Week 2.

Every test runs on both benchmark datasets. Expected values are computed from the raw file with
pandas, never from Studio."""

import pandas as pd

from tests.studio.helpers import BASE, run


def _sum(frame: pd.DataFrame) -> float:
    return float(frame["amount"].sum())  # nulls are skipped, as SQL skips them


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))


def _tile(result: dict, tile_id: str) -> dict:
    tile = result["tiles"][tile_id]
    assert tile["status"] == "done", tile
    return tile


def test_1_the_kpi_total_is_the_independent_total_nulls_included(dashboard):
    result = run(dashboard)
    assert _close(_tile(result, "total")["value"], _sum(dashboard["frame"]))
    assert _tile(result, "count")["value"] == len(dashboard["frame"])


def test_2_the_bar_values_sum_to_the_kpi(dashboard):
    result = run(dashboard)
    bar = _tile(result, "regions")
    assert _close(sum(value for _, value in bar["rows"]), _tile(result, "total")["value"])
    if dashboard["kind"] == "hard":  # null regions are shown, not dropped
        unknown = [value for label, value in bar["rows"] if label == "Unknown"]
        nulls = dashboard["frame"][dashboard["frame"]["region"].isna()]
        assert len(unknown) == 1 and _close(unknown[0], _sum(nulls))


def test_3_clicking_north_filters_the_kpi_and_highlights_north_on_the_bar(dashboard):
    everything = run(dashboard)
    clicked = run(dashboard, {"selections": {"regions": ["North"]}})
    north = dashboard["frame"][dashboard["frame"]["region"] == "North"]
    assert _close(_tile(clicked, "total")["value"], _sum(north))
    assert _tile(clicked, "count")["value"] == len(north)
    bar = _tile(clicked, "regions")
    assert bar["highlight"] == ["North"]
    assert bar["rows"] == _tile(everything, "regions")["rows"]  # the bar itself is not filtered


def test_4_north_and_a_february_date_filter_combine(dashboard):
    state = {
        "filters": {"when": {"start": "2026-02-01", "end": "2026-02-28"}},
        "selections": {"regions": ["North"]},
    }
    result = run(dashboard, state)
    frame = dashboard["frame"]
    february = frame["order_date"].dt.normalize().between("2026-02-01", "2026-02-28")
    expected = frame[(frame["region"] == "North") & february]
    assert len(expected) > 0
    assert _close(_tile(result, "total")["value"], _sum(expected))
    assert _tile(result, "count")["value"] == len(expected)
    # The bar is filtered by February but not by its own selection.
    bar = {label: value for label, value in _tile(result, "regions")["rows"]}
    assert _close(bar["North"], _sum(expected))
    assert len(bar) > 1


def test_5_renaming_a_column_gives_broken_and_adding_one_gives_changed(dashboard):
    from backend.data import registry

    client, dataset_id = dashboard["client"], dashboard["dataset_id"]
    load = lambda: client.get(f"{BASE}/dashboards/{dashboard['id']}").json()  # noqa: E731
    assert load()["compatibility"]["state"] == "Compatible"
    schema = registry.get(dataset_id)["schema"]
    columns = schema["columns"]

    added = {
        **schema,
        "columns": [*columns, {"name": "notes", "type": "categorical", "null_count": 0}],
    }
    registry.update_schema(dataset_id, added)
    assert load()["compatibility"]["state"] == "Changed"

    renamed = [{**c, "name": "area"} if c["name"] == "region" else c for c in columns]
    registry.update_schema(dataset_id, {**schema, "columns": renamed})
    loaded = load()["compatibility"]
    assert loaded["state"] == "Broken" and loaded["missing"] == ["region"]
    refused = client.post(f"{BASE}/dashboards/{dashboard['id']}/run", json={"state": {}})
    assert refused.status_code == 409 and "region" in refused.json()["detail"]


def test_the_same_state_always_gives_the_same_numbers(dashboard):
    state = {"selections": {"regions": ["West"]}, "filters": {"region": ["West", "East"]}}
    a, b = run(dashboard, state), run(dashboard, state)
    for tile in ("total", "regions", "count"):
        assert (
            _tile(a, tile)["value" if tile != "regions" else "rows"]
            == _tile(b, tile)["value" if tile != "regions" else "rows"]
        )
