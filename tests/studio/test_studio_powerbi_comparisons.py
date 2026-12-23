"""A histogram and the comparisons by date group in the Power BI export (docs/studio-powerbi-comparisons.md).
The numbers of both are compared in Power BI Desktop (`python -m tests.studio.powerbi.compare`); these tests
check what can be checked without it: that the export is written and passes the schemas, that the bins are
Studio's own, that the DAX of the two bin columns puts every value where Studio's query does, and what the
README says."""

import io
import json
import re
import zipfile

import pandas as pd
import pytest

from backend.data import registry
from backend.studio.powerbi import dax_map, package
from backend.studio.spec import parse
from tests.studio.helpers import make_dashboard, run

MEASURES = [{"id": "rows", "op": "count"}]
HISTOGRAMS = [
    {"id": "amounts", "kind": "histogram", "field": "amount", "title": "Amounts"},
    {"id": "units", "kind": "histogram", "field": "quantity", "title": "Units"},
]


@pytest.fixture
def histograms(studio):
    dashboard = make_dashboard(studio, HISTOGRAMS, MEASURES, [], main_date="order_date")
    return {
        **dashboard,
        "spec_obj": parse(dashboard["spec"]),
        "record": registry.get(studio["dataset_id"]),
    }


def unzip(data: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {n: z.read(n) for n in z.namelist()}


def test_a_histogram_is_exported_and_passes_the_published_schemas(histograms):
    data = package.build(
        histograms["spec_obj"], histograms["record"], "Hist"
    )  # raises if a file fails
    files = unzip(data)
    text = {n: b.decode("utf-8") for n, b in files.items() if not n.endswith(".parquet")}
    assert package.validate(text) == []
    visuals = {
        n.split("/")[-2]: json.loads(t) for n, t in text.items() if n.endswith("visual.json")
    }
    visual = visuals["amounts"]["visual"]
    assert visual["visualType"] == "clusteredColumnChart"
    state = visual["query"]["queryState"]
    assert state["Category"]["projections"][0]["queryRef"] == "data.amount (bin)"
    assert state["Y"]["projections"][0]["queryRef"] == "data.amounts (histogram count)"
    assert visual["query"]["sortDefinition"]["sort"][0]["direction"] == "Ascending"


def test_the_model_has_the_label_column_sorted_by_the_lower_edge_and_a_count(histograms):
    data = package.build(histograms["spec_obj"], histograms["record"], "Hist")
    model = unzip(data)["Hist.SemanticModel/definition/tables/data.tmdl"].decode("utf-8")
    assert "\tcolumn 'amount (bin)' = VAR _v = 'data'[amount] RETURN IF(ISBLANK(_v)" in model
    assert "\t\tsortByColumn: 'amount (bin start)'" in model
    assert "\tcolumn 'amount (bin start)' = " in model
    assert "\tmeasure 'amounts (histogram count)' = COUNT('data'[amount])" in model
    assert "\tcolumn 'quantity (bin)' = " in model  # each binned field has its own pair


def test_the_bins_are_studios_own_cut_from_every_exported_row(histograms):
    """The same labels, edges and counts as Studio's tile with no filter."""
    got = run(histograms)["tiles"]
    frame = histograms["frame"]
    bins = package.histogram_bins(histograms["spec_obj"], frame)
    for tile_id, field in (("amounts", "amount"), ("units", "quantity")):
        studio = got[tile_id]["bins"]
        assert [(b["low"], b["high"], b["label"]) for b in studio] == bins[field]


def _chooser(expression: str):
    """Read the DAX of a bin column back into (threshold, result) pairs, highest first, as Power BI will."""
    pairs = re.findall(r'_v >= (-?[0-9.]+), ("(?:[^"]|"")*"|-?[0-9.]+)', expression)
    assert pairs
    return [
        (float(t), r[1:-1].replace('""', '"') if r.startswith('"') else float(r)) for t, r in pairs
    ]


@pytest.mark.parametrize("field", ["amount", "quantity"])
def test_the_dax_of_the_bin_columns_puts_every_value_where_studios_query_does(histograms, field):
    spec = histograms["spec_obj"]
    frame = histograms["frame"]
    bins = package.histogram_bins(spec, frame)[field]
    label, start = (c[1] for c in dax_map.bin_columns(field, bins))
    by_label, by_start = _chooser(label), _chooser(start)
    values = pd.to_numeric(frame[field], errors="coerce").dropna()

    def pick(chosen, value):
        return next(result for threshold, result in chosen if value >= threshold)

    counted = pd.Series([pick(by_label, v) for v in values]).value_counts()
    got = run(histograms)["tiles"]["amounts" if field == "amount" else "units"]["bins"]
    assert {b["label"]: b["count"] for b in got if b["count"]} == counted.to_dict()
    assert {pick(by_start, v) for v in values} == {b["low"] for b in got if b["count"]}
    assert all(not isinstance(result, str) for _, result in by_start)  # the sort column is a number
    # the lower edge is in its bin, the upper edge is in the next
    first = bins[0]
    assert pick(by_label, first[0]) == first[2]
    assert pick(by_label, bins[1][0]) == bins[1][2]


def test_the_readme_says_how_a_histogram_differs_under_a_filter(histograms):
    data = package.build(histograms["spec_obj"], histograms["record"], "Hist")
    readme = unzip(data)["README.txt"].decode("utf-8")
    assert "A histogram's bins are cut once" in readme
    assert "keep the whole data's width" in readme and "differ from Prism's" in readme
    assert "A bin with no rows is not drawn here" in readme


def test_a_histogram_of_a_column_that_is_missing_every_value_blocks_the_export(studio, tmp_path):
    frame = studio["frame"]
    bad = make_dashboard(
        studio,
        [{"id": "h", "kind": "histogram", "field": "amount", "title": "Amounts"}],
        MEASURES,
        [],
        main_date="order_date",
    )
    spec = parse(bad["spec"])
    record = dict(registry.get(studio["dataset_id"]))
    emptied = frame.assign(amount=float("nan"))
    path = tmp_path / "empty.parquet"
    emptied.to_parquet(path)
    record["path"] = str(path)
    with pytest.raises(package.ExportRefused) as refused:
        package.build(spec, record, "x")
    assert any("has no values to put in the histogram" in r for r in refused.value.reasons)
