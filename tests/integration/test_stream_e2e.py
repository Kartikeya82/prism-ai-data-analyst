"""Producer -> Kafka -> Spark consumer -> Delta -> Prism, with real containers.

Needs Docker and the consumer image (docker compose --profile stream build consumer).
Run it with:  pytest -m integration
"""

import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mlflow import MlflowClient

from backend.data import stream
from backend.db import sqlite
from backend.main import app
from orchestration.tracking import mlflow_logger as logger

ROOT = Path(__file__).resolve().parents[2]
EVENTS = 40
pytestmark = pytest.mark.integration


def compose(*args, env=None, check=True):
    return subprocess.run(
        ["docker", "compose", *args],
        cwd=ROOT,
        env={**os.environ, **(env or {})},
        check=check,
        capture_output=True,
        text=True,
        timeout=300,
    )


@pytest.fixture(scope="module")
def running(tmp_path_factory):
    if (
        not shutil.which("docker")
        or subprocess.run(["docker", "info"], capture_output=True).returncode
    ):
        pytest.skip("Docker is not running")
    root = tmp_path_factory.mktemp("prism")
    folder = root / "stream"
    folder.mkdir()
    topic = f"e2e-{uuid.uuid4().hex[:8]}"
    env = {"STREAM_DIR": folder.as_posix(), "STREAM_TOPIC": topic, "BATCH_SECONDS": "5"}
    compose("up", "-d", "--wait", "kafka")
    compose("--profile", "stream", "rm", "-sf", "consumer", check=False)
    compose("--profile", "stream", "up", "-d", "consumer", env=env)
    yield root, topic
    compose("--profile", "stream", "rm", "-sf", "consumer", env=env, check=False)
    compose(
        "exec",
        "-T",
        "kafka",
        "kafka-topics",
        "--bootstrap-server",
        "localhost:9092",
        "--delete",
        "--topic",
        topic,
        check=False,
    )


def test_events_reach_prism_through_kafka_spark_and_delta(running, monkeypatch, tmp_path):
    root, topic = running
    monkeypatch.setattr(sqlite, "STORE", root)
    sent = subprocess.run(
        [
            sys.executable,
            "-m",
            "streaming.kafka_producer",
            "--kind",
            "sensor",
            "--count",
            str(EVENTS),
            "--rate",
            "0",
            "--drift-after",
            "25",
            "--topic",
            topic,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert sent.returncode == 0, sent.stdout + sent.stderr

    deadline = time.monotonic() + 180
    while time.monotonic() < deadline and stream.summary()["total_rows"] < EVENTS:
        time.sleep(2)
    client = TestClient(app, base_url="http://localhost")
    body = client.get("/stream/summary").json()
    assert body["total_rows"] == EVENTS and body["delta_ready"]
    assert body["schema_drift"] and body["new_fields"] == ["firmware"]

    assert stream.log_new_batches(tmp_path / "mlflow") == body["total_batches"]
    mlflow = MlflowClient(tracking_uri=logger.uri(tmp_path / "mlflow"))
    runs = mlflow.search_runs([mlflow.get_experiment_by_name("prism-stream").experiment_id])
    assert sum(r.data.metrics["row_count"] for r in runs) == EVENTS
    assert any(r.data.tags["prism.schema_drift"] == "true" for r in runs)

    made = client.post("/stream/snapshot")
    assert made.status_code == 201 and made.json()["schema"]["row_count"] == EVENTS
