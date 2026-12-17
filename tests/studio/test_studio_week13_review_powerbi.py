"""Independent review of Studio Week 13: the Power BI export of pages, and the hierarchy check's input.
Each test failed before its fix."""

import copy
import json

from backend.studio.powerbi import package, pbir
from backend.studio.spec import parse
from tests.studio.helpers import BASE
from tests.studio.test_studio_pages import paged  # noqa: F401 (the fixture is used by name)


def test_pages_whose_ids_differ_only_in_punctuation_get_their_own_power_bi_page(paged):
    """'a-b' and 'a_b' were both written as ReportSection_a_b: one page.json overwrote the other and both
    pages' visuals landed in one folder. Ids that share their first 37 characters collided the same way.
    """
    raw = copy.deepcopy(paged["spec"])
    long = "x" * 60
    for n, page_id in enumerate(["a-b", "a_b", long + "1", long + "2"]):
        raw["pages"].append({"id": page_id, "title": f"P{n}"})
        raw["tiles"].append({"id": f"p{n}", "kind": "kpi", "measure": "orders", "page": page_id})
        raw["layout"].append({"tile": f"p{n}", "x": 0, "y": 0, "w": 3, "h": 2})
    files = pbir.files(parse(raw), "Sales")
    assert package.validate(files) == []
    order = json.loads(files["definition/pages/pages.json"])["pageOrder"]
    assert len(order) == len(set(order)) == len(raw["pages"])
    for n in range(4):
        page = order[4 + n]
        body = json.loads(files[f"definition/pages/{page}/page.json"])
        assert body["displayName"] == f"P{n}" and len(page) <= 50
        visuals = [p for p in files if p.startswith(f"definition/pages/{page}/visuals/p")]
        assert visuals == [f"definition/pages/{page}/visuals/p{n}/visual.json"]  # its tile only


def test_a_tooltip_pages_column_is_a_tooltip_field_in_desktop(paged):
    """Desktop 2.161.851.0 showed the tooltip page's column as an ordinary page filter ("region is (All)")
    and the Tooltip well empty; with howCreated Drillthrough it shows it in the Tooltip well (seen in
    Desktop, docs/studio-review-week13.md)."""
    files = pbir.files(parse(paged["spec"]), "Sales")
    tip = json.loads(files["definition/pages/ReportSection_tip/page.json"])
    assert tip["filterConfig"]["filters"][0]["howCreated"] == "Drillthrough"


def test_the_hierarchy_check_refuses_levels_that_are_not_column_names(paged):
    """A list inside `levels` was a server error (unhashable type)."""
    got = paged["client"].post(
        f"{BASE}/hierarchies/check",
        json={"dataset_id": paged["dataset_id"], "levels": [["region"], ["product"]]},
    )
    assert got.status_code == 422
    assert "Name at least two different columns" in got.json()["detail"]
