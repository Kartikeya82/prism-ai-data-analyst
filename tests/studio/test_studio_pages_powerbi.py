"""Studio v2, Week 13: pages in the Power BI export. Every JSON file must pass Microsoft's published schema;
a page becomes a Power BI page, a detail page a drill-through page, a tooltip page a tooltip page. A page's
own filter is a slicer on that page only; a dashboard filter is one synced slicer on every page. A
one-page dashboard is written as before. Opening the project in Power BI Desktop is a separate check that
was not done for these pages (see docs/studio-week13.md)."""

import copy
import io
import json
import zipfile

from backend.studio.powerbi import package, pbir
from backend.studio.spec import parse
from tests.studio.helpers import BASE
from tests.studio.test_studio_pages import paged, spec_of  # noqa: F401  (the fixture and the spec)


def written(spec: dict) -> dict:
    files = pbir.files(parse(spec), "Sales")
    assert package.validate(files) == []
    return {path: json.loads(text) for path, text in files.items()}


def test_every_page_is_written_and_valid(paged):
    files = written(paged["spec"])
    order = files["definition/pages/pages.json"]["pageOrder"]
    assert order == [
        "ReportSection",
        "ReportSection_second",
        "ReportSection_details",
        "ReportSection_tip",
    ]
    for name in order:
        assert files[f"definition/pages/{name}/page.json"]["name"] == name
    assert files["definition/pages/ReportSection/page.json"]["displayName"] == "Sales"


def test_a_detail_page_is_a_drill_through_page_on_its_column(paged):
    page = written(paged["spec"])["definition/pages/ReportSection_details/page.json"]
    assert page["type"] == "Drillthrough" and page["pageBinding"]["type"] == "Drillthrough"
    parameter = page["pageBinding"]["parameters"][0]
    column = parameter["fieldExpr"]["Column"]
    assert column["Property"] == "region"
    assert page["filterConfig"]["filters"][0]["name"] == parameter["boundFilter"]
    assert page["filterConfig"]["filters"][0]["howCreated"] == "Drillthrough"


def test_a_tooltip_page_is_small_and_the_tile_points_at_it(paged):
    files = written(paged["spec"])
    tip = files["definition/pages/ReportSection_tip/page.json"]
    assert tip["type"] == "Tooltip" and tip["width"] == 320 and tip["height"] >= 240
    assert tip["pageBinding"]["type"] == "Tooltip"
    bar = files["definition/pages/ReportSection/visuals/regions/visual.json"]
    shown = bar["visual"]["objects"]["visualTooltip"][0]["properties"]
    assert shown["section"]["expr"]["Literal"]["Value"] == "'ReportSection_tip'"
    assert shown["type"]["expr"]["Literal"]["Value"] == "'ReportPage'"
    cats = files["definition/pages/ReportSection/visuals/cats/visual.json"]
    assert "visualTooltip" not in cats["visual"].get("objects", {})


def test_tiles_are_on_their_own_pages(paged):
    files = written(paged["spec"])

    def visuals(page: str) -> set[str]:
        prefix = f"definition/pages/{page}/visuals/"
        return {p[len(prefix) :].split("/")[0] for p in files if p.startswith(prefix)}

    assert {"total", "regions", "cats"} <= visuals("ReportSection")
    assert "s_total" not in visuals("ReportSection") and "s_total" in visuals(
        "ReportSection_second"
    )
    assert {"d_total", "d_orders", "d_cats"} <= visuals("ReportSection_details")
    assert {"t_total", "t_orders"} == visuals("ReportSection_tip")  # no slicers on a tooltip


def test_a_page_filter_is_a_slicer_on_its_page_and_a_dashboard_filter_is_synced(paged):
    files = written(paged["spec"])

    def slicers(page: str) -> dict:
        prefix = f"definition/pages/{page}/visuals/"
        return {
            p[len(prefix) :].split("/")[0]: v
            for p, v in files.items()
            if p.startswith(prefix) and "/slicer_" in p
        }

    assert set(slicers("ReportSection")) == {
        "slicer_when"
    }  # the page filter is not on the first page
    assert set(slicers("ReportSection_second")) == {"slicer_when", "slicer_second_region"}
    assert (
        slicers("ReportSection_second")["slicer_second_region"]["visual"].get("syncGroup") is None
    )
    for page in ("ReportSection", "ReportSection_second", "ReportSection_details"):
        assert slicers(page)["slicer_when"]["visual"]["syncGroup"]["groupName"] == "sync_when"
    first = files["definition/pages/ReportSection/page.json"]["visualInteractions"]
    assert all(
        "s_total" not in i["source"] + i["target"] for i in first
    )  # no interaction across pages


def test_a_one_page_dashboard_is_written_as_before(paged):
    one = copy.deepcopy(paged["spec"])
    one["pages"] = [{"id": "page1", "title": "Page 1"}]
    one["tiles"] = [t for t in one["tiles"] if not t.get("page")]
    for t in one["tiles"]:
        t.pop("tooltip", None)
    one["layout"] = [p for p in one["layout"] if p["tile"] in {t["id"] for t in one["tiles"]}]
    files = written(one)
    assert files["definition/pages/pages.json"]["pageOrder"] == ["ReportSection"]
    assert "pageBinding" not in files["definition/pages/ReportSection/page.json"]
    slicer = files["definition/pages/ReportSection/visuals/slicer_when/visual.json"]
    assert "syncGroup" not in slicer["visual"]


def test_the_export_endpoint_holds_every_page(paged):
    client = paged["client"]
    got = client.post(f"{BASE}/dashboards/{paged['id']}/export/powerbi", json={})
    if (
        got.status_code == 409
    ):  # the hard data's region has "north" and "North": Power BI would merge them
        assert "capital" in got.json()["detail"].lower()
        return
    assert got.status_code == 200, got.text
    names = zipfile.ZipFile(io.BytesIO(got.content)).namelist()
    for page in (
        "ReportSection",
        "ReportSection_second",
        "ReportSection_details",
        "ReportSection_tip",
    ):
        assert any(f"/definition/pages/{page}/page.json" in n for n in names), page
