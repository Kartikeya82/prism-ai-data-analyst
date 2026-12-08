"""Plan v3 Priority 4: questions about a random sample of a PostgreSQL table.

The tests that need a server run only when PRISM_TEST_PG_DSN names one (see docker-compose.yml);
they make their own tables there and drop them. `test_done_when_...` is the plan's check.
"""

import os
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pandas as pd
import psycopg
import pytest
from fastapi.testclient import TestClient

from backend.data import origins, postgres_loader
from backend.db import sqlite
from backend.main import app
from orchestration import graph
from orchestration.response.validator import validate_response

client = TestClient(app, base_url="http://localhost")
DSN = os.getenv("PRISM_TEST_PG_DSN")
needs_server = pytest.mark.skipif(not DSN, reason="PRISM_TEST_PG_DSN is not set")
CSV = Path(__file__).parent.parent / "data" / "demo_orders.csv"


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    return tmp_path


def test_database_values_become_file_values():
    rows = [
        (
            Decimal("1.50"),
            date(2026, 1, 2),
            datetime(2026, 1, 2, 12, tzinfo=timezone(timedelta(hours=2))),
            UUID(int=1),
            {"a": 1},
            b"x",
        )
    ]
    frame, left_out = postgres_loader._frame(rows, ["price", "day", "at", "id", "extra", "raw"])

    assert left_out == ["extra", "raw"]
    assert frame["price"].tolist() == [1.5]
    assert frame["at"][0] == pd.Timestamp("2026-01-02 10:00")
    assert frame["id"][0].endswith("000000000001")


def test_only_random_sampling_exists():
    with pytest.raises(ValueError, match="random"):
        postgres_loader.load_from_postgres("", "public.orders", strategy="first")


@pytest.mark.parametrize("target", ["postgresql://u:s3cret@127.0.0.1:1/db", "s3cret nonsense"])
def test_the_connection_string_is_never_repeated(target):
    reply = client.post(
        "/connections/postgres/table", json={"target": target, "table": "public.orders"}
    )

    assert reply.status_code == 422 and "s3cret" not in reply.text


@pytest.fixture
def orders():
    """public.prism_test_orders, holding the demo orders; a small table and a view beside it."""
    data = pd.read_csv(CSV)
    with psycopg.connect(DSN, autocommit=True) as db:
        db.execute("DROP VIEW IF EXISTS prism_test_view")
        db.execute("DROP TABLE IF EXISTS prism_test_orders, prism_test_small")
        db.execute(
            "CREATE TABLE prism_test_orders (order_date date, product_category text, "
            "product_name text, region text, sales_rep text, units_sold int, unit_price numeric, "
            "revenue numeric, discount_pct numeric, customer_segment text, returned boolean)"
        )
        with db.cursor() as cursor, cursor.copy(
            "COPY prism_test_orders FROM STDIN WITH (FORMAT csv, HEADER true)"
        ) as copy:
            copy.write(CSV.read_bytes())
        db.execute("CREATE TABLE prism_test_small AS SELECT * FROM prism_test_orders LIMIT 20")
        db.execute("CREATE VIEW prism_test_view AS SELECT region, revenue FROM prism_test_orders")
        yield data
        db.execute("DROP VIEW prism_test_view")
        db.execute("DROP TABLE prism_test_orders, prism_test_small")


@needs_server
def test_a_large_table_is_sampled_and_a_small_one_read_whole(orders):
    frame, info = postgres_loader.load_from_postgres(DSN, "public.prism_test_orders")
    assert len(frame) == 500 and info["table_rows"] == len(orders) and not info["whole_table"]
    again, _ = postgres_loader.load_from_postgres(DSN, "public.prism_test_orders")
    assert again.equals(frame)  # the seed makes it repeat

    small, info = postgres_loader.load_from_postgres(DSN, "public.prism_test_small")
    assert len(small) == 20 and info["whole_table"]

    view, info = postgres_loader.load_from_postgres(DSN, "public.prism_test_view")
    assert len(view) == 500 and list(view.columns) == ["region", "revenue"]


@needs_server
def test_done_when_average_order_value_by_region_is_answered(orders, monkeypatch, store):
    sql = 'SELECT "region", AVG("revenue") AS average FROM data GROUP BY "region"'

    def model(messages, tools, tier):
        if tier == "light":
            call = {"name": "run_sql_query", "arguments": {"query": sql}}
            return {"content": None, "tool_calls": [call]}
        return {"content": "Done.", "tool_calls": []}

    monkeypatch.setattr(graph, "complete", model)
    opened = client.post(
        "/connections/postgres/table",
        json={"target": DSN, "table": "public.prism_test_orders"},
    )
    assert opened.status_code == 200, opened.text
    opened = opened.json()
    assert opened["sample"]["sampled_rows"] == 500 and opened["schema"]["row_count"] == 500
    session = client.post("/sessions", json={"dataset_id": opened["dataset_id"]}).json()

    body = client.post(
        f"/sessions/{session['session_id']}/message",
        json={"message": "what is the average order value by region?"},
    ).json()

    assert validate_response(body) == [] and body["validation"] == "pass"
    assert body["checks"]["checked"] > 0  # recounted
    assert f"random sample of 500 of {len(orders):,} rows" in body["method_citation"]
    assert "not those of the whole table" in body["finding"]
    # The connection string is nowhere in what Prism keeps.
    assert DSN.encode() not in (store / "prism.db").read_bytes()


def test_totals_over_time_are_not_made_from_a_sample():
    upload = client.post("/datasets/upload", files={"file": (CSV.name, CSV.read_bytes())}).json()
    info = {"database": "shop", "table": "public.orders", "sampled_rows": 500}
    origins.add(
        upload["dataset_id"],
        "postgres_sample",
        {**info, "table_rows": 5000, "approximate": False, "whole_table": False},
    )
    session = client.post("/sessions", json={"dataset_id": upload["dataset_id"]}).json()
    url = f"/sessions/{session['session_id']}/message"

    refused = client.post(url, json={"message": "forecast revenue for next quarter"})
    assert refused.status_code == 422 and "needs the whole table" in refused.json()["detail"]

    average = client.post(url, json={"message": "forecast average revenue for next quarter"})
    assert average.status_code == 200 and "random sample" in average.json()["finding"]
