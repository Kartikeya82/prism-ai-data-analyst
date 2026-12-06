import json
from pathlib import Path

import pandas as pd
import pytest

from backend.analytics.eda.describe import describe_dataset
from backend.analytics.eda.report import run_full_eda
from backend.analytics.validation.verifier import verify_describe, verify_quality
from backend.data.schema import typed, typed_table

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"


@pytest.fixture(scope="module")
def sales():
    return typed_table(CSV)


@pytest.fixture(scope="module")
def report(sales):
    return run_full_eda(sales)


def verdicts(value):
    """Every verdict in a report, wherever it sits."""
    if isinstance(value, dict):
        if "checked_values" in value:
            yield value
        for item in value.values():
            yield from verdicts(item)
    elif isinstance(value, list):
        for item in value:
            yield from verdicts(item)


def test_every_section_is_present_and_every_check_passes(report):
    assert list(report) == [
        "schema",
        "describe",
        "outliers",
        "correlation",
        "distributions",
        "categorical",
        "quality",
        "charts",
    ]
    assert report["schema"]["row_count"] == 50000
    assert [d["column"] for d in report["distributions"]] == [
        "units_sold",
        "unit_price",
        "revenue",
        "discount_pct",
    ]
    assert [c["column"] for c in report["categorical"]] == [
        "product_category",
        "product_name",
        "region",
        "sales_rep",
        "customer_segment",
        "returned",
    ]
    found = list(verdicts(report))
    assert len(found) > 20
    assert all(v["status"] == "pass" and v["discrepancies"] == [] for v in found)
    assert [c["kind"] for c in report["charts"]][:3] == ["heatmap", "histogram", "box"]


def test_known_data_quality(report, sales):
    quality = report["quality"]
    assert quality["duplicate_rows"] == int(sales.duplicated().sum()) > 0
    assert quality["high_null"] == quality["high_cardinality"] == quality["constant"] == []
    nulls = {c["name"]: c["null_count"] for c in report["schema"]["columns"]}
    assert nulls["discount_pct"] / 50000 == pytest.approx(0.08, abs=0.01)


def test_running_it_twice_gives_identical_numbers(sales, report):
    again = run_full_eda(sales)
    assert json.dumps(again, sort_keys=True) == json.dumps(report, sort_keys=True)


def test_small_and_awkward_data():
    frame = typed(pd.DataFrame({"n": [1.0, 2, 3, 4, 5], "c": ["a", "a", "a", "a", "a"]}))
    report = run_full_eda(frame)
    assert report["correlation"] is None and report["quality"]["constant"] == ["c"]
    assert all(v["status"] != "fail" for v in verdicts(report))
    nothing = run_full_eda(typed(pd.DataFrame({"c": ["a", "b"]})))
    assert nothing["distributions"] == [] and nothing["outliers"]["columns"] == {}


def test_describe_now_checks_counts_and_every_column(sales):
    output = describe_dataset(sales)
    verdict = verify_describe(sales, output)
    names = verdict["checked_values"]
    assert {"row_count", "column_count", "region.unique_count", "region.null_count"} <= set(names)
    output["columns"]["region"]["unique_count"] += 1
    assert verify_describe(sales, output)["status"] == "fail"


def test_the_quality_check_catches_a_wrong_count(sales, report):
    found = {k: v for k, v in report["quality"].items() if k != "validation"}
    found["duplicate_rows"] += 1
    assert verify_quality(sales, found)["status"] == "fail"
