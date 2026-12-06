"""Phase 1 acceptance test.

In plain English: start the backend, upload the retail sales CSV, and ask
"show me total revenue by region". The response must contain a SQL query, totals
that match DuckDB computing them directly, and a method citation.

It calls the live models set in .env, so it is skipped without their keys.
"""

import os
from pathlib import Path

import pytest

from backend.db import sqlite
from orchestration.llm.provider import provider_for
from orchestration.response.validator import validate_response

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"
MISSING_KEYS = [
    key for key in (provider_for(t)[2] for t in ("light", "reasoning")) if not os.getenv(key)
]


@pytest.mark.skipif(bool(MISSING_KEYS), reason=f"not set: {', '.join(MISSING_KEYS)}")
def test_total_revenue_by_region(tmp_path, monkeypatch):
    import duckdb
    from fastapi.testclient import TestClient

    from backend.main import app

    monkeypatch.setattr(sqlite, "STORE", tmp_path)  # not the user's own datasets
    client = TestClient(app, base_url="http://localhost")
    with CSV.open("rb") as f:
        upload = client.post("/datasets/upload", files={"file": (CSV.name, f, "text/csv")})
    dataset_id = upload.json()["dataset_id"]
    session_id = client.post("/sessions", json={"dataset_id": dataset_id}).json()["session_id"]
    response = client.post(
        f"/sessions/{session_id}/message", json={"message": "show me total revenue by region"}
    ).json()

    assert validate_response(response) == []
    assert response["validation"] == "pass"
    assert response["method_citation"] == (
        "I ran a SQL GROUP BY query using DuckDB directly on your local file."
    )
    assert "select" in response["code"].lower()

    expected = dict(
        duckdb.execute(
            "SELECT region, SUM(revenue) FROM read_csv_auto(?) GROUP BY region", [str(CSV)]
        ).fetchall()
    )
    assert dict(response["result"]["rows"]) == pytest.approx(expected, rel=1e-9)


@pytest.mark.skipif(bool(MISSING_KEYS), reason=f"not set: {', '.join(MISSING_KEYS)}")
def test_total_revenue_by_region_from_sqlite(tmp_path):
    import sqlite3
    from contextlib import closing

    import pandas as pd
    from fastapi.testclient import TestClient

    from backend.main import app

    database = tmp_path / "shop.db"
    sales = pd.read_csv(CSV)
    with closing(sqlite3.connect(database)) as connection:
        sales.to_sql("sales", connection, index=False)
    before = database.read_bytes()
    client = TestClient(app, base_url="http://localhost")
    created = client.post("/sessions", json={"database": str(database), "table": "sales"})
    response = client.post(
        f"/sessions/{created.json()['session_id']}/message",
        json={"message": "show me total revenue by region"},
    ).json()

    assert validate_response(response) == []
    assert response["validation"] == "pass"
    assert "the table sales in your SQLite database" in response["method_citation"]
    expected = sales.groupby("region")["revenue"].sum().to_dict()
    assert dict(response["result"]["rows"]) == pytest.approx(expected, rel=1e-9)
    assert database.read_bytes() == before
