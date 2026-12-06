"""Week 15: SHAP values add up, and `explain_model` answers with charts that were all checked."""

import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.analytics.ml import evaluator, shap_explainer
from backend.data.schema import typed
from backend.db import sqlite
from backend.main import app
from orchestration.tools import ml_tools

client = TestClient(app, base_url="http://localhost")


def xor(n=900, seed=0):
    rng = np.random.default_rng(seed)
    a, b, c = rng.normal(size=(3, n))
    return typed(pd.DataFrame({"hit": (a * b) > 0, "a": a, "b": b, "c": c}))


def saved(frame) -> str:
    path = Path(tempfile.mkdtemp()) / "d.parquet"
    frame.to_parquet(path)
    return str(path)


@pytest.mark.parametrize("name", ["Logistic regression", "Random forest", "XGBoost"])
@pytest.mark.parametrize("problem", ["binary", "multiclass", "regression"])
def test_values_add_up_to_the_model_output(name, problem):
    rng = np.random.default_rng(3)
    X = pd.DataFrame(rng.normal(size=(300, 3)), columns=list("abc"))
    y = {
        "binary": (X.a > 0).astype(int).to_numpy(),
        "multiclass": np.digitize(X.a, [-0.4, 0.4]),
        "regression": X.a.to_numpy() + X.b.to_numpy(),
    }[problem]
    if problem == "regression" and name == "Logistic regression":
        pytest.skip("not in the regressor menu")
    if problem != "regression" and name == "Linear regression":
        pytest.skip()
    model, Xtr, Xte, *_ = evaluator.fit_holdout(name, problem, X, y)
    k = {"binary": 2, "multiclass": 3, "regression": 0}[problem]
    found = shap_explainer.explain(name, problem, model, Xtr, shap_explainer.sample(Xte), k)
    gap = np.abs(found["base"][None, :] + found["values"].sum(axis=1) - found["output"]).max()
    assert gap < 1e-3


def test_explain_when_a_forest_or_boosting_wins_is_fully_verified():
    out = ml_tools._explain({"path": saved(xor())}, "hit", None, None, [])
    assert out["best"] in ("Random forest", "XGBoost")  # logistic regression cannot learn a product
    assert out["validation"]["status"] == "pass", out["validation"]["discrepancies"]
    assert {i["feature"] for i in out["shap"]["mean_abs"][:2]} == {"a", "b"}
    kinds = [c["kind"] for c in out["charts"]]
    assert kinds == [
        "importance",
        "shap_bar",
        "shap_beeswarm",
        "shap_force",
        "confusion",
        "roc",
        "comparison",
    ]
    assert all(c["validation"]["status"] == "pass" for c in out["charts"])
    assert out["shap"]["method"] == "TreeExplainer"


def test_a_wrong_importance_or_shap_value_is_caught():
    from backend.analytics.validation import verifier

    frame = xor()
    path = saved(frame)
    out = ml_tools._explain({"path": path}, "hit", None, None, [])
    out["importance"]["items"][0]["value"] += 0.05
    out["shap"]["row"]["prediction"] += 0.5
    ml = out["validation"]
    assert ml["status"] == "pass"  # the verdict recorded when it was made
    from backend.analytics.ml import comparator

    # Verifying again, with the altered output, must fail.
    prepared = comparator.prepare(frame, "hit", None, frozenset(), None)
    model, Xtr, Xte, ytr, yte, guess = evaluator.fit_holdout(
        out["best"], "binary", prepared["X"], prepared["y"]
    )
    sample = shap_explainer.sample(Xte)
    found = shap_explainer.explain(out["best"], "binary", model, Xtr, sample, 2)
    art = {"values": found["values"], "base": found["base"], "idx": 0, "charts": []}
    verdict, _ = verifier.verify_explain(frame, out, art)
    assert verdict["status"] == "fail"
    assert any(d["value"].startswith("importance.") for d in verdict["discrepancies"])
    assert any(d["value"] == "shap.row_prediction" for d in verdict["discrepancies"])


def test_regression_gets_actual_against_predicted_and_residuals():
    rng = np.random.default_rng(2)
    frame = typed(
        pd.DataFrame({"y": rng.normal(size=400), "x": rng.normal(size=400)}).assign(
            y=lambda d: 2 * d.x + d.y * 0.1
        )
    )
    out = ml_tools._explain({"path": saved(frame)}, "y", None, None, [])
    assert [c["kind"] for c in out["charts"]][-3:] == [
        "actual_vs_predicted",
        "residuals",
        "comparison",
    ]
    assert out["validation"]["status"] == "pass" and all(
        c["validation"]["status"] == "pass" for c in out["charts"]
    )


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")


def test_explain_the_best_model_through_the_api(store):
    frame = xor().rename(columns={"hit": "returned"})
    made = client.post(
        "/datasets/upload", files={"file": ("t.csv", frame.to_csv(index=False).encode())}
    )
    session = client.post("/sessions", json={"dataset_id": made.json()["dataset_id"]}).json()[
        "session_id"
    ]
    ask = lambda q: client.post(f"/sessions/{session}/message", json={"message": q}).json()
    early = client.post("/sessions", json={"dataset_id": made.json()["dataset_id"]}).json()[
        "session_id"
    ]
    nothing = client.post(
        f"/sessions/{early}/message", json={"message": "explain the best model"}
    ).json()
    assert nothing["validation"] == "fail" and "no model to explain" in nothing["finding"]
    assert ask("predict returned")["tool"] == "compare_models"
    body = ask("explain the best model")
    assert body["tool"] == "explain_model" and body["validation"] == "pass"
    assert (
        "Feature importances are computed as" in body["method_citation"]
        and "SHAP" in body["method_citation"]
    )
    assert "importance" in [c["kind"] for c in body["charts"]] and "shap_beeswarm" in [
        c["kind"] for c in body["charts"]
    ]
    assert body["finding_by_rule"] and body["code"] and "shap" in body["code"]
