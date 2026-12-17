"""Independent review of Studio Week 13 (pages, drill-through, tooltips, hierarchies): what broke.

Each test failed before its fix. Numbers are checked against pandas on the raw file, on the clean and
the hard benchmark dataset."""

import copy

import pytest

from backend.studio import store
from backend.studio.spec import SPEC_VERSION
from tests.studio.helpers import BASE, run
from tests.studio.test_studio_pages import (  # noqa: F401 (the fixture is used by name)
    close,
    paged,
    revenue,
    value,
)

# --- undo across the migration of a version 1 spec --------------------------------------------------------


def test_undo_reaches_past_the_migration_of_an_old_dashboard(studio):
    """An old dashboard's history holds version 1 specs. Opening it migrated the current spec and saved
    the result as a new step; undoing to a version 1 step migrated and saved it again as a new step, so
    the redo was lost and Undo could never get further back than the last old step."""
    client = studio["client"]
    created = client.post(f"{BASE}/dashboards", json={"dataset_id": studio["dataset_id"]})
    dashboard_id = created.json()["id"]
    old = copy.deepcopy(created.json()["spec"])
    old.pop("pages"), old.pop("hierarchies")
    old["spec_version"] = 1
    first, second = copy.deepcopy(old), copy.deepcopy(old)
    first["tiles"][0]["title"] = "First"
    second["tiles"][0]["title"] = "Second"
    store.save(dashboard_id, first)  # two steps as an old Studio stored them
    store.save(dashboard_id, second)
    base = f"{BASE}/dashboards/{dashboard_id}"
    opened = client.get(base).json()
    assert (
        opened["spec"]["tiles"][0]["title"] == "Second"
        and opened["spec"]["spec_version"] == SPEC_VERSION
    )
    titles = []
    for _ in range(3):
        got = client.post(f"{base}/undo")
        if got.status_code != 200:
            break
        titles.append(got.json()["spec"]["tiles"][0]["title"])
        assert got.json()["spec"]["spec_version"] == SPEC_VERSION
    assert "First" in titles, titles
    redone = client.post(f"{base}/redo")
    assert redone.status_code == 200, redone.text


# --- a detail page's tiles: tooltips and a second drill ----------------------------------------------


def nested_spec(spec: dict) -> dict:
    """The review's spec: the Week 13 test spec plus a category tooltip on the detail page's bar and a
    category detail page."""
    raw = copy.deepcopy(spec)
    raw["pages"] += [
        {"id": "cat_tip", "title": "Category tooltip", "kind": "tooltip", "field": "category"},
        {"id": "cat_details", "title": "Category details", "kind": "detail", "field": "category"},
    ]
    for tile in raw["tiles"]:
        if tile["id"] == "d_cats":
            tile["tooltip"] = "cat_tip"
    raw["tiles"] += [
        {"id": "ct_total", "kind": "kpi", "measure": "revenue", "page": "cat_tip"},
        {"id": "cd_total", "kind": "kpi", "measure": "revenue", "page": "cat_details"},
    ]
    raw["layout"] += [
        {"tile": "ct_total", "x": 0, "y": 0, "w": 6, "h": 2},
        {"tile": "cd_total", "x": 0, "y": 0, "w": 3, "h": 2},
    ]
    return raw


def test_a_new_tile_goes_under_the_tiles_that_name_the_first_page_too(paged):
    """A tile may name the first page or leave the page out; both are on the first page. A new tile was
    placed under the tiles that left it out only, on top of one that named it, and the patch was then
    refused for an overlap."""
    client, base = paged["client"], f"{BASE}/dashboards/{paged['id']}"
    named = {"id": "named", "kind": "kpi", "measure": "orders", "page": "overview"}
    first = client.post(
        f"{base}/patch",
        json={"patch": {"ops": [{"op": "add", "kind": "tile", "id": "named", "value": named}]}},
    )
    assert first.status_code == 200, first.text
    plain = {"kind": "kpi", "measure": "revenue"}
    second = client.post(
        f"{base}/patch",
        json={"patch": {"ops": [{"op": "add", "kind": "tile", "id": "plain", "value": plain}]}},
    )
    assert second.status_code == 200, second.text


def test_the_hierarchy_queries_are_inside_the_spark_subset_when_the_columns_hold_nulls():
    """Week 13 checked the subset with no nullable columns. On the hard data (missing regions) Spark refused
    both queries: ORDER BY without NULLS FIRST or LAST (tests/studio/test_studio_week13_review_spark.py ran it).
    """
    from backend.engines import sql_subset
    from backend.studio import hierarchies

    for sql in (
        hierarchies._breaking_sql("product", "region"),
        hierarchies._parents_sql("product", "region", ["North"]),
        hierarchies._breaking_sql("region", "product"),
        hierarchies._parents_sql("region", "product", ["P0001"]),
    ):
        sql_subset.check(sql, None)  # None: every column may hold nulls


def test_a_tooltip_on_a_detail_page_tile_is_refused_with_a_reason(paged):
    """The tooltip endpoint replaced the detail page's drill by its own, so a tooltip on the detail page of
    West showed the category's revenue over every region. A detail page's tiles have no tooltip now.
    """
    raw = nested_spec(paged["spec"])
    got = paged["client"].put(f"{BASE}/dashboards/{paged['id']}", json=raw)
    assert got.status_code == 422
    assert "tooltips are shown on ordinary pages only" in got.text


def test_details_open_from_an_ordinary_page_only(paged):
    """A second "Open details" from a detail page replaced the first value: the total on the second
    page was the category over every region, not the value clicked (West and C1). It is refused."""
    raw = nested_spec(paged["spec"])
    next(t for t in raw["tiles"] if t["id"] == "d_cats").pop("tooltip")
    client, base = paged["client"], f"{BASE}/dashboards/{paged['id']}"
    assert client.put(base, json=raw).status_code == 200
    state = {
        "page": "cat_details",
        "drill": {"tile": "d_cats", "values": ["C1"], "from_page": "details"},
    }
    started = client.post(f"{base}/run", json={"state": state})
    assert started.status_code == 422
    assert "ordinary page only" in started.json()["detail"]
    # from an ordinary page it opens, and its total is the clicked value
    raw["tiles"].append(
        {
            "id": "o_cats",
            "kind": "bar",
            "measure": "revenue",
            "dimension": "by_category",
            "page": "second",
        }
    )
    raw["layout"].append({"tile": "o_cats", "x": 0, "y": 4, "w": 6, "h": 4})
    assert client.put(base, json=raw).status_code == 200
    frame = paged["frame"]
    ok = {
        "page": "cat_details",
        "drill": {"tile": "o_cats", "values": ["C1"], "from_page": "second"},
    }
    assert close(value(run(paged, ok), "cd_total"), revenue(frame[frame["category"] == "C1"]))
