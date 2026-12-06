import math
import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd
import pytest

from backend.analytics.eda.describe import describe_dataset
from backend.analytics.validation.verifier import verify_describe
from backend.data import registry
from backend.data.schema import detect_schema, typed, typed_table
from backend.db import sqlite
from orchestration.tools.registry import TOOLS
from tests.fixtures.known_values import known_means

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"
STATISTICS = ["mean", "median", "std", "min", "max", "p25", "p75"]


def test_known_values():
    result = describe_dataset(known_means())

    assert (result["row_count"], result["column_count"]) == (5, 2)
    a, b = result["columns"]["a"], result["columns"]["b"]
    assert [a[s] for s in STATISTICS] == pytest.approx([3, 3, math.sqrt(2.5), 1, 5, 2, 4])
    assert [b[s] for s in STATISTICS] == pytest.approx([25, 25, math.sqrt(125), 10, 40, 20, 30])
    assert (a["type"], a["null_count"], a["unique_count"]) == ("numeric", 0, 5)


def test_other_types_and_nulls():
    frame = typed(
        pd.DataFrame(
            {
                "n": [1.0, None, 3.0, 3.0],
                "city": ["Pune", "Pune", None, "Delhi"],
                "flag": [True, False, True, None],
                "when": ["2024-01-01", None, "2024-01-02", "2024-01-02"],
                "one": ["7", None, None, None],
            }
        )
    )

    columns = describe_dataset(frame)["columns"]

    assert list(columns) == ["n", "city", "flag", "when", "one"]
    assert columns["n"]["mean"] == pytest.approx(7 / 3)
    assert [(c["type"], c["null_count"], c["unique_count"]) for c in columns.values()] == [
        ("numeric", 1, 2),
        ("categorical", 1, 2),
        ("boolean", 1, 2),
        ("datetime", 1, 2),
        ("numeric", 3, 1),
    ]
    for name in ("city", "flag", "when"):
        assert [columns[name][s] for s in STATISTICS] == [None] * 7
    assert columns["one"]["mean"] == 7 and columns["one"]["std"] is None
    assert verify_describe(frame, describe_dataset(frame))["status"] == "pass"


@pytest.mark.parametrize("frame", [known_means(), typed_table(CSV)], ids=["known", "demo"])
def test_verifier_confirms(frame):
    output = describe_dataset(frame)

    verdict = verify_describe(frame, output)

    assert verdict["status"] == "pass" and verdict["discrepancies"] == []
    kinds = [c["type"] == "numeric" for c in output["columns"].values()]
    # row and column counts, then 9 figures for a numeric column and 2 for any other
    assert len(verdict["checked_values"]) == 2 + sum(9 if numeric else 2 for numeric in kinds)


@pytest.mark.parametrize("key, wrong", [("mean", 3.001), ("std", None), ("type", "categorical")])
def test_verifier_catches_a_wrong_value(key, wrong):
    frame = known_means()
    output = describe_dataset(frame)
    output["columns"]["a"][key] = wrong

    verdict = verify_describe(frame, output)

    assert verdict["status"] == "fail"
    assert [d["value"] for d in verdict["discrepancies"]] == [f"a.{key}"]


def test_a_table_without_numbers_still_has_its_counts_checked():
    frame = typed(pd.DataFrame({"city": ["Pune", "Delhi"]}))
    verdict = verify_describe(frame, describe_dataset(frame))
    assert verdict["status"] == "pass"
    assert verdict["checked_values"] == [
        "row_count",
        "column_count",
        "city.unique_count",
        "city.null_count",
    ]


def test_the_tool_reads_a_file_and_a_table(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    registry.add("d1", CSV.name, CSV, detect_schema(CSV))
    database = tmp_path / "shop.db"
    with closing(sqlite3.connect(database)) as connection:
        pd.read_csv(CSV).to_sql("sales", connection, index=False)
    tool = TOOLS["describe_dataset"].fn

    from_file = tool({"dataset_id": "d1"})
    from_table = tool({"database": str(database), "table": "sales"})

    assert from_file["validation"]["status"] == from_table["validation"]["status"] == "pass"
    assert from_file["row_count"] == 50000
    assert list(from_file["columns"]) == list(from_table["columns"])
    assert from_file["columns"]["revenue"] == pytest.approx(from_table["columns"]["revenue"])
    schema = {c["name"]: c["type"] for c in detect_schema(CSV)["columns"]}
    assert {n: c["type"] for n, c in from_file["columns"].items()} == schema
    with pytest.raises(LookupError):
        tool({"dataset_id": "nope"})
