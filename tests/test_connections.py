import logging
import os
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from backend.data.connections import connect_postgres, connect_sqlite, get_schema, list_tables
from backend.main import app

client = TestClient(app, base_url="http://localhost")


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "shop #1.db"
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("CREATE TABLE orders (id INTEGER, total REAL)")
        connection.execute("CREATE VIEW big AS SELECT * FROM orders WHERE total > 100")
    return path


def test_lists_tables_and_columns(database):
    with closing(connect_sqlite(str(database))) as connection:
        assert list_tables(connection) == ["big", "orders"]
        assert get_schema(connection, "orders") == [
            {"name": "id", "type": "INTEGER"},
            {"name": "total", "type": "REAL"},
        ]


def test_sqlite_is_read_only(database):
    with closing(connect_sqlite(str(database))) as connection:
        with pytest.raises(sqlite3.OperationalError):
            connection.execute("INSERT INTO orders VALUES (1, 2)")


def test_missing_file_is_not_created(tmp_path):
    with pytest.raises(FileNotFoundError):
        connect_sqlite(str(tmp_path / "none.db"))
    assert list(tmp_path.iterdir()) == []


def post(kind, target, **kwargs):
    return client.post("/connections", json={"kind": kind, "target": target}, **kwargs)


def test_api_describes_sqlite(database):
    body = post("sqlite", str(database)).json()
    assert body["name"] == "shop #1.db"
    assert [table["name"] for table in body["tables"]] == ["big", "orders"]


def test_api_errors(database, tmp_path):
    assert post("sqlite", str(tmp_path / "none.db")).status_code == 404
    text = tmp_path / "not.db"
    text.write_text("just text " * 100)
    assert post("sqlite", str(text)).status_code == 422
    other = post("sqlite", str(database), headers={"Origin": "http://evil.example"})
    assert other.status_code == 403


@pytest.mark.parametrize(
    "dsn",
    ["postgresql://u:s3cret@127.0.0.1:1/db", "s3cret", "host=127.0.0.1 port=1 password=s3cret"],
)
def test_password_never_returned_or_logged(dsn, caplog):
    caplog.set_level(logging.DEBUG)
    response = post("postgres", dsn)
    assert response.status_code == 422
    assert "s3cret" not in response.text and "s3cret" not in caplog.text


@pytest.mark.skipif(not os.getenv("PRISM_TEST_PG_DSN"), reason="PRISM_TEST_PG_DSN is not set")
def test_postgres_is_read_only():
    import psycopg

    with closing(connect_postgres(os.environ["PRISM_TEST_PG_DSN"])) as connection:
        tables = list_tables(connection)
        if tables:
            assert get_schema(connection, tables[0])
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            connection.execute("CREATE TABLE prism_probe (a int)")
