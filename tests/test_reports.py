import json
import re
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.analytics.eda.report import run_full_eda
from backend.data.schema import typed, typed_table
from backend.db import sqlite
from backend.main import app
from backend.reporting.html_report import render_html
from orchestration.response import views
from tests.test_orchestration import model  # noqa: F401  (a fixture)

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"
client = TestClient(app, base_url="http://localhost")


@pytest.fixture(scope="module")
def sections():
    return views.sections(run_full_eda(typed_table(CSV)))


@pytest.fixture(scope="module")
def page(sections):
    return render_html("Prism EDA report", "retail_sales.csv", sections)


def test_the_page_is_self_contained(page):
    assert not re.search(
        r"<script[^>]+src=|<link\b|@import|url\(|https?://(?!www\.w3\.org)",
        re.sub(r"<script>.*?</script>", "", page, flags=re.S),
    )
    assert "Plotly.newPlot" in page and "showSendToCloud: false" in page
    assert (
        page.count('class="chart"')
        == len(re.findall(r'<script type="application/json"', page))
        > 10
    )
    for section in (
        "Data quality",
        "Descriptive statistics",
        "Outliers",
        "Correlation",
        "Distributions",
        "Categorical columns",
    ):
        assert f"<h2>{section}<span" in page
    assert page.count("figures checked") == 6


def test_the_figures_in_the_page_are_the_figures_of_the_report(sections, page):
    embedded = [
        json.loads(m)
        for m in re.findall(r'<script type="application/json" id="fig\d+">(.*?)</script>', page)
    ]
    drawn = [chart["figure"] for section in sections for chart in section["charts"]]
    assert embedded == drawn


def test_hostile_names_cannot_break_out():
    nasty = "</script><script>alert(1)</script><img src=x onerror=alert(2)>"
    frame = typed(
        pd.DataFrame(
            {nasty: [1.0, 2, 3, 4, 5, 6, 7, 8], "label": [nasty, "a", "a", "a", "b", "b", "b", "b"]}
        )
    )
    report = run_full_eda(frame)

    page = render_html(nasty, nasty, views.sections(report))

    assert "<img" not in page and "alert(1)</script>" not in page
    assert page.count("</script>") == page.count("<script")
    assert "&lt;/script&gt;" in page
    embedded = re.findall(r'<script type="application/json" id="fig\d+">(.*?)</script>', page)
    assert embedded and all("<" not in item and ">" not in item for item in embedded)
    assert any(
        nasty
        in json.loads(item)["layout"]["xaxis"]["title"]["text"]
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        for item in embedded
    )


def test_downloading_after_an_eda(model, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(sqlite, "STORE", tmp_path)
    upload = client.post("/datasets/upload", files={"file": (CSV.name, CSV.read_bytes())})
    session_id = client.post("/sessions", json={"dataset_id": upload.json()["dataset_id"]}).json()[
        "session_id"
    ]
    assert client.get(f"/sessions/{session_id}/report").status_code == 404
    model.tool = ("run_full_eda", {})

    body = client.post(
        f"/sessions/{session_id}/message", json={"message": "perform EDA on this dataset"}
    ).json()

    assert body["validation"] == "pass" and body["report_url"] == f"/sessions/{session_id}/report"
    assert [s["title"] for s in body["sections"]][:3] == [
        "Data quality",
        "Descriptive statistics",
        "Outliers",
    ]
    assert all(s["status"] == "pass" for s in body["sections"])
    assert body["result"]["row_count"] <= 50 and body["charts"] == []
    response = client.get(body["report_url"])
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/html")
    assert response.headers["content-disposition"] == 'attachment; filename="prism-eda-report.html"'
    assert "Plotly.newPlot" in response.text and CSV.name in response.text
    assert client.get("/sessions/nope/report").status_code == 404
