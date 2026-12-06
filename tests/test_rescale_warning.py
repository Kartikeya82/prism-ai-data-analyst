"""A warning when an answer is about a column that an earlier step standardised or rescaled."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.db import sqlite
from backend.main import app
from orchestration.response.views import rescale_note

client = TestClient(app, base_url="http://localhost")
RESCALED = ["units", "price"]


def test_which_answers_get_the_note():
    sql = rescale_note(
        "run_sql_query",
        {"query": 'SELECT SUM("units") FROM data'},
        RESCALED,
        'SELECT SUM("units") FROM data',
    )
    assert sql and "units was" in sql[1] and "not in the original units" in sql[0]
    assert rescale_note("run_sql_query", {}, RESCALED, "SELECT COUNT(*) FROM data") is None
    assert (
        rescale_note("describe_dataset", {}, RESCALED)
        and "units, price were" in rescale_note("describe_dataset", {}, RESCALED)[1]
    )
    assert rescale_note("analyse_distribution", {"column": "price"}, RESCALED)
    assert rescale_note("analyse_distribution", {"column": "other"}, RESCALED) is None
    assert rescale_note("compare_models", {"target": "units"}, RESCALED)
    assert (
        rescale_note("compare_models", {"target": "other"}, RESCALED) is None
    )  # scaling predictors does not change a model's errors
    assert rescale_note(
        "run_regression", {"target": "other"}, RESCALED
    )  # but it changes coefficients
    assert rescale_note("propose_cleaning_plan", {}, RESCALED) is None
    assert rescale_note("describe_dataset", {}, []) is None


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")


def test_the_warning_appears_only_after_a_scaling_step_was_applied(store):
    frame = pd.DataFrame({"units": np.arange(1.0, 41.0), "label": ["a", "b"] * 20})
    made = client.post(
        "/datasets/upload", files={"file": ("d.csv", frame.to_csv(index=False).encode())}
    )
    session = client.post("/sessions", json={"dataset_id": made.json()["dataset_id"]}).json()[
        "session_id"
    ]
    ask = lambda q: client.post(f"/sessions/{session}/message", json={"message": q}).json()
    assert "rescaled" not in ask("summary statistics")["method_citation"]
    plan = ask("scale the numeric columns")
    ticked = [s["id"] for s in plan["cleaning"]["steps"] if s["default_on"]]
    assert (
        client.post(
            f"/sessions/{session}/cleaning/{plan['plan_id']}", json={"approved": ticked}
        ).status_code
        == 200
    )
    body = ask("summary statistics")
    assert "Warning: units was standardised or rescaled" in body["method_citation"]
    assert "units was rescaled by an earlier step" in body["finding"]
