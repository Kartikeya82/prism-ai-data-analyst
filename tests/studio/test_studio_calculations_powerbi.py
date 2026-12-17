"""Studio Week 10 in the Power BI export: each calculation has the DAX the plan names, and anything the
export could not reproduce faithfully blocks it with a reason. The numbers themselves are compared in
Power BI Desktop (`python -m tests.studio.powerbi.compare`), which these tests do not run."""

import io
import zipfile

import pytest

from backend.data import registry
from backend.studio.powerbi import dax_map, package
from backend.studio.spec import Measure, parse
from tests.studio.helpers import kpi, make_dashboard

MEASURES = [
    {
        "id": "total",
        "op": "sum",
        "field": "amount",
        "format": {"kind": "currency", "currency": "USD"},
    },
    {"id": "rows", "op": "count"},
    {"id": "yoy", "op": "yoy", "of": "total"},
    {"id": "mom", "op": "mom", "of": "total"},
    {"id": "before", "op": "previous_period", "of": "total"},
    {"id": "ytd", "op": "ytd", "of": "total"},
    {"id": "share", "op": "percent_of_total", "of": "total", "total": "all_rows"},
    {"id": "share_all", "op": "percent_of_total", "of": "total", "total": "ignore_dimension"},
    {"id": "cum", "op": "running_total", "of": "total"},
    {"id": "rnk", "op": "rank", "of": "total", "ties": "skip"},
    {"id": "rnk_dense", "op": "rank", "of": "rows", "ties": "dense"},
]
DIMENSIONS = [
    {"id": "by_month", "field": "order_date", "grain": "month"},
    {"id": "by_currency", "field": "currency"},
]
FILTERS = [{"id": "when", "field": "order_date", "kind": "date"}]


def bar(tile_id: str, measure: str, dimension="by_currency", kind="bar") -> dict:
    return {
        "id": tile_id,
        "kind": kind,
        "measure": measure,
        "dimension": dimension,
        "title": tile_id,
    }


@pytest.fixture
def exportable(studio):
    tiles = [
        *[kpi(f"k_{m}", m) for m in ("yoy", "mom", "before", "ytd")],
        bar("shares", "share"),
        bar("shares_all", "share_all"),
        bar("running", "cum", "by_month", "line"),
        bar("ranks", "rnk"),
        bar("dense", "rnk_dense", "by_month", "line"),
    ]
    dashboard = make_dashboard(
        studio, tiles, MEASURES, DIMENSIONS, main_date="order_date", filters=FILTERS
    )
    return {
        **dashboard,
        "spec_obj": parse(dashboard["spec"]),
        "record": registry.get(studio["dataset_id"]),
    }


def blocked(spec: dict, record) -> list[str]:
    with pytest.raises(package.ExportRefused) as refused:
        package.build(parse(spec), record, "x")
    return refused.value.reasons


def test_each_calculation_has_the_dax_the_plan_names(exportable):
    spec = exportable["spec_obj"]
    dax = {m.id: dax_map.dax(spec, m) for m in spec.measures}
    assert (
        "SAMEPERIODLASTYEAR('Date'[Date])" in dax["yoy"]
        and "ISFILTERED('Date'[Date])" in dax["yoy"]
    )
    assert "DIVIDE(_now - _before, ABS(_before))" in dax["yoy"]
    assert "DATEADD('Date'[Date], -1, MONTH)" in dax["mom"]
    assert "DATEADD('Date'[Date], -_days, DAY)" in dax["before"] and dax["before"].endswith(
        "_before)"
    )
    assert "TOTALYTD([total], 'Date'[Date])" in dax["ytd"]
    assert "ALLSELECTED()" in dax["share"] and "DIVIDE(_now, _all)" in dax["share"]
    assert "ALL('data'[currency])" in dax["share_all"]
    assert (  # no undated rows (the Date table's blank row), no months after the data
        "FILTER(ALLSELECTED('Date'), NOT ISBLANK('Date'[Date]) && 'Date'[Date] <= _last)"
        in dax["cum"]
    )
    assert "ISEMPTY('data')" in dax["cum"]
    assert "RANKX(ALLSELECTED('data'[currency]), [total], , DESC, Skip)" in dax["rnk"]
    assert "RANKX(ALLSELECTED('Date'[Month]), [rows], , DESC, Dense)" in dax["rnk_dense"]


def test_the_formats_follow_what_each_calculation_shows(exportable):
    spec = exportable["spec_obj"]
    parts = {m.id: m for m in spec.measures}
    fs = lambda i: dax_map.format_string(
        parts[i], frozenset(), parts.get(parts[i].of)
    )  # noqa: E731
    assert fs("yoy") == fs("share") == "0.0%"
    assert fs("rnk") == "#,0"
    assert fs("ytd") == fs("before") == fs("cum") == fs("total") == "\\$#,0.00;-\\$#,0.00"


def test_the_export_of_the_calculations_is_written_and_passes_the_schemas(exportable):
    data = package.build(exportable["spec_obj"], exportable["record"], "Calc")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        tables = z.read("Calc.SemanticModel/definition/tables/data.tmdl").decode("utf-8")
        names = set(z.namelist())
        text = {n: z.read(n).decode("utf-8") for n in names if not n.endswith(".parquet")}
    assert "Calc.SemanticModel/definition/tables/Date.tmdl" in names
    for fragment in ("SAMEPERIODLASTYEAR", "TOTALYTD", "RANKX", "ALLSELECTED"):
        assert fragment in tables
    assert package.validate(text) == []


@pytest.mark.parametrize(
    "tile, words",
    [
        (bar("by_group", "yoy", "by_month", "line"), "only as a single number"),
        (bar("by_group", "ytd", "by_month", "line"), "only as a single number"),
        (bar("by_group", "cum"), "running totals by date only"),
        (bar("by_group", "rnk", "tops"), "keeps only the first 3 groups"),
        (bar("by_group", "share_all", "by_month", "line"), "categories only"),
    ],
)
def test_what_the_export_cannot_reproduce_is_blocked_with_the_reason(exportable, tile, words):
    spec = exportable["spec"]
    spec["dimensions"] = [*spec["dimensions"], {"id": "tops", "field": "region", "top": 3}]
    spec["tiles"] = [*spec["tiles"], tile]
    assert any(words in reason for reason in blocked(spec, exportable["record"]))


def test_a_rank_shown_over_two_dimensions_cannot_be_one_measure(exportable):
    spec = exportable["spec"]
    spec["tiles"] = [*spec["tiles"], bar("also", "rnk", "by_month", "line")]
    assert any("more than one dimension" in r for r in blocked(spec, exportable["record"]))


def test_a_measure_no_tile_shows_cannot_block_the_export(exportable):
    spec = exportable["spec"]
    spec["measures"] = [*spec["measures"], {"id": "unseen", "op": "ytd", "of": "total"}]
    assert package.build(parse(spec), exportable["record"], "x")
    assert Measure(**spec["measures"][-1]).op == "ytd"
