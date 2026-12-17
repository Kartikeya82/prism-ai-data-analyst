"""Studio Week 11: the intermediate charts. Each chart's numbers are compared with a pandas
computation made here, on the clean and the hard benchmark data; invalid charts are refused with a
reason; conditional formatting is checked against styles worked out by hand."""

import hashlib
import math

import numpy as np
import pandas as pd
import pytest

from backend.studio.charts import formatting
from backend.studio.charts.histogram import bin_edges, nice_width
from backend.studio.spec import FormatRule
from tests.studio.helpers import make_dashboard, run, try_save

MEASURES = [
    {"id": "total", "op": "sum", "field": "amount"},
    {"id": "rows", "op": "count"},
    {"id": "mean", "op": "average", "field": "amount"},
    {"id": "units", "op": "sum", "field": "quantity"},
    {"id": "per_unit", "op": "ratio", "numerator": "total", "denominator": "units"},
]
DIMENSIONS = [
    {"id": "by_region", "field": "region"},
    {"id": "by_status", "field": "status"},
    {"id": "by_currency", "field": "currency"},
    {"id": "by_month", "field": "order_date", "grain": "month"},
    {"id": "by_product", "field": "product"},
]
FILTERS = [
    {"id": "when", "field": "order_date", "kind": "date"},
    {"id": "region", "field": "region", "kind": "category"},
]


def tile(kind: str, **more) -> dict:
    return {"id": "t", "kind": kind, "title": "t", **more}


def one(studio, kind: str, state=None, **more) -> dict:
    """Run a dashboard of one tile and return the finished tile."""
    spec = make_dashboard(
        studio, [tile(kind, **more)], MEASURES, DIMENSIONS, main_date="order_date", filters=FILTERS
    )
    return run(spec, state)["tiles"]["t"]


def close(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))


def labelled(frame: pd.DataFrame, column: str) -> pd.Series:
    return frame[column].astype("string").fillna("Unknown").astype(object)


def months(frame: pd.DataFrame) -> pd.Series:
    return frame["order_date"].dt.strftime("%Y-%m").fillna("Unknown")


def pivot(frame, rows: pd.Series, columns: pd.Series, how: str, column="amount"):
    """{(row, column): value} the way pandas works it out, for the pairs that have rows."""
    grouped = frame.groupby([rows, columns])
    if how == "count":
        return grouped.size().to_dict()
    found = grouped[column].sum() if how == "sum" else grouped[column].mean()
    return {k: (None if pd.isna(v) else v) for k, v in found.items()}


def verified(got: dict) -> None:
    assert got["status"] == "done", got
    assert all(c["ok"] for c in got["checks"]), got["checks"]
    assert got["level"] == "Verified", (got["level"], got["checks"])


# --- stacked bars and areas ----------------------------------------------------------------------------------


def test_stacked_bar_cells_match_pandas_and_every_stack_adds_up(studio):
    frame = studio["frame"]
    got = one(studio, "stacked_bar", measure="total", dimension="by_region", series="by_status")
    want = pivot(frame, labelled(frame, "region"), labelled(frame, "status"), "sum")
    assert [s["label"] for s in got["series"]] == sorted({k[1] for k in want})
    for s in got["series"]:
        for category, value in zip(got["categories"], s["values"]):
            assert close(value, want.get((category, s["label"]), 0.0)), (category, s["label"])
    assert set(got["categories"]) == {k[0] for k in want}
    totals = {c: sum(v for (r, _), v in want.items() if r == c) for c in got["categories"]}
    assert all(close(t, totals[c]) for c, t in zip(got["categories"], got["totals"]))
    assert got["totals"] == sorted(got["totals"], reverse=True)  # sorted by value, largest first
    verified(got)


def test_a_100_percent_stack_shows_each_part_as_a_share_of_its_group(studio):
    frame = studio["frame"]
    got = one(studio, "stacked_bar_100", measure="rows", dimension="by_region", series="by_status")
    want = pivot(frame, labelled(frame, "region"), labelled(frame, "status"), "count")
    for i, category in enumerate(got["categories"]):
        total = sum(v for (r, _), v in want.items() if r == category)
        shares = [s["shares"][i] for s in got["series"]]
        assert close(sum(shares), 1.0)
        for s in got["series"]:
            assert close(s["shares"][i], want.get((category, s["label"]), 0) / total)
    verified(got)


def test_a_stacked_area_runs_in_date_order_and_adds_up_to_the_line(studio):
    frame = studio["frame"]
    got = one(studio, "stacked_area", measure="rows", dimension="by_month", series="by_status")
    want = pivot(frame, months(frame), labelled(frame, "status"), "count")
    assert got["categories"] == sorted(got["categories"])
    for s in got["series"]:
        for category, value in zip(got["categories"], s["values"]):
            assert value == want.get((category, s["label"]), 0)
    line = one(studio, "line", measure="rows", dimension="by_month")
    assert [[c, t] for c, t in zip(got["categories"], got["totals"])] == line["rows"]
    verified(got)


def test_a_dimension_that_keeps_the_top_n_gives_those_stacks_and_says_so(studio):
    dimensions = [*DIMENSIONS, {"id": "top_products", "field": "product", "top": 3}]
    spec = make_dashboard(
        studio,
        [tile("stacked_bar", measure="total", dimension="top_products", series="by_currency")],
        MEASURES,
        dimensions,
        main_date="order_date",
        filters=FILTERS,
    )
    got = run(spec)["tiles"]["t"]
    frame = studio["frame"]
    best = frame.groupby("product")["amount"].sum().sort_values(ascending=False)
    assert got["categories"] == list(best.index[:3])
    assert "Showing the top 3 groups" in got["notes"][0]
    assert got["status"] == "done" and all(c["ok"] for c in got["checks"])


# --- area, combo, pie and donut --------------------------------------------------------------------------------


def test_an_area_has_the_numbers_of_the_line_of_the_same_measure(studio):
    area = one(studio, "area", measure="total", dimension="by_month")
    line = one(studio, "line", measure="total", dimension="by_month")
    assert area["rows"] == line["rows"] and area["display"] == line["display"]
    verified(area)


def test_a_combo_has_both_measures_over_the_same_groups(studio):
    frame = studio["frame"]
    got = one(studio, "combo", measures=["total", "units"], dimension="by_region")
    region = labelled(frame, "region")
    totals, units = frame.groupby(region)["amount"].sum(), frame.groupby(region)["quantity"].sum()
    assert {r[0] for r in got["rows"]} == set(totals.index)
    for label, total, unit in got["rows"]:
        assert close(total, totals[label]) and close(unit, units[label])
    assert [p["type"] for p in got["parts"]] == ["bar", "line"]
    assert [p["axis"] for p in got["parts"]] == ["left", "right"]
    verified(got)


def test_a_pie_has_shares_that_add_up_to_one(studio):
    frame = studio["frame"]
    got = one(studio, "pie", measure="rows", dimension="by_status")
    counts = labelled(frame, "status").value_counts()
    assert {r[0]: r[1] for r in got["rows"]} == counts.to_dict()
    assert close(sum(got["shares"]), 1.0)
    for (label, value), share in zip(got["rows"], got["shares"]):
        assert close(share, value / counts.sum())
    verified(got)
    donut = one(studio, "donut", measure="rows", dimension="by_status")
    assert donut["shares"] == got["shares"]


def test_a_pie_of_more_than_8_slices_is_n_a_with_the_reason(studio):
    got = one(studio, "pie", measure="rows", dimension="by_product")
    assert got["display"] == "n/a" and "at most 8" in got["note"]
    if studio["kind"] == "hard":  # misspelt regions: 11 groups with the missing ones
        regions = one(studio, "donut", measure="rows", dimension="by_region")
        assert regions["display"] == "n/a" and "11 slices" in regions["note"]


def test_a_pie_of_the_top_8_is_drawn_and_says_its_shares_are_of_the_slices_shown(studio):
    dimensions = [*DIMENSIONS, {"id": "top_products", "field": "product", "top": 5}]
    spec = make_dashboard(
        studio,
        [tile("pie", measure="rows", dimension="top_products")],
        MEASURES,
        dimensions,
        main_date="order_date",
    )
    got = run(spec)["tiles"]["t"]
    assert len(got["rows"]) == 5 and close(sum(got["shares"]), 1.0)
    assert got["notes"] == ["The shares are of the slices shown, not of every group."]


def test_a_pie_with_a_negative_part_is_n_a(studio):
    # the net amount of some products is below zero (refunds) on the hard data
    if studio["kind"] != "hard":
        pytest.skip("only the hard data has refunds")
    frame = studio["frame"]
    net = frame.groupby("product")["amount"].sum()
    assert (net < 0).any()
    dimensions = [{"id": "worst", "field": "product", "top": 8, "sort": "value_asc"}]
    spec = make_dashboard(
        studio, [tile("pie", measure="total", dimension="worst")], MEASURES, dimensions
    )
    assert run(spec)["tiles"]["t"]["display"] == "n/a"


# --- histogram --------------------------------------------------------------------------------------------------


def expected_edges(values: pd.Series) -> list[float]:
    """The bins by the rule, worked out here in another way: Sturges' bin count, the smallest nice
    width that is not below range / count, edges at multiples of the width."""
    n, low, high = len(values), float(values.min()), float(values.max())
    bins = math.ceil(math.log2(n)) + 1
    raw = (high - low) / bins
    width = min(
        step * 10.0**power
        for power in range(-8, 9)
        for step in (1, 2, 2.5, 5)
        if step * 10.0**power >= raw * (1 - 1e-12)
    )
    if low == round(low) and high == round(high):
        width = max(width, 1.0)
    first = math.floor(low / width) * width
    edges = [first]
    while edges[-1] <= high:
        edges.append(first + len(edges) * width)
    return edges


@pytest.mark.parametrize("column", ["amount", "quantity"])
def test_histogram_bins_follow_the_rule_and_count_every_value(studio, column):
    frame = studio["frame"]
    got = one(studio, "histogram", field=column)
    values = frame[column].dropna()
    edges = expected_edges(values)
    counts = np.histogram(values.to_numpy(float), bins=edges)[0]
    assert [b["count"] for b in got["bins"]] == list(counts)
    assert all(close(b["low"], e) for b, e in zip(got["bins"], edges))
    assert close(got["bin_width"], edges[1] - edges[0])
    assert sum(b["count"] for b in got["bins"]) == len(values) == got["count"]
    assert f"bin width {got['bin_width']:,.10g}" in got["axis_title"]
    verified(got)


def test_histogram_bins_are_worked_out_from_the_rows_that_pass_the_filters(studio):
    frame = studio["frame"]
    state = {"filters": {"region": ["North"]}}
    got = one(studio, "histogram", state, field="amount")
    values = frame.loc[frame["region"] == "North", "amount"].dropna()
    assert got["count"] == len(values)
    counts = np.histogram(values.to_numpy(float), bins=expected_edges(values))[0]
    assert [b["count"] for b in got["bins"]] == list(counts)


def test_nice_widths_and_whole_numbers():
    assert nice_width(0.43) == 0.5 and nice_width(1.2) == 2 and nice_width(2.4) == 2.5
    assert nice_width(7) == 10 and nice_width(0.0031) == 0.005
    edges = bin_edges(1, 8, 20_000)  # a column of whole numbers is not binned finer than 1
    assert edges[1] - edges[0] == 1 and edges[0] == 1 and edges[-1] > 8
    assert bin_edges(5, 5, 10) == [5, 6]  # one value: one bin


# --- matrix and heatmap -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["matrix", "heatmap"])
def test_matrix_cells_match_pandas_and_a_pair_with_no_rows_is_empty(studio, kind):
    frame = studio["frame"]
    got = one(studio, kind, measure="mean", dimension="by_region", series="by_status")
    want = pivot(frame, labelled(frame, "region"), labelled(frame, "status"), "mean")
    assert got["column_labels"] == sorted({k[1] for k in want})
    for i, r in enumerate(got["row_labels"]):
        for j, c in enumerate(got["column_labels"]):
            assert close(got["cells"][i][j], want.get((r, c))), (r, c)
    assert set(got["row_labels"]) == {k[0] for k in want}
    verified(got)


def test_matrix_of_sums_adds_up_to_the_total(studio):
    frame = studio["frame"]
    got = one(studio, "matrix", measure="total", dimension="by_month", series="by_currency")
    assert close(sum(v or 0 for line in got["cells"] for v in line), frame["amount"].sum())
    verified(got)


def test_a_matrix_too_wide_or_too_big_is_n_a_with_the_way_out(studio):
    got = one(studio, "heatmap", measure="rows", dimension="by_status", series="by_product")
    assert got["display"] == "n/a"
    if studio["kind"] == "clean":  # 40 products: more columns than the 24 a matrix shows
        assert "40 series" in got["note"]
    else:  # 5,000 products: more groups than the engine returns
        assert "more than 1,000 groups" in got["note"]


def test_a_matrix_of_the_top_n_rows_asks_for_those_groups_only(studio):
    dimensions = [*DIMENSIONS, {"id": "top_products", "field": "product", "top": 4}]
    spec = make_dashboard(
        studio,
        [tile("matrix", measure="total", dimension="top_products", series="by_currency")],
        MEASURES,
        dimensions,
    )
    got = run(spec)["tiles"]["t"]
    frame = studio["frame"]
    best = frame.groupby("product")["amount"].sum().sort_values(ascending=False)[:4]
    assert set(got["row_labels"]) == set(best.index)
    for label, line in zip(got["row_labels"], got["cells"]):
        assert close(sum(v or 0 for v in line), best[label])
    assert "top 4 rows" in got["notes"][0]


# --- scatter ------------------------------------------------------------------------------------------------------


def test_scatter_points_are_the_groups_with_the_values_of_their_measures(studio):
    frame = studio["frame"]
    got = one(studio, "scatter", measures=["total", "units"], dimension="by_product")
    totals = frame.groupby("product")["amount"].sum()
    units = frame.groupby("product")["quantity"].sum()
    assert len(got["points"]) == min(len(totals), 1000)
    for label, x, y in got["points"]:
        assert close(x, totals[label]) and close(y, units[label])
    if studio["kind"] == "clean":
        assert not got["sampled"] and len(got["points"]) == 40
        assert "notes" not in got
        verified(got)
    else:
        assert got["sampled"] and "sample" in got["notes"][0]
        assert all(c["ok"] for c in got["checks"])


def test_a_scatter_above_the_limit_keeps_the_same_sample_every_time(studio):
    if studio["kind"] != "hard":
        pytest.skip("only the hard data has more than 1,000 products")
    frame = studio["frame"]
    first = one(studio, "scatter", measures=["total", "units"], dimension="by_product")
    again = one(studio, "scatter", measures=["total", "units"], dimension="by_product")
    assert first["points"] == again["points"]
    # the points kept are those whose labels come first when ordered by MD5 (usable on both engines)
    products = sorted(frame["product"].unique(), key=lambda p: hashlib.md5(p.encode()).hexdigest())
    assert [p[0] for p in first["points"]] == products[:1000]


# --- conditional formatting -----------------------------------------------------------------------------------------


def rule(**more) -> FormatRule:
    return FormatRule(**more)


def test_threshold_rules_colour_the_first_that_matches_and_skip_missing_values():
    rules = [
        rule(kind="threshold", op=">", value=100, color="green"),
        rule(kind="threshold", op="between", value=10, upper=100, color="amber"),
        rule(kind="threshold", op="<", value=10, color="red"),
    ]
    got = formatting.style_column(rules, [150, 100, 10, 9.99, None])
    assert [s and s["background"] for s in got] == [
        formatting.COLORS["green"],
        formatting.COLORS["amber"],  # 100 is not above 100; both ends of between count
        formatting.COLORS["amber"],
        formatting.COLORS["red"],
        None,
    ]


def test_a_colour_scale_runs_from_the_lowest_to_the_highest_value():
    rules = [rule(kind="scale", low="white", high="blue")]
    got = formatting.style_column(rules, [0, 5, 10, None])
    assert got[0]["background"] == "#ffffff" and got[2]["background"] == "#bbdefb"
    assert got[1]["background"] == "#ddeefd" and got[3] is None
    flat = formatting.style_column(rules, [4, 4])  # no spread: the middle colour
    assert flat[0]["background"] == flat[1]["background"] == "#ddeefd"


def test_data_bars_are_a_fraction_of_the_range_that_includes_zero():
    got = formatting.style_column([rule(kind="bars")], [2, 4, 8, None])
    assert [s and s["bar"] for s in got] == [0.25, 0.5, 1.0, None]
    assert got[0]["bar_color"] == formatting.COLORS["blue"]
    negative = formatting.style_column([rule(kind="bars", color="red")], [-10, 0, 10])
    assert [s["bar"] for s in negative] == [0.0, 0.5, 1.0]


def test_a_table_column_is_styled_by_its_own_rules(studio):
    frame = studio["frame"]
    region = labelled(frame, "region")
    totals = frame.groupby(region)["amount"].sum()
    cut = float(totals.median()) + 0.005  # not on a total, where float rounding could differ
    rules = [
        {"kind": "threshold", "measure": "total", "op": ">", "value": cut, "color": "green"},
        {"kind": "bars", "measure": "rows", "color": "amber"},
    ]
    got = one(studio, "table", measures=["total", "rows"], dimension="by_region", rules=rules)
    assert got["status"] == "done"
    assert len(got["styles"]) == len(got["rows"])
    most = max(r[2] for r in got["rows"])
    for row, style in zip(got["rows"], got["styles"]):
        assert style[0] is None
        has = style[1] and style[1].get("background") == formatting.COLORS["green"]
        assert bool(has) == (totals[row[0]] > cut)
        assert close(style[2]["bar"], row[2] / most)


def test_a_matrix_is_styled_across_the_whole_grid(studio):
    rules = [{"kind": "scale", "low": "white", "high": "green"}]
    got = one(
        studio, "matrix", measure="total", dimension="by_region", series="by_currency", rules=rules
    )
    cells = [v for line in got["cells"] for v in line if v is not None]
    low, high = min(cells), max(cells)
    for line, styles in zip(got["cells"], got["styles"]):
        for v, style in zip(line, styles):
            if v is None:
                assert style is None
            elif v == low:
                assert style["background"] == "#ffffff"
            elif v == high:
                assert style["background"] == formatting.COLORS["green"]


# --- spec rules: invalid charts are refused with a reason ---------------------------------------------------------------


REFUSED = {
    "a pie of an average": (
        {"kind": "pie", "measure": "mean", "dimension": "by_region"},
        "must add up",
    ),
    "a pie with 40 slices": (
        {"kind": "pie", "measure": "rows", "dimension": "top40"},
        "shows at most 8",
    ),
    "a stack of an average": (
        {"kind": "stacked_bar", "measure": "mean", "dimension": "by_region", "series": "by_status"},
        "must add up",
    ),
    "a stack with no series": (
        {"kind": "stacked_bar", "measure": "total", "dimension": "by_region"},
        "needs a series",
    ),
    "a stack split by itself": (
        {
            "kind": "stacked_bar",
            "measure": "total",
            "dimension": "by_region",
            "series": "by_region",
        },
        "same dimension",
    ),
    "a stacked area on a text dimension": (
        {
            "kind": "stacked_area",
            "measure": "total",
            "dimension": "by_region",
            "series": "by_status",
        },
        "not grouped by year",
    ),
    "an area on a text dimension": (
        {"kind": "area", "measure": "total", "dimension": "by_region"},
        "not grouped by year",
    ),
    "a combo with one measure": (
        {"kind": "combo", "measures": ["total"], "dimension": "by_region"},
        "exactly 2 measures",
    ),
    "a combo with one measure twice": (
        {"kind": "combo", "measures": ["total", "total"], "dimension": "by_region"},
        "same measure",
    ),
    "a histogram of a text column": (
        {"kind": "histogram", "field": "region"},
        "not a number column",
    ),
    "a histogram with no column": ({"kind": "histogram"}, "needs the number column"),
    "a histogram with a dimension": (
        {"kind": "histogram", "field": "amount", "dimension": "by_region"},
        "takes no measure",
    ),
    "a matrix with no columns": (
        {"kind": "matrix", "measure": "total", "dimension": "by_region"},
        "needs a series",
    ),
    "a scatter with one measure": (
        {"kind": "scatter", "measures": ["total"], "dimension": "by_product"},
        "exactly 2 measures",
    ),
    "a scatter that keeps the top N": (
        {"kind": "scatter", "measures": ["total", "units"], "dimension": "top40"},
        "cannot keep only the top",
    ),
    "a rule on a bar": (
        {
            "kind": "bar",
            "measure": "total",
            "dimension": "by_region",
            "rules": [{"kind": "bars"}],
        },
        "only a table or a matrix",
    ),
    "a threshold with no number": (
        {
            "kind": "table",
            "measures": ["total"],
            "dimension": "by_region",
            "rules": [{"kind": "threshold", "measure": "total", "op": ">", "color": "red"}],
        },
        "needs op, value and color",
    ),
    "a rule on a column the table lacks": (
        {
            "kind": "table",
            "measures": ["total"],
            "dimension": "by_region",
            "rules": [{"kind": "bars", "measure": "rows"}],
        },
        "not a column of the table",
    ),
    "a heatmap with rules": (
        {
            "kind": "heatmap",
            "measure": "total",
            "dimension": "by_region",
            "series": "by_status",
            "rules": [{"kind": "bars"}],
        },
        "use a matrix",
    ),
    "a change over time in a combo": (
        {"kind": "combo", "measures": ["total", "change"], "dimension": "by_month"},
        "change over time",
    ),
    "a series on a bar": (
        {"kind": "bar", "measure": "total", "dimension": "by_region", "series": "by_status"},
        "cannot have one",
    ),
}


@pytest.mark.parametrize("name", list(REFUSED))
def test_an_invalid_chart_is_refused_with_a_reason(studio, name):
    one_tile, reason = REFUSED[name]
    dimensions = [*DIMENSIONS, {"id": "top40", "field": "product", "top": 40}]
    measures = [*MEASURES, {"id": "change", "op": "growth", "of": "total"}]
    got = try_save(
        studio,
        [{"id": "t", "title": "t", **one_tile}],
        measures,
        dimensions,
        main_date="order_date",
    )
    assert got.status_code == 422, got.text
    assert reason in got.json()["detail"], got.text


def test_a_selection_on_a_pie_or_a_stack_filters_the_other_tiles(studio):
    frame = studio["frame"]
    tiles = [
        {"id": "total", "kind": "kpi", "measure": "total", "title": "k"},
        tile("pie", id="p", measure="rows", dimension="by_status"),
        {
            "id": "s",
            "kind": "stacked_bar",
            "measure": "total",
            "dimension": "by_status",
            "series": "by_currency",
            "title": "s",
        },
    ]
    spec = make_dashboard(studio, tiles, MEASURES, DIMENSIONS, main_date="order_date")
    done = run(spec, {"selections": {"p": ["completed"]}})
    want = frame.loc[frame["status"] == "completed", "amount"].sum()
    assert close(done["tiles"]["total"]["value"], want)
    assert close(sum(done["tiles"]["s"]["totals"]), want)  # the other chart is filtered too
    assert done["tiles"]["p"]["highlight"] == ["completed"]
    again = run(spec, {"selections": {"s": ["cancelled"]}})
    assert close(
        again["tiles"]["total"]["value"], frame.loc[frame["status"] == "cancelled", "amount"].sum()
    )


# --- the HTML export carries the new charts ---------------------------------------------------------------------


def test_the_html_export_carries_every_new_chart_and_asks_nothing_of_the_network(studio):
    import json
    import re

    from plotly.offline import get_plotlyjs

    tiles = [
        tile("stacked_bar", id="a", measure="total", dimension="by_status", series="by_currency"),
        tile("pie", id="b", measure="rows", dimension="by_status"),
        tile("histogram", id="c", field="amount"),
        tile("matrix", id="d", measure="total", dimension="by_status", series="by_currency"),
        tile("scatter", id="e", measures=["total", "units"], dimension="by_product"),
        tile("combo", id="f", measures=["total", "rows"], dimension="by_month"),
        tile("heatmap", id="g", measure="total", dimension="by_status", series="by_currency"),
    ]
    spec = make_dashboard(studio, tiles, MEASURES, DIMENSIONS, main_date="order_date")
    got = studio["client"].post(
        f"/api/studio/dashboards/{spec['id']}/export/html",
        json={"mode": "aggregated", "state": {}, "dry_run": False},
    )
    assert got.status_code == 200, got.text
    page = got.text
    data = json.loads(re.search(r'id="studio-data">(.*?)</script>', page, re.S).group(1))
    exported = data["views"]["exported"]
    live = run(spec, {})["tiles"]
    for tile_id in "abcdefg":
        assert exported[tile_id]["status"] == "done", exported[tile_id]
        for key in ("categories", "shares", "bins", "cells", "points", "rows", "series", "columns"):
            if key in live[tile_id]:
                assert exported[tile_id][key] == live[tile_id][key], (tile_id, key)
    assert "chartFigure" in page  # the offline script knows how to draw them
    ours = page.replace(get_plotlyjs(), "")
    for outward in (
        "http://",
        "https://",
        "<script src",
        "<link",
        "@import",
        "fetch(",
        "XMLHttpRequest",
    ):
        assert outward not in ours, outward
