"""Studio Week 12: the spec rules of the advanced charts (waterfall, funnel, treemap, small multiples, gauge,
box plot, bullet, Sankey). Each invalid chart is refused with a reason a person can act on. These tests need
no data and no server: they read the spec only."""

import pytest

from backend.studio.spec import SpecError, parse

COLUMNS = [
    {"name": "order_date", "type": "datetime"},
    {"name": "region", "type": "categorical"},
    {"name": "status", "type": "categorical"},
    {"name": "product", "type": "categorical"},
    {"name": "amount", "type": "numeric"},
    {"name": "quantity", "type": "numeric"},
]
YEARS = [
    {"label": "2025", "start": "2025-01-01", "end": "2025-12-31"},
    {"label": "2026", "start": "2026-01-01", "end": "2026-12-31"},
]


def spec(tile: dict, dimensions=(), measures=()) -> dict:
    return {
        "spec_version": 1,
        "dataset": {"dataset_id": "d", "version": "v", "columns": COLUMNS},
        "main_date": "order_date",
        "measures": [
            {"id": "total", "op": "sum", "field": "amount"},
            {"id": "mean", "op": "average", "field": "amount"},
            {"id": "rows", "op": "count"},
            {"id": "units", "op": "sum", "field": "quantity"},
            {"id": "growth", "op": "growth", "of": "total"},
            *measures,
        ],
        "dimensions": [
            {"id": "by_region", "field": "region"},
            {"id": "by_status", "field": "status"},
            {"id": "by_product", "field": "product"},
            {"id": "by_month", "field": "order_date", "grain": "month"},
            {"id": "top_region", "field": "region", "top": 2},
            *dimensions,
        ],
        "tiles": [{"id": "t", "title": "t", **tile}],
    }


def refused(tile: dict, *words: str) -> None:
    with pytest.raises(SpecError) as error:
        parse(spec(tile))
    text = " ".join(error.value.reasons)
    for word in words:
        assert word in text, text


def accepted(tile: dict):
    return parse(spec(tile)).tiles[0]


# --- waterfall ---------------------------------------------------------------------------------------------


def test_a_waterfall_needs_two_periods():
    base = {"kind": "waterfall", "measure": "total", "dimension": "by_region"}
    refused(base, "two periods")
    refused({**base, "periods": YEARS[:1]}, "two periods")
    refused({**base, "periods": [*YEARS, YEARS[0]]}, "two periods")
    assert accepted({**base, "periods": YEARS}).periods[1].label == "2026"


def test_a_waterfalls_periods_are_days_that_do_not_overlap_or_run_backwards():
    base = {"kind": "waterfall", "measure": "total", "dimension": "by_region"}
    refused(
        {**base, "periods": [YEARS[0], {"start": "2025-06-01", "end": "2026-01-31"}]}, "overlap"
    )
    refused(
        {**base, "periods": [YEARS[0], {"start": "2026-03-01", "end": "2026-02-01"}]}, "ends before"
    )
    refused(
        {**base, "periods": [YEARS[0], {"start": "2026-13-01", "end": "2026-12-31"}]}, "not a date"
    )


def test_a_waterfall_needs_a_measure_that_adds_up_and_a_plain_breakdown():
    base = {"kind": "waterfall", "dimension": "by_region", "periods": YEARS}
    refused({**base, "measure": "mean"}, "must add up")
    ok = {**base, "measure": "total"}
    refused({**ok, "dimension": "by_month"}, "not a date grouping")
    refused({**ok, "dimension": "top_region"}, "every group")
    refused({**ok, "series": "by_status"}, "cannot have one")
    assert accepted(ok).kind == "waterfall"


def test_a_waterfall_needs_a_date_column_to_cut_the_periods_by():
    raw = spec(
        {"kind": "waterfall", "measure": "total", "dimension": "by_region", "periods": YEARS}
    )
    raw["main_date"] = None
    with pytest.raises(SpecError) as error:
        parse(raw)
    assert "date column" in " ".join(error.value.reasons)


# --- funnel ------------------------------------------------------------------------------------------------


def test_a_funnel_needs_stages_in_order_without_repeats():
    base = {"kind": "funnel", "measure": "rows", "dimension": "by_status"}
    refused(base, "stages")
    refused({**base, "stages": ["completed"]}, "at least two")
    refused({**base, "stages": ["completed", "completed"]}, "twice")
    refused({**base, "stages": ["completed", ""]}, "empty")
    assert accepted({**base, "stages": ["completed", "cancelled"]}).stages == [
        "completed",
        "cancelled",
    ]


def test_a_funnel_groups_a_category_not_dates():
    base = {"kind": "funnel", "measure": "rows", "stages": ["a", "b"]}
    refused({**base, "dimension": "by_month"}, "not a date grouping")
    refused({**base, "dimension": "top_region"}, "every stage")


# --- treemap -----------------------------------------------------------------------------------------------


def test_a_treemap_shows_parts_of_a_whole_so_its_measure_must_add_up():
    refused({"kind": "treemap", "measure": "mean", "dimension": "by_region"}, "must add up")
    refused({"kind": "treemap", "measure": "total", "dimension": "top_region"}, "Other")
    assert (
        accepted({"kind": "treemap", "measure": "total", "dimension": "by_product"}).kind
        == "treemap"
    )


# --- small multiples ---------------------------------------------------------------------------------------


def test_small_multiples_need_a_series_for_the_panels_and_a_dimension_for_the_axis():
    base = {"kind": "small_multiples", "measure": "total"}
    refused({**base, "dimension": "by_month"}, "needs a series")
    refused({**base, "series": "by_region"}, "needs a dimension")
    refused({**base, "dimension": "by_region", "series": "by_region"}, "same dimension")
    assert accepted({**base, "dimension": "by_month", "series": "by_region"}).series == "by_region"


def test_small_multiples_cannot_keep_only_the_top_panels_and_cap_the_count_at_12():
    base = {"kind": "small_multiples", "measure": "total", "dimension": "by_month"}
    refused({**base, "series": "top_region"}, "top 2")
    from backend.studio.charts import small_multiples

    assert small_multiples.MAX_PANELS == 12


# --- gauge and bullet --------------------------------------------------------------------------------------


def test_a_gauge_needs_a_target_measure_or_a_fixed_target_not_both():
    refused({"kind": "gauge", "measure": "total"}, "target")
    refused({"kind": "gauge", "measures": ["total", "total"]}, "same measure")
    refused(
        {"kind": "gauge", "measure": "total", "target": 5, "measures": ["total", "units"]},
        "not a list",
    )
    refused({"kind": "gauge", "measure": "total", "target": 0}, "above zero")
    refused(
        {"kind": "gauge", "measure": "total", "target": 5, "dimension": "by_region"}, "no dimension"
    )
    assert accepted({"kind": "gauge", "measure": "total", "target": 5000}).target == 5000
    assert accepted({"kind": "gauge", "measures": ["total", "units"]}).measures == [
        "total",
        "units",
    ]


def test_a_bullet_needs_a_dimension_and_a_target_like_a_gauge():
    refused({"kind": "bullet", "measure": "total", "target": 5}, "needs a dimension")
    refused({"kind": "bullet", "measure": "total", "dimension": "by_region"}, "target")
    ok = accepted({"kind": "bullet", "measure": "total", "target": 100, "dimension": "by_region"})
    assert ok.studio_only is True


# --- box plot, Sankey, and what only Studio draws ----------------------------------------------------------


def test_a_box_plot_bins_no_measure_but_needs_a_number_column_and_groups():
    refused({"kind": "box_plot", "dimension": "by_region"}, "number column")
    refused(
        {"kind": "box_plot", "field": "region", "dimension": "by_region"}, "not a number column"
    )
    refused({"kind": "box_plot", "field": "amount"}, "needs a dimension")
    refused(
        {"kind": "box_plot", "field": "amount", "dimension": "by_region", "measure": "total"},
        "no measure",
    )
    refused({"kind": "box_plot", "field": "amount", "dimension": "top_region"}, "every group")
    ok = accepted({"kind": "box_plot", "field": "amount", "dimension": "by_region"})
    assert ok.studio_only is True


def test_a_sankey_needs_two_dimensions_and_a_measure_that_adds_up():
    base = {"kind": "sankey", "measure": "total", "dimension": "by_region", "series": "by_status"}
    refused({**base, "measure": "mean"}, "must add up")
    refused({k: v for k, v in base.items() if k != "series"}, "needs a series")
    assert accepted(base).studio_only is True


def test_only_the_studio_only_charts_carry_the_flag():
    refused(
        {"kind": "treemap", "measure": "total", "dimension": "by_region", "studio_only": True},
        "Studio-only",
    )
    flagged = accepted(
        {"kind": "sankey", "measure": "total", "dimension": "by_region", "series": "by_status"}
    )
    assert (
        flagged.studio_only
        and parse(spec(flagged.model_dump(exclude_defaults=True))).tiles[0].studio_only
    )


def test_the_new_settings_are_refused_on_the_older_tiles():
    refused(
        {"kind": "bar", "measure": "total", "dimension": "by_region", "stages": ["a", "b"]},
        "stages",
    )
    refused({"kind": "kpi", "measure": "total", "periods": YEARS}, "periods")
    refused({"kind": "kpi", "measure": "total", "target": 4}, "target")
    refused({"kind": "pie", "measure": "total", "dimension": "by_region", "target": 4}, "target")
