from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from backend.data import schema
from backend.data.schema import column_type, detect_schema, read_table, typed_table

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"


def types(path):
    return {c["name"]: c["type"] for c in detect_schema(path)["columns"]}


def test_demo_csv_schema():
    found = detect_schema(CSV)

    assert found["row_count"] == 50000
    assert found["file_size"] == CSV.stat().st_size
    assert types(CSV) == {
        "order_date": "datetime",
        "product_category": "categorical",
        "product_name": "categorical",
        "region": "categorical",
        "sales_rep": "categorical",
        "units_sold": "numeric",
        "unit_price": "numeric",
        "revenue": "numeric",
        "discount_pct": "numeric",
        "customer_segment": "categorical",
        "returned": "boolean",
    }
    nulls = {c["name"]: c["null_count"] for c in found["columns"]}
    assert nulls.pop("discount_pct") == pd.read_csv(CSV).discount_pct.isna().sum()
    assert set(nulls.values()) == {0}


@pytest.mark.parametrize(
    "values, expected",
    [
        (["007", "012"], "categorical"),
        (["0", "1", "1"], "boolean"),
        (["yes", "No", "YES"], "boolean"),
        (["1", "1"], "numeric"),
        (["1", "2", "3.5"], "numeric"),
        (["0.5", "0.25"], "numeric"),
        (["2024", "2025"], "numeric"),
        (["2024-01-02", "03/04/2024", "5 Jan 2024"], "datetime"),
        (["2024-01-02T10:00:00+01:00", "2024-01-02T10:00:00+05:30"], "datetime"),
        (["North", "South"], "categorical"),
        (["May", "June"], "categorical"),
        (["today", "now"], "categorical"),
        ([None, None], "categorical"),
        (["1,234", "5,000"], "categorical"),
        (["A12", "123"], "categorical"),
        ([0, 1, 0], "boolean"),
        ([0, 1, 2], "numeric"),
        ([0.0, 1.0, np.nan], "boolean"),
        ([True, False], "boolean"),
        (pd.to_datetime(["2024-01-01"]), "datetime"),
    ],
)
def test_column_type(values, expected):
    assert column_type(pd.Series(values).infer_objects()) == expected


@pytest.mark.parametrize("suffix", [".csv", ".xlsx", ".parquet", ".json"])
def test_formats_agree(tmp_path, suffix):
    frame = pd.DataFrame(
        {
            "code": ["007", "012", "100"],
            "amount": [1.5, 2.0, None],
            "when": ["2024-01-02", "2024-02-03", "2024-03-04"],
            "active": [True, False, True],
            "city": ["Pune", "Delhi", "Pune"],
        }
    )
    path = tmp_path / f"frame{suffix}"
    if suffix == ".csv":
        frame.to_csv(path, index=False)
    elif suffix == ".xlsx":
        frame.to_excel(path, index=False)
    elif suffix == ".parquet":
        frame.to_parquet(path, index=False)
    else:
        frame.to_json(path, orient="records")

    found = detect_schema(path)

    assert found["row_count"] == 3
    assert [(c["name"], c["type"], c["null_count"]) for c in found["columns"]] == [
        ("code", "categorical", 0),
        ("amount", "numeric", 1),
        ("when", "datetime", 0),
        ("active", "boolean", 0),
        ("city", "categorical", 0),
    ]


def test_csv_cp1252(tmp_path):
    path = tmp_path / "a.csv"
    path.write_bytes("name,n\ncafé,1\n".encode("cp1252"))
    assert read_table(path)["name"][0] == "café"


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16"])
def test_csv_byte_order_mark(tmp_path, encoding):
    path = tmp_path / "a.csv"
    path.write_text("name,n\ncafé,1\n", encoding=encoding)
    assert list(read_table(path).columns) == ["name", "n"]


def test_semicolon_csv(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("name;price\napple;1,50\npear;2,25\n")
    assert list(read_table(path).columns) == ["name", "price"]


def test_single_column_csv(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("name\nalice\nbob\n")
    assert list(read_table(path).columns) == ["name"]


def test_trailing_delimiter_does_not_shift_columns(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("a,b\n1,2,\n3,4,\n")
    assert read_table(path).to_dict("list") == {"a": ["1", "3"], "b": ["2", "4"]}


def test_header_only_csv(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("a,b\n")
    found = detect_schema(path)
    assert found["row_count"] == 0
    assert {c["type"] for c in found["columns"]} == {"categorical"}


def test_parquet_named_index_is_kept(tmp_path):
    path = tmp_path / "a.parquet"
    pd.DataFrame({"id": ["a", "b"], "n": [1, 2]}).set_index("id").to_parquet(path)
    assert list(read_table(path).columns) == ["id", "n"]
    assert list(read_table(path, nrows=100).columns) == ["id", "n"]


@pytest.mark.parametrize(
    "name, content, message",
    [
        ("empty.csv", b"", "empty"),
        ("long_row.csv", b"a,b\n1,2\n3,4,5\n", "line 3"),
        ("nested.json", b'[{"a": {"b": 1}}]', "nested"),
        ("bad.parquet", b"not parquet", "parsed|Parquet"),
        ("bad.xlsx", b"not excel", "parsed|zip"),
    ],
)
def test_unreadable_files_are_rejected(tmp_path, name, content, message):
    path = tmp_path / name
    path.write_bytes(content)
    with pytest.raises(ValueError, match=f"(?i){message}"):
        read_table(path)


def test_multi_sheet_excel_rejected(tmp_path):
    path = tmp_path / "two.xlsx"
    with pd.ExcelWriter(path) as writer:
        pd.DataFrame({"a": [1]}).to_excel(writer, sheet_name="Sales", index=False)
        pd.DataFrame({"a": [1]}).to_excel(writer, sheet_name="Notes", index=False)
    with pytest.raises(ValueError, match="Sales, Notes"):
        read_table(path)


@pytest.mark.parametrize("suffix", [".xlsx", ".parquet"])
def test_expanded_size_cap(tmp_path, monkeypatch, suffix):
    path = tmp_path / f"a{suffix}"
    frame = pd.DataFrame({"a": range(100)})
    frame.to_excel(path, index=False) if suffix == ".xlsx" else frame.to_parquet(path)
    monkeypatch.setattr(schema, "MAX_EXPANDED_BYTES", 10)
    with pytest.raises(ValueError, match="expands"):
        read_table(path)


def test_a_parquet_preview_needs_only_its_first_row_group_to_fit(tmp_path, monkeypatch):
    path = tmp_path / "many.parquet"
    pd.DataFrame({"a": range(10_000)}).to_parquet(path, row_group_size=1_000)
    whole = sum(pq.ParquetFile(path).metadata.row_group(i).total_byte_size for i in range(10))
    monkeypatch.setattr(
        schema, "MAX_EXPANDED_BYTES", whole // 2
    )  # one group fits, the file does not
    assert len(read_table(path, nrows=5)) == 5
    with pytest.raises(ValueError, match="expands"):
        read_table(path)


def test_typed_table_matches_the_schema():
    frame = typed_table(CSV)
    checks = {
        "numeric": pd.api.types.is_numeric_dtype,
        "datetime": pd.api.types.is_datetime64_any_dtype,
        "boolean": pd.api.types.is_bool_dtype,
        "categorical": pd.api.types.is_string_dtype,
    }
    for column in detect_schema(CSV)["columns"]:
        assert checks[column["type"]](frame[column["name"]]), column
        assert frame[column["name"]].isna().sum() == column["null_count"]


def test_typed_values(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("code,flag,bit,when\n007,Yes,0,2024-01-02\nNA,no,1,03/04/2024\n012,,1,\n")
    frame = typed_table(path)
    assert frame["code"].tolist()[::2] == ["007", "012"] and pd.isna(frame["code"][1])
    assert frame["flag"].tolist()[:2] == [True, False] and pd.isna(frame["flag"][2])
    assert frame["bit"].tolist() == [False, True, True]
    assert frame["when"][1] == pd.Timestamp("2024-03-04")


def test_names_differing_only_in_capitals_rejected(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("id,ID\n1,2\n")
    with pytest.raises(ValueError, match="same name"):
        read_table(path)
