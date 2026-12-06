"""Phase 2 acceptance: the plan's questions, asked of the live models set in .env."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.db import sqlite
from backend.main import app
from orchestration.response.validator import validate_response
from tests.test_phase1_acceptance import MISSING_KEYS

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"
pytestmark = pytest.mark.skipif(bool(MISSING_KEYS), reason=f"not set: {', '.join(MISSING_KEYS)}")


def ask(tmp_path, monkeypatch, question):
    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    client = TestClient(app, base_url="http://localhost")
    upload = client.post("/datasets/upload", files={"file": (CSV.name, CSV.read_bytes())})
    created = client.post("/sessions", json={"dataset_id": upload.json()["dataset_id"]})
    session_id = created.json()["session_id"]
    response = client.post(f"/sessions/{session_id}/message", json={"message": question})
    assert response.status_code == 200, response.text
    body = response.json()
    assert validate_response(body) == []
    return body


def test_most_correlated(tmp_path, monkeypatch):
    body = ask(tmp_path, monkeypatch, "what columns are most correlated?")
    assert body["tool"] == "compute_correlation_matrix" and body["validation"] == "pass"
    assert "D'Agostino-Pearson" in body["method_citation"]


def test_distribution_of_revenue(tmp_path, monkeypatch):
    body = ask(tmp_path, monkeypatch, "show me the distribution of revenue")
    assert body["tool"] == "analyse_distribution" and body["validation"] == "pass"
    assert [chart["kind"] for chart in body["charts"]] == ["histogram", "box"]


def test_full_eda_report(tmp_path, monkeypatch):
    body = ask(tmp_path, monkeypatch, "perform EDA on this dataset")
    assert body["tool"] == "run_full_eda" and body["validation"] == "pass"
    assert body["sections"] and body["report_url"]
