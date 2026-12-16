"""Studio Week 2: every v1 measure, formats, grain and time zone, sorting and top-N, the table tile,
n/a values, and the refusals. Expected values are computed from the raw file with pandas."""

import json

import pandas as pd
import pytest

from backend.studio.formats import format_value
from backend.studio.spec import Format
from tests.studio.helpers import BASE, kpi, make_dashboard, run, try_save


def close(a, b) -> bool:
    return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))


def done(result: dict, tile_id: str) -> dict:
    tile = result["tiles"][tile_id]
    assert tile["status"] == "done", tile
    return tile


MEASURES = [
    {"id": "total", "op": "sum", "field": "amount"},
    {"id": "mean", "op": "average", "field": "amount"},
    {"id": "rows", "op": "count"},
    {"id": "priced", "op": "count", "field": "amount"},
    {"id": "products", "op": "distinct_count", "field": "product"},
    {"id": "least", "op": "min", "field": "amount"},
    {"id": "most", "op": "max", "field": "amount"},
    {"id": "per_unit", "op": "ratio", "numerator": "total", "denominator": "units"},
    {"id": "units", "op": "sum", "field": "quantity"},
]


def test_every_measure_matches_pandas_with_nulls_and_refunds(studio):
    frame = studio["frame"]
    expected = {
        "total": frame["amount"].sum(),
        "mean": frame["amount"].mean(),
        "rows": len(frame),
        "priced": frame["amount"].count(),
        "products": frame["product"].nunique(),
        "least": frame["amount"].min(),
        "most": frame["amount"].max(),
        "per_unit": frame["amount"].sum() / frame["quantity"].sum(),
        "units": frame["quantity"].sum(),
    }
    tiles = [kpi(name, name) for name in expected]
    result = run(make_dashboard(studio, tiles, MEASURES))
    for name, want in expected.items():
        assert close(done(result, name)["value"], float(want)), name


def test_growth_compares_two_periods_of_equal_length(studio):
    frame = studio["frame"]
    measures = [
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "change", "op": "growth", "of": "total"},
    ]
    dashboard = make_dashboard(studio, [kpi("change", "change")], measures, main_date="order_date")
    state = {"filters": {"when": {"start": "2026-02-01", "end": "2026-02-28"}}}
    got = done(run(dashboard, state), "change")
    day = frame["order_date"].dt.normalize()
    now = frame.loc[day.between("2026-02-01", "2026-02-28"), "amount"].sum()
    before = frame.loc[day.between("2026-01-04", "2026-01-31"), "amount"].sum()  # 28 days before
    assert close(got["value"], (now - before) / abs(before))
    assert got["display"].endswith("%")


def test_growth_without_a_date_range_says_what_is_needed(studio):
    measures = [
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "change", "op": "growth", "of": "total"},
    ]
    dashboard = make_dashboard(studio, [kpi("change", "change")], measures, main_date="order_date")
    got = done(run(dashboard), "change")
    assert got["value"] is None and got["display"] == "n/a" and "date range" in got["note"]


def by(grain: str, **more) -> dict:
    return {"id": "when_by", "field": "order_date", "grain": grain, **more}


def pandas_groups(frame: pd.DataFrame, grain: str, zone: str = "UTC") -> pd.Series:
    dates = frame["order_date"].dt.tz_localize("UTC").dt.tz_convert(zone)
    label = {
        "year": dates.dt.year.astype("Int64").astype(str),
        "quarter": dates.dt.year.astype("Int64").astype(str)
        + "-Q"
        + dates.dt.quarter.astype("Int64").astype(str),
        "month": dates.dt.strftime("%Y-%m"),
    }[grain].where(dates.notna(), "Unknown")
    return frame.groupby(label)["amount"].sum()


@pytest.mark.parametrize("grain", ["year", "quarter", "month"])
def test_grain_changes_keep_the_total_and_match_the_groups(studio, grain):
    tiles = [
        {"id": "line", "kind": "line", "measure": "total", "dimension": "when_by", "title": "t"},
        kpi("all", "total"),
    ]
    measures = [{"id": "total", "op": "sum", "field": "amount"}]
    dashboard = make_dashboard(studio, tiles, measures, [by("month")])
    result = run(dashboard, {"grain": grain})
    line = done(result, "line")
    rows = dict(line["rows"])
    want = pandas_groups(studio["frame"], grain)
    assert set(rows) == set(want.index)
    assert all(close(rows[k], v) for k, v in want.items())
    assert close(sum(rows.values()), done(result, "all")["value"])
    assert [label for label, _ in line["rows"]] == sorted(rows)  # dates run in order


def test_a_time_zone_moves_the_group_a_late_evening_falls_in(studio):
    tiles = [
        {"id": "line", "kind": "line", "measure": "rows", "dimension": "when_by", "title": "t"}
    ]
    measures = [{"id": "rows", "op": "count"}]
    dashboard = make_dashboard(studio, tiles, measures, [by("month")], timezone="Asia/Kolkata")
    rows = dict(done(run(dashboard), "line")["rows"])
    dates = studio["frame"]["order_date"].dt.tz_localize("UTC").dt.tz_convert("Asia/Kolkata")
    want = dates.dt.strftime("%Y-%m").fillna("Unknown").value_counts()
    assert rows == {k: int(v) for k, v in want.items()}


def test_a_date_range_uses_days_in_the_specs_time_zone(studio):
    tiles = [kpi("n", "rows")]
    dashboard = make_dashboard(
        studio, tiles, [{"id": "rows", "op": "count"}], timezone="Asia/Kolkata"
    )
    state = {"filters": {"when": {"start": "2026-02-01", "end": "2026-02-28"}}}
    got = done(run(dashboard, state), "n")["value"]
    local = studio["frame"]["order_date"].dt.tz_localize("UTC").dt.tz_convert("Asia/Kolkata")
    assert got == int(
        local.dt.date.between(
            pd.Timestamp("2026-02-01").date(), pd.Timestamp("2026-02-28").date()
        ).sum()
    )


def test_a_selected_month_filters_the_other_tiles_in_the_same_grain(studio):
    tiles = [
        {"id": "line", "kind": "line", "measure": "total", "dimension": "when_by", "title": "t"},
        kpi("all", "total"),
    ]
    measures = [{"id": "total", "op": "sum", "field": "amount"}]
    dashboard = make_dashboard(studio, tiles, measures, [by("month")])
    result = run(dashboard, {"selections": {"line": ["2026-03"]}})
    want = pandas_groups(studio["frame"], "month")["2026-03"]
    assert close(done(result, "all")["value"], want)
    assert done(result, "line")["highlight"] == ["2026-03"]


def test_top_n_and_sort_rules(studio):
    frame = studio["frame"]
    measures = [{"id": "total", "op": "sum", "field": "amount"}]
    dims = [
        {"id": "top", "field": "product", "top": 5},
        {"id": "low", "field": "product", "top": 3, "sort": "value_asc"},
        {"id": "names", "field": "product", "top": 4, "sort": "label_desc"},
    ]
    tiles = [
        {"id": k, "kind": "bar", "measure": "total", "dimension": k, "title": k}
        for k in ("top", "low", "names")
    ]
    result = run(make_dashboard(studio, tiles, measures, dims))
    per = frame.groupby(frame["product"].astype(str))["amount"].sum()
    assert [label for label, _ in done(result, "top")["rows"]] == list(per.nlargest(5).index)
    assert [label for label, _ in done(result, "low")["rows"]] == list(per.nsmallest(3).index)
    assert [label for label, _ in done(result, "names")["rows"]] == sorted(per.index, reverse=True)[
        :4
    ]
    assert "Breakdown adds up to the total" not in str(
        done(result, "top")["checks"]
    )  # cut by top-N: skipped


def test_the_table_tile_shows_500_rows_with_a_note_and_the_dimensions_sort_order(studio):
    frame = studio["frame"]
    measures = [{"id": "total", "op": "sum", "field": "amount"}, {"id": "rows", "op": "count"}]
    tiles = [
        {
            "id": "grid",
            "kind": "table",
            "measures": ["total", "rows"],
            "dimension": "p",
            "title": "t",
        }
    ]
    table = done(
        run(make_dashboard(studio, tiles, measures, [{"id": "p", "field": "product"}])), "grid"
    )
    groups = frame["product"].nunique()
    per = frame.groupby(frame["product"].astype(str))["amount"].sum().sort_values(ascending=False)
    assert len(table["rows"]) == min(groups, 500)
    assert table["rows"][0][0] == per.index[0] and close(table["rows"][0][1], per.iloc[0])
    assert table["columns"][0]["title"] == "product" and len(table["columns"]) == 3
    if groups > 500:
        assert any(f"first 500 of {groups:,}" in note for note in table["notes"])
    else:
        assert "notes" not in table


def test_formats_are_applied_by_the_one_shared_formatter(studio):
    measures = [
        {
            "id": "money",
            "op": "sum",
            "field": "amount",
            "format": {"kind": "currency", "currency": "USD"},
        },
        {
            "id": "share",
            "op": "ratio",
            "numerator": "money",
            "denominator": "all",
            "format": {"kind": "percent"},
        },
        {"id": "all", "op": "sum", "field": "amount"},
        {
            "id": "kilos",
            "op": "sum",
            "field": "quantity",
            "format": {"kind": "units", "unit": "kg"},
        },
    ]
    result = run(
        make_dashboard(studio, [kpi("a", "money"), kpi("b", "share"), kpi("c", "kilos")], measures)
    )
    total = studio["frame"]["amount"].sum()
    assert done(result, "a")["display"] == format_value(
        total, Format(kind="currency", currency="USD")
    )
    assert done(result, "b")["display"] == "100.0%"
    assert done(result, "c")["display"].endswith(" kg")


def test_a_failing_tile_does_not_stop_the_others(dashboard, monkeypatch):
    from backend.execution.sandbox import ExecutionError
    from backend.studio import runner

    real = runner._ask

    def ask(sql, source):
        if "COALESCE(COUNT(*), 0)" in sql:  # the count tile only
            raise ExecutionError("the engine stopped")
        return real(sql, source)

    monkeypatch.setattr(runner, "_ask", ask)
    result = run(dashboard)
    assert (
        result["tiles"]["count"]["status"] == "failed"
        and "stopped" in result["tiles"]["count"]["error"]
    )
    assert (
        result["tiles"]["total"]["status"] == "done"
        and result["tiles"]["regions"]["status"] == "done"
    )


# --- n/a, never infinity ------------------------------------------------------------------------


@pytest.fixture
def gaps(tmp_path, monkeypatch):
    """Five months: January has no quantity, March has no rows, April sold nothing."""
    from fastapi.testclient import TestClient

    from backend.db import sqlite
    from backend.main import app

    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    frame = pd.DataFrame(
        {
            "order_date": pd.to_datetime(["2026-01-10", "2026-02-10", "2026-04-10", "2026-05-10"]),
            "amount": [10.0, 20.0, 0.0, 5.0],
            "quantity": [0, 4, 1, 1],
        }
    )
    path = tmp_path / "gaps.parquet"
    frame.to_parquet(path, index=False)
    client = TestClient(app, base_url="http://localhost")
    uploaded = client.post("/datasets/upload", files={"file": (path.name, path.read_bytes())})
    return {"client": client, "dataset_id": uploaded.json()["dataset_id"], "frame": frame}


def test_ratio_and_growth_show_na_with_a_reason_never_infinity(gaps):
    measures = [
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "units", "op": "sum", "field": "quantity"},
        {"id": "per_unit", "op": "ratio", "numerator": "total", "denominator": "units"},
        {"id": "change", "op": "growth", "of": "total"},
    ]
    tiles = [
        {"id": "ratio", "kind": "line", "measure": "per_unit", "dimension": "m", "title": "r"},
        {"id": "growth", "kind": "line", "measure": "change", "dimension": "m", "title": "g"},
    ]
    dimension = [{"id": "m", "field": "order_date", "grain": "month"}]
    result = run(make_dashboard(gaps, tiles, measures, dimension, main_date="order_date"))
    ratio, growth = done(result, "ratio"), done(result, "growth")
    assert dict(ratio["rows"])["2026-01"] is None and "denominator" in ratio["reasons"][0]
    assert ratio["display"][0] == "n/a"
    assert dict(ratio["rows"])["2026-02"] == 5.0  # 20 / 4
    values = dict(growth["rows"])
    assert values["2026-01"] is None and "no data for the previous month" in growth["reasons"][0]
    assert close(values["2026-02"], 1.0)  # 10 -> 20
    assert (
        values["2026-04"] is None and "no data for the previous month" in growth["reasons"][2]
    )  # March is missing
    assert values["2026-05"] is None and "was zero" in growth["reasons"][3]  # April sold 0
    text = json.dumps(result)
    assert "Infinity" not in text and "NaN" not in text


# --- refusals ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "case, words",
    [
        ("ratio_of_ratio", "not a plain measure"),
        ("growth_no_main_date", "needs a main date"),
        ("growth_on_a_category", "must group the main date"),
        ("line_without_grain", "not grouped by year, quarter or month"),
        ("growth_top_n", "cannot keep only the top 3"),
        ("average_of_text", "averages 'region', which is not a number column"),
        ("bad_zone", "not a time zone name"),
        ("currency_without_code", "gives no three-letter code"),
        ("grain_on_text", "is not a date column"),
    ],
)
def test_unsupported_combinations_are_refused_with_a_reason(studio, case, words):
    total = {"id": "total", "op": "sum", "field": "amount"}
    change = {"id": "change", "op": "growth", "of": "total"}
    month = {"id": "m", "field": "order_date", "grain": "month"}
    plain = {"id": "r", "field": "region"}
    line = lambda dim, measure: {
        "id": "t",
        "kind": "line",
        "measure": measure,
        "dimension": dim,
        "title": "t",
    }  # noqa: E731
    cases = {
        "ratio_of_ratio": (
            [line("m", "again")],
            [
                total,
                {"id": "per", "op": "ratio", "numerator": "total", "denominator": "total"},
                {"id": "again", "op": "ratio", "numerator": "per", "denominator": "total"},
            ],
            [month],
            {},
        ),
        "growth_no_main_date": ([line("m", "change")], [total, change], [month], {}),
        "growth_on_a_category": (
            [{"id": "t", "kind": "bar", "measure": "change", "dimension": "r", "title": "t"}],
            [total, change],
            [plain],
            {"main_date": "order_date"},
        ),
        "line_without_grain": ([line("r", "total")], [total], [plain], {}),
        "growth_top_n": (
            [line("m", "change")],
            [total, change],
            [{**month, "top": 3}],
            {"main_date": "order_date"},
        ),
        "average_of_text": ([], [{"id": "x", "op": "average", "field": "region"}], [], {}),
        "bad_zone": ([], [total], [], {"timezone": "Mars/Base"}),
        "currency_without_code": ([], [{**total, "format": {"kind": "currency"}}], [], {}),
        "grain_on_text": ([], [total], [{"id": "g", "field": "region", "grain": "month"}], {}),
    }
    tiles, measures, dimensions, extra = cases[case]
    refused = try_save(studio, tiles, measures, dimensions, **extra)
    assert refused.status_code == 422, refused.text
    assert words in refused.json()["detail"], refused.json()
