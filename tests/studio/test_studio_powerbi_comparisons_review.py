"""Review of the Power BI export of comparisons by date group and the histogram (23 Dec 2026,
docs/studio-review-powerbi-comparisons.md). The numbers are compared in Power BI Desktop by
`python -m tests.studio.powerbi.compare` (dashboards 15 to 18); these tests check what can be checked without it.
"""

import io
import re
import zipfile
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from backend.data import registry
from backend.studio import calculations, links, runner
from backend.studio import state as states
from backend.studio.powerbi import dax_map, package
from backend.studio.spec import parse
from tests.studio.helpers import BASE, kpi, make_dashboard, run
from tests.studio.powerbi import compare, dashboards
from tests.studio.test_studio_powerbi_comparisons import _chooser

CARDS = [
    {"id": "total", "op": "sum", "field": "amount"},
    {"id": "yoy", "op": "yoy", "of": "total"},
    {"id": "mom", "op": "mom", "of": "total"},
    {"id": "before", "op": "previous_period", "of": "total"},
]


# --- the card's earlier period that starts before the Date table (the reported bug) -----------------------


def _edate(day: date, months: int) -> date:
    """DAX EDATE: the same day `months` later, the last day of the month when that month is shorter."""
    return calculations.shift_month(day, months)


def _dax_expected(op: str, start: date, end: date) -> int:
    """The card's _expected as the DAX now works it out (calendar arithmetic, not the Date table's months)."""
    days = (end - start).days + 1
    first, last = {
        "yoy": (_edate(start, -12), _edate(end, -12)),
        "mom": (_edate(start, -1), _edate(end, -1)),
        "previous_period": (start - timedelta(days=days), start - timedelta(days=1)),
    }[op]
    return (last.year - first.year) * 12 + last.month - first.month + 1


RANGES = [
    (date(2024, 2, 15), date(2024, 12, 31)),  # the reported case, moved to a leap year
    (date(2025, 2, 15), date(2025, 12, 31)),
    (date(2024, 1, 10), date(2024, 2, 20)),
    (date(2024, 2, 29), date(2024, 3, 31)),
    (date(2025, 2, 1), date(2025, 2, 28)),
    (date(2024, 11, 15), date(2025, 2, 20)),
    (date(2025, 3, 31), date(2025, 3, 31)),
    (date(2024, 1, 1), date(2025, 6, 30)),
]


@pytest.mark.parametrize("op", ["yoy", "mom", "previous_period"])
@pytest.mark.parametrize("start, end", RANGES)
def test_the_cards_expected_months_are_studios_by_calendar_arithmetic(op, start, end):
    """Studio counts the months its earlier range touches (previous_range, months_between); so must Power BI,
    whether or not the Date table holds those months."""
    studio = calculations.months_between(*calculations.previous_range(op, start, end))
    assert _dax_expected(op, start, end) == studio


def test_the_cards_dax_counts_the_months_by_arithmetic_not_from_the_date_table(studio):
    dashboard = make_dashboard(
        studio, [kpi(f"k_{m}", m) for m in ("yoy", "mom", "before")], CARDS, main_date="order_date"
    )
    spec = parse(dashboard["spec"])
    dax = {m.id: dax_map.dax(spec, m) for m in spec.measures}
    expected = "VAR _expected = (YEAR(_to) - YEAR(_from)) * 12 + MONTH(_to) - MONTH(_from) + 1 "
    shifts = {
        "yoy": "VAR _from = EDATE(MIN('Date'[Date]), -12) VAR _to = EDATE(MAX('Date'[Date]), -12) ",
        "mom": "VAR _from = EDATE(MIN('Date'[Date]), -1) VAR _to = EDATE(MAX('Date'[Date]), -1) ",
        "before": "VAR _from = MIN('Date'[Date]) - _days VAR _to = MIN('Date'[Date]) - 1 ",
    }
    for name, shift in shifts.items():
        card = dax[name].split(", VAR _days = ", 1)[1]  # the card's branch, after the group's
        assert shift in card and expected in card
        assert "COUNTROWS(VALUES('Date'[Month]))" not in card
        # the group's branch still counts the months of the whole earlier group from the Date table
        assert "VAR _expected = CALCULATE(COUNTROWS(VALUES('Date'[Month]))" in dax[name]


@pytest.mark.parametrize("base, coalesced", [("total", True), ("rows", True), ("mean", False)])
def test_a_period_with_no_value_is_zero_for_a_sum_or_count_as_in_studio(studio, base, coalesced):
    """Studio's sum or count over rows with no value is 0 (COALESCE), so a month whose amounts are all missing,
    or a card's range with no rows, is a fall of 100% there; Power BI's SUM is blank, which gave blank (seen in
    Desktop, dashboard 17). An average over no values is n/a in both."""
    measures = [
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "rows", "op": "count"},
        {"id": "mean", "op": "average", "field": "amount"},
        {"id": "y", "op": "yoy", "of": base},
        {"id": "m", "op": "mom", "of": base},
    ]
    dashboard = make_dashboard(studio, [kpi("k_y", "y"), kpi("k_m", "m")], measures)
    spec = parse(dashboard["spec"])
    names = {"total": "[total]", "rows": "[rows]", "mean": "[mean]"}
    for measure in ("y", "m"):
        text = dax_map.dax(spec, next(m for m in spec.measures if m.id == measure))
        now = f"COALESCE({names[base]}, 0)" if coalesced else names[base]
        assert text.count(f"VAR _now = {now} ") == 2  # the group's branch and the card's
        assert f"VAR _before = CALCULATE({names[base]}, " in text  # an earlier blank stays n/a


# --- the harness's dashboards: Studio runs every state, and the export passes the schemas ------------------


def _upload(client, path) -> str:
    uploaded = client.post("/datasets/upload", files={"file": (path.name, path.read_bytes())})
    assert uploaded.status_code == 201, uploaded.text
    return uploaded.json()["dataset_id"]


def _harness_dashboard(client, number: int, files: dict):
    """Dashboard `number` of the harness, saved as compare.check saves it."""
    build = dashboards.BUILDERS[number - 1]
    upload = files[dashboards.KINDS[number - 1]]
    others = {}
    if isinstance(upload, dict):
        upload, others = upload["sales"], {k: v for k, v in upload.items() if k != "sales"}
    dataset_id = _upload(client, upload)
    for key, path in others.items():
        accepted = client.post(
            f"{BASE}/relationships",
            json={
                "main": {"dataset_id": dataset_id, "column": key},
                "lookup": {"dataset_id": _upload(client, path), "column": key},
            },
        )
        assert accepted.status_code == 201, accepted.text
    made = client.post(f"{BASE}/dashboards", json={"dataset_id": dataset_id}).json()
    frame = pd.read_parquet(upload)
    _, _, body, plan = dashboards.spec_for(build, made["spec"]["dataset"], frame, made["spec"])
    saved = client.put(f"{BASE}/dashboards/{made['id']}", json=body)
    assert saved.status_code == 200, saved.text
    return made["id"], dataset_id, parse(body), plan


@pytest.fixture
def harness(files, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from backend.db import sqlite
    from backend.main import app

    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    leap = compare.leap_file(files["clean"])
    return TestClient(app, base_url="http://localhost"), {
        **files,
        dashboards.LEAP: leap,
        **compare.linked_files(tmp_path / "linked"),
    }


@pytest.mark.parametrize("number", [15, 16, 17, 18])
def test_the_comparison_dashboards_run_in_studio_and_export_valid_packages(harness, number):
    client, files = harness
    dashboard_id, dataset_id, spec, plan = _harness_dashboard(client, number, files)
    record = registry.get(dataset_id)
    source = links.source(spec, dataset_id)
    for name, raw in plan.items():
        state = states.parse(spec, raw)
        done = runner.execute(spec, state, source, registry.version_id(record), "duckdb")
        for tile_id, tile in done["tiles"].items():
            assert tile["status"] == "done", (name, tile_id, tile.get("error"))
    exported = client.post(f"{BASE}/dashboards/{dashboard_id}/export/powerbi", json={})
    assert exported.status_code == 200, exported.text
    with zipfile.ZipFile(io.BytesIO(exported.content)) as z:
        text = {n: z.read(n).decode("utf-8") for n in z.namelist() if not n.endswith(".parquet")}
    assert package.validate(text) == []


def test_the_leap_dashboard_has_rows_on_29_february_and_studio_says_na_where_the_bug_was(harness):
    """Dashboard 17's reported state: the year-on-year card is n/a in Studio (the earlier period, 15 Feb 2023 on,
    is before the data); month on month and the previous period of 15 Feb to 20 Mar 2024 have numbers.
    """
    client, files = harness
    frame = pd.read_parquet(files[dashboards.LEAP])
    assert (frame["order_date"].dt.strftime("%m-%d") == "02-29").any()
    assert frame["order_date"].min() == pd.Timestamp("2024-01-01")
    _, dataset_id, spec, plan = _harness_dashboard(client, 17, files)
    record = registry.get(dataset_id)
    source = links.source(spec, dataset_id)

    def cards(state_name):
        state = states.parse(spec, plan[state_name])
        done = runner.execute(spec, state, source, registry.version_id(record), "duckdb")
        return {k: done["tiles"][k] for k in ("k_yoy", "k_mom", "k_before")}

    reported = cards("15 Feb 2024 to 31 Dec 2024 (the reported card)")
    assert reported["k_yoy"]["display"] == "n/a"
    assert (
        reported["k_before"]["display"] == "n/a"
    )  # 15 Feb 2024 is 321 days in: the period starts in 2023
    short = cards("15 Feb 2024 to 20 Mar 2024")
    assert short["k_yoy"]["display"] == "n/a"
    assert short["k_mom"]["value"] is not None and short["k_before"]["value"] is not None
    january = cards("10 Jan 2024 to 20 Feb 2024")
    assert january["k_mom"]["display"] == "n/a" and january["k_before"]["display"] == "n/a"
    after = cards(
        "1 Jul 2025 to 30 Sep 2025 (after the last row)"
    )  # no rows: a sum of 0, a fall of 100%
    assert after["k_yoy"]["value"] == -1.0
    state = states.parse(spec, plan["North, whose May 2024 has no amounts"])
    done = runner.execute(spec, state, source, registry.version_id(record), "duckdb")
    may = next(r for r in done["tiles"]["by_month"]["rows"] if r[0] == "2024-05")
    assert may[1] == 0 and may[2] == -1.0  # total 0 (rows, no amounts), month on month -100%


# --- refusals that still hold --------------------------------------------------------------------------------


def _blocked(spec, record) -> list[str]:
    with pytest.raises(package.ExportRefused) as refused:
        package.build(spec, record, "x")
    return refused.value.reasons


@pytest.mark.parametrize("grain", ["year", "quarter", "month"])
def test_growth_by_any_date_group_is_still_refused(studio, grain):
    measures = [*CARDS, {"id": "chg", "op": "growth", "of": "total"}]
    dims = [{"id": "d", "field": "order_date", "grain": grain}]
    tile = {"id": "g", "kind": "bar", "measure": "chg", "dimension": "d", "title": "g"}
    dashboard = make_dashboard(studio, [tile], measures, dims, main_date="order_date")
    said = _blocked(parse(dashboard["spec"]), registry.get(studio["dataset_id"]))
    assert any("change against the previous period by group" in r for r in said)


def test_a_comparison_by_a_date_other_than_the_main_date_is_still_refused(studio):
    """Studio itself refuses it (the dimension must group the main date), so it never reaches the export."""
    from tests.studio.helpers import try_save

    dims = [{"id": "d", "field": "shipment_date", "grain": "month"}]
    tile = {"id": "y", "kind": "bar", "measure": "yoy", "dimension": "d", "title": "y"}
    said = try_save(studio, [tile], CARDS, dims, main_date="order_date")
    assert said.status_code == 422 and "must group the main date" in said.text


def test_a_heatmap_is_still_refused(studio):
    measures = [{"id": "rows", "op": "count"}]
    dims = [{"id": "r", "field": "region"}, {"id": "s", "field": "status"}]
    tile = {"id": "h", "kind": "heatmap", "measure": "rows", "dimension": "r", "series": "s"}
    dashboard = make_dashboard(studio, [tile], measures, dims, main_date="order_date")
    said = _blocked(parse(dashboard["spec"]), registry.get(studio["dataset_id"]))
    assert any("heatmap" in r for r in said)


# --- histograms on awkward columns ---------------------------------------------------------------------------


def _with_amounts(studio, tmp_path, amounts) -> dict:
    """The dataset with its amount column replaced, uploaded, and a histogram of it."""
    frame = studio["frame"].copy()
    frame["amount"] = (
        amounts[: len(frame)] if len(amounts) >= len(frame) else np.resize(amounts, len(frame))
    )
    path = tmp_path / "odd_amounts.parquet"
    frame.to_parquet(path, index=False)
    client = studio["client"]
    uploaded = client.post("/datasets/upload", files={"file": (path.name, path.read_bytes())})
    assert uploaded.status_code == 201, uploaded.text
    other = {**studio, "dataset_id": uploaded.json()["dataset_id"], "frame": frame}
    tile = {"id": "h", "kind": "histogram", "field": "amount", "title": "Amounts"}
    dashboard = make_dashboard(
        other, [tile], [{"id": "rows", "op": "count"}], main_date="order_date"
    )
    return {**dashboard, "record": registry.get(other["dataset_id"])}


def _rng_amounts(kind: str) -> np.ndarray:
    rng = np.random.default_rng(7)
    n = 20_000
    return {
        "single value": np.full(n, 42.5),
        "single whole value": np.full(n, 7.0),
        "negative only": -np.round(rng.lognormal(3, 0.5, n), 2),
        "very skewed": np.round(rng.pareto(0.6, n) * 10, 2),
        "whole numbers as floats": rng.integers(-5, 13, n).astype(float),
        "tiny fractions": np.round(rng.normal(0, 0.003, n), 6),
        "with nulls": np.where(rng.random(n) < 0.3, np.nan, np.round(rng.normal(100, 30, n), 2)),
    }[kind]


@pytest.mark.parametrize(
    "kind",
    [
        "single value",
        "single whole value",
        "negative only",
        "very skewed",
        "whole numbers as floats",
        "tiny fractions",
        "with nulls",
    ],
)
def test_the_exported_bins_put_every_value_where_studio_does(studio, tmp_path, kind):
    if studio["kind"] == "hard":
        pytest.skip("one dataset is enough: the amount column is replaced")
    dashboard = _with_amounts(studio, tmp_path, _rng_amounts(kind))
    spec = parse(dashboard["spec"])
    frame = dashboard["frame"]
    bins = package.histogram_bins(spec, frame)["amount"]
    shown = run(dashboard)["tiles"]["h"]
    assert shown["status"] == "done", shown.get("error")
    assert [(b["low"], b["high"], b["label"]) for b in shown["bins"]] == bins
    label = dax_map.bin_columns("amount", bins)[0][1]
    chosen = _chooser(label)
    values = pd.to_numeric(frame["amount"], errors="coerce").dropna()
    counted = pd.Series([next(r for t, r in chosen if v >= t) for v in values]).value_counts()
    assert {b["label"]: b["count"] for b in shown["bins"] if b["count"]} == counted.to_dict()
    data = package.build(spec, dashboard["record"], "Hist")  # the schemas are checked in here
    assert data


def test_a_bin_literal_reads_back_as_the_edge_itself():
    """Edges such as 0.1 * 3 are written as the shortest decimal that is the same double, never 1e-05."""
    for edge in (0.30000000000000004, 1e-05, -0.0025, 125000000.0, -400.0):
        text = dax_map._number(edge)
        assert "e" not in text.lower() and float(text) == edge
    assert re.fullmatch(r"-?[0-9.]+", dax_map._number(2.5e-07))


def test_bins_whose_names_are_the_same_block_the_export(studio, tmp_path):
    """Bins narrower than the label's 10 significant digits share one name ('1,234,567,890 to 1,234,567,890');
    Power BI groups the bars by the label, so it drew 3 bars where Studio draws 11 (seen in Desktop 2.161.851.0
    with the refusal bypassed). The export is refused with the reason."""
    if studio["kind"] == "hard":
        pytest.skip("one dataset is enough: the amount column is replaced")
    rng = np.random.default_rng(3)
    dashboard = _with_amounts(studio, tmp_path, np.round(1234567890 + rng.random(20_000), 3))
    said = _blocked(parse(dashboard["spec"]), dashboard["record"])
    assert any("too narrow for their names to tell them apart" in r for r in said)
