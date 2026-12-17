"""Studio Week 12: the advanced charts. Each chart's numbers are compared with a pandas computation made
here, on the clean and the hard benchmark data. Invalid charts are refused with a reason (the spec rules
themselves are in test_studio_advanced_spec.py)."""

import numpy as np
import pandas as pd
import pytest

from tests.studio.helpers import make_dashboard, run, try_save
from tests.studio.test_studio_charts import close, labelled, months, verified

MEASURES = [
    {"id": "total", "op": "sum", "field": "amount"},
    {"id": "rows", "op": "count"},
    {"id": "mean", "op": "average", "field": "amount"},
    {"id": "units", "op": "sum", "field": "quantity"},
]
DIMENSIONS = [
    {"id": "by_region", "field": "region"},
    {"id": "by_status", "field": "status"},
    {"id": "by_month", "field": "order_date", "grain": "month"},
    {"id": "by_product", "field": "product"},
    {"id": "top_products", "field": "product", "top": 3},
]
FILTERS = [
    {"id": "when", "field": "order_date", "kind": "date"},
    {"id": "region", "field": "region", "kind": "category"},
]
FIRST = {"label": "H1 2025", "start": "2025-01-01", "end": "2025-06-30"}
SECOND = {"label": "H1 2026", "start": "2026-01-01", "end": "2026-06-30"}


def one(studio, kind: str, state=None, **more) -> dict:
    spec = make_dashboard(
        studio,
        [{"id": "t", "kind": kind, "title": "t", **more}],
        MEASURES,
        DIMENSIONS,
        main_date="order_date",
        filters=FILTERS,
    )
    return run(spec, state)["tiles"]["t"]


def between(frame: pd.DataFrame, period: dict) -> pd.DataFrame:
    day = frame["order_date"].dt.normalize()
    return frame[(day >= period["start"]) & (day <= period["end"])]


# --- waterfall -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("measure,column", [("total", "amount"), ("rows", None)])
def test_waterfall_steps_are_the_change_of_each_group_and_sum_from_start_to_end(
    studio, measure, column
):
    frame = studio["frame"]
    got = one(studio, "waterfall", measure=measure, dimension="by_region", periods=[FIRST, SECOND])

    def by_region(period):
        part = between(frame, period)
        names = labelled(part, "region")
        return part.groupby(names)[column].sum() if column else part.groupby(names).size()

    a, b = by_region(FIRST), by_region(SECOND)
    steps = got["steps"]
    start, end, middle = steps[0], steps[-1], steps[1:-1]
    assert (start["kind"], end["kind"]) == ("start", "end")
    assert (start["label"], end["label"]) == ("H1 2025", "H1 2026")
    assert close(start["value"], a.sum()) and close(end["value"], b.sum())
    assert {s["label"] for s in middle} == set(a.index) | set(b.index)
    for step in middle:
        assert close(step["value"], b.get(step["label"], 0) - a.get(step["label"], 0))
    assert close(start["value"] + sum(s["value"] for s in middle), end["value"])
    names = [c["name"] for c in got["checks"]]
    assert "Steps add up from the start to the end" in names
    verified(got)


def test_a_date_filter_narrows_both_periods_and_the_steps_still_add_up(studio):
    frame = studio["frame"]
    window = {"start": "2025-03-01", "end": "2026-04-30"}
    got = one(
        studio,
        "waterfall",
        {"filters": {"when": window}},
        measure="total",
        dimension="by_region",
        periods=[FIRST, SECOND],
    )
    inside = between(frame, {"start": window["start"], "end": window["end"]})
    a, b = between(inside, FIRST)["amount"].sum(), between(inside, SECOND)["amount"].sum()
    assert close(got["steps"][0]["value"], a) and close(got["steps"][-1]["value"], b)
    verified(got)


def test_a_waterfall_by_the_month_dimension_or_without_periods_is_refused_with_a_reason(studio):
    measures = MEASURES
    bad = [
        ({"kind": "waterfall", "measure": "total", "dimension": "by_region"}, "two periods"),
        (
            {
                "kind": "waterfall",
                "measure": "total",
                "dimension": "by_month",
                "periods": [FIRST, SECOND],
            },
            "not a date grouping",
        ),
        (
            {
                "kind": "waterfall",
                "measure": "mean",
                "dimension": "by_region",
                "periods": [FIRST, SECOND],
            },
            "must add up",
        ),
    ]
    for tile, reason in bad:
        got = try_save(
            studio,
            [{"id": "t", "title": "t", **tile}],
            measures,
            DIMENSIONS,
            main_date="order_date",
        )
        assert got.status_code == 422 and reason in got.json()["detail"], got.text


def test_a_waterfall_of_too_many_steps_says_how_to_cut_them(studio):
    got = one(studio, "waterfall", measure="total", dimension="by_product", periods=[FIRST, SECOND])
    if studio["kind"] == "clean":  # 40 products
        assert got["display"] == "n/a" and "at most 30" in got["note"]
    else:
        assert got["display"] == "n/a" and "1,000" in got["note"]


# --- funnel --------------------------------------------------------------------------------------------------


def test_funnel_stages_are_in_the_order_given_with_their_shares(studio):
    frame = studio["frame"]
    stages = ["West", "North", "East", "Nowhere"]
    got = one(studio, "funnel", measure="rows", dimension="by_region", stages=stages)
    counts = labelled(frame, "region").value_counts()
    assert [s["label"] for s in got["stages"]] == stages
    values = [counts.get(s, 0) for s in stages]
    assert [s["value"] for s in got["stages"]] == values
    assert got["stages"][0]["of_first"] == 1.0
    assert close(got["stages"][1]["of_first"], values[1] / values[0])
    assert close(got["stages"][1]["of_previous"], values[1] / values[0])
    assert close(got["stages"][2]["of_previous"], values[2] / values[1])
    assert got["stages"][3]["value"] == 0
    assert any("No rows for the stage 'Nowhere'" in n for n in got["notes"])
    verified(got)


def test_funnel_with_a_measure_that_does_not_add_up_and_stages_that_do_not_narrow(studio):
    frame = studio["frame"]
    got = one(
        studio, "funnel", measure="mean", dimension="by_status", stages=["completed", "cancelled"]
    )
    mean = frame.groupby(labelled(frame, "status"))["amount"].mean()
    assert close(got["stages"][0]["value"], mean["completed"])
    assert close(got["stages"][1]["value"], mean["cancelled"])
    verified(got)


# --- treemap -------------------------------------------------------------------------------------------------


def test_a_treemap_groups_beyond_30_as_other_and_other_is_the_sum_of_its_groups(studio):
    if studio["kind"] == "hard":
        got = one(studio, "treemap", measure="rows", dimension="by_product")
        assert got["display"] == "n/a" and "more than 1,000 groups" in got["note"]
        return
    frame = studio["frame"]
    got = one(studio, "treemap", measure="total", dimension="by_product")
    sums = frame.groupby("product")["amount"].sum().sort_values(ascending=False, kind="stable")
    tree = got["tree"]
    assert len(tree) == 31 and tree[-1]["label"] == "Other" and tree[-1]["groups"] == 10
    for part, (label, value) in zip(tree, list(sums.items())[:30]):
        assert part["label"] == label and close(part["value"], value)
    assert close(tree[-1]["value"], sums.iloc[30:].sum())
    assert close(sum(p["value"] for p in tree), frame["amount"].sum())
    assert close(sum(p["share"] for p in tree), 1.0)
    names = [c["name"] for c in got["checks"]]
    assert "Other equals the sum of the groups it holds" in names
    verified(got)


def test_a_treemap_of_30_groups_or_fewer_has_no_other(studio):
    frame = studio["frame"]
    got = one(studio, "treemap", measure="rows", dimension="by_region")
    counts = labelled(frame, "region").value_counts()
    assert {p["label"]: p["value"] for p in got["tree"]} == counts.to_dict()
    assert all("groups" not in p for p in got["tree"])
    verified(got)


def test_a_treemap_with_a_negative_or_missing_part_is_n_a_and_the_other_group_is_exact():
    from backend.studio import semantics
    from backend.studio.charts import treemap
    from backend.studio.spec import parse
    from tests.studio.test_studio_advanced_spec import spec as base

    tile = {"id": "t", "kind": "treemap", "measure": "total", "dimension": "by_region"}
    parsed = parse(base(tile))
    state = __import__("backend.studio.state", fromlist=["x"]).DashboardState()
    rows = [[f"g{n:02d}", 100.0 - n] for n in range(35)]
    got = treemap.shape(parsed, parsed.tiles[0], {"rows": rows, "row_count": 35}, state, None, [])
    assert [p["label"] for p in got["tree"]][-1] == "Other" and len(got["tree"]) == 31
    assert (
        got["tree"][-1]["value"] == sum(v for _, v in rows[30:]) and got["tree"][-1]["groups"] == 5
    )
    for bad in (-1.0, None):
        with pytest.raises(semantics.NotAvailable, match="negative or missing"):
            output = {"rows": [["a", 5.0], ["b", bad]], "row_count": 2}
            treemap.shape(parsed, parsed.tiles[0], output, state, None, [])


# --- small multiples -----------------------------------------------------------------------------------------


def test_small_multiples_have_a_panel_for_each_value_with_the_values_of_a_pivot(studio):
    frame = studio["frame"]
    got = one(studio, "small_multiples", measure="total", dimension="by_month", series="by_region")
    want = frame.groupby([months(frame), labelled(frame, "region")])["amount"].sum()
    panels = {s["label"]: s for s in got["series"]}
    assert set(panels) == set(labelled(frame, "region")) and len(panels) <= 12
    assert got["panel_kind"] == "line" and got["categories"] == sorted(got["categories"])
    for label, panel in panels.items():
        for category, value in zip(got["categories"], panel["values"]):
            assert close(value, want.get((category, label), 0.0)), (category, label)
    verified(got)


def test_small_multiples_by_a_category_are_bars_and_a_mean_has_gaps(studio):
    frame = studio["frame"]
    got = one(studio, "small_multiples", measure="mean", dimension="by_status", series="by_region")
    want = frame.groupby([labelled(frame, "status"), labelled(frame, "region")])["amount"].mean()
    assert got["panel_kind"] == "bar"
    for panel in got["series"]:
        for category, value in zip(got["categories"], panel["values"]):
            again = want.get((category, panel["label"]))
            assert close(value, None if again is None or pd.isna(again) else again)
    verified(got)


def test_more_than_12_panels_is_refused_with_the_way_out(studio):
    got = one(studio, "small_multiples", measure="rows", dimension="by_status", series="by_product")
    assert got["display"] == "n/a"
    if studio["kind"] == "clean":  # 40 products
        assert "40 panels" in got["note"] and "at most 12" in got["note"]
    else:
        assert "1,000 groups" in got["note"]


def test_a_series_of_many_values_is_refused_when_the_profile_shows_it():
    from backend.studio import charts
    from backend.studio.spec import parse
    from tests.studio.test_studio_advanced_spec import spec as base

    tiles = [
        {
            "id": "m",
            "kind": "small_multiples",
            "measure": "total",
            "dimension": "by_month",
            "series": "by_product",
        },
        {
            "id": "s",
            "kind": "sankey",
            "measure": "total",
            "dimension": "by_region",
            "series": "by_product",
        },
        {
            "id": "w",
            "kind": "waterfall",
            "measure": "total",
            "dimension": "by_product",
            "periods": [FIRST, SECOND],
        },
    ]
    raw = base(tiles[0])
    raw["tiles"] = [{"title": t["id"], **t} for t in tiles]
    profile = {"columns": [{"name": "product", "type": "categorical", "distinct": 40}]}
    found = " ".join(charts.profile_problems(parse(raw), profile))
    assert "40 series; it shows at most 12" in found
    assert "40 steps; a waterfall shows at most 30" in found
    profile["columns"][0]["distinct"] = 10
    assert charts.profile_problems(parse(raw), profile) == []


# --- gauge ---------------------------------------------------------------------------------------------------


def test_a_gauge_against_a_fixed_target(studio):
    frame = studio["frame"]
    got = one(studio, "gauge", measure="total", target=1_000_000)
    assert close(got["value"], frame["amount"].sum())
    assert got["target"] == 1_000_000
    assert close(got["reach"], frame["amount"].sum() / 1_000_000)
    assert got["axis"][0] == 0 and close(got["axis"][1], max(got["value"], 1_000_000) * 1.25)
    verified(got)


def test_a_gauge_against_a_target_measure_follows_the_filters(studio):
    frame = studio["frame"]
    got = one(studio, "gauge", {"filters": {"region": ["North"]}}, measures=["total", "units"])
    north = frame[frame["region"] == "North"]
    assert close(got["value"], north["amount"].sum())
    assert close(got["target"], north["quantity"].sum())
    assert close(got["reach"], north["amount"].sum() / north["quantity"].sum())
    verified(got)


def test_a_gauge_over_no_rows_says_there_is_no_data(studio):
    got = one(studio, "gauge", {"filters": {"region": ["Atlantis"]}}, measure="total", target=5)
    assert got["empty"]["message"] == "No data for this selection"


# --- the Studio-only charts ----------------------------------------------------------------------------------


def test_a_bullet_compares_each_group_with_its_target(studio):
    frame = studio["frame"]
    got = one(studio, "bullet", measures=["total", "units"], dimension="by_region")
    totals = frame.groupby(labelled(frame, "region"))["amount"].sum()
    units = frame.groupby(labelled(frame, "region"))["quantity"].sum()
    for (label, value, goal), reach in zip(got["rows"], got["reach"]):
        assert close(value, totals[label]) and close(goal, units[label])
        assert close(reach, totals[label] / units[label])
    assert any("only in Studio" in n for n in got["notes"])
    verified(got)
    fixed = one(studio, "bullet", measure="total", target=50_000, dimension="by_region")
    assert fixed["targets"] == [50_000] * len(fixed["rows"])
    verified(fixed)


def test_a_box_plot_has_the_five_numbers_of_each_group(studio):
    frame = studio["frame"]
    got = one(studio, "box_plot", field="amount", dimension="by_region")
    by = {b["label"]: b for b in got["boxes"]}
    names = labelled(frame, "region")
    assert set(by) == set(names)
    for label, values in frame["amount"].groupby(names):
        values = values.dropna().to_numpy()
        q1, med, q3 = np.percentile(values, [25, 50, 75])
        box = by[label]
        assert box["n"] == len(values)
        for key, want in (
            ("min", values.min()),
            ("q1", q1),
            ("median", med),
            ("q3", q3),
            ("max", values.max()),
            ("mean", values.mean()),
        ):
            assert close(box[key], float(want)), (label, key)
    assert any("only in Studio" in n for n in got["notes"])
    verified(got)


def test_more_than_12_boxes_is_refused(studio):
    got = one(studio, "box_plot", field="amount", dimension="by_product")
    assert got["display"] == "n/a"
    assert "at most 12" in got["note"] or "1,000" in got["note"]


def test_a_sankey_has_a_band_for_each_pair_that_adds_up_to_both_sides(studio):
    frame = studio["frame"]
    got = one(studio, "sankey", measure="rows", dimension="by_region", series="by_status")
    pairs = frame.groupby([labelled(frame, "region"), labelled(frame, "status")]).size()
    for panel in got["series"]:
        for category, value in zip(got["categories"], panel["values"]):
            assert value == pairs.get((category, panel["label"]), 0)
    assert sum(got["totals"]) == len(frame)
    assert any("only in Studio" in n for n in got["notes"])
    verified(got)


def test_the_studio_only_flag_is_in_the_saved_spec(studio):
    spec = make_dashboard(
        studio,
        [
            {
                "id": "t",
                "kind": "sankey",
                "measure": "rows",
                "dimension": "by_region",
                "series": "by_status",
            }
        ],
        MEASURES,
        DIMENSIONS,
    )
    saved = studio["client"].get(f"/api/studio/dashboards/{spec['id']}").json()
    assert saved["spec"]["tiles"][0].get("studio_only") in (
        True,
        None,
    )  # the stored spec is as sent
    from backend.studio.spec import parse

    assert parse(saved["spec"]).tiles[0].studio_only is True
