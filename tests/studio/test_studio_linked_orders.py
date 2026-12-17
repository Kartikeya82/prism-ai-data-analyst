"""Studio v2, Week 15 on the clean and the hard orders datasets: a lookup made from the orders' own regions is linked,
the dashboard grouped by the lookup's field has the totals of the pandas join (Unknown for an order with no region),
and a dashboard with nothing linked reads the data exactly as before (its SQL has no join in it)."""

import io

import pandas as pd
import pytest

from backend.studio import semantics
from backend.studio import state as states
from backend.studio.spec import parse
from backend.studio.state import UNKNOWN
from tests.studio.helpers import BASE, full_spec, run

MEASURES = [{"id": "revenue", "op": "sum", "field": "amount"}, {"id": "orders", "op": "count"}]


@pytest.fixture
def grouped(studio):
    """The orders with a lookup of their region values (each once) and the group each belongs to."""
    client, frame = studio["client"], studio["frame"]
    regions = sorted(frame["region"].dropna().astype(str).unique())
    lookup = pd.DataFrame(
        {"region": regions, "grp": ["A" if n % 2 else "B" for n in range(len(regions))]}
    )
    buffer = io.BytesIO()
    lookup.to_parquet(buffer)
    up = client.post(
        "/datasets/upload", files={"file": ("region_groups.parquet", buffer.getvalue())}
    )
    assert up.status_code == 201, up.text
    lookup_id = up.json()["dataset_id"]
    accepted = client.post(
        f"{BASE}/relationships",
        json={
            "main": {"dataset_id": studio["dataset_id"], "column": "region"},
            "lookup": {"dataset_id": lookup_id, "column": "region"},
        },
    )
    assert accepted.status_code == 201, accepted.text
    return {**studio, "lookup": lookup}


def test_a_lookup_grouping_equals_the_pandas_join_and_totals_still_add_up(grouped):
    client = grouped["client"]
    created = client.post(f"{BASE}/dashboards", json={"dataset_id": grouped["dataset_id"]}).json()
    assert [t["alias"] for t in created["spec"]["tables"]] == ["region_groups"]
    body = {
        **full_spec(created["spec"]["dataset"]),
        "spec_version": 3,
        "tables": created["spec"]["tables"],
        "relationships": created["spec"]["relationships"],
        "measures": MEASURES,
        "dimensions": [{"id": "by_group", "field": "region_groups.grp"}],
        "filters": [{"id": "grp", "field": "region_groups.grp", "kind": "category"}],
        "tiles": [
            {"id": "total", "kind": "kpi", "measure": "revenue"},
            {"id": "groups", "kind": "bar", "measure": "revenue", "dimension": "by_group"},
            {"id": "counts", "kind": "bar", "measure": "orders", "dimension": "by_group"},
        ],
        "layout": [],
    }
    saved = client.put(f"{BASE}/dashboards/{created['id']}", json=body)
    assert saved.status_code == 200, saved.text
    board = {**grouped, "id": created["id"]}
    tiles = run(board)["tiles"]
    frame, lookup = grouped["frame"], grouped["lookup"]
    joined = frame.assign(_k=frame["region"].astype("string")).merge(
        lookup.assign(_k=lookup["region"].astype("string")), how="left", on="_k"
    )
    assert len(joined) == len(frame)
    names = joined["grp"].astype("string").fillna(UNKNOWN)
    want = joined.groupby(names)["amount"].sum()
    got = {label: value for label, value in tiles["groups"]["rows"]}
    assert set(got) == set(want.index)
    for label in want.index:
        assert got[label] == pytest.approx(float(want[label]), rel=1e-9, abs=1e-6), label
    assert tiles["total"]["value"] == pytest.approx(float(frame["amount"].sum()))
    assert sum(got.values()) == pytest.approx(tiles["total"]["value"])
    assert sum(v for _, v in tiles["counts"]["rows"]) == len(frame)
    unknown = int(frame["region"].isna().sum())
    assert dict(map(tuple, tiles["counts"]["rows"])).get(UNKNOWN, 0) == unknown
    for tile in tiles.values():
        assert tile["status"] == "done" and tile["level"] in ("Verified", "Query checked"), tile
    one = run(board, {"filters": {"grp": ["A"]}})["tiles"]
    assert one["total"]["value"] == pytest.approx(
        float(joined.loc[joined["grp"] == "A", "amount"].sum())
    )


def test_a_dashboard_with_nothing_linked_reads_data_only(dashboard):
    spec = parse(dashboard["saved_spec"] if "saved_spec" in dashboard else dashboard["spec"])
    assert spec.tables == [] and semantics.source(spec) == "data"
    state = states.parse(spec, {})
    for tile in spec.tiles:
        sql = semantics.tile_sql(spec, tile, states.conditions(spec, state, tile.id), state)
        assert "JOIN" not in sql and " FROM data" in sql
    tiles = run(dashboard)["tiles"]
    assert all(t["status"] == "done" for t in tiles.values())
    assert all(
        "Linked tables keep every row once" not in [c["name"] for c in t["checks"]]
        for t in tiles.values()
    )
