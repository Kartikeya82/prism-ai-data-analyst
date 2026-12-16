"""Studio Week 6: the HTML export. Aggregated files hold no rows and open offline; the ready-made filter
views match the live dashboard; including the data is refused over the size limit."""

import json
import re

import pytest
from plotly.offline import get_plotlyjs

from backend.studio import export_html
from tests.studio.helpers import BASE, kpi, make_dashboard, run


def export(dashboard, mode="aggregated", state=None, dry_run=False):
    return dashboard["client"].post(
        f"{BASE}/dashboards/{dashboard['id']}/export/html",
        json={"mode": mode, "state": state or {}, "dry_run": dry_run},
    )


def data_of(page: str) -> dict:
    return json.loads(re.search(r'id="studio-data">(.*?)</script>', page, re.S).group(1))


@pytest.fixture(scope="module")
def plotly_js():
    return get_plotlyjs()


def test_an_aggregated_file_holds_no_rows_and_asks_nothing_of_the_network(dashboard, plotly_js):
    got = export(dashboard)
    assert got.status_code == 200 and got.headers["content-type"].startswith("text/html")
    assert "attachment" in got.headers["content-disposition"]
    page = got.text
    assert 'id="studio-rows"' not in page and "without the rows of the data" in page
    frame = dashboard["frame"]
    for stamp in frame["order_date"].dropna().head(300).dt.strftime("%Y-%m-%d %H:%M:%S"):
        assert stamp not in page and stamp.replace(" ", "T") not in page
    ours = page.replace(
        plotly_js, ""
    )  # the chart library mentions its own web addresses in its text
    for outward in (
        "http://",
        "https://",
        "<script src",
        "<link",
        "@import",
        "fetch(",
        "XMLHttpRequest",
        "WebSocket",
    ):
        assert outward not in ours, outward


def test_the_ready_made_views_match_the_live_dashboard(dashboard):
    frame = dashboard["frame"]
    regions = sorted(str(r) for r in frame["region"].dropna().unique())
    state = {"filters": {"region": [regions[0]]}}
    page = export(dashboard, state=state).text
    data = data_of(page)
    live = run(dashboard, state)
    assert data["views"]["exported"]["total"]["value"] == live["tiles"]["total"]["value"]
    assert data["views"]["exported"]["regions"]["rows"] == live["tiles"]["regions"]["rows"]
    assert "all" in data["views"]  # the unfiltered dashboard too, since the export was filtered
    region = next(f for f in data["filters"] if f["id"] == "region")
    assert set(region["values"]) >= set(regions[:3])
    for value in region["values"][:3]:
        shown = data["views"][f"region\u0000{value}"]
        want = run(dashboard, {"filters": {"region": [value]}})["tiles"]
        for tile_id in ("total", "count", "regions"):
            assert (
                shown[tile_id]["value" if tile_id != "regions" else "rows"]
                == want[tile_id]["value" if tile_id != "regions" else "rows"]
            ), (value, tile_id)


def test_filters_that_cannot_have_views_say_why(studio):
    filters = [
        {"id": "when", "field": "order_date", "kind": "date"},
        {"id": "product", "field": "product", "kind": "category"},
        {"id": "region", "field": "region", "kind": "category"},
    ]
    measures = [{"id": "revenue", "op": "sum", "field": "amount"}]
    made = make_dashboard(studio, [kpi("k", "revenue")], measures, filters=filters)
    data = data_of(export(made).text)
    by_id = {f["id"]: f for f in data["filters"]}
    assert "Date ranges" in by_id["when"]["reason"] and "values" not in by_id["when"]
    assert "More than 20 values" in by_id["product"]["reason"]
    assert by_id["region"]["values"]
    assert "all" not in data["views"]  # an unfiltered export needs no second copy of itself


def test_the_dialog_says_what_is_inside_each_mode(dashboard):
    aggregated = export(dashboard, dry_run=True).json()
    assert (
        aggregated["mode"] == "aggregated"
        and aggregated["rows"] is None
        and aggregated["warning"] is None
    )
    assert any("No rows of the data" in line for line in aggregated["contains"])
    assert any(u["filter"] == "when" for u in aggregated["unavailable"])
    state = {"filters": {"region": [str(dashboard["frame"]["region"].dropna().iloc[0])]}}
    include = export(dashboard, "include_data", state, dry_run=True).json()
    want = int((dashboard["frame"]["region"] == state["filters"]["region"][0]).sum())
    assert include["rows"] == want and include["megabytes"] > 0 and include["allowed"]
    assert "read every value" in include["warning"]
    assert any(f"{want:,} rows" in line for line in include["contains"])


def test_including_the_data_embeds_the_filtered_rows(dashboard):
    value = str(dashboard["frame"]["region"].dropna().iloc[0])
    page = export(dashboard, "include_data", {"filters": {"region": [value]}}).text
    rows = json.loads(re.search(r'id="studio-rows">(.*?)</script>', page, re.S).group(1))
    assert len(rows) == int((dashboard["frame"]["region"] == value).sum())
    assert "with the rows of the data" in page and "read every value" in page
    assert len(data_of(page)["row_columns"]) == dashboard["frame"].shape[1]


def test_including_the_data_over_the_limit_is_refused(dashboard, monkeypatch):
    monkeypatch.setattr(export_html, "LIMIT_MB", 0.001)
    assert export(dashboard, "include_data", dry_run=True).json()["allowed"] is False
    refused = export(dashboard, "include_data")
    assert refused.status_code == 422 and "over the limit" in refused.json()["detail"]
    assert export(dashboard).status_code == 200  # the aggregated file has no such limit


def test_an_unknown_mode_is_refused(dashboard):
    assert export(dashboard, "everything").status_code == 422
