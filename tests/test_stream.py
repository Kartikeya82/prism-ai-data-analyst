"""The live stream as Prism sees it: a batch log and a Delta table the Spark consumer wrote."""

import json
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
from deltalake import write_deltalake
from fastapi.testclient import TestClient
from mlflow import MlflowClient

from backend.data import registry, stream
from backend.db import sqlite
from backend.main import app
from orchestration.tracking import mlflow_logger as logger

client = TestClient(app, base_url="http://localhost")


def line(batch_id, rows=10, ago=0.0, drift=False):
    return {
        "batch_id": batch_id,
        "at": (datetime.now(timezone.utc) - timedelta(seconds=ago)).isoformat(timespec="seconds"),
        "rows": rows,
        "latency_s": 1.5,
        "schema_drift": drift,
        "new_fields": ["firmware"] if drift else [],
    }


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")
    (tmp_path / "store" / "stream").mkdir(parents=True)
    return tmp_path / "store" / "stream"


def write_log(folder, lines, tail=""):
    (folder / "batches.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines) + tail)


def test_nothing_has_arrived_yet(store):
    body = client.get("/stream/summary").json()
    assert (
        body["total_batches"] == 0
        and body["running"] is False
        and body["seconds_since_last"] is None
    )


def test_the_summary_totals_the_batches_and_says_whether_it_is_running(store):
    write_log(
        store, [line(0, 30, ago=40), line(1, 12, ago=3)], tail='{"batch_id": 2, "at"'
    )  # a half line
    body = client.get("/stream/summary").json()
    assert body["total_batches"] == 2 and body["total_rows"] == 42
    assert body["running"] is True and 2 <= body["seconds_since_last"] <= 6
    write_log(store, [line(0, 30, ago=600)])
    assert client.get("/stream/summary").json()["running"] is False


def test_drift_is_reported_with_the_field_names(store):
    write_log(store, [line(0), line(1, drift=True)])
    body = client.get("/stream/summary").json()
    assert body["schema_drift"] is True and body["new_fields"] == ["firmware"]


def test_only_the_recent_batches_are_sent(store):
    write_log(store, [line(i) for i in range(50)])
    body = client.get("/stream/summary").json()
    assert len(body["batches"]) == stream.RECENT and body["total_batches"] == 50


def test_each_batch_is_logged_to_mlflow_once_even_after_a_restart(store, tmp_path):
    ml = tmp_path / "mlflow"
    write_log(store, [line(0, 30), line(1, 12, drift=True)])
    assert stream.log_new_batches(ml) == 2
    assert stream.log_new_batches(ml) == 0  # nothing new
    write_log(store, [line(0, 30), line(1, 12, drift=True), line(2, 7)])
    assert stream.log_new_batches(ml) == 1  # only the new one, as after a restart
    client_ = MlflowClient(tracking_uri=logger.uri(ml))
    runs = client_.search_runs([client_.get_experiment_by_name("prism-stream").experiment_id])
    assert sorted(r.data.tags["prism.batch_id"] for r in runs) == ["0", "1", "2"]
    drifted = [r for r in runs if r.data.tags["prism.schema_drift"] == "true"]
    assert [r.data.tags["prism.new_fields"] for r in drifted] == ["firmware"]
    assert {r.data.metrics["row_count"] for r in runs} == {30.0, 12.0, 7.0}


def test_a_fresh_batch_log_is_logged_from_the_start(store, tmp_path):
    ml = tmp_path / "mlflow"
    write_log(store, [line(0), line(1), line(2)])
    stream.log_new_batches(ml)
    write_log(store, [line(0)])  # the stream was started afresh
    assert stream.log_new_batches(ml) == 1


def test_a_snapshot_of_the_delta_table_becomes_a_dataset(store):
    frame = pd.DataFrame(
        {
            "event_id": [1, 2, 3],
            "temperature": [20.5, 21.0, 22.5],
            "event_time": pd.to_datetime(
                ["2026-12-06T10:00:00Z", "2026-12-06T10:00:01Z", "2026-12-06T10:00:02Z"]
            ),
        }
    )
    write_deltalake(str(store / "delta" / "events"), frame)
    made = client.post("/stream/snapshot")
    assert made.status_code == 201
    body = made.json()
    assert body["schema"]["row_count"] == 3
    assert {c["name"] for c in body["schema"]["columns"]} == {
        "event_id",
        "temperature",
        "event_time",
    }
    assert registry.get(body["dataset_id"])["name"] == body["name"]


def test_a_snapshot_before_any_data_says_so(store):
    refused = client.post("/stream/snapshot")
    assert refused.status_code == 422 and "No stream data" in refused.json()["detail"]
