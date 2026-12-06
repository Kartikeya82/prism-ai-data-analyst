from pathlib import Path

import pandas as pd
import pytest

from backend.analytics.eda.outliers import detect_outliers
from backend.analytics.validation.verifier import verify_outliers
from backend.data import registry
from backend.data.schema import detect_schema, typed, typed_table
from backend.db import sqlite
from backend.execution import sandbox
from orchestration.tools.registry import TOOLS
from tests.fixtures.known_values import known_outliers

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"


@pytest.mark.parametrize("method, threshold", [("iqr", 1.5), ("zscore", 3.0)])
def test_known_outlier(method, threshold):
    assert detect_outliers(known_outliers(), method) == {
        "x": {
            "method": method,
            "threshold": threshold,
            "outlier_count": 1,
            "outlier_indices_sample": [20],
        }
    }


def test_iqr_is_the_default():
    assert detect_outliers(known_outliers())["x"]["method"] == "iqr"


@pytest.mark.parametrize("method", ["iqr", "zscore"])
def test_equal_values_have_no_outliers(method):
    frame = pd.DataFrame({"x": [0.1] * 30})
    found = detect_outliers(frame, method)
    assert found["x"]["outlier_count"] == 0
    assert verify_outliers(frame, found, method)["status"] == "pass"


def test_the_sample_is_the_first_ten():
    frame = pd.DataFrame({"x": [1000] * 12 + list(range(1, 101))})
    found = detect_outliers(frame)["x"]
    assert found["outlier_count"] == 12
    assert found["outlier_indices_sample"] == list(range(10))


def test_only_numeric_columns():
    frame = typed(pd.DataFrame({"n": [1, 2, 3], "city": ["a", "b", "c"], "f": [True, False, True]}))
    assert list(detect_outliers(frame)) == ["n"]
    for name in ("city", "f", "missing"):
        with pytest.raises(ValueError, match="not a numeric column"):
            detect_outliers(frame, columns=[name])


@pytest.mark.parametrize("method", ["iqr", "zscore"])
@pytest.mark.parametrize("frame", [known_outliers(), typed_table(CSV)], ids=["known", "demo"])
def test_verifier_confirms(frame, method):
    found = detect_outliers(frame, method)

    verdict = verify_outliers(frame, found, method)

    assert verdict["status"] == "pass" and verdict["discrepancies"] == []
    assert len(verdict["checked_values"]) == 2 * len(found) > 0


@pytest.mark.parametrize("key, wrong", [("outlier_count", 2), ("outlier_indices_sample", [19])])
def test_verifier_catches_a_wrong_value(key, wrong):
    frame = known_outliers()
    found = detect_outliers(frame)
    found["x"][key] = wrong

    verdict = verify_outliers(frame, found, "iqr")

    assert verdict["status"] == "fail"
    assert [d["value"] for d in verdict["discrepancies"]] == [f"x.{key}"]


def test_verifier_notices_a_missing_column():
    frame = pd.DataFrame({"a": [1, 2, 3], "b": [4, 5, 6]})
    found = detect_outliers(frame)
    del found["b"]
    assert verify_outliers(frame, found, "iqr")["status"] == "fail"


def test_the_tool(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    registry.add("d1", CSV.name, CSV, detect_schema(CSV))
    tool = TOOLS["detect_outliers"].fn

    by_default = tool({"dataset_id": "d1"})
    chosen = tool({"dataset_id": "d1", "method": "zscore", "columns": ["revenue"]})

    assert by_default["validation"]["status"] == chosen["validation"]["status"] == "pass"
    assert by_default["columns"]["revenue"]["method"] == "iqr"
    assert list(chosen["columns"]) == ["revenue"]
    with pytest.raises(sandbox.ExecutionError, match="not a numeric column"):
        tool({"dataset_id": "d1", "columns": ["region"]})
