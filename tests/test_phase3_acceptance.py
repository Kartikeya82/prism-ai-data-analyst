"""Week 16: upload, clean, encode, scale, predict, explain, on three datasets, through the API.
The only manual step is ticking the cleaning steps, which the test does as the default boxes."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.db import sqlite
from backend.main import app

client = TestClient(app, base_url="http://localhost")
RETAIL = Path(__file__).parent.parent / "data" / "retail_sales.csv"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")


def medical(n=2000, seed=0) -> pd.DataFrame:
    """About 6 % of patients have the disease; some values are missing and some rows repeat."""
    rng = np.random.default_rng(seed)
    age, bmi, glucose = rng.normal(55, 12, n), rng.normal(27, 4, n), rng.normal(100, 18, n)
    logit = -5.2 + 0.03 * (age - 55) + 0.06 * (bmi - 27) + 0.05 * (glucose - 100)
    frame = pd.DataFrame(
        {
            "age": age.round(0),
            "bmi": bmi.round(1),
            "glucose": glucose.round(0),
            "smoker": rng.choice(["yes", "no"], n, p=[0.25, 0.75]),
            "disease": rng.random(n) < 1 / (1 + np.exp(-logit)),
        }
    )
    frame.loc[rng.choice(n, 60, replace=False), "bmi"] = np.nan
    return pd.concat([frame, frame.head(25)], ignore_index=True)


def housing(n=1500, seed=1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    area, rooms = rng.normal(120, 30, n), rng.integers(1, 7, n)
    city = rng.choice(["Leeds", "York", "Hull"], n)
    price = (
        1500 * area + 8000 * rooms + np.where(city == "York", 20000, 0) + rng.normal(0, 15000, n)
    )
    frame = pd.DataFrame(
        {"area": area.round(1), "rooms": rooms, "city": city, "price": price.round(0)}
    )
    frame.loc[rng.choice(n, 40, replace=False), "area"] = np.nan
    return frame


class Flow:
    def __init__(self, frame: pd.DataFrame):
        made = client.post(
            "/datasets/upload", files={"file": ("d.csv", frame.to_csv(index=False).encode())}
        )
        self.session = client.post(
            "/sessions", json={"dataset_id": made.json()["dataset_id"]}
        ).json()["session_id"]
        self.answers = []

    def ask(self, text: str) -> dict:
        response = client.post(f"/sessions/{self.session}/message", json={"message": text})
        assert response.status_code == 200, response.text
        body = response.json()
        self.answers.append(body)
        return body

    def approve(self, body: dict) -> dict:
        if not body.get("plan_id") or not body["cleaning"]["steps"]:
            return body
        ticked = [s["id"] for s in body["cleaning"]["steps"] if s["default_on"]]
        done = client.post(
            f"/sessions/{self.session}/cleaning/{body['plan_id']}", json={"approved": ticked}
        )
        assert done.status_code == 200, done.text
        assert done.json()["validation"] == "pass"
        return done.json()

    def run(self, predict: str) -> dict:
        self.approve(self.ask("clean the dataset"))
        self.approve(self.ask("encode the categorical columns"))
        self.approve(self.ask("scale the numeric columns"))
        self.ask(predict)
        return self.ask("explain the best model")


def check_every_response(flow: Flow) -> None:
    """Finding, method citation, code and a validation indicator, none of them failed."""
    for body in flow.answers:
        assert body["finding"] and body["method_citation"] and body["code"], body["tool"]
        assert body["validation"] in ("pass", "warn"), (body["tool"], body["validation_note"])
        assert all(c.get("figure") for c in body["charts"])


def test_retail_flow(store):
    flow = Flow(pd.read_csv(RETAIL))
    explained = flow.run("predict whether an order will be returned")
    assert flow.answers[-2]["tool"] == "compare_models" and explained["tool"] == "explain_model"
    assert "binary classification" in flow.answers[-2]["method_citation"]
    assert explained["validation"] == "pass" and len(explained["charts"]) >= 6
    check_every_response(flow)


def test_retail_clusters(store):
    flow = Flow(pd.read_csv(RETAIL))
    found = flow.ask("find clusters in the data")
    assert found["tool"] == "cluster_data" and found["validation"] == "pass"
    assert [c["kind"] for c in found["charts"]] == ["clusters", "silhouette"]
    assert "silhouette" in found["method_citation"]
    check_every_response(flow)


def test_medical_flow_with_class_imbalance(store):
    flow = Flow(medical())
    explained = flow.run("predict disease")
    comparison = flow.answers[-2]
    assert comparison["tool"] == "compare_models" and comparison["validation"] == "pass"
    # With 94 % healthy patients, accuracy alone is nearly 0.94: the answer must say how it compares.
    assert (
        "always guessing" in comparison["method_citation"]
        or "no better than" in comparison["method_citation"]
        or "CV accuracy" in comparison["method_citation"]
    )
    assert explained["validation"] == "pass"
    check_every_response(flow)


def test_regression_flow(store):
    flow = Flow(housing())
    explained = flow.run("predict price")
    comparison = flow.answers[-2]
    assert "regression" in comparison["method_citation"] and "RMSE" in comparison["method_citation"]
    assert explained["validation"] == "pass"
    assert {c["kind"] for c in explained["charts"]} >= {
        "actual_vs_predicted",
        "residuals",
        "shap_beeswarm",
    }
    check_every_response(flow)
