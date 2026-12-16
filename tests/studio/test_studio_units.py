"""Studio Week 1: the spec checks, query building, state rules, invariants and compatibility."""

import copy

import pytest

from backend.studio import compat, invariants, semantics, state
from backend.studio.spec import SpecError, parse
from tests.studio.helpers import full_spec

COLUMNS = [
    {"name": "region", "type": "categorical"},
    {"name": "amount", "type": "numeric"},
    {"name": "order_date", "type": "datetime"},
    {"name": "shipment_date", "type": "datetime"},
]


def spec_dict(**changes):
    raw = full_spec({"dataset_id": "d1", "version": "v1", "columns": COLUMNS})
    raw.update(changes)
    return raw


def reasons(raw) -> str:
    with pytest.raises(SpecError) as caught:
        parse(raw)
    return " | ".join(caught.value.reasons)


# --- spec ---------------------------------------------------------------------------------------


def test_a_valid_spec_parses():
    assert parse(spec_dict()).tiles[1].dimension == "by_region"


def test_a_tile_that_names_a_missing_measure_is_refused_in_plain_words():
    raw = spec_dict()
    raw["tiles"][0]["measure"] = "profit"
    assert "Tile 'total' uses the measure 'profit', which is not defined." in reasons(raw)


def test_a_measure_on_a_missing_column_is_refused():
    raw = spec_dict()
    raw["measures"][0]["field"] = "price"
    assert "Measure 'revenue' uses the column 'price', which the dataset does not have." in reasons(
        raw
    )


def test_a_sum_of_a_text_column_is_refused():
    raw = spec_dict()
    raw["measures"][0]["field"] = "region"
    assert "Measure 'revenue' adds up 'region', which is not a number column." in reasons(raw)


def test_a_bar_needs_a_dimension_and_a_kpi_must_not_have_one():
    raw = spec_dict()
    del raw["tiles"][1]["dimension"]
    raw["tiles"][0]["dimension"] = "by_region"
    text = reasons(raw)
    assert "Tile 'regions' is a bar, so it needs a dimension." in text
    assert "Tile 'total' is a number, so it cannot have a dimension." in text


def test_a_date_filter_needs_a_date_column_and_a_category_filter_a_category_column():
    raw = spec_dict()
    raw["filters"][0]["field"] = "amount"
    raw["filters"][1]["field"] = "region"
    text = reasons(raw)
    assert "Filter 'region' lists categories, but 'amount' is not a category column." in text
    assert "Filter 'when' is a date range, but 'region' is not a date column." in text


def test_duplicate_ids_a_wrong_version_and_unknown_settings_are_refused():
    raw = spec_dict()
    raw["tiles"][1]["id"] = "total"
    assert "Two tiles are called 'total'." in reasons(raw)
    assert "spec version 7" in reasons(spec_dict(spec_version=7))
    assert "colour" in reasons(spec_dict(colour="red"))


def test_a_layout_entry_for_no_tile_is_refused():
    raw = spec_dict()
    raw["layout"].append({"tile": "ghost", "x": 0, "y": 0, "w": 1, "h": 1})
    assert "The layout places a tile 'ghost' that does not exist." in reasons(raw)


# --- state --------------------------------------------------------------------------------------


def test_a_tiles_own_selection_highlights_it_and_filters_the_others():
    spec = parse(spec_dict())
    picked = state.click(state.DashboardState(), "regions", "North")
    assert state.conditions(spec, picked, "regions") == []
    other = state.conditions(spec, picked, "total")
    assert [(c.field, c.values) for c in other] == [("region", ("North",))]
    assert state.highlighted(picked, "regions") == ["North"]
    assert state.highlighted(picked, "total") == []


def test_clicking_the_only_selected_value_clears_it():
    picked = state.click(state.DashboardState(), "regions", "North")
    assert state.click(picked, "regions", "North").selections == {}


def test_filter_bar_and_selection_both_apply():
    spec = parse(spec_dict())
    picked = state.DashboardState.model_validate(
        {
            "filters": {"when": {"start": "2026-02-01"}, "region": ["West"]},
            "selections": {"regions": ["North"]},
        }
    )
    found = state.conditions(spec, picked, "total")
    assert sorted(c.field for c in found) == ["order_date", "region", "region"]


@pytest.mark.parametrize(
    "bad, words",
    [
        ({"filters": {"nope": ["x"]}}, "no filter called 'nope'"),
        ({"selections": {"total": ["x"]}}, "'total' is not a bar"),
        ({"selections": {"ghost": ["x"]}}, "no tile called 'ghost'"),
        ({"filters": {"when": ["x"]}}, "date range"),
        ({"filters": {"region": {"start": "2026-01-01"}}}, "list of values"),
        ({"filters": {"when": {"start": "February"}}}, "not a date"),
    ],
)
def test_a_state_that_does_not_fit_the_spec_is_refused(bad, words):
    with pytest.raises(state.StateError) as caught:
        state.parse(parse(spec_dict()), bad)
    assert words in " ".join(caught.value.reasons)


# --- queries ------------------------------------------------------------------------------------


def test_a_quote_in_a_value_cannot_end_the_text():
    spec = parse(spec_dict())
    sql = semantics.tile_sql(
        spec, spec.tiles[0], [state.Condition("region", values=("O'Brien'; DROP TABLE data; --",))]
    )
    assert "'O''Brien''; DROP TABLE data; --'" in sql


def test_nulls_are_shown_as_unknown_and_unknown_selects_the_nulls():
    spec = parse(spec_dict())
    bar = semantics.tile_sql(spec, spec.tiles[1], [])
    assert "COALESCE(CAST(\"region\" AS VARCHAR), 'Unknown')" in bar and "GROUP BY 1" in bar
    where = semantics.tile_sql(
        spec, spec.tiles[0], [state.Condition("region", values=("Unknown", "West"))]
    )
    assert '"region" IS NULL OR CAST("region" AS VARCHAR) IN (\'West\')' in where


def test_a_date_range_compares_days():
    spec = parse(spec_dict())
    sql = semantics.tile_sql(
        spec, spec.tiles[0], [state.Condition("order_date", start="2026-02-01", end="2026-02-28")]
    )
    assert "CAST(\"order_date\" AS DATE) >= DATE '2026-02-01'" in sql
    assert "CAST(\"order_date\" AS DATE) <= DATE '2026-02-28'" in sql


# --- invariants ---------------------------------------------------------------------------------


def test_the_breakdown_check_passes_when_the_bars_add_up_and_fails_when_they_do_not():
    assert invariants.breakdown_matches_total([["a", 1.5], ["b", 2.5]], 4.0).ok
    wrong = invariants.breakdown_matches_total([["a", 1.5], ["b", 2.5]], 4.5)
    assert not wrong.ok and "4.5" in wrong.detail


def test_the_breakdown_check_is_skipped_when_rows_were_cut_off():
    assert invariants.breakdown_matches_total([["a", 1.0]], 5.0, cut_off=True) is None


def test_filtered_may_not_exceed_unfiltered_for_a_non_negative_measure():
    assert invariants.filtered_within_unfiltered(3.0, 5.0, lowest=0).ok
    assert not invariants.filtered_within_unfiltered(6.0, 5.0, lowest=0).ok
    assert (
        invariants.filtered_within_unfiltered(6.0, 5.0, lowest=-1) is None
    )  # refunds: not applicable


def test_a_tile_with_no_passing_check_is_only_spec_checked():
    assert invariants.level([]) == "Spec checked"
    assert invariants.level([invariants.Check("x", True, "")]) == "Query checked"
    assert invariants.level([invariants.Check("x", False, "")]) == "Check failed"


# --- compatibility ------------------------------------------------------------------------------


def test_compatibility_is_compatible_changed_or_broken():
    spec = parse(spec_dict())
    same = copy.deepcopy(COLUMNS)
    assert compat.check(spec, same)["state"] == "Compatible"
    added = [*same, {"name": "notes", "type": "categorical"}]
    assert compat.check(spec, added) == {
        "state": "Changed", "missing": [], "added": ["notes"], "retyped": [],
    }  # fmt: skip
    unused_gone = [c for c in same if c["name"] != "shipment_date"]
    assert compat.check(spec, unused_gone)["state"] == "Changed"
    renamed = [{**c, "name": "area"} if c["name"] == "region" else c for c in same]
    assert compat.check(spec, renamed)["missing"] == ["region"]
    assert compat.check(spec, renamed)["state"] == "Broken"
    retyped = [{**c, "type": "numeric"} if c["name"] == "region" else c for c in same]
    assert compat.check(spec, retyped) == {
        "state": "Broken", "missing": [], "added": [], "retyped": ["region"],
    }  # fmt: skip


# --- formats ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value, fmt, shown",
    [
        (1234.5, {"kind": "currency", "currency": "USD"}, "$1,234.50"),
        (-1234.5, {"kind": "currency", "currency": "EUR"}, "-€1,234.50"),
        (99, {"kind": "currency", "currency": "CHF", "places": 0}, "CHF 99"),
        (0.153, {"kind": "percent"}, "15.3%"),
        (-0.5, {"kind": "percent", "places": 0}, "-50%"),
        (1234.56, {"kind": "integer"}, "1,235"),
        (3.14159, {"kind": "decimals", "places": 3}, "3.142"),
        (12, {"kind": "units", "unit": "kg"}, "12 kg"),
        (5.0, {"kind": "number"}, "5"),
        (1234567.891, {"kind": "number"}, "1,234,567.89"),
        (None, {"kind": "currency", "currency": "USD"}, "n/a"),
        (float("inf"), {"kind": "number"}, "n/a"),
        (float("nan"), {"kind": "percent"}, "n/a"),
    ],
)
def test_the_shared_formatter(value, fmt, shown):
    from backend.studio.formats import format_value
    from backend.studio.spec import Format

    assert format_value(value, Format(**fmt)) == shown
