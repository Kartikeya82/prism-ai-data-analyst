"""Studio v2, Week 13: pages, page filters, drill-through, tooltips and hierarchies.

Every test that computes runs on the clean and the hard benchmark dataset. The numbers are checked
against pandas on the raw file. The dataset gets two derived columns: `category` (each product belongs
to exactly one: a sound hierarchy) while `region` is sold in by every product (an unsound one)."""

import copy

import pandas as pd
import pytest

from backend.studio import migrations, pages
from backend.studio import state as states
from backend.studio import store
from backend.studio.spec import SPEC_VERSION, SpecError, parse
from tests.studio.helpers import BASE, run

WHEN = {"start": "2026-02-01", "end": "2026-04-30"}


def close(a, b) -> bool:
    return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))


def revenue(frame: pd.DataFrame) -> float:
    return float(frame["amount"].sum())


def of_region(frame: pd.DataFrame, label: str) -> pd.DataFrame:
    return frame[frame["region"].isna()] if label == "Unknown" else frame[frame["region"] == label]


def spec_of(dataset: dict) -> dict:
    return {
        "spec_version": SPEC_VERSION,
        "dataset": dataset,
        "main_date": "order_date",
        "measures": [
            {"id": "revenue", "op": "sum", "field": "amount"},
            {"id": "orders", "op": "count"},
        ],
        "dimensions": [
            {"id": "by_region", "field": "region"},
            {"id": "by_category", "field": "category"},
        ],
        "filters": [{"id": "when", "field": "order_date", "kind": "date"}],
        "pages": [
            {"id": "overview", "title": "Overview"},
            {
                "id": "second",
                "title": "Second",
                "filters": [{"id": "second_region", "field": "region", "kind": "category"}],
            },
            {"id": "details", "title": "Region details", "kind": "detail", "field": "region"},
            {"id": "tip", "title": "Region tooltip", "kind": "tooltip", "field": "region"},
        ],
        "tiles": [
            {"id": "total", "kind": "kpi", "measure": "revenue", "title": "Revenue"},
            {
                "id": "regions",
                "kind": "bar",
                "measure": "revenue",
                "dimension": "by_region",
                "title": "Revenue by region",
                "tooltip": "tip",
            },
            {
                "id": "cats",
                "kind": "bar",
                "measure": "revenue",
                "dimension": "by_category",
                "title": "Revenue by category",
            },
            {"id": "s_total", "kind": "kpi", "measure": "revenue", "page": "second"},
            {
                "id": "s_regions",
                "kind": "bar",
                "measure": "revenue",
                "dimension": "by_region",
                "page": "second",
            },
            {"id": "d_total", "kind": "kpi", "measure": "revenue", "page": "details"},
            {"id": "d_orders", "kind": "kpi", "measure": "orders", "page": "details"},
            {
                "id": "d_cats",
                "kind": "bar",
                "measure": "revenue",
                "dimension": "by_category",
                "page": "details",
            },
            {"id": "t_total", "kind": "kpi", "measure": "revenue", "page": "tip"},
            {"id": "t_orders", "kind": "kpi", "measure": "orders", "page": "tip"},
        ],
        "layout": [
            {"tile": "total", "x": 0, "y": 0, "w": 3, "h": 2},
            {"tile": "regions", "x": 3, "y": 0, "w": 6, "h": 4},
            {"tile": "cats", "x": 0, "y": 4, "w": 6, "h": 4},
            {"tile": "s_total", "x": 0, "y": 0, "w": 3, "h": 2},  # the same places, on another page
            {"tile": "s_regions", "x": 3, "y": 0, "w": 6, "h": 4},
            {"tile": "d_total", "x": 0, "y": 0, "w": 3, "h": 2},
            {"tile": "d_orders", "x": 3, "y": 0, "w": 3, "h": 2},
            {"tile": "d_cats", "x": 0, "y": 2, "w": 6, "h": 4},
            {"tile": "t_total", "x": 0, "y": 0, "w": 6, "h": 2},
            {"tile": "t_orders", "x": 6, "y": 0, "w": 6, "h": 2},
        ],
    }


@pytest.fixture
def paged(studio, tmp_path):
    """A saved multi-page dashboard on the dataset plus a `category` column made from `product`."""
    client = studio["client"]
    frame = studio["frame"].copy()
    frame["category"] = frame["product"].map(lambda p: f"C{int(p[1:]) % 5}")
    path = tmp_path / "catalog.parquet"
    frame.to_parquet(path, index=False)
    uploaded = client.post("/datasets/upload", files={"file": (path.name, path.read_bytes())})
    assert uploaded.status_code == 201, uploaded.text
    created = client.post(f"{BASE}/dashboards", json={"dataset_id": uploaded.json()["dataset_id"]})
    assert created.status_code == 201, created.text
    spec = spec_of(created.json()["spec"]["dataset"])
    saved = client.put(f"{BASE}/dashboards/{created.json()['id']}", json=spec)
    assert saved.status_code == 200, saved.text
    return {
        **studio,
        "frame": frame,
        "id": created.json()["id"],
        "spec": spec,
        "dataset_id": uploaded.json()["dataset_id"],
    }


def value(result: dict, tile: str) -> float:
    got = result["tiles"][tile]
    assert got["status"] == "done", got
    return got["value"]


# --- the spec: pages, migration, refusals ------------------------------------------------------------


def test_a_saved_multi_page_dashboard_reloads_with_its_pages(paged):
    client = paged["client"]
    got = client.get(f"{BASE}/dashboards/{paged['id']}").json()["spec"]
    assert [p["id"] for p in got["pages"]] == ["overview", "second", "details", "tip"]
    assert got["pages"][1]["filters"][0]["id"] == "second_region"
    assert [t["id"] for t in got["tiles"] if t.get("page") == "details"] == [
        "d_total",
        "d_orders",
        "d_cats",
    ]
    assert got["tiles"][1]["tooltip"] == "tip"


def test_a_version_1_spec_is_migrated_to_one_page_and_still_runs(studio):
    client = studio["client"]
    created = client.post(f"{BASE}/dashboards", json={"dataset_id": studio["dataset_id"]})
    old = copy.deepcopy(created.json()["spec"])
    old.pop("pages"), old.pop("hierarchies")
    old["spec_version"] = 1
    store.save(created.json()["id"], old)  # as an old Studio stored it
    opened = client.get(f"{BASE}/dashboards/{created.json()['id']}").json()["spec"]
    assert opened["spec_version"] == SPEC_VERSION == 3
    assert [p["id"] for p in opened["pages"]] == ["page1"]
    assert opened["hierarchies"] == []
    assert all(t.get("page") is None for t in opened["tiles"])  # no page named: the first page
    assert parse(old).model_dump(mode="json") == parse(opened).model_dump(mode="json")
    finished = run({**studio, "id": created.json()["id"]})
    assert all(t["status"] == "done" for t in finished["tiles"].values())


def test_the_version_1_to_2_step_keeps_everything_else():
    old = {"spec_version": 1, "tiles": [{"id": "a"}], "measures": []}
    new = migrations.migrate(old)
    assert new["spec_version"] == 3 and new["tiles"] == old["tiles"]
    assert new["pages"][0]["id"] == "page1"


def _reasons(raw: dict) -> str:
    with pytest.raises(SpecError) as caught:
        parse(raw)
    return " ".join(caught.value.reasons)


def test_the_spec_refuses_bad_pages_with_a_reason(paged):
    base = paged["spec"]

    def changed(edit):
        raw = copy.deepcopy(base)
        edit(raw)
        return _reasons(raw)

    assert "'nowhere' that does not exist" in changed(
        lambda r: r["tiles"][0].update(page="nowhere")
    )
    assert "Two pages are called 'second'" in changed(lambda r: r["pages"].append({"id": "second"}))
    assert "first page" in changed(lambda r: r["pages"].reverse())
    assert "needs the column" in changed(lambda r: r["pages"][2].pop("field"))
    assert "not a category column" in changed(lambda r: r["pages"][2].update(field="amount"))
    assert "tooltip page" in changed(lambda r: r["tiles"][1].update(tooltip="second"))
    assert "groups 'category'" in changed(lambda r: r["tiles"][2].update(tooltip="tip"))
    assert "Two filters are called 'when'" in changed(
        lambda r: r["pages"][1]["filters"].append(
            {"id": "when", "field": "region", "kind": "category"}
        )
    )
    assert "which is not on that page" in changed(
        lambda r: r["pages"][1]["filters"][0].update(applies_to=["total"])
    )
    assert "a tooltip is small" in changed(
        lambda r: r["tiles"].extend(
            {"id": f"x{n}", "kind": "kpi", "measure": "orders", "page": "tip"} for n in range(3)
        )
    )
    assert "holds only" in changed(
        lambda r: r["tiles"].append(
            {
                "id": "tt",
                "kind": "table",
                "measures": ["orders"],
                "dimension": "by_region",
                "page": "tip",
            }
        )
    )


def test_tiles_on_different_pages_may_share_a_place_but_not_on_one_page(paged):
    raw = copy.deepcopy(paged["spec"])
    parse(raw)  # total and s_total are both at 0,0
    raw["layout"][3] = {"tile": "s_total", "x": 0, "y": 0, "w": 12, "h": 4}  # over s_regions
    assert "'s_total' and 's_regions' overlap" in _reasons(raw)


# --- page filters do not leak -------------------------------------------------------------------------


def test_a_page_filter_reaches_its_own_page_only(paged):
    frame = paged["frame"]
    state = {"filters": {"second_region": ["North"]}}
    other = run(paged, {**state, "page": "overview"})
    assert close(value(other, "total"), revenue(frame))  # no leak to the first page
    own = run(paged, {**state, "page": "second"})
    assert close(value(own, "s_total"), revenue(frame[frame["region"] == "North"]))
    plain = run(paged, {"page": "second"})
    assert close(value(plain, "s_total"), revenue(frame))


def test_a_page_filter_does_not_reach_the_pages_a_value_opens(paged):
    """Only a page's own filter is private to it; a detail page does not take another page's filter
    unless the value was clicked on that page (then it is part of what the value means)."""
    frame = paged["frame"]
    state = {
        "filters": {"second_region": ["North"]},
        "page": "details",
        "drill": {"tile": "regions", "values": ["South"], "from_page": "overview"},
    }
    got = run(paged, state)
    assert close(value(got, "d_total"), revenue(frame[frame["region"] == "South"]))


def test_a_dashboard_filter_reaches_every_page(paged):
    frame = paged["frame"]
    days = pd.to_datetime(frame["order_date"]).dt.strftime("%Y-%m-%d")
    inside = frame[(days >= WHEN["start"]) & (days <= WHEN["end"])]
    for page, tile in (("overview", "total"), ("second", "s_total")):
        got = run(paged, {"filters": {"when": WHEN}, "page": page})
        assert close(value(got, tile), revenue(inside))


def test_a_selection_on_one_page_filters_that_page_only(paged):
    frame = paged["frame"]
    state = {"selections": {"s_regions": ["East"]}}
    assert close(value(run(paged, {**state, "page": "overview"}), "total"), revenue(frame))
    second = run(paged, {**state, "page": "second"})
    assert second["tiles"]["s_regions"]["highlight"] == ["East"]


def test_only_the_page_on_show_is_run(paged):
    got = run(paged, {"page": "second"})
    assert set(got["tiles"]) == {"s_total", "s_regions"}
    assert set(run(paged)["tiles"]) == {"total", "regions", "cats"}


def test_a_state_naming_a_missing_page_or_filter_is_refused(paged):
    client = paged["client"]
    base = f"{BASE}/dashboards/{paged['id']}/run"
    assert client.post(base, json={"state": {"page": "ghost"}}).status_code == 422
    assert client.post(base, json={"state": {"filters": {"ghost": ["x"]}}}).status_code == 422
    bad = {
        "page": "overview",
        "drill": {"tile": "regions", "values": ["North"], "from_page": "overview"},
    }
    assert "ordinary page" in client.post(base, json={"state": bad}).json()["detail"]
    wrong = {
        "page": "details",
        "drill": {"tile": "cats", "values": ["C1"], "from_page": "overview"},
    }
    assert "groups 'category'" in client.post(base, json={"state": wrong}).json()["detail"]


# --- drill-through ------------------------------------------------------------------------------------


def drilled(label: str, **more) -> dict:
    return {
        "page": "details",
        "drill": {"tile": "regions", "values": [label], "from_page": "overview"},
        **more,
    }


def test_drill_through_totals_equal_the_clicked_value(paged):
    frame = paged["frame"]
    first = run(paged)
    rows = first["tiles"]["regions"]["rows"]
    assert len(rows) >= 4
    for label, clicked in rows:  # every bar, including "Unknown" on the hard data
        detail = run(paged, drilled(label))
        assert close(value(detail, "d_total"), clicked), label
        assert close(value(detail, "d_total"), revenue(of_region(frame, label))), label
        assert value(detail, "d_orders") == len(of_region(frame, label))
        categories = detail["tiles"]["d_cats"]["rows"]  # the page is one value, broken down
        assert close(sum(v for _, v in categories if v is not None), clicked)


def test_drill_through_totals_equal_the_clicked_value_under_filters_and_selections(paged):
    """What restricted the clicked bar still applies on the detail page, so the totals still match."""
    frame = paged["frame"]
    days = pd.to_datetime(frame["order_date"]).dt.strftime("%Y-%m-%d")
    inside = frame[(days >= WHEN["start"]) & (days <= WHEN["end"])]
    state = {"filters": {"when": WHEN}, "selections": {"cats": ["C1", "C2"]}}
    clicked = run(paged, state)["tiles"]["regions"]["rows"]
    assert clicked
    for label, shown in clicked:
        detail = run(paged, drilled(label, **state))
        rows = of_region(inside[inside["category"].isin(["C1", "C2"])], label)
        assert close(value(detail, "d_total"), shown), label
        assert close(shown, revenue(rows)), label


def test_the_detail_page_says_what_it_is_filtered_to(paged):
    detail = run(paged, drilled("North", filters={"when": WHEN}))
    where = detail["tiles"]["d_total"]["method"]
    assert "region: North" in where and "order_date: 2026-02-01 to 2026-04-30" in where


def test_back_returns_to_the_page_the_value_was_opened_from():
    state = states.DashboardState()
    state = states.apply(
        state,
        {
            "type": "drill",
            "tile": "regions",
            "value": "North",
            "page": "details",
            "from_page": "overview",
        },
    )
    assert state.page == "details" and state.drill.values == ["North"]
    back = states.apply(state, {"type": "back"})
    assert back.page == "overview" and back.drill is None
    assert states.apply(back, {"type": "open_page", "page": "second"}).page == "second"


# --- tooltips -----------------------------------------------------------------------------------------


def hover(paged, label: str, state: dict | None = None):
    return paged["client"].post(
        f"{BASE}/dashboards/{paged['id']}/tooltip",
        json={"tile": "regions", "value": label, "state": state or {}},
    )


def test_a_tooltip_shows_the_values_for_the_hovered_bar_and_is_cached(paged):
    frame = paged["frame"]
    label = run(paged)["tiles"]["regions"]["rows"][0][0]
    first = hover(paged, label)
    assert first.status_code == 200, first.text
    body = first.json()
    assert set(body["tiles"]) == {"t_total", "t_orders"} and body["page"]["id"] == "tip"
    assert close(body["tiles"]["t_total"]["value"], revenue(of_region(frame, label)))
    assert body["tiles"]["t_orders"]["value"] == len(of_region(frame, label))
    again = hover(paged, label).json()  # asked a second time: answered from the cache
    assert (
        again["queries"] == 0
        and again["tiles"]["t_total"]["value"] == body["tiles"]["t_total"]["value"]
    )


def test_a_tooltip_follows_the_filters_on_the_hovered_tile(paged):
    frame = paged["frame"]
    state = {"selections": {"cats": ["C3"]}}
    got = hover(paged, "North", state).json()
    rows = of_region(frame[frame["category"] == "C3"], "North")
    assert close(got["tiles"]["t_total"]["value"], revenue(rows))


def test_a_tile_without_a_tooltip_is_refused(paged):
    client = paged["client"]
    refused = client.post(
        f"{BASE}/dashboards/{paged['id']}/tooltip", json={"tile": "cats", "value": "C1"}
    )
    assert refused.status_code == 422 and "no tooltip" in refused.json()["detail"]


# --- hierarchies --------------------------------------------------------------------------------------


def check(paged, levels):
    return paged["client"].post(
        f"{BASE}/hierarchies/check", json={"dataset_id": paged["dataset_id"], "levels": levels}
    )


def test_a_sound_hierarchy_passes(paged):
    got = check(paged, ["category", "product"])
    assert got.status_code == 200 and got.json()["ok"] is True
    assert got.json()["pairs"][0]["breaking"] == []


def test_an_inconsistent_hierarchy_is_refused_with_the_rows_that_break_it(paged):
    frame = paged["frame"]
    got = check(paged, ["region", "product"]).json()
    assert got["ok"] is False
    shown = got["pairs"][0]["breaking"]
    assert shown and "does not sit under exactly one 'region'" in got["reasons"][0]
    parents = frame.assign(region=frame["region"].fillna("Unknown")).groupby("product")["region"]
    truth = parents.nunique()
    for (
        row
    ) in shown:  # every child named really has more than one parent, and the parents are right
        assert truth[row["child"]] > 1
        assert row["parents"] == sorted(parents.get_group(row["child"]).unique())
    assert got["pairs"][0]["more"] == (int((truth > 1).sum()) > 50)


def test_the_check_names_a_child_with_two_parents_exactly(paged):
    """A made-up case: one product listed under a second category."""
    frame = paged["frame"].copy()
    frame.loc[frame["product"] == frame["product"].iloc[0], "category"] = "C9"
    frame.loc[frame.index[frame["product"] == frame["product"].iloc[0]][::2], "category"] = "C8"
    path = paged["client"]  # upload the edited frame as its own dataset
    import io

    buffer = io.BytesIO()
    frame.to_parquet(buffer, index=False)
    uploaded = path.post("/datasets/upload", files={"file": ("bent.parquet", buffer.getvalue())})
    got = path.post(
        f"{BASE}/hierarchies/check",
        json={"dataset_id": uploaded.json()["dataset_id"], "levels": ["category", "product"]},
    ).json()
    bent = frame["product"].iloc[0]
    assert got["ok"] is False
    assert [b for b in got["pairs"][0]["breaking"] if b["child"] == bent][0]["parents"] == [
        "C8",
        "C9",
    ]


def test_the_check_refuses_what_is_not_a_hierarchy(paged):
    assert check(paged, ["region"]).status_code == 422
    assert check(paged, ["region", "region"]).status_code == 422
    assert check(paged, ["region", "ghost"]).status_code == 422
    assert "not a category column" in check(paged, ["region", "amount"]).json()["detail"]


def test_prism_proposes_only_hierarchies_that_hold(paged):
    got = (
        paged["client"]
        .post(f"{BASE}/hierarchies/check", json={"dataset_id": paged["dataset_id"]})
        .json()
    )
    assert {"levels": ["category", "product"]} in got["proposals"]
    for proposal in got["proposals"]:
        assert check(paged, proposal["levels"]).json()["ok"] is True
    assert {"levels": ["region", "product"]} not in got["proposals"]


def test_saving_an_inconsistent_hierarchy_is_refused_and_a_sound_one_is_kept(paged):
    client, base = paged["client"], f"{BASE}/dashboards/{paged['id']}"
    bad = {**paged["spec"], "hierarchies": [{"id": "geo", "levels": ["region", "product"]}]}
    refused = client.put(base, json=bad)
    assert (
        refused.status_code == 422
        and "does not sit under exactly one 'region'" in refused.json()["detail"]
    )
    assert client.get(base).json()["spec"]["hierarchies"] == []
    good = {
        **paged["spec"],
        "hierarchies": [{"id": "catalogue", "levels": ["category", "product"]}],
    }
    assert client.put(base, json=good).status_code == 200
    assert client.get(base).json()["spec"]["hierarchies"][0]["levels"] == ["category", "product"]
    assert client.put(base, json=good).status_code == 200  # already saved: not checked again


def test_the_spec_refuses_a_hierarchy_with_a_missing_or_number_column(paged):
    raw = copy.deepcopy(paged["spec"])
    raw["hierarchies"] = [{"id": "h", "levels": ["category", "amount"]}]
    assert "not a category column" in _reasons(raw)
    raw["hierarchies"] = [{"id": "h", "levels": ["category"]}]
    assert "at least two levels" in _reasons(raw)


# --- undo and history, the edit lock, the pages on disk -----------------------------------------------


def test_adding_a_page_is_one_undoable_step(paged):
    client, base = paged["client"], f"{BASE}/dashboards/{paged['id']}"
    more = copy.deepcopy(paged["spec"])
    more["pages"].append({"id": "extra", "title": "Extra"})
    more["tiles"].append({"id": "e_total", "kind": "kpi", "measure": "orders", "page": "extra"})
    more["layout"].append({"tile": "e_total", "x": 0, "y": 0, "w": 3, "h": 2})
    changed = client.post(f"{base}/patch", json={"spec": more, "summary": "Adds a page"})
    assert changed.status_code == 200 and changed.json()["can_undo"]
    assert [p["id"] for p in changed.json()["spec"]["pages"]][-1] == "extra"
    assert value(run(paged, {"page": "extra"}), "e_total") == len(paged["frame"])
    undone = client.post(f"{base}/undo").json()
    assert [p["id"] for p in undone["spec"]["pages"]] == ["overview", "second", "details", "tip"]
    assert "e_total" not in [t["id"] for t in undone["spec"]["tiles"]]
    redone = client.post(f"{base}/redo").json()
    assert redone["spec"]["pages"][-1]["id"] == "extra"


def test_another_window_cannot_change_the_pages_until_it_takes_over(paged):
    client, base = paged["client"], f"{BASE}/dashboards/{paged['id']}"
    client.post(f"{base}/lock", json={"window": "one"})
    more = copy.deepcopy(paged["spec"])
    more["pages"].append({"id": "extra", "title": "Extra"})
    refused = client.put(base, json=more, headers={"X-Studio-Window": "two"})
    assert refused.status_code == 409
    assert "extra" not in [p["id"] for p in client.get(base).json()["spec"]["pages"]]
    assert client.put(base, json=more, headers={"X-Studio-Window": "one"}).status_code == 200


def test_a_new_tile_asked_for_on_a_page_lands_on_that_page(paged):
    client, base = paged["client"], f"{BASE}/dashboards/{paged['id']}"
    answer = client.post(
        f"{base}/ask", json={"request": "add a bar chart of orders by region", "page": "second"}
    ).json()
    if answer["kind"] != "patch":
        pytest.skip("the request needs the model: " + str(answer))
    added = [o for o in answer["patch"] if o["op"] == "add" and o["kind"] == "tile"]
    assert added and all(o["value"]["page"] == "second" for o in added)
    applied = client.post(f"{base}/patch", json={"patch": {"ops": answer["patch"]}})
    assert applied.status_code == 200, applied.text
    on = [t for t in applied.json()["spec"]["tiles"] if t["id"] == added[0]["id"]]
    assert on[0]["page"] == "second"


def test_the_html_export_holds_the_page_on_show(paged):
    client, base = paged["client"], f"{BASE}/dashboards/{paged['id']}/export/html"
    got = client.post(
        base, json={"mode": "aggregated", "dry_run": True, "state": {"page": "second"}}
    )
    assert got.status_code == 200 and "page on show" in got.json()["page_note"]
    page = client.post(base, json={"mode": "aggregated", "state": {"page": "second"}})
    assert page.status_code == 200
    assert '"s_total"' in page.text and '"cats"' not in page.text


def test_pages_helpers_resolve_the_first_page_for_tiles_with_none(paged):
    spec = parse(paged["spec"])
    assert pages.page_id(spec, spec.tiles[0]) == "overview"
    assert [t.id for t in pages.tiles_on(spec, "overview")] == ["total", "regions", "cats"]
    flat, state = pages.flatten(
        spec, states.DashboardState(page="second", selections={"regions": ["North"]})
    )
    assert [t.id for t in flat.tiles] == ["s_total", "s_regions"] and state.selections == {}
    assert [f.id for f in flat.filters] == ["when", "second_region"]


def test_add_a_page_called_is_understood_by_rule_and_one_step_of_history(dashboard):
    client, base = dashboard["client"], f"{BASE}/dashboards/{dashboard['id']}"
    answer = client.post(f"{base}/ask", json={"request": "add a page called Sales details"}).json()
    assert answer["kind"] == "patch" and answer["source"] == "rules"
    assert answer["patch"] == [
        {"op": "add", "kind": "page", "id": "sales_details", "value": {"title": "Sales details"}}
    ]
    assert answer["summary"] == "Adds 1 page."
    applied = client.post(f"{base}/patch", json={"patch": {"ops": answer["patch"]}})
    assert applied.status_code == 200, applied.text
    assert [p["id"] for p in applied.json()["spec"]["pages"]] == ["page1", "sales_details"]
    assert client.post(f"{base}/undo").json()["spec"]["pages"][0]["id"] == "page1"
    again = client.post(f"{base}/ask", json={"request": "add a page"}).json()
    assert again["kind"] == "none" and "call the page" in again["message"]


def test_a_page_can_be_added_without_the_word_called(dashboard):
    client, base = dashboard["client"], f"{BASE}/dashboards/{dashboard['id']}"
    for request, title in (
        ("add page sale details", "sale details"),
        ("new page Overview", "Overview"),
    ):
        answer = client.post(f"{base}/ask", json={"request": request}).json()
        assert answer["kind"] == "patch" and answer["patch"][0]["value"] == {
            "title": title
        }, request
    other = client.post(f"{base}/ask", json={"request": "add page filter on region"}).json()
    assert not any(
        op.get("kind") == "page" for op in other.get("patch") or []
    )  # not a page called "filter on region"
