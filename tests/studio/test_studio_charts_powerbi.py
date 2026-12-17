"""Studio Week 11: the new charts in the Power BI export. Every JSON file must pass Microsoft's published
schema (package.build checks); each exportable chart gets the right visual and roles; a chart Power BI
cannot draw blocks the export with a reason instead of being written wrongly. Opening the project in
Power BI Desktop is a separate check (see docs/studio-week11.md)."""

import json

import pytest

from backend.data import registry
from backend.studio.powerbi import package, pbir
from backend.studio.spec import parse
from tests.studio.helpers import make_dashboard

MEASURES = [
    {"id": "total", "op": "sum", "field": "amount"},
    {"id": "rows", "op": "count"},
    {"id": "mean", "op": "average", "field": "amount"},
    {"id": "units", "op": "sum", "field": "quantity"},
]
DIMENSIONS = [
    {"id": "by_status", "field": "status"},
    {"id": "by_currency", "field": "currency"},
    {"id": "by_month", "field": "order_date", "grain": "month"},
    {"id": "by_product", "field": "product"},
    {"id": "top_products", "field": "product", "top": 5},
]
RULES = [
    {"kind": "threshold", "measure": "total", "op": ">", "value": 1000, "color": "green"},
    {
        "kind": "threshold",
        "measure": "total",
        "op": "between",
        "value": 10,
        "upper": 1000,
        "color": "amber",
    },
    {"kind": "bars", "measure": "rows", "color": "blue"},
]
TILES = [
    {
        "id": "sb",
        "kind": "stacked_bar",
        "measure": "total",
        "dimension": "by_status",
        "series": "by_currency",
    },
    {
        "id": "sb100",
        "kind": "stacked_bar_100",
        "measure": "rows",
        "dimension": "by_status",
        "series": "by_currency",
    },
    {"id": "ar", "kind": "area", "measure": "total", "dimension": "by_month"},
    {
        "id": "sa",
        "kind": "stacked_area",
        "measure": "rows",
        "dimension": "by_month",
        "series": "by_currency",
    },
    {"id": "co", "kind": "combo", "measures": ["total", "rows"], "dimension": "by_status"},
    {"id": "pi", "kind": "pie", "measure": "rows", "dimension": "by_status"},
    {"id": "do", "kind": "donut", "measure": "total", "dimension": "top_products"},
    {
        "id": "mx",
        "kind": "matrix",
        "measure": "total",
        "dimension": "by_status",
        "series": "by_currency",
        "rules": [{"kind": "scale", "low": "white", "high": "green"}],
    },
    {"id": "sc", "kind": "scatter", "measures": ["total", "units"], "dimension": "by_product"},
    {
        "id": "tb",
        "kind": "table",
        "measures": ["total", "rows"],
        "dimension": "by_status",
        "rules": RULES,
    },
]
VISUALS = {
    "sb": ("columnChart", {"Category", "Series", "Y"}),  # stackedColumnChart is not a visual type
    "sb100": ("hundredPercentStackedColumnChart", {"Category", "Series", "Y"}),
    "ar": ("areaChart", {"Category", "Y"}),
    "sa": ("stackedAreaChart", {"Category", "Series", "Y"}),
    "co": ("lineClusteredColumnComboChart", {"Category", "Y", "Y2"}),
    "pi": ("pieChart", {"Category", "Y"}),
    "do": ("donutChart", {"Category", "Y"}),
    "mx": ("pivotTable", {"Rows", "Columns", "Values"}),
    "sc": ("scatterChart", {"Category", "X", "Y"}),
    "tb": ("tableEx", {"Values"}),
}


@pytest.fixture
def exported(studio):
    tiles = [{**t, "title": t["id"]} for t in TILES]
    placed = [
        {"tile": t["id"], "x": (i % 3) * 4, "y": (i // 3) * 3, "w": 4, "h": 3}
        for i, t in enumerate(tiles)
    ]
    dashboard = make_dashboard(
        studio, tiles, MEASURES, DIMENSIONS, main_date="order_date", layout=placed
    )
    return {
        **dashboard,
        "spec_obj": parse(dashboard["spec"]),
        "record": registry.get(studio["dataset_id"]),
    }


def visuals(spec) -> dict:
    out = pbir.files(spec, "t")
    prefix = f"definition/pages/{pbir.PAGE_NAME}/visuals/"
    return {
        path[len(prefix) :].split("/")[0]: json.loads(text)
        for path, text in out.items()
        if path.startswith(prefix)
    }


def test_the_export_with_every_exportable_chart_passes_the_published_schemas(exported):
    data = package.build(exported["spec_obj"], exported["record"], "Charts")
    assert len(data) > 1000  # build() raises if any file fails its schema


def test_each_chart_is_the_right_visual_with_its_fields_in_the_right_roles(exported):
    got = visuals(exported["spec_obj"])
    for tile_id, (visual_type, roles) in VISUALS.items():
        visual = got[tile_id]["visual"]
        assert visual["visualType"] == visual_type, tile_id
        assert set(visual["query"]["queryState"]) == roles, tile_id
    # the combo's bars are the first measure and its line the second, on the other axis
    state = got["co"]["visual"]["query"]["queryState"]
    assert state["Y"]["projections"][0]["queryRef"] == "data.total"
    assert state["Y2"]["projections"][0]["queryRef"] == "data.rows"
    # a stack: the group on the axis, the series split, the one measure
    state = got["sb"]["visual"]["query"]["queryState"]
    assert state["Category"]["projections"][0]["queryRef"] == "data.status"
    assert state["Series"]["projections"][0]["queryRef"] == "data.currency"
    # a dimension that keeps its top N is a TopN filter, as for a bar
    assert got["do"]["filterConfig"]["filters"][0]["type"] == "TopN"
    # a date series uses the Date table
    assert (
        got["sa"]["visual"]["query"]["queryState"]["Category"]["projections"][0]["queryRef"]
        == "Date.Month"
    )


def test_a_click_on_a_pie_or_a_stack_filters_the_other_visuals(exported):
    page = json.loads(
        pbir.files(exported["spec_obj"], "t")[f"definition/pages/{pbir.PAGE_NAME}/page.json"]
    )
    rules = {(r["source"], r["target"]): r["type"] for r in page["visualInteractions"]}
    assert rules[("pi", "sb")] == "DataFilter" and rules[("sb", "pi")] == "DataFilter"
    assert rules[("mx", "pi")] == "NoFilter" and rules[("sc", "pi")] == "NoFilter"


def test_thresholds_scales_and_data_bars_are_written_as_power_bi_formats(exported):
    got = visuals(exported["spec_obj"])
    table = got["tb"]["visual"]["objects"]
    back = table["values"][0]["properties"]["backColor"]["solid"]["color"]["expr"]
    assert table["values"][0]["selector"] == {
        "data": [{"dataViewWildcard": {"matchingOption": 1}}],  # every cell (checked in Desktop)
        "metadata": "data.total",
    }
    cases = back["Conditional"]["Cases"]
    assert cases[0]["Condition"]["Comparison"]["ComparisonKind"] == 1  # greater than
    assert cases[0]["Condition"]["Comparison"]["Right"] == {"Literal": {"Value": "1000.0D"}}
    assert cases[0]["Value"] == {"Literal": {"Value": "'#c8e6c9'"}}
    between = cases[1]["Condition"]["And"]  # both ends count
    assert [
        between["Left"]["Comparison"]["ComparisonKind"],
        between["Right"]["Comparison"]["ComparisonKind"],
    ] == [2, 4]
    bars = table["columnFormatting"][0]
    assert bars["selector"] == {"metadata": "data.rows"} and "dataBars" in bars["properties"]
    matrix = got["mx"]["visual"]["objects"]["values"][0]
    gradient = matrix["properties"]["backColor"]["solid"]["color"]["expr"]["FillRule"]["FillRule"][
        "linearGradient2"
    ]
    assert gradient["min"]["color"] == {"Literal": {"Value": "'#ffffff'"}}
    assert gradient["max"]["color"] == {"Literal": {"Value": "'#c8e6c9'"}}


def blocked(exported, tiles, extra=()):
    spec = exported["spec"] | {
        "tiles": [*exported["spec"]["tiles"], *tiles],
        "dimensions": [*exported["spec"]["dimensions"], *extra],
    }
    with pytest.raises(package.ExportRefused) as refused:
        package.build(parse(spec), exported["record"], "x")
    return " ".join(refused.value.reasons)


def test_a_chart_power_bi_cannot_draw_blocks_the_export_with_the_reason(exported):
    said = blocked(
        exported,
        [
            {"id": "h", "kind": "histogram", "field": "amount", "title": "Amounts"},
            {
                "id": "m",
                "kind": "heatmap",
                "measure": "rows",
                "dimension": "by_status",
                "series": "by_currency",
                "title": "Heat",
            },
        ],
    )
    assert "'Amounts' is a histogram" in said and "no visual that bins" in said
    assert "'Heat' is a heatmap" in said and "no heatmap visual" in said


def test_formatting_power_bi_cannot_hold_and_a_date_other_than_the_main_one_block_it(exported):
    mixed = [
        {"kind": "scale", "measure": "total", "low": "white", "high": "red"},
        {"kind": "threshold", "measure": "total", "op": "<", "value": 5, "color": "grey"},
    ]
    said = blocked(
        exported,
        [
            {
                "id": "m2",
                "kind": "table",
                "measures": ["total"],
                "dimension": "by_status",
                "rules": mixed,
                "title": "Mixed",
            },
            {
                "id": "s2",
                "kind": "stacked_bar",
                "measure": "rows",
                "dimension": "by_status",
                "series": "by_shipped",
                "title": "Shipped",
            },
        ],
        [{"id": "by_shipped", "field": "shipment_date", "grain": "month"}],
    )
    assert "'Mixed' colours one column by a scale and by thresholds" in said
    assert "'Shipped' splits by the date 'shipment_date'" in said
