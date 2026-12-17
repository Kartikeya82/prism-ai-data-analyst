"""Studio Week 12: the HTML export carries what each advanced chart needs to be drawn offline, and its script
has a drawing for each. (That the page draws them in a real browser was checked by hand; see
docs/studio-week12.md.)"""

import json
import re

from backend.studio import export_html
from tests.studio.helpers import BASE, make_dashboard
from tests.studio.test_studio_advanced_charts import (
    DIMENSIONS,
    FILTERS,
    FIRST,
    MEASURES,
    SECOND,
)

TILES = [
    {
        "id": "wf",
        "kind": "waterfall",
        "measure": "total",
        "dimension": "by_status",
        "periods": [FIRST, SECOND],
    },
    {
        "id": "fn",
        "kind": "funnel",
        "measure": "rows",
        "dimension": "by_status",
        "stages": ["completed", "cancelled"],
    },
    {"id": "tm", "kind": "treemap", "measure": "total", "dimension": "by_status"},
    {
        "id": "sm",
        "kind": "small_multiples",
        "measure": "total",
        "dimension": "by_month",
        "series": "by_status",
    },
    {"id": "gg", "kind": "gauge", "measure": "total", "target": 1_000_000},
    {"id": "bx", "kind": "box_plot", "field": "amount", "dimension": "by_status"},
    {"id": "bl", "kind": "bullet", "measure": "total", "target": 50_000, "dimension": "by_status"},
    {
        "id": "sk",
        "kind": "sankey",
        "measure": "rows",
        "dimension": "by_region",
        "series": "by_status",
    },
]
# What the page needs from each tile: the field `drawn` looks at, and the ones its drawing reads.
NEEDS = {
    "wf": ("steps", ["steps"]),
    "fn": ("stages", ["stages"]),
    "tm": ("tree", ["tree"]),
    "sm": ("series", ["series", "categories", "panel_kind"]),
    "gg": ("axis", ["value", "target", "target_display", "reach_display", "axis"]),
    "bx": ("boxes", ["boxes", "field"]),
    "bl": ("targets", ["rows", "targets", "target_display", "reach_display"]),
    "sk": ("series", ["series", "categories"]),
}


def test_the_export_holds_each_advanced_charts_numbers_and_the_script_draws_it(studio):
    spec = make_dashboard(
        studio, TILES, MEASURES, DIMENSIONS, main_date="order_date", filters=FILTERS
    )
    got = studio["client"].post(
        f"{BASE}/dashboards/{spec['id']}/export/html",
        json={"mode": "aggregated", "state": {}, "dry_run": False},
    )
    assert got.status_code == 200, got.text
    data = json.loads(re.search(r'id="studio-data">(.*?)</script>', got.text, re.S).group(1))
    tiles = data["views"]["exported"]
    for tile in TILES:
        shown = tiles[tile["id"]]
        assert shown["status"] == "done", (tile["kind"], shown.get("error"))
        drawn, reads = NEEDS[tile["id"]]
        for key in [drawn, *reads]:
            assert shown.get(key) is not None, (tile["kind"], key)
        assert f"t.kind === '{tile['kind']}'" in export_html.SCRIPT, tile["kind"]
        assert f"{tile['kind']}: '{drawn}'" in export_html.SCRIPT, tile["kind"]
    assert all(
        key in export_html.KEEP for _, reads in NEEDS.values() for key in reads
    ), "a field a drawing reads is not kept in the file"
