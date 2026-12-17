"""Bugs the review of Studio Weeks 10-12 found by opening the exports in Power BI Desktop 2.161.851.0
(tests/studio/powerbi_results.md, docs/studio-review-week10-12.md). Each test failed before its fix.
"""

import json
from datetime import date

from backend.studio import calculations
from backend.studio.formats import format_value
from backend.studio.powerbi import dax_map, pbir
from backend.studio.spec import Format, parse
from tests.studio.helpers import make_dashboard
from tests.studio.test_studio_calculations import board, close, got, kpi, one, range_state, run


def test_a_whole_month_is_compared_with_the_whole_month_before():
    """February was compared with 1-28 January (DATEADD and SAMEPERIODLASTYEAR, and so Power BI, take all of
    January); a month of 30 days with the first 30 days of the month before."""
    feb = calculations.previous_range("mom", date(2026, 2, 1), date(2026, 2, 28))
    assert feb == (date(2026, 1, 1), date(2026, 1, 31))
    april = calculations.previous_range("mom", date(2026, 4, 1), date(2026, 4, 30))
    assert april == (date(2026, 3, 1), date(2026, 3, 31))
    leap = calculations.previous_range("yoy", date(2027, 2, 1), date(2027, 2, 28))
    assert leap == (date(2026, 2, 1), date(2026, 2, 28))
    leap = calculations.previous_range("yoy", date(2029, 2, 1), date(2029, 2, 28))
    assert leap == (date(2028, 2, 1), date(2028, 2, 29))
    mid = calculations.previous_range(
        "mom", date(2026, 3, 5), date(2026, 3, 20)
    )  # not to a month end
    assert mid == (date(2026, 2, 5), date(2026, 2, 20))


def test_february_against_january_counts_all_of_january(studio):
    frame = studio["frame"]
    result = run(board(studio, [kpi("mom_k", "mom")]), range_state("2026-02-01", "2026-02-28"))
    now, jan = one(frame, "2026-02-01", "2026-02-28"), one(frame, "2026-01-01", "2026-01-31")
    tile = got(result, "mom_k")
    assert close(tile["value"], (now - jan) / abs(jan))
    assert tile["level"] != "Check failed", tile["checks"]


def test_a_tiny_negative_share_is_shown_as_zero_not_minus_zero():
    """Studio showed "-0.0%" where Power BI shows "0.0%"."""
    assert format_value(-0.00001, Format(kind="percent")) == "0.0%"
    assert format_value(-0.004, Format(kind="integer")) == "0"
    assert format_value(-0.5, Format(kind="percent")) == "-50.0%"


def _spec(studio, measures, tiles, dimensions=()):
    return parse(make_dashboard(studio, tiles, measures, dimensions)["spec"])


def _visual(spec, tile_id: str) -> dict:
    prefix = f"definition/pages/{pbir.PAGE_NAME}/visuals/{tile_id}/"
    return next(
        json.loads(text) for path, text in pbir.files(spec, "t").items() if path.startswith(prefix)
    )


def test_the_running_total_in_power_bi_has_no_months_after_the_data_and_no_undated_rows(studio):
    """Power BI carried the last total on to months with no rows (2026-07 onwards), and counted the rows with
    no date in every month (the blank row of the Date table is earlier than any date in DAX)."""
    measures = [{"id": "total", "op": "sum", "field": "amount"},
                {"id": "cum", "op": "running_total", "of": "total"}]  # fmt: skip
    dims = [{"id": "m", "field": "order_date", "grain": "month"}]
    tiles = [{"id": "c", "kind": "line", "measure": "cum", "dimension": "m", "title": "c"}]
    spec = _spec(studio, measures, tiles, dims)
    text = dax_map.dax(spec, next(m for m in spec.measures if m.id == "cum"))
    assert "ISEMPTY('data')" in text
    assert "NOT ISBLANK(" in text


def test_conditional_colours_select_every_cell(studio):
    """Without a dataViewWildcard selector Desktop drew no background colour at all."""
    measures = [{"id": "total", "op": "sum", "field": "amount"}]
    dims = [{"id": "r", "field": "region"}]
    rules = [{"kind": "scale", "measure": "total", "low": "red", "high": "green"}]
    tiles = [{"id": "t", "kind": "table", "measures": ["total"], "dimension": "r", "title": "t",
              "rules": rules}]  # fmt: skip
    found = json.dumps(_visual(_spec(studio, measures, tiles, dims), "t"))
    assert "dataViewWildcard" in found and "backColor" in found


def test_a_stacked_bar_is_a_visual_desktop_knows():
    """ "stackedColumnChart" is not a Power BI visual: Desktop asked for a custom visual instead."""
    assert dax_map.tile_kinds()["stacked_bar"] == "columnChart"
