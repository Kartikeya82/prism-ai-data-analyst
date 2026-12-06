"""The comparison view reads runs from the same local store the logger writes."""

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from orchestration.tracking import mlflow_logger as logger
from tests.test_tracking import final

client = TestClient(app, base_url="http://localhost")


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(logger, "STORE", tmp_path / "mlflow")
    monkeypatch.setattr(logger, "_export", lambda figure: b"png")
    monkeypatch.setattr(logger, "provider_for", lambda tier: ("m", "", ""))
    return tmp_path / "mlflow"


def test_no_runs_before_anything_is_recorded(store):
    assert client.get("/runs").json() == {"runs": [], "not_saved": logger.FAILED}


def test_runs_come_newest_first_with_badges(store):
    first = logger.record(final(), store)
    other = final(planned_by="model")
    other["execution_results"]["output"]["method"] = "pearson"
    second = logger.record(other, store)
    runs = client.get("/runs").json()["runs"]
    assert [r["id"] for r in runs] == [second, first]
    assert runs[1]["badges"] == ["Validated", "Method: Spearman", "Planned by rules"]
    assert "Planned by a model" in runs[0]["badges"]


def test_two_runs_are_compared_and_the_differences_marked(store):
    a = logger.record(final(), store)
    changed = final()
    changed["execution_results"]["output"]["pairs"][0]["r"] = 0.25
    b = logger.record(changed, store)
    body = client.get(f"/runs/compare?ids={a},{b}").json()
    assert "r_price__units" in body["differing"] and "row_count" not in body["differing"]
    assert [r["id"] for r in body["runs"]] == [a, b]


def test_comparing_needs_two_known_runs(store):
    a = logger.record(final(), store)
    assert client.get(f"/runs/compare?ids={a}").status_code == 422
    assert client.get(f"/runs/compare?ids={a},nope").status_code == 404


def test_runs_that_could_not_be_saved_are_counted(store, monkeypatch):
    monkeypatch.setattr(logger, "FAILED", 0)
    monkeypatch.setattr(logger, "record", lambda done: 1 / 0)
    logger._safely(final())
    assert client.get("/runs").json()["not_saved"] == 1
