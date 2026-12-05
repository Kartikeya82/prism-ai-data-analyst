"""Phase 1 acceptance test.

In plain English: start the backend, upload the retail sales CSV, and ask
"show me total revenue by region". The response must contain a SQL query, totals
that match DuckDB computing them directly, and a method citation.

The endpoint payloads are provisional until the API is built in Weeks 2 and 4.
"""

import os
from pathlib import Path

import pytest

from orchestration.llm.provider import provider_for
from orchestration.response.validator import validate_response

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"
MISSING_KEYS = [
    key for key in (provider_for(t)[2] for t in ("light", "reasoning")) if not os.getenv(key)
]


@pytest.mark.skipif(bool(MISSING_KEYS), reason=f"not set: {', '.join(MISSING_KEYS)}")
@pytest.mark.xfail(strict=True, reason="Phase 1 is not built yet")
def test_total_revenue_by_region():
    import duckdb
    from fastapi.testclient import TestClient

    from backend.main import app

    client = TestClient(app)
    with CSV.open("rb") as f:
        upload = client.post("/datasets/upload", files={"file": (CSV.name, f, "text/csv")})
    dataset_id = upload.json()["dataset_id"]
    session_id = client.post("/sessions", json={"dataset_id": dataset_id}).json()["session_id"]
    response = client.post(
        f"/sessions/{session_id}/message", json={"message": "show me total revenue by region"}
    ).json()

    assert validate_response(response) == []
    assert "select" in response["code"].lower()

    expected = dict(
        duckdb.execute(
            "SELECT region, SUM(revenue) FROM read_csv_auto(?) GROUP BY region", [str(CSV)]
        ).fetchall()
    )
    assert dict(response["result"]["rows"]) == pytest.approx(expected, abs=1e-6)
