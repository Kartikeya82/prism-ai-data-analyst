"""Week 25: demo flow 1, the questions of docs/demo-script.md on the demo file, through the API.
Flow 2 is covered by test_folder_watcher.py and flow 3 by tests/integration/test_stream_e2e.py."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.db import sqlite
from backend.main import app

client = TestClient(app, base_url="http://localhost")
DEMO = Path(__file__).parent.parent / "data" / "demo_orders.csv"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")


def test_csv_to_report(store):
    dataset = client.post("/datasets/upload", files={"file": (DEMO.name, DEMO.read_bytes())}).json()
    session = client.post("/sessions", json={"dataset_id": dataset["dataset_id"]}).json()
    answers = []
    for question in (
        "perform EDA on this dataset",
        "show the correlation matrix",
        "predict whether an order will be returned",
        "explain the best model",
    ):
        body = client.post(
            f"/sessions/{session['session_id']}/message", json={"message": question}
        ).json()
        assert body["validation"] == "pass", (question, body.get("finding"))
        answers.append({**body, "question": question})
    model, explained = answers[2], answers[3]
    # The demo needs a model that really finds the pattern built into the file.
    assert "no better than guessing" not in model["finding"]
    assert "discount_pct" in explained["finding"] and "units_sold" in explained["finding"]
    chat = {
        "id": "chat-demo-flow",
        "dataset": dataset,
        "turns": [{"question": a["question"], "answer": a} for a in answers],
        "updated": 1.0,
    }
    client.put(f"/chats/{chat['id']}", json=chat)
    report = client.get(f"/chats/report/{explained['answer_id']}")
    assert report.status_code == 200 and "Random forest" in report.text
