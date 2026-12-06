"""Questions about one table of a SQLite database, which is only ever read."""

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.data.schema import detect_schema
from backend.db import sqlite
from backend.main import app
from orchestration.response.validator import validate_response
from orchestration.tools.sql_tool import query_file, query_table
from tests.test_orchestration import SQL, model  # noqa: F401  (model is a fixture)

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"
client = TestClient(app, base_url="http://localhost")


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")


def make(path, *statements):
    with closing(sqlite3.connect(path)) as connection, connection:
        for statement in statements:
            connection.execute(statement)
    return str(path)


@pytest.fixture
def shop(tmp_path):
    folder = tmp_path / "shop"
    folder.mkdir()
    path = folder / "shop.db"
    with closing(sqlite3.connect(path)) as connection:
        pd.read_csv(CSV).to_sql("sales", connection, index=False)
    return str(path)


def snapshot(path):
    folder = Path(path).parent
    return hashlib.sha256(Path(path).read_bytes()).hexdigest(), sorted(
        p.name for p in folder.iterdir()
    )


def open_table(path, table):
    return client.post("/connections/sqlite/table", json={"path": path, "table": table})


def start(path, table):
    return client.post("/sessions", json={"database": path, "table": table})


def ask(session_id, message="show me total revenue by region"):
    return client.post(f"/sessions/{session_id}/message", json={"message": message})


def test_same_totals_as_the_csv_and_database_unchanged(shop):
    before = snapshot(shop)

    from_table = query_table(SQL, shop, "sales")

    from_file = query_file(SQL, str(CSV))
    assert dict(from_table["rows"]) == pytest.approx(dict(from_file["rows"]), rel=1e-9)
    assert snapshot(shop) == before


def test_a_table_is_described_like_the_file(shop):
    body = open_table(shop, "sales").json()

    assert body["name"] == "sales"
    assert body["database"] == {
        "path": str(Path(shop).resolve()),
        "name": "shop.db",
        "table": "sales",
        "left_out": [],
    }
    expected = detect_schema(CSV)
    assert body["schema"]["columns"] == expected["columns"]
    assert body["schema"]["row_count"] == 50000
    assert body["schema"]["file_size"] == Path(shop).stat().st_size
    assert len(body["preview"]["rows"]) == 100
    assert body["preview"]["columns"][0] == "order_date"


def test_question_end_to_end(model, shop, tmp_path):  # noqa: F811
    before = snapshot(shop)
    created = start(shop, "sales")
    assert created.status_code == 201

    body = ask(created.json()["session_id"]).json()

    assert validate_response(body) == []
    assert body["validation"] == "pass"
    assert body["method_citation"] == (
        "I ran a SQL GROUP BY query using DuckDB directly on the table sales in your SQLite database."
    )
    expected = pd.read_csv(CSV).groupby("region")["revenue"].sum().to_dict()
    assert dict(body["result"]["rows"]) == pytest.approx(expected, rel=1e-9)
    sent = json.dumps([[messages, tools] for _, messages, tools in model.calls])
    assert "shop.db" not in sent and tmp_path.name not in sent
    assert snapshot(shop) == before
    assert not (tmp_path / "store").exists()  # nothing about the connection is saved


def test_each_question_reads_the_table_again(model, tmp_path):  # noqa: F811
    path = make(tmp_path / "a.db", "CREATE TABLE t (n INTEGER)", "INSERT INTO t VALUES (5)")
    model.sql = "SELECT SUM(n) AS s FROM data"
    session_id = start(path, "t").json()["session_id"]
    assert ask(session_id).json()["result"]["rows"] == [[5]]

    make(path, "INSERT INTO t VALUES (7)")

    assert ask(session_id).json()["result"]["rows"] == [[12]]


def test_binary_columns_are_left_out(tmp_path):
    path = make(
        tmp_path / "a.db",
        "CREATE TABLE t (name TEXT, photo BLOB, n INTEGER)",
        "INSERT INTO t VALUES ('a', NULL, 1), ('b', x'0102', 2)",
    )

    body = open_table(path, "t").json()

    assert body["database"]["left_out"] == ["photo"]
    assert [c["name"] for c in body["schema"]["columns"]] == ["name", "n"]
    assert query_table("SELECT * FROM data", path, "t")["columns"] == ["name", "n"]


def test_a_table_of_only_binary_data_is_refused(tmp_path):
    path = make(tmp_path / "a.db", "CREATE TABLE t (b BLOB)", "INSERT INTO t VALUES (x'01')")
    response = open_table(path, "t")
    assert response.status_code == 422 and "binary" in response.json()["detail"]


def test_a_table_name_cannot_inject_sql(tmp_path):
    name = 'x"; DROP TABLE keep; --'
    quoted = '"' + name.replace('"', '""') + '"'
    path = make(
        tmp_path / "a.db",
        "CREATE TABLE keep (n INTEGER)",
        f"CREATE TABLE {quoted} (n INTEGER)",
        f"INSERT INTO {quoted} VALUES (3)",
    )

    assert query_table("SELECT n FROM data", path, name)["rows"] == [[3]]
    assert open_table(path, "keep").status_code == 200
    assert open_table(path, "keep; DROP TABLE keep").status_code == 404


@pytest.mark.parametrize("send", [open_table, start])
def test_refusals(tmp_path, send):
    path = make(tmp_path / "a.db", "CREATE TABLE t (n INTEGER)")
    text = tmp_path / "note.db"
    text.write_text("not a database, only some text that is long enough to be read as a header")

    assert send(str(tmp_path / "none.db"), "t").status_code == 404
    assert not (tmp_path / "none.db").exists()
    assert send(path, "nope").json() == {"detail": "There is no table named nope in a.db."}
    assert send(str(text), "t").status_code == 422


@pytest.mark.parametrize("body", [{}, {"database": "a.db"}, {"table": "t"}])
def test_a_session_needs_one_source(body):
    response = client.post("/sessions", json=body)
    assert response.status_code == 422


def test_database_removed_mid_session(model, tmp_path):  # noqa: F811
    path = make(tmp_path / "a.db", "CREATE TABLE t (n INTEGER)", "INSERT INTO t VALUES (1)")
    session_id = start(path, "t").json()["session_id"]
    Path(path).unlink()

    response = ask(session_id)

    assert response.status_code == 404
    assert response.json()["detail"] == "That database is not there any more. Connect to it again."
    assert model.calls == []
