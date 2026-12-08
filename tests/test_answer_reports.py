"""Week 24: any saved answer downloads as one offline HTML file, and a recorded run leads back to
its answer."""

import json
import re

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.db import sqlite
from backend.main import app
from orchestration.tracking import mlflow_logger

client = TestClient(app, base_url="http://localhost")
RETAIL = "data/retail_sales.csv"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")


def conversation(questions):
    """Ask the questions and save the chat as the browser does."""
    frame = pd.read_csv(RETAIL).head(400)
    dataset = client.post(
        "/datasets/upload",
        files={"file": ("retail.csv", frame.to_csv(index=False).encode())},
    ).json()
    session = client.post("/sessions", json={"dataset_id": dataset["dataset_id"]}).json()
    turns = []
    for question in questions:
        body = client.post(
            f"/sessions/{session['session_id']}/message", json={"message": question}
        ).json()
        turns.append(
            {
                "question": question,
                "finding": body["finding"],
                "answer": {**body, "question": question},
            }
        )
    chat = {"id": "chat-week-24", "dataset": dataset, "turns": turns, "updated": 1.0}
    assert client.put(f"/chats/{chat['id']}", json=chat).status_code == 200
    return [t["answer"] for t in turns]


def figures(page):
    found = re.findall(r'<script type="application/json" id="fig\d+">(.*?)</script>', page, re.S)
    return [json.loads(f) for f in found]


def test_reports_for_an_eda_a_test_and_a_model(store):
    answers = conversation(
        [
            "perform eda on this dataset",
            "is there a significant difference in revenue between region",
            "predict whether an order will be returned",
        ]
    )
    assert len({a["answer_id"] for a in answers}) == 3
    for number, answer in enumerate(answers):
        response = client.get(f"/chats/report/{answer['answer_id']}")
        assert response.status_code == 200
        assert 'filename="prism-report.html"' in response.headers["content-disposition"]
        page = response.text
        assert answer["question"] in page and "Method" in page and "Validation" in page
        assert "<script src=" not in page and "<link " not in page  # nothing to fetch
        sections = answer.get("sections") or [answer]
        charts = [c for s in sections for c in s["charts"]]
        assert [f["data"] for f in figures(page)] == [c["figure"]["data"] for c in charts]
        where = client.get(f"/chats/answer/{answer['answer_id']}").json()
        assert where == {"chat_id": "chat-week-24", "turn": number}


def test_a_sql_answer_is_not_reported_as_recounted(store, monkeypatch):
    answer = {
        "answer_id": "a" * 32,
        "question": "total <b>revenue</b>",
        "tool": "run_sql_query",
        "finding": "Revenue is 10.",
        "method_citation": "One SELECT.",
        "code": "SELECT 1",
        "validation": "pass",
        "validation_note": "This checks the query, not the figures.",
        "result": {"columns": ["total"], "rows": [[10]], "row_count": 1},
        "charts": [],
    }
    chat = {
        "id": "chat-sql-one",
        "dataset": {"name": "t.csv"},
        "turns": [{"question": answer["question"], "answer": answer}],
        "updated": 1.0,
    }
    client.put(f"/chats/{chat['id']}", json=chat)
    page = client.get(f"/chats/report/{answer['answer_id']}").text
    assert "not recounted" in page and "figures" not in page.split("<h2>Result")[1][:120]
    assert "<b>revenue</b>" not in page and "&lt;b&gt;revenue" in page

    recounted = {**answer, "checks": {"checked": 2, "discrepancies": []}, "warning": "<i>Check</i>"}
    chat["turns"] = [{"question": answer["question"], "answer": recounted}]
    client.put(f"/chats/{chat['id']}", json=chat)
    page = client.get(f"/chats/report/{answer['answer_id']}").text
    assert "figures recounted" in page and "not recounted" not in page
    assert '<p class="warning">&lt;i&gt;Check&lt;/i&gt;</p>' in page


def test_unknown_or_deleted_answers(store):
    answers = conversation(["describe the data"])
    assert client.get("/chats/report/" + "0" * 32).status_code == 404
    client.delete("/chats/chat-week-24")
    assert client.get(f"/chats/answer/{answers[0]['answer_id']}").status_code == 404


def test_a_run_carries_the_answer_id_and_keeps_the_answer(store, tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(mlflow_logger, "submit", sent.append)
    answers = conversation(["describe the data"])
    runs = tmp_path / "mlflow"
    monkeypatch.setattr(mlflow_logger, "STORE", runs)
    run_id = mlflow_logger.record(sent[0], runs)
    listed = client.get("/runs").json()["runs"]
    assert listed[0]["tags"]["answer_id"] == answers[0]["answer_id"]
    kept = client.get(f"/runs/{run_id}/answer").json()
    assert kept["finding"] == answers[0]["finding"] and kept["method_citation"]
    assert client.get("/runs/nosuchrun/answer").status_code == 404


def test_applying_cleaning_steps_is_a_step_in_the_history(store, tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(mlflow_logger, "submit", sent.append)
    rows = "n,city\n1,a\n1,a\n,b\n3,c\n"
    dataset = client.post("/datasets/upload", files={"file": ("d.csv", rows.encode())}).json()
    session = client.post("/sessions", json={"dataset_id": dataset["dataset_id"]}).json()
    url = f"/sessions/{session['session_id']}"
    plan = client.post(f"{url}/message", json={"message": "clean the dataset"}).json()
    ticked = [s["id"] for s in plan["cleaning"]["steps"] if s["default_on"]]
    done = client.post(f"{url}/cleaning/{plan['plan_id']}", json={"approved": ticked}).json()
    runs = tmp_path / "mlflow"
    monkeypatch.setattr(mlflow_logger, "STORE", runs)
    mlflow_logger.record(sent[-1], runs)
    listed = client.get("/runs").json()["runs"][0]
    assert listed["tags"]["answer_id"] == done["answer_id"]
    assert listed["tags"]["tool"] == "apply_cleaning_plan"
    assert listed["params"]["query"].startswith("Apply ")
