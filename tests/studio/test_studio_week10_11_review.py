"""Bugs found by the independent review of Studio Weeks 10-12 (docs/studio-review-week10-12.md), on both
benchmark datasets. Each test failed before its fix."""

import numpy as np
import pandas as pd

from tests.studio.helpers import make_dashboard, run, try_save
from tests.studio.test_studio_calculations import synthetic

MEASURES = [
    {"id": "total", "op": "sum", "field": "amount"},
    {"id": "qty", "op": "sum", "field": "quantity"},
    {"id": "cum", "op": "running_total", "of": "total"},
    {"id": "cum_qty", "op": "running_total", "of": "qty"},
    {"id": "rnk_qty", "op": "rank", "of": "qty", "ties": "skip"},
    {"id": "rnk", "op": "rank", "of": "total", "ties": "skip"},
]


def _tile(tile_id, kind, dimension, measure=None, measures=None, **extra):
    body = {"id": tile_id, "kind": kind, "dimension": dimension, "title": tile_id, **extra}
    return body | ({"measures": measures} if measures else {"measure": measure})


def test_a_running_total_by_date_shown_newest_first_passes_its_end_check(studio):
    """The check compared the total with the last row shown, which is the oldest month when the dates are
    shown newest first: a correct tile was "Check failed"."""
    dims = [{"id": "m", "field": "order_date", "grain": "month", "sort": "label_desc"}]
    result = run(make_dashboard(studio, [_tile("c", "line", "m", "cum")], MEASURES, dims))
    tile = result["tiles"]["c"]
    assert tile["level"] != "Check failed", tile["checks"]
    frame = studio["frame"]
    want = frame.groupby(frame["order_date"].dt.strftime("%Y-%m"))["amount"].sum().cumsum()
    got = dict(tile["rows"])
    assert abs(got[want.index[-1]] - want.iloc[-1]) < 1e-6
    names = {c["name"]: c["ok"] for c in tile["checks"]}
    if "Unknown" not in got:  # with undated rows the end check does not apply
        assert names["Running total ends at the total"] is True


def test_a_running_total_of_the_last_periods_only_is_refused(studio):
    """Newest first with a top N kept the last N months and started the running total at the first of them,
    which is not a running total of the data (the recount disagreed)."""
    dims = [{"id": "m", "field": "order_date", "grain": "month", "sort": "label_desc", "top": 3}]
    saved = try_save(
        studio, [_tile("c", "line", "m", "cum")], MEASURES, dims, main_date="order_date"
    )
    assert saved.status_code == 422
    assert "last 3 periods" in saved.text


def test_a_rank_of_the_top_groups_by_another_measure_is_refused(studio):
    """A table kept the top 5 products by its first column and ranked another measure among those 5 only:
    rank 4 for a product that is 16th."""
    dims = [{"id": "p", "field": "product", "top": 5}]
    tiles = [_tile("t", "table", "p", measures=["total", "rnk_qty"])]
    saved = try_save(studio, tiles, MEASURES, dims, main_date="order_date")
    assert saved.status_code == 422
    assert "ranks 'qty' but keeps the top 5 by 'total'" in saved.text
    # ranking the measure the top is chosen by is still allowed, and right
    tiles = [_tile("t", "table", "p", measures=["total", "rnk"])]
    result = run(make_dashboard(studio, tiles, MEASURES, dims))
    assert result["tiles"]["t"]["level"] == "Verified", result["tiles"]["t"]["checks"]


def test_a_running_total_in_the_order_of_another_measure_is_refused(studio):
    dims = [{"id": "p", "field": "product"}]
    tiles = [_tile("t", "table", "p", measures=["total", "cum_qty"])]
    saved = try_save(studio, tiles, MEASURES, dims, main_date="order_date")
    assert saved.status_code == 422
    assert "running total of 'qty' in the order of 'total'" in saved.text


def test_a_rank_or_running_total_cut_at_the_row_limit_is_not_a_failed_check(studio):
    """Over more groups than the engine returns, the tile shows n/a for a rank or running total (rightly),
    but the recount worked them out and called the tile "Check failed"."""
    if studio["frame"]["product"].nunique() <= 1000:
        return  # only the hard data has more products than the engine's 1,000 rows
    dims = [{"id": "p", "field": "product"}]
    tiles = [_tile("t", "table", "p", measures=["qty", "cum_qty", "rnk_qty"])]
    result = run(make_dashboard(studio, tiles, MEASURES, dims))
    tile = result["tiles"]["t"]
    assert all(row[2] is None and row[3] is None for row in tile["rows"])
    assert tile["level"] != "Check failed", tile["checks"]
    assert "engine_cut" not in tile


def test_a_table_with_one_measure_can_have_formatting_rules(studio):
    """A table may name its one column in `measure`; its rules were refused as "not a column of the table"
    and, if saved another way, never drawn."""
    dims = [{"id": "r", "field": "currency"}]
    rule = {"kind": "threshold", "measure": "total", "op": ">", "value": 0, "color": "green"}
    tiles = [_tile("t", "table", "r", "total", rules=[rule])]
    result = run(make_dashboard(studio, tiles, MEASURES, dims))
    tile = result["tiles"]["t"]
    assert tile["status"] == "done"
    positive = [n for n, row in enumerate(tile["rows"]) if row[1] > 0]
    assert positive and all(tile["styles"][n][1] == {"background": "#c8e6c9"} for n in positive)


def test_a_histogram_of_fractions_between_whole_numbers_is_not_binned_by_one(tmp_path, monkeypatch):
    """A rate between 0 and 1 has whole numbers at both ends, which was taken to mean a whole-number
    column: two bins, '0 to 1' and '1 to 2'. Whether the values are whole is now asked of the data.
    """
    rate = np.round(np.random.default_rng(1).random(400), 3)
    rate[:5], rate[5:10] = 0.0, 1.0
    days = pd.Timestamp("2025-01-01") + pd.to_timedelta(np.arange(400), unit="D")
    made = synthetic(tmp_path, monkeypatch, pd.DataFrame({"order_date": days, "rate": rate}))
    tiles = [{"id": "h", "kind": "histogram", "field": "rate", "title": "h"}]
    tile = run(make_dashboard(made, tiles, [], filters=[]))["tiles"]["h"]
    assert tile["bin_width"] < 1 and len(tile["bins"]) >= 5, tile["bins"]
    assert sum(b["count"] for b in tile["bins"]) == 400
    assert tile["level"] == "Verified", tile["checks"]
