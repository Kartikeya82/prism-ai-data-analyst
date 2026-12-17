"""Studio Week 10: calculations (year-on-year, month-on-month, previous period, year to date, % of total,
running total, rank). Every expected number is worked out from the raw file with pandas, on both
benchmark datasets; none comes from Studio. The Spark and Power BI equivalents are in the files beside
this one."""

import math

import pandas as pd
import pytest

from tests.studio.helpers import kpi, make_dashboard, run, try_save

MEASURES = [
    {"id": "total", "op": "sum", "field": "amount"},
    {"id": "rows", "op": "count"},
    {"id": "yoy", "op": "yoy", "of": "total"},
    {"id": "mom", "op": "mom", "of": "total"},
    {"id": "before", "op": "previous_period", "of": "total"},
    {"id": "ytd", "op": "ytd", "of": "total"},
    {"id": "share", "op": "percent_of_total", "of": "total", "total": "all_rows"},
    {"id": "share_all", "op": "percent_of_total", "of": "total", "total": "ignore_dimension"},
    {"id": "cum", "op": "running_total", "of": "total"},
    {"id": "rnk", "op": "rank", "of": "total", "ties": "skip"},
    {"id": "rnk_dense", "op": "rank", "of": "total", "ties": "dense"},
]
DIMENSIONS = [
    {"id": "by_month", "field": "order_date", "grain": "month"},
    {"id": "by_region", "field": "region"},
    {"id": "by_currency", "field": "currency"},
]
FILTERS = [
    {"id": "when", "field": "order_date", "kind": "date"},
    {"id": "region", "field": "region", "kind": "category"},
]


def tile(tile_id: str, measure: str, dimension: str | None = None, kind: str | None = None) -> dict:
    kind = kind or ("kpi" if dimension is None else "bar")
    body = {"id": tile_id, "kind": kind, "measure": measure, "title": tile_id}
    return body | ({"dimension": dimension} if dimension else {})


def board(studio, tiles, measures=MEASURES, dimensions=DIMENSIONS):
    filters = [f for f in FILTERS if f["field"] in studio["frame"].columns]
    return make_dashboard(
        studio, tiles, measures, dimensions, main_date="order_date", filters=filters
    )


def synthetic(tmp_path, monkeypatch, frame: pd.DataFrame) -> dict:
    """A small made-up dataset uploaded to a temporary store, for the cases the benchmarks lack."""
    from fastapi.testclient import TestClient

    from backend.db import sqlite
    from backend.main import app

    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    path = tmp_path / "made_up.parquet"
    frame.to_parquet(path, index=False)
    client = TestClient(app, base_url="http://localhost")
    uploaded = client.post("/datasets/upload", files={"file": (path.name, path.read_bytes())})
    assert uploaded.status_code == 201, uploaded.text
    return {"client": client, "dataset_id": uploaded.json()["dataset_id"], "frame": frame}


def got(result: dict, tile_id: str) -> dict:
    found = result["tiles"][tile_id]
    assert found["status"] == "done", found
    return found


def rows_of(result: dict, tile_id: str) -> dict:
    return {label: value for label, value in got(result, tile_id)["rows"]}


def reasons_of(result: dict, tile_id: str) -> dict:
    found = got(result, tile_id)
    return {row[0]: why for row, why in zip(found["rows"], found["reasons"])}


def close(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6)


def month_sums(frame: pd.DataFrame) -> pd.Series:
    """Sum of amount per month of order_date, in label order (rows with no date are left out)."""
    return frame.groupby(frame["order_date"].dt.strftime("%Y-%m"))["amount"].sum().sort_index()


def region_sums(frame: pd.DataFrame, rows=None) -> pd.Series:
    rows = frame if rows is None else rows
    return rows.groupby(rows["region"].fillna("Unknown"))["amount"].sum()


def days(frame: pd.DataFrame, start: str, end: str) -> pd.Series:
    day = frame["order_date"].dt.normalize()
    return (day >= pd.Timestamp(start)) & (day <= pd.Timestamp(end))


def range_state(start: str, end: str) -> dict:
    return {"filters": {"when": {"start": start, "end": end}}}


# --- running total ------------------------------------------------------------------------------------


def test_a_running_total_by_month_ends_at_the_total_of_the_dated_rows(studio):
    frame = studio["frame"]
    result = run(board(studio, [tile("c", "cum", "by_month", "line")]))
    values = rows_of(result, "c")
    want = month_sums(frame).cumsum()
    assert {k: v for k, v in values.items() if k != "Unknown"}.keys() == set(want.index)
    for label, expected in want.items():
        assert close(values[label], expected), label
    assert close(values[want.index[-1]], frame.loc[frame["order_date"].notna(), "amount"].sum())
    names = [c["name"] for c in got(result, "c")["checks"]]
    if "Unknown" in values:  # rows with no date have no place in the order, nor in its total
        assert values["Unknown"] is None
        assert "no date" in reasons_of(result, "c")["Unknown"]
        assert "Running total ends at the total" not in names
    else:
        assert "Running total ends at the total" in names


def test_a_running_total_by_a_ranked_category_ends_at_the_total_of_all_rows(studio):
    frame = studio["frame"]
    result = run(board(studio, [tile("c", "cum", "by_region")]))
    sums = region_sums(frame)
    order = sums.reset_index().sort_values(["amount", "region"], ascending=[False, True])
    want = order["amount"].cumsum()
    shown = got(result, "c")["rows"]
    assert [r[0] for r in shown] == list(order["region"])
    for (_, value), expected in zip(shown, want):
        assert close(value, expected)
    assert close(shown[-1][1], frame["amount"].sum())


def test_year_to_date_restarts_each_year(studio):
    frame = studio["frame"]
    for grain in ("month", "quarter"):
        result = run(board(studio, [tile("y", "ytd", "by_month", "line")]), {"grain": grain})
        names = frame["order_date"].dt.strftime("%Y-%m")
        if grain == "quarter":
            names = (
                frame["order_date"].dt.year.astype("Int64").astype(str)
                + "-Q"
                + frame["order_date"].dt.quarter.astype("Int64").astype(str)
            )
        sums = frame.groupby(names)["amount"].sum().sort_index()
        want = sums.groupby(sums.index.str[:4]).cumsum()
        values = rows_of(result, "y")
        for label, expected in want.items():
            assert close(values[label], expected), (grain, label)


# --- % of total ---------------------------------------------------------------------------------------


def test_shares_sum_to_100_percent_and_match_the_groups(studio):
    frame = studio["frame"]
    result = run(board(studio, [tile("s", "share", "by_region")]))
    values = rows_of(result, "s")
    sums = region_sums(frame)
    for label, total in sums.items():
        assert close(values[label], total / frame["amount"].sum()), label
    assert close(sum(values.values()), 1.0)
    assert any(c["name"] == "Shares add up to 100%" for c in got(result, "s")["checks"])


def test_shares_under_a_filter_are_of_the_rows_that_pass_it(studio):
    frame = studio["frame"]
    state = {
        "filters": {
            "region": ["North", "South"],
            **range_state("2025-03-01", "2025-09-30")["filters"],
        }
    }
    result = run(board(studio, [tile("s", "share", "by_region")]), state)
    rows = frame[frame["region"].isin(["North", "South"]) & days(frame, "2025-03-01", "2025-09-30")]
    values = rows_of(result, "s")
    for label, total in region_sums(frame, rows).items():
        assert close(values[label], total / rows["amount"].sum()), label
    assert close(sum(values.values()), 1.0)


def test_a_share_that_ignores_its_own_dimension_keeps_the_other_filters_only(studio):
    frame = studio["frame"]
    state = {"filters": {"region": ["North"], **range_state("2025-03-01", "2025-09-30")["filters"]}}
    result = run(board(studio, [tile("s", "share_all", "by_region")]), state)
    everyone = frame[days(frame, "2025-03-01", "2025-09-30")]  # the region filter is not applied
    north = everyone[everyone["region"] == "North"]["amount"].sum()
    values = rows_of(result, "s")
    assert list(values) == ["North"]
    assert close(values["North"], north / everyone["amount"].sum())
    assert values["North"] < 1.0  # other regions are in the total, not on the chart


def test_a_share_of_a_zero_total_is_na_with_the_reason(tmp_path, monkeypatch):
    studio = zero_total(tmp_path, monkeypatch)
    result = run(
        board(
            studio,
            [tile("s", "share", "by_group")],
            [
                {"id": "total", "op": "sum", "field": "amount"},
                {"id": "share", "op": "percent_of_total", "of": "total", "total": "all_rows"},
            ],
            [{"id": "by_group", "field": "grp"}],
        )
    )
    shown = got(result, "s")
    assert shown["display"] == ["n/a", "n/a"] and "total is zero" in shown["reasons"][0]


def zero_total(tmp_path, monkeypatch) -> dict:
    return synthetic(
        tmp_path,
        monkeypatch,
        pd.DataFrame(
            {
                "order_date": pd.to_datetime(["2026-01-05", "2026-01-06"]),
                "amount": [5.0, -5.0],
                "grp": ["a", "b"],
            }
        ),
    )


# --- rank ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("ties, method", [("skip", "min"), ("dense", "dense")])
def test_ranks_match_pandas_on_months_and_regions(studio, ties, method):
    frame = studio["frame"]
    measure = "rnk" if ties == "skip" else "rnk_dense"
    result = run(
        board(studio, [tile("m", measure, "by_month", "line"), tile("r", measure, "by_region")])
    )
    months = month_sums(frame)
    want = months.rank(ascending=False, method=method).astype(int)
    values = rows_of(result, "m")
    for label, rank in want.items():
        assert values[label] == rank, label
    regions = region_sums(frame)
    want = regions.rank(ascending=False, method=method).astype(int)
    values = rows_of(result, "r")
    for label, rank in want.items():
        assert values[label] == rank, label


def test_ties_follow_the_stated_rule(tmp_path, monkeypatch):
    # a and b have 3 rows, c has 2, d has 1
    groups = ["a"] * 3 + ["b"] * 3 + ["c"] * 2 + ["d"]
    studio = synthetic(
        tmp_path,
        monkeypatch,
        pd.DataFrame(
            {
                "order_date": pd.to_datetime(["2026-01-05"] * 9),
                "amount": [1.0] * 9,
                "grp": groups,
            }
        ),
    )
    measures = [
        {"id": "n", "op": "count"},
        {"id": "skip", "op": "rank", "of": "n", "ties": "skip"},
        {"id": "dense", "op": "rank", "of": "n", "ties": "dense"},
    ]
    tiles = [tile("s", "skip", "g"), tile("d", "dense", "g")]
    result = run(board(studio, tiles, measures, [{"id": "g", "field": "grp"}]))
    assert rows_of(result, "s") == {"a": 1, "b": 1, "c": 3, "d": 4}
    assert rows_of(result, "d") == {"a": 1, "b": 1, "c": 2, "d": 3}
    assert "tie" in got(result, "s")["method"] and "skipping" in got(result, "s")["method"]
    assert "without skipping" in got(result, "d")["method"]


# --- year-on-year, month-on-month, previous period ----------------------------------------------------


def expected_change(sums: pd.Series, label: str, before: str | None):
    if before is None or before not in sums.index or sums[before] == 0:
        return None
    return (sums[label] - sums[before]) / abs(sums[before])


def test_year_on_year_by_month_compares_with_the_same_month_a_year_earlier(studio):
    frame = studio["frame"]
    sums = month_sums(frame)
    result = run(board(studio, [tile("y", "yoy", "by_month", "line")]))
    values, why = rows_of(result, "y"), reasons_of(result, "y")
    assert any(label.startswith("2026") for label in sums.index)
    for label in sums.index:
        year, month = label.split("-")
        before = f"{int(year) - 1}-{month}"
        assert close(values[label], expected_change(sums, label, before)), label
        if label.startswith("2025"):
            assert "same month last year" in why[label]


def test_year_on_year_by_year_needs_every_month_of_the_year_before(studio):
    frame = studio["frame"]
    by_year = frame.groupby(frame["order_date"].dt.year)["amount"].sum()
    result = run(board(studio, [tile("y", "yoy", "by_month", "line")]), {"grain": "year"})
    values, why = rows_of(result, "y"), reasons_of(result, "y")
    assert close(values["2026"], (by_year[2026] - by_year[2025]) / abs(by_year[2025]))
    assert values["2025"] is None and "previous year" in why["2025"]


def test_year_on_year_with_a_year_of_missing_months_is_na_and_says_why(tmp_path, monkeypatch):
    # 2025 has January to August only; 2026 has January and September
    dates = [f"2025-{m:02d}-10" for m in range(1, 9)] + ["2026-01-10", "2026-09-10"]
    studio = synthetic(
        tmp_path,
        monkeypatch,
        pd.DataFrame(
            {
                "order_date": pd.to_datetime(dates),
                "amount": [10.0] * 8 + [20.0, 5.0],
                "grp": ["a"] * 10,
            }
        ),
    )
    dash = board(studio, [tile("y", "yoy", "by_month", "line")], MEASURES[:3], DIMENSIONS[:1])
    year = run(dash, {"grain": "year"})
    assert got(year, "y")["display"] == ["n/a", "n/a"]
    assert "8 of its 12 months" in reasons_of(year, "y")["2026"]
    month = run(dash)
    values, why = rows_of(month, "y"), reasons_of(month, "y")
    assert close(values["2026-01"], 1.0)  # 10 -> 20
    assert values["2026-09"] is None and "same month last year" in why["2026-09"]
    quarter = run(dash, {"grain": "quarter"})
    assert close(rows_of(quarter, "y")["2026-Q1"], (20 - 30) / 30)  # 2025-Q1 has all three months
    assert rows_of(quarter, "y")["2026-Q3"] is None  # 2025-Q3 has July and August only
    assert "2 of its 3 months" in reasons_of(quarter, "y")["2026-Q3"]


def test_month_on_month_needs_months_and_says_so_otherwise(studio):
    frame = studio["frame"]
    sums = month_sums(frame)
    result = run(board(studio, [tile("m", "mom", "by_month", "line")]))
    values = rows_of(result, "m")
    labels = list(sums.index)
    for n, label in enumerate(labels):
        assert close(values[label], expected_change(sums, label, labels[n - 1] if n else None))
    year = run(board(studio, [tile("m", "mom", "by_month", "line")]), {"grain": "year"})
    assert set(rows_of(year, "m").values()) == {None}
    assert all("by month" in why for k, why in reasons_of(year, "m").items() if k != "Unknown")


def test_previous_period_gives_the_value_of_the_group_before(studio):
    frame = studio["frame"]
    sums = month_sums(frame)
    result = run(board(studio, [tile("p", "before", "by_month", "line")]))
    values, why = rows_of(result, "p"), reasons_of(result, "p")
    labels = list(sums.index)
    assert values[labels[0]] is None and "previous month" in why[labels[0]]
    for n in range(1, len(labels)):
        assert close(values[labels[n]], sums[labels[n - 1]])


# --- the same measures as one number ------------------------------------------------------------------


def one(frame, start, end) -> float:
    return frame.loc[days(frame, start, end), "amount"].sum()


def test_one_number_comparisons_use_the_selected_dates(studio):
    frame = studio["frame"]
    tiles = [kpi("yoy_k", "yoy"), kpi("mom_k", "mom"), kpi("prev_k", "before"), kpi("ytd_k", "ytd")]
    dash = board(studio, tiles)
    result = run(dash, range_state("2026-03-01", "2026-05-31"))
    now, before = one(frame, "2026-03-01", "2026-05-31"), one(frame, "2025-03-01", "2025-05-31")
    assert close(got(result, "yoy_k")["value"], (now - before) / abs(before))
    assert close(got(result, "ytd_k")["value"], one(frame, "2026-01-01", "2026-05-31"))
    march = run(dash, range_state("2026-03-01", "2026-03-31"))
    now, feb = one(frame, "2026-03-01", "2026-03-31"), one(frame, "2026-02-01", "2026-02-28")
    assert close(got(march, "mom_k")["value"], (now - feb) / abs(feb))
    assert close(got(march, "prev_k")["value"], one(frame, "2026-01-29", "2026-02-28"))
    assert got(march, "yoy_k")["display"].endswith("%")


def test_one_number_comparisons_say_what_is_missing(studio):
    dash = board(studio, [kpi("yoy_k", "yoy"), kpi("ytd_k", "ytd")])
    none = run(dash)
    assert got(none, "yoy_k")["display"] == "n/a" and "date range" in got(none, "yoy_k")["note"]
    early = run(dash, range_state("2025-01-01", "2025-03-31"))  # the data has nothing before 2025
    assert got(early, "yoy_k")["display"] == "n/a"
    assert "0 of its 3 months" in got(early, "yoy_k")["note"]
    assert got(early, "ytd_k")["value"] is not None


# --- refusals -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "case, words",
    [
        ("share_of_average", "adds up groups"),
        ("ytd_of_average", "adds up groups"),
        ("share_without_total", "does not say what the total is"),
        ("rank_without_ties", "does not say how ties"),
        ("share_on_a_number", "needs groups"),
        ("running_on_category_by_label", "ranked by value"),
        ("rank_with_top_by_label", "keeps only the first 3"),
        ("yoy_on_a_category", "must group the main date"),
        ("yoy_without_main_date", "needs a main date"),
        ("derived_of_derived", "not a plain measure"),
    ],
)
def test_calculations_that_would_mislead_are_refused_with_a_reason(studio, case, words):
    total = {"id": "total", "op": "sum", "field": "amount"}
    average = {"id": "mean", "op": "average", "field": "amount"}
    month = {"id": "m", "field": "order_date", "grain": "month"}
    region = {"id": "r", "field": "region"}
    share = {"id": "x", "op": "percent_of_total", "of": "total", "total": "all_rows"}
    cases = {
        "share_of_average": (
            [tile("t", "x", "r")],
            [total, average, share | {"of": "mean"}],
            [region],
            {},
        ),
        "ytd_of_average": (
            [tile("t", "x", "m", "line")],
            [total, average, {"id": "x", "op": "ytd", "of": "mean"}],
            [month],
            {},
        ),
        "share_without_total": (
            [tile("t", "x", "r")],
            [total, {"id": "x", "op": "percent_of_total", "of": "total"}],
            [region],
            {},
        ),
        "rank_without_ties": (
            [tile("t", "x", "r")],
            [total, {"id": "x", "op": "rank", "of": "total"}],
            [region],
            {},
        ),
        "share_on_a_number": ([kpi("t", "x")], [total, share], [], {}),
        "running_on_category_by_label": (
            [tile("t", "x", "r")],
            [total, {"id": "x", "op": "running_total", "of": "total"}],
            [region | {"sort": "label_asc"}],
            {},
        ),
        "rank_with_top_by_label": (
            [tile("t", "x", "r")],
            [total, {"id": "x", "op": "rank", "of": "total", "ties": "skip"}],
            [region | {"top": 3, "sort": "label_asc"}],
            {},
        ),
        "yoy_on_a_category": (
            [tile("t", "x", "r")],
            [total, {"id": "x", "op": "yoy", "of": "total"}],
            [region],
            {"main_date": "order_date"},
        ),
        "yoy_without_main_date": (
            [kpi("t", "x")],
            [total, {"id": "x", "op": "yoy", "of": "total"}],
            [],
            {"main_date": None},
        ),
        "derived_of_derived": (
            [tile("t", "x", "r")],
            [total, share | {"id": "s"}, {"id": "x", "op": "rank", "of": "s", "ties": "skip"}],
            [region],
            {},
        ),
    }
    tiles, measures, dimensions, more = cases[case]
    refused = try_save(studio, tiles, measures, dimensions, **({"main_date": "order_date"} | more))
    assert refused.status_code == 422, refused.text
    assert words in " ".join(refused.json()["reasons"]), refused.json()


# --- checks and levels --------------------------------------------------------------------------------


def test_every_calculation_is_independently_recounted_and_verified(studio):
    tiles = [
        tile("c", "cum", "by_month", "line"),
        tile("cr", "cum", "by_region"),
        tile("y", "ytd", "by_month", "line"),
        tile("s", "share", "by_region"),
        tile("sa", "share_all", "by_currency"),
        tile("r", "rnk", "by_currency"),
        tile("yo", "yoy", "by_month", "line"),
        tile("mo", "mom", "by_month", "line"),
        tile("pr", "before", "by_month", "line"),
    ]
    dash = board(studio, tiles)
    result = run(dash)
    for found in result["tiles"].values():
        assert found["status"] == "done" and found["level"] == "Verified", found
    kpis = board(studio, [kpi("a", "yoy"), kpi("b", "mom"), kpi("c", "before"), kpi("d", "ytd")])
    result = run(kpis, range_state("2026-02-01", "2026-04-30"))
    for found in result["tiles"].values():
        assert found["level"] == "Verified", found


def test_a_wrong_calculation_would_be_caught_by_the_recount(studio, monkeypatch):
    from backend.studio import calculations

    real = calculations.running
    monkeypatch.setattr(
        calculations, "running", lambda values: [None if v is None else v + 1 for v in real(values)]
    )
    result = run(board(studio, [tile("c", "cum", "by_region")]))
    assert result["tiles"]["c"]["level"] == "Check failed"
