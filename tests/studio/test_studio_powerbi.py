"""Studio Week 8: the Power BI export. Every JSON file must pass Microsoft's published schema; the
measure mapping is a fixed table and anything outside it blocks the export with a reason; the
cross-filter rules are written for every pair of visuals. Opening the project in Power BI Desktop
and comparing numbers is Week 9."""

import io
import json
import zipfile

import pandas as pd
import pytest

from backend.data import registry
from backend.studio.powerbi import dax_map, package, pbir, tmdl
from backend.studio.spec import Measure, parse
from tests.studio.helpers import BASE, kpi, make_dashboard

MEASURES = [
    {"id": "total", "op": "sum", "field": "amount"},
    {"id": "mean", "op": "average", "field": "amount"},
    {"id": "rows", "op": "count"},
    {"id": "priced", "op": "count", "field": "amount"},
    {"id": "products", "op": "distinct_count", "field": "product"},
    {"id": "least", "op": "min", "field": "amount"},
    {"id": "most", "op": "max", "field": "amount"},
    {"id": "units", "op": "sum", "field": "quantity"},
    {"id": "per_unit", "op": "ratio", "numerator": "total", "denominator": "units"},
    {"id": "change", "op": "growth", "of": "total", "format": {"kind": "percent"}},
]
DIMENSIONS = [
    {
        "id": "by_region",
        "field": "currency",
    },  # not region: the hard data has capitals-only spellings
    {"id": "top_products", "field": "product", "top": 5},
    {"id": "by_month", "field": "order_date", "grain": "month"},
]
TILES = [
    *[kpi(f"k_{m['id']}", m["id"]) for m in MEASURES],
    {"id": "regions", "kind": "bar", "measure": "total", "dimension": "by_region", "title": "r"},
    {"id": "tops", "kind": "bar", "measure": "total", "dimension": "top_products", "title": "t"},
    {"id": "months", "kind": "line", "measure": "per_unit", "dimension": "by_month", "title": "m"},
    {
        "id": "grid",
        "kind": "table",
        "measures": ["total", "rows"],
        "dimension": "by_region",
        "title": "g",
    },
]
FILTERS = [
    {"id": "when", "field": "order_date", "kind": "date"},
    {"id": "region", "field": "currency", "kind": "category"},
]


@pytest.fixture
def exported(studio):
    placed = [
        {"tile": t["id"], "x": (i % 3) * 4, "y": (i // 3) * 3, "w": 4, "h": 3}
        for i, t in enumerate(TILES)
    ]
    dashboard = make_dashboard(
        studio, TILES, MEASURES, DIMENSIONS, main_date="order_date", filters=FILTERS, layout=placed
    )
    return {
        **dashboard,
        "spec_obj": parse(dashboard["spec"]),
        "record": registry.get(studio["dataset_id"]),
    }


def unzip(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {n: z.read(n) for n in z.namelist()}


def test_the_project_has_every_file_and_passes_the_published_schemas(exported):
    data = package.build(exported["spec_obj"], exported["record"], "Sales dashboard")
    files = unzip(data)
    names = set(files)
    assert (
        "Sales_dashboard.pbip" in names and "README.txt" in names and "data/data.parquet" in names
    )
    assert "Sales_dashboard.SemanticModel/definition/tables/data.tmdl" in names
    assert "Sales_dashboard.SemanticModel/definition/tables/Date.tmdl" in names
    assert "Sales_dashboard.SemanticModel/definition/relationships.tmdl" in names
    assert "Sales_dashboard.Report/definition/pages/ReportSection/page.json" in names
    visuals = [n for n in names if n.endswith("visual.json")]
    assert len(visuals) == len(TILES) + len(FILTERS)
    text = {n: b.decode("utf-8") for n, b in files.items() if not n.endswith(".parquet")}
    assert package.validate(text) == []
    assert not any(
        "http://" in t or "https://" in t for n, t in text.items() if n.endswith(".tmdl")
    )


def test_the_schema_check_catches_a_wrong_file(exported):
    spec = exported["spec_obj"]
    files = {f"R/{p}": t for p, t in pbir.files(spec, "x").items()}
    path = next(p for p in files if p.endswith("page.json"))
    broken = json.loads(files[path])
    broken["visualInteractions"][0]["type"] = "Filter"  # not a value the schema has
    files[path] = json.dumps(broken)
    problems = package.validate(files)
    assert problems and "visualInteractions" in problems[0]


def test_the_data_is_the_rows_prism_reads_with_typed_columns(exported):
    data = package.build(exported["spec_obj"], exported["record"], "d")
    frame = pd.read_parquet(io.BytesIO(unzip(data)["data/data.parquet"]))
    assert len(frame) == len(exported["frame"])
    assert list(frame.columns) == [c.name for c in exported["spec_obj"].dataset.columns]
    assert str(frame["amount"].dtype) == "float64" and str(frame["order_date"].dtype).startswith(
        "datetime64"
    )
    assert frame["amount"].sum() == pytest.approx(exported["frame"]["amount"].sum())


def test_the_same_dashboard_exports_the_same_files(exported):
    one = pbir.files(exported["spec_obj"], "t") | tmdl.files(exported["spec_obj"])
    two = pbir.files(exported["spec_obj"], "t") | tmdl.files(exported["spec_obj"])
    assert one == two


@pytest.mark.parametrize(
    "measure, expected",
    [
        ({"id": "a", "op": "sum", "field": "amount"}, "SUM('data'[amount])"),
        ({"id": "a", "op": "average", "field": "amount"}, "AVERAGE('data'[amount])"),
        ({"id": "a", "op": "count"}, "COUNTROWS('data')"),
        ({"id": "a", "op": "count", "field": "amount"}, "COUNT('data'[amount])"),
        (
            {"id": "a", "op": "distinct_count", "field": "product"},
            "DISTINCTCOUNTNOBLANK('data'[product])",
        ),
        ({"id": "a", "op": "min", "field": "amount"}, "MIN('data'[amount])"),
        ({"id": "a", "op": "max", "field": "amount"}, "MAX('data'[amount])"),
    ],
)
def test_each_measure_has_the_mapped_dax(exported, measure, expected):
    spec = exported["spec_obj"]
    assert dax_map.dax(spec, Measure(**measure)) == expected


def test_a_ratio_is_divide_and_a_growth_is_over_the_date_table(exported):
    spec = exported["spec_obj"]
    parts = {m.id: m for m in spec.measures}
    assert dax_map.dax(spec, parts["per_unit"]) == "DIVIDE([total], [units])"
    change = dax_map.dax(spec, parts["change"])
    assert "DATEADD('Date'[Date], -_days, DAY)" in change and "BLANK()" in change
    assert dax_map.format_string(parts["change"]) == "0.0%"


def test_formats_become_format_strings(exported):
    spec = exported["spec_obj"]

    def fs(**fmt):
        return dax_map.format_string(Measure(id="a", op="sum", field="amount", format=fmt))

    assert fs(kind="currency", currency="USD") == "\\$#,0.00;-\\$#,0.00"
    assert fs(kind="currency", currency="EUR", places=0) == "\\€#,0;-\\€#,0"
    assert fs(kind="integer") == "#,0" and fs(kind="decimals", places=3) == "#,0.000"
    assert fs(kind="units", unit="kg") == "#,0 \\k\\g"
    assert tmdl.name("order_date (day)") == "'order_date (day)'" and tmdl.name("amount") == "amount"
    assert len(dax_map.measure_names(spec).values()) == len(
        set(dax_map.measure_names(spec).values())
    )


def test_anything_the_table_does_not_cover_blocks_the_export_with_every_reason(exported):
    spec = exported["spec"] | {"timezone": "Asia/Kolkata"}
    spec["tiles"] = [
        *spec["tiles"],
        {
            "id": "g_by",
            "kind": "line",
            "measure": "change",
            "dimension": "by_month",
            "title": "bad",
        },
        {
            "id": "first",
            "kind": "bar",
            "measure": "total",
            "dimension": "labelled",
            "title": "first",
        },
    ]
    spec["dimensions"] = [
        *spec["dimensions"],
        {"id": "labelled", "field": "region", "top": 3, "sort": "label_asc"},
    ]
    spec["filters"] = [
        *spec["filters"],
        {"id": "shipped", "field": "shipment_date", "kind": "date"},
    ]
    with pytest.raises(package.ExportRefused) as refused:
        package.build(parse(spec), exported["record"], "x")
    said = " ".join(refused.value.reasons)
    for needle in (
        "time zone Asia/Kolkata",
        "previous period by group",
        "label order",
        "shipment_date",
    ):
        assert needle in said, said


def test_a_dashboard_with_no_date_work_has_no_date_table(studio):
    dashboard = make_dashboard(
        studio,
        [
            kpi("k", "rows"),
            {"id": "b", "kind": "bar", "measure": "rows", "dimension": "r", "title": "b"},
        ],
        [{"id": "rows", "op": "count"}],
        [{"id": "r", "field": "region"}],
        filters=[{"id": "region", "field": "region", "kind": "category"}],
    )
    spec = parse(dashboard["spec"])
    assert set(tmdl.files(spec)) == {
        "definition/database.tmdl",
        "definition/model.tmdl",
        "definition/expressions.tmdl",
        "definition/tables/data.tmdl",
    }
    assert "order_date (day)" not in tmdl.files(spec)["definition/tables/data.tmdl"]


def test_every_pair_of_visuals_has_a_cross_filter_rule(exported):
    spec = exported["spec_obj"]
    page = json.loads(pbir.files(spec, "t")[f"definition/pages/{pbir.PAGE_NAME}/page.json"])
    rules = {(r["source"], r["target"]): r["type"] for r in page["visualInteractions"]}
    names = [v for v in {s for s, _ in rules} | {t for _, t in rules}]
    assert len(names) == len(TILES) + len(FILTERS)
    assert len(rules) == len(names) * (len(names) - 1)  # each pair, each direction, once
    assert (
        rules[("regions", "tops")] == "DataFilter"
        and rules[("regions", "slicer_region")] == "NoFilter"
    )
    assert rules[("k_total", "regions")] == "NoFilter" and rules[("grid", "regions")] == "NoFilter"
    assert (
        rules[("slicer_region", "k_total")] == "DataFilter"
        and rules[("slicer_when", "slicer_region")] == "NoFilter"
    )


def test_a_filter_with_applies_to_reaches_only_those_tiles(studio):
    dashboard = make_dashboard(
        studio,
        [kpi("one", "rows"), kpi("two", "rows")],
        [{"id": "rows", "op": "count"}],
        filters=[{"id": "region", "field": "region", "kind": "category", "applies_to": ["one"]}],
    )
    page = json.loads(
        pbir.files(parse(dashboard["spec"]), "t")[f"definition/pages/{pbir.PAGE_NAME}/page.json"]
    )
    rules = {(r["source"], r["target"]): r["type"] for r in page["visualInteractions"]}
    assert (
        rules[("slicer_region", "one")] == "DataFilter"
        and rules[("slicer_region", "two")] == "NoFilter"
    )


def test_visuals_have_the_roles_sorts_top_n_and_scaled_positions(exported):
    spec = exported["spec_obj"]
    out = pbir.files(spec, "t")
    visual = lambda n: json.loads(
        out[f"definition/pages/{pbir.PAGE_NAME}/visuals/{n}/visual.json"]
    )  # noqa: E731
    assert visual("k_total")["visual"]["visualType"] == "card"
    bars = visual("regions")["visual"]
    assert bars["visualType"] == "clusteredBarChart" and set(bars["query"]["queryState"]) == {
        "Category",
        "Y",
    }
    assert [s["direction"] for s in bars["query"]["sortDefinition"]["sort"]] == [
        "Descending",
        "Ascending",
    ]
    assert visual("months")["visual"]["visualType"] == "lineChart"
    month = visual("months")["visual"]["query"]["queryState"]["Category"]["projections"][0]
    assert month["queryRef"] == "Date.Month"
    assert visual("grid")["visual"]["visualType"] == "tableEx"
    top = visual("tops")["filterConfig"]["filters"][0]
    assert top["type"] == "TopN"
    assert top["filter"]["From"][0]["Expression"]["Subquery"]["Query"]["Top"] == 5
    assert "filterConfig" not in visual("regions")
    page = json.loads(out[f"definition/pages/{pbir.PAGE_NAME}/page.json"])
    for name in ("k_total", "regions", "grid"):
        p = visual(name)["position"]
        assert (
            0 <= p["x"]
            and p["x"] + p["width"] <= page["width"]
            and p["y"] + p["height"] <= page["height"]
        )
    assert visual("regions")["position"]["width"] == pytest.approx(4 * pbir.COLUMN - pbir.GAP)


def test_the_endpoint_gives_a_zip_a_dry_run_and_the_reasons(exported):
    client, dashboard_id = exported["client"], exported["id"]
    dry = client.post(f"{BASE}/dashboards/{dashboard_id}/export/powerbi", json={"dry_run": True})
    assert dry.status_code == 200 and dry.json()["allowed"] is True
    got = client.post(f"{BASE}/dashboards/{dashboard_id}/export/powerbi", json={})
    assert got.status_code == 200 and got.headers["content-type"] == "application/zip"
    assert "powerbi.zip" in got.headers["content-disposition"]
    assert "data/data.parquet" in unzip(got.content)
    spec = exported["spec"] | {"timezone": "Asia/Kolkata"}
    assert client.put(f"{BASE}/dashboards/{dashboard_id}", json=spec).status_code == 200
    blocked = client.post(
        f"{BASE}/dashboards/{dashboard_id}/export/powerbi", json={"dry_run": True}
    )
    assert blocked.status_code == 409 and "time zone" in blocked.json()["detail"]


def test_a_file_over_the_limit_or_not_local_is_refused(exported, monkeypatch):
    monkeypatch.setattr(package, "LIMIT_MB", 0)
    with pytest.raises(package.ExportRefused, match="over the 0 MB limit"):
        package.build(exported["spec_obj"], exported["record"], "x")
    with pytest.raises(package.ExportRefused, match="not a local file"):
        package.preflight(exported["spec_obj"], {"path": "x.s3"})


def test_text_that_differs_only_by_capitals_blocks_the_export_where_power_bi_would_disagree(studio):
    """Power BI treats 'North' and 'north' as one value; Studio keeps them apart. The hard data has
    both; the clean data has neither."""
    dashboard = make_dashboard(
        studio,
        [{"id": "b", "kind": "bar", "measure": "rows", "dimension": "r", "title": "b"}],
        [{"id": "rows", "op": "count"}],
        [{"id": "r", "field": "region"}],
    )
    spec, record = parse(dashboard["spec"]), registry.get(studio["dataset_id"])
    if studio["kind"] == "clean":
        assert package.build(spec, record, "x")
        return
    with pytest.raises(package.ExportRefused) as refused:
        package.build(spec, record, "x")
    assert "'region' has values that differ only by capital letters" in refused.value.reasons[0]
    assert "'North' / 'north'" in refused.value.reasons[0]
    over_status = make_dashboard(
        studio,
        [{"id": "b", "kind": "bar", "measure": "rows", "dimension": "s", "title": "b"}],
        [{"id": "rows", "op": "count"}],
        [{"id": "s", "field": "status"}],
    )
    assert package.build(
        parse(over_status["spec"]), record, "x"
    )  # a column without that problem is fine


def test_a_total_of_whole_numbers_is_shown_without_decimals_like_studio(exported):
    spec = exported["spec_obj"]
    units = next(m for m in spec.measures if m.id == "units")
    assert dax_map.format_string(units) == "#,0.00"
    assert dax_map.format_string(units, frozenset({"quantity"})) == "#,0"
    assert (
        dax_map.format_string(
            Measure(id="a", op="average", field="quantity"), frozenset({"quantity"})
        )
        == "#,0.00"
    )
