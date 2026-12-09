"""The full report explains itself: a rule-written note under each section, and an optional
plain-English summary from the model that may not add a figure."""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.db import sqlite
from backend.main import app
from orchestration.response import plain, views
from orchestration.tools import eda_tools

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"


@pytest.fixture(scope="module")
def sections():
    return views.sections(eda_tools._full({"path": str(CSV)}, "iqr"))


def test_every_section_has_a_note_in_plain_words(sections):
    assert [s["title"] for s in sections] == [
        "Data quality",
        "Descriptive statistics",
        "Outliers",
        "Correlation",
        "Distributions",
        "Categorical columns",
    ]
    for section in sections:
        assert section["meaning"] and len(section["meaning"]) < 400
        assert not re.search(
            r"\b(because|causes?d?|should|must)\b", section["meaning"].replace("causing", ""), re.I
        )


def test_the_notes_state_the_figures_of_their_section(sections):
    notes = {s["title"]: s["meaning"] for s in sections}
    assert "500 of 50,000 rows repeat" in notes["Data quality"]
    assert (
        "r = 0.90" in notes["Correlation"] and "not the same as one causing" in notes["Correlation"]
    )
    assert "947" in notes["Outliers"] and "revenue" in notes["Outliers"]
    assert "long tail of unusually large values in revenue" in notes["Distributions"]
    assert "93.1%" in notes["Categorical columns"]


@pytest.fixture
def report(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    client = TestClient(app, base_url="http://localhost")
    upload = client.post("/datasets/upload", files={"file": (CSV.name, CSV.read_bytes())})
    session = client.post("/sessions", json={"dataset_id": upload.json()["dataset_id"]}).json()[
        "session_id"
    ]
    answer = client.post(f"/sessions/{session}/message", json={"message": "generate a report"})
    assert answer.status_code == 200, answer.text
    return client, session, answer.json()


def _says(monkeypatch, text):
    monkeypatch.setattr(
        plain, "complete", lambda messages, tools, tier: {"content": text, "tool_calls": []}
    )


def test_a_report_request_runs_the_eda_and_carries_the_notes(report):
    _, _, answer = report
    assert answer["tool"] == "run_full_eda" and answer["finding_by_rule"]
    assert all(s["meaning"] for s in answer["sections"])


def test_the_summary_is_kept_and_put_in_the_download(report, monkeypatch):
    client, session, answer = report
    _says(
        monkeypatch,
        "Units sold and revenue go together strongly (r = 0.90), and a few orders are unusually large.",
    )
    got = client.post(answer["report_url"] + "/summary")
    assert got.status_code == 200 and "go together" in got.json()["summary"]
    page = client.get(answer["report_url"]).text
    assert "In plain English" in page and "go together strongly" in page
    assert "What this means." in page and "reworded by the model" in page


def test_a_summary_with_a_new_figure_is_refused_and_the_download_has_none(report, monkeypatch):
    client, _, answer = report
    _says(monkeypatch, "Sales are up 35% and revenue goes with units sold.")
    got = client.post(answer["report_url"] + "/summary")
    assert got.status_code == 502 and "stays within" in got.json()["detail"]
    assert "In plain English" not in client.get(answer["report_url"]).text


def test_the_model_sees_the_notes_and_not_the_data(report, monkeypatch):
    client, _, answer = report
    seen = []
    monkeypatch.setattr(
        plain,
        "complete",
        lambda m, t, tier: seen.append(m) or {"content": "Fine.", "tool_calls": []},
    )
    client.post(answer["report_url"] + "/summary")
    text = seen[0][1]["content"]
    assert "Correlation:" in text and "rows" in text
    assert "retail_sales" not in text and len(text) < 3000
