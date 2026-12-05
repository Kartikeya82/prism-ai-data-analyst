import socket
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from backend.data.duckdb_runner import UnsafeQuery, run_sql

CSV = str(Path(__file__).parent.parent / "data" / "retail_sales.csv")


def write(tmp_path, name, text, encoding="utf-8"):
    path = tmp_path / name
    path.write_text(text, encoding=encoding)
    return str(path)


def test_sum_by_region_matches_pandas():
    result = run_sql('SELECT "region", SUM("revenue") AS total FROM data GROUP BY 1', CSV)
    expected = pd.read_csv(CSV).groupby("region")["revenue"].sum()
    assert dict(result.values) == pytest.approx(expected.to_dict(), rel=1e-9)


def test_sees_what_the_schema_describes(tmp_path):
    path = write(tmp_path, "a.csv", "code;n\n007;1\nNA;2\n", "cp1252")
    result = run_sql("SELECT code, n FROM data ORDER BY n", path)
    assert result["code"][0] == "007" and pd.isna(result["code"][1])


def test_excel_without_network(tmp_path, monkeypatch):
    path = tmp_path / "a.xlsx"
    pd.DataFrame({"n": [1, 2]}).to_excel(path, index=False)

    def refuse(*args):
        raise AssertionError("network call")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    assert run_sql("SELECT SUM(n) AS s FROM data", str(path))["s"][0] == 3


@pytest.mark.parametrize(
    "query",
    [
        "SELECT 1; DROP TABLE data",
        "DROP TABLE data",
        "DELETE FROM data",
        "COPY data TO 'x.csv'",
        "ATTACH 'x.db'",
        "INSTALL httpfs",
        "PRAGMA version",
        "SET threads = 1",
        "CREATE TABLE t (a int)",
        "",
    ],
)
def test_rejects_anything_but_one_select(query):
    with pytest.raises(UnsafeQuery):
        run_sql(query, CSV)


@pytest.mark.parametrize(
    "query",
    [
        f"SELECT * FROM read_csv('{CSV}')",
        f"SELECT * FROM '{CSV}'",
        "SELECT * FROM read_text('requirements.txt')",
        "SELECT * FROM glob('*')",
        "SELECT * FROM frame",
    ],
)
def test_cannot_reach_outside_the_table(query):
    with pytest.raises(duckdb.Error):
        run_sql(query, CSV)
