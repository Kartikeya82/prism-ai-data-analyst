"""Studio Week 12: the advanced charts in the Power BI export. Every JSON file must pass Microsoft's
published schemas (package.build checks); each exportable chart gets the right visual and roles and the
measures it needs; the Studio-only charts are left out with a note, not blocked; what cannot be written
safely blocks the export with a reason. What these tests cannot do is open the project in Power BI Desktop
(see docs/studio-week12.md for what is unverified)."""

import io
import json
import zipfile

import pytest
from jsonschema import Draft7Validator

from backend.data import registry
from backend.studio.charts.formatting import COLORS
from backend.studio.powerbi import dax_map, package, pbir, pbir_charts, tmdl
from backend.studio.spec import FormatRule, Tile, parse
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
]
PERIODS = [
    {"label": "H1 2025", "start": "2025-01-01", "end": "2025-06-30"},
    {"label": "H1 2026", "start": "2026-01-01", "end": "2026-06-30"},
]
EXPORTABLE = [
    {"id": "wf", "kind": "waterfall", "measure": "total", "dimension": "by_status", "periods": PERIODS},
    {"id": "fu", "kind": "funnel", "measure": "rows", "dimension": "by_status", "stages": ["completed", "cancelled"]},
    {"id": "tm", "kind": "treemap", "measure": "total", "dimension": "by_status"},
    {"id": "ga", "kind": "gauge", "measure": "total", "target": 1000000},
    {"id": "gm", "kind": "gauge", "measures": ["total", "units"]},
]  # fmt: skip
STUDIO_ONLY = [
    {"id": "bx", "kind": "box_plot", "field": "amount", "dimension": "by_status"},
    {"id": "bu", "kind": "bullet", "measure": "total", "target": 5000, "dimension": "by_status"},
    {"id": "sk", "kind": "sankey", "measure": "rows", "dimension": "by_status", "series": "by_currency"},
]  # fmt: skip
VISUALS = {
    "wf": ("waterfallChart", {"Category", "Y"}),
    "fu": ("funnel", {"Category", "Y"}),
    "tm": ("treemap", {"Group", "Values"}),
    "ga": ("gauge", {"Y", "TargetValue"}),
    "gm": ("gauge", {"Y", "TargetValue"}),
}


def build_spec(studio, tiles, **more):
    tiles = [{**t, "title": t["id"]} for t in tiles]
    placed = [
        {"tile": t["id"], "x": (i % 3) * 4, "y": (i // 3) * 3, "w": 4, "h": 3}
        for i, t in enumerate(tiles)
    ]
    dashboard = make_dashboard(
        studio, tiles, MEASURES, DIMENSIONS, main_date="order_date", layout=placed, **more
    )
    return parse(dashboard["spec"]), registry.get(studio["dataset_id"])


@pytest.fixture
def exported(studio):
    spec, record = build_spec(studio, [*EXPORTABLE, *STUDIO_ONLY])
    return {"spec": spec, "record": record, "studio": studio}


def visuals(spec) -> dict:
    out = pbir.files(spec, "t")
    prefix = f"definition/pages/{pbir.PAGE_NAME}/visuals/"
    return {
        path[len(prefix) :].split("/")[0]: json.loads(text)
        for path, text in out.items()
        if path.startswith(prefix)
    }


def test_the_export_passes_the_published_schemas_and_names_what_it_left_out(exported):
    data = package.build(
        exported["spec"], exported["record"], "Charts"
    )  # raises on a schema failure
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        readme = z.read("README.txt").decode()
        names = z.namelist()
    assert "Left out of this report" in readme
    for tile in STUDIO_ONLY:
        assert (
            f"'{tile['id']}' is a {tile['kind'].replace('_', ' ')}, which only Studio draws"
            in readme
        )
    assert not any("/bx/" in n or "/bu/" in n or "/sk/" in n for n in names)
    assert any("/wf/visual.json" in n for n in names)


def test_the_studio_only_charts_are_skipped_not_blocking_and_their_measures_stay_out(exported):
    spec = exported["spec"]
    assert [t.studio_only for t in spec.tiles if t.kind in ("box_plot", "bullet", "sankey")] == [
        True
    ] * 3
    trimmed = pbir_charts.without_studio_only(spec)
    assert {t.id for t in trimmed.tiles} == {t["id"] for t in EXPORTABLE}
    assert {p.tile for p in trimmed.layout} <= {t["id"] for t in EXPORTABLE}
    dax_map.check(trimmed)  # nothing here blocks
    assert len(pbir_charts.skipped(spec)) == 3
    assert pbir_charts.skipped(trimmed) == []
    assert set(visuals(trimmed)) == {*EXPORTABLE_IDS, "slicer_when"}


EXPORTABLE_IDS = [t["id"] for t in EXPORTABLE]


def test_each_exportable_chart_is_the_right_visual_with_its_fields_in_the_right_roles(exported):
    got = visuals(pbir_charts.without_studio_only(exported["spec"]))
    for tile_id, (visual_type, roles) in VISUALS.items():
        visual = got[tile_id]["visual"]
        assert visual["visualType"] == visual_type, tile_id
        assert set(visual["query"]["queryState"]) == roles, tile_id

    def ref(tile_id, role):
        return got[tile_id]["visual"]["query"]["queryState"][role]["projections"][0]["queryRef"]

    assert ref("wf", "Category") == "data.status"
    assert ref("wf", "Y") == "data.wf (waterfall change)"  # the change between the two periods
    assert ref("fu", "Y") == "data.rows" and ref("tm", "Group") == "data.status"
    assert ref("ga", "Y") == "data.total" and ref("ga", "TargetValue") == "data.ga (gauge target)"
    assert ref("gm", "TargetValue") == "data.units"  # a target measure is the measure itself


def test_a_funnel_keeps_only_its_stages_and_a_waterfall_sorts_by_its_change(exported):
    got = visuals(pbir_charts.without_studio_only(exported["spec"]))
    stage_filter = got["fu"]["filterConfig"]["filters"][0]
    assert stage_filter["type"] == "Categorical"
    values = stage_filter["filter"]["Where"][0]["Condition"]["In"]["Values"]
    assert [v[0]["Literal"]["Value"] for v in values] == ["'completed'", "'cancelled'"]
    sort = got["wf"]["visual"]["query"]["sortDefinition"]["sort"]
    assert sort[0]["direction"] == "Descending"
    assert sort[0]["field"]["Measure"]["Property"] == "wf (waterfall change)"


def test_the_model_has_the_waterfall_change_and_the_gauge_target_as_measures(exported):
    spec = pbir_charts.without_studio_only(exported["spec"])
    files = tmdl.files(spec)
    table = files["definition/tables/data.tmdl"]
    assert "measure 'wf (waterfall change)' = VAR _a = CALCULATE([total], " in table
    day = "'data'[order_date (day)]"
    assert f"{day} >= DATE(2025, 1, 1), {day} <= DATE(2025, 6, 30))" in table
    assert f"{day} >= DATE(2026, 1, 1), {day} <= DATE(2026, 6, 30))" in table
    assert "RETURN COALESCE(_b, 0) - COALESCE(_a, 0)" in table
    assert "measure 'ga (gauge target)' = 1000000" in table
    assert "gm (gauge target)" not in table  # a target measure needs no constant
    assert "definition/tables/Date.tmdl" in files  # the periods are cut on the day column


def test_what_power_bi_cannot_hold_blocks_the_export_with_the_reason(studio, monkeypatch):
    monkeypatch.setattr(
        pbir_charts, "SMALL_MULTIPLES_ROLE", None
    )  # the block, should the well be unknown
    spec, record = build_spec(
        studio,
        [
            {"id": "sm", "kind": "small_multiples", "measure": "total", "dimension": "by_month", "series": "by_currency"},
            {"id": "fu", "kind": "funnel", "measure": "rows", "dimension": "by_status", "stages": ["Unknown", "completed"]},
        ],
    )  # fmt: skip
    with pytest.raises(package.ExportRefused) as refused:
        package.build(spec, record, "x")
    said = " ".join(refused.value.reasons)
    assert "'sm' is small multiples" in said and "has not been confirmed" not in said
    assert "name has been confirmed in Power BI Desktop" in said
    assert "'fu' has the stage 'Unknown'" in said


def test_small_multiples_export_with_the_well_desktop_names(studio):
    """Review of Weeks 10-12: Desktop 2.161.851.0's cartesian visuals call the well 'Rows'."""
    assert pbir_charts.SMALL_MULTIPLES_ROLE == "Rows"
    spec, record = build_spec(
        studio,
        [{"id": "sm", "kind": "small_multiples", "measure": "total", "dimension": "by_month", "series": "by_currency"}],
    )  # fmt: skip
    package.build(spec, record, "x")


def test_a_waterfall_on_a_date_other_than_the_main_one_blocks_the_export(studio):
    spec, record = build_spec(
        studio,
        [{**EXPORTABLE[0], "date": "shipment_date"}],
    )
    with pytest.raises(package.ExportRefused) as refused:
        package.build(spec, record, "x")
    assert "compares periods of 'shipment_date'" in " ".join(refused.value.reasons)


def test_small_multiples_use_the_small_multiples_well_once_its_name_is_known(studio, monkeypatch):
    monkeypatch.setattr(pbir_charts, "SMALL_MULTIPLES_ROLE", "Rows")
    spec, record = build_spec(
        studio,
        [
            {"id": "sm", "kind": "small_multiples", "measure": "total", "dimension": "by_month", "series": "by_currency"},
            {"id": "sb", "kind": "small_multiples", "measure": "rows", "dimension": "by_status", "series": "by_currency"},
        ],
    )  # fmt: skip
    package.build(spec, record, "x")  # passes the schemas
    got = visuals(spec)
    assert got["sm"]["visual"]["visualType"] == "lineChart"
    assert got["sb"]["visual"]["visualType"] == "clusteredColumnChart"
    state = got["sm"]["visual"]["query"]["queryState"]
    assert set(state) == {"Category", "Y", "Rows"}
    assert state["Rows"]["projections"][0]["queryRef"] == "data.currency"
    assert state["Category"]["projections"][0]["queryRef"] == "Date.Month"


# --- the conditional-format expressions, against Microsoft's own definitions -----------------------------------


def _container_validator():
    uri = (
        "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/semanticQuery/"
        "1.4.0/schema.json#/definitions/QueryExpressionContainer"
    )
    return Draft7Validator({"$ref": uri}, registry=package._registry())


def _expressions(node, found=None):
    """Every Conditional, FillRule, Comparison and And expression inside a formatting object."""
    found = [] if found is None else found
    if isinstance(node, dict):
        if len(node) == 1 and next(iter(node)) in ("Conditional", "FillRule", "Comparison", "And"):
            found.append(node)
        for value in node.values():
            _expressions(value, found)
    elif isinstance(node, list):
        for value in node:
            _expressions(value, found)
    return found


def test_conditional_format_expressions_are_valid_query_expressions():
    field = {"Measure": {"Expression": {"SourceRef": {"Entity": "data"}}, "Property": "m"}}
    rules = [
        FormatRule(kind="threshold", measure="m", op="between", value=1, upper=5, color="red"),
        FormatRule(kind="threshold", measure="m", op=">", value=7, color="green"),
        FormatRule(kind="threshold", measure="m", op="<=", value=0, color="amber"),
        FormatRule(kind="scale", measure="n", low="white", high="blue"),
        FormatRule(kind="bars", measure="n", color="blue"),
    ]
    tile = Tile(id="t", kind="table", measures=["m", "n"], dimension="d", rules=rules)
    other = {"Measure": {"Expression": {"SourceRef": {"Entity": "data"}}, "Property": "n"}}
    out = pbir_charts.objects(
        tile, {"m": field, "n": other}, {"m": "data.m", "n": "data.n"}, COLORS
    )
    checked = _expressions(out)
    kinds = {next(iter(e)) for e in checked}
    assert kinds == {"Conditional", "FillRule", "Comparison", "And"}
    validator = _container_validator()
    for expression in checked:
        assert list(validator.iter_errors(expression)) == [], expression
    # a rule must refer to its own column: the selector names the measure's query reference
    # (and every cell: without the wildcard Desktop 2.161.851.0 drew no colour)
    each = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}
    assert [v["selector"] for v in out["values"]] == [
        {**each, "metadata": "data.m"},
        {**each, "metadata": "data.n"},
    ]
    # the comparison kinds are the schema's: 1 greater, 2 at least, 3 less, 4 at most
    cases = out["values"][0]["properties"]["backColor"]["solid"]["color"]["expr"]["Conditional"][
        "Cases"
    ]
    kinds = [
        c["Condition"]["Comparison"]["ComparisonKind"] if "Comparison" in c["Condition"] else None
        for c in cases
    ]
    assert kinds == [None, 1, 4]
