"""Week 13: regression on tables whose answers are worked out by hand, then checked by the verifier."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.analytics.charts import model_charts
from backend.analytics.stats import regression as reg
from backend.analytics.validation import verifier
from backend.data.schema import typed
from backend.db import sqlite
from backend.main import app
from orchestration.routing import route

client = TestClient(app, base_url="http://localhost")


def table(n=300, seed=0, noise=0.5):
    rng = np.random.default_rng(seed)
    x1, x2 = rng.normal(size=n), rng.normal(size=n)
    y = 3 + 2 * x1 - x2 + rng.normal(scale=noise, size=n)
    return typed(pd.DataFrame({"y": y, "x1": x1, "x2": x2}))


def test_linear_recovers_known_coefficients():
    frame = table()
    out, X, _, fitted, resid = reg.linear_regression(frame, "y")
    found = {c["name"]: c["coef"] for c in out["coefficients"]}
    assert found["const"] == pytest.approx(3, abs=0.1)
    assert found["x1"] == pytest.approx(2, abs=0.1) and found["x2"] == pytest.approx(-1, abs=0.1)
    assert out["n_used"] == 300 and out["n_dropped"] == 0
    assert verifier.verify_linear(frame, out)["status"] == "pass"
    for chart in model_charts.linear_charts(fitted, resid, X.shape[1]):
        assert verifier.verify_model_chart(frame, out, chart)["status"] == "pass"


def test_exact_fit_has_r2_one():
    x = np.arange(20.0)
    frame = typed(pd.DataFrame({"y": 1 + 2 * x, "x": x, "z": x**2}))
    out = reg.linear_regression(frame, "y")[0]
    assert out["r2"] == pytest.approx(1.0)


def test_durbin_watson_by_hand():
    frame = table(seed=2)
    out, *_, resid = reg.linear_regression(frame, "y")
    assert out["durbin_watson"] == pytest.approx(np.sum(np.diff(resid) ** 2) / np.sum(resid**2))


def test_overlapping_predictors_have_high_vif():
    rng = np.random.default_rng(1)
    x1 = rng.normal(size=200)
    frame = typed(
        pd.DataFrame(
            {"y": x1 + rng.normal(size=200), "a": x1, "b": x1 + rng.normal(scale=0.05, size=200)}
        )
    )
    out = reg.linear_regression(frame, "y")[0]
    assert all(v["high"] for v in out["vif"])
    assert "overlap strongly" in __import__(
        "orchestration.response.views", fromlist=["x"]
    )._regression_citation(out, "your local file")


def test_text_predictor_is_one_hot_with_a_baseline_and_gaps_are_dropped():
    frame = table(n=120)
    frame["g"] = ["a", "b", "c"] * 40
    frame.loc[:5, "x1"] = np.nan
    out = reg.linear_regression(typed(frame), "y")[0]
    assert out["n_dropped"] == 6 and out["n_used"] == 114
    assert out["dropped_first"] == ["g_a"] and "g_b" in out["predictors"]
    assert verifier.verify_linear(typed(frame), out)["status"] == "pass"


def test_unusable_columns_are_left_out_and_reported():
    frame = table(n=60)
    frame["const"] = 1
    frame["id"] = range(60)
    out = reg.linear_regression(typed(frame), "y")[0]
    reasons = {e["column"]: e["reason"] for e in out["excluded"]}
    assert "const" in reasons and "id" in reasons
    out = reg.linear_regression(typed(frame), "y", derived=frozenset({"x2"}))[0]
    assert "x2" not in out["predictors"]


def test_refusals():
    frame = table(n=60)
    with pytest.raises(ValueError, match="not a numeric"):
        reg.linear_regression(typed(frame.assign(t=["u", "v"] * 30)), "t")
    with pytest.raises(ValueError, match="too few"):
        reg.linear_regression(frame.head(3), "y")
    with pytest.raises(ValueError, match="no column"):
        reg.linear_regression(frame, "nope")


def logistic_table(seed=0, n=400):
    rng = np.random.default_rng(seed)
    x1, x2 = rng.normal(size=n), rng.normal(size=n)
    p = 1 / (1 + np.exp(-(0.5 + 1.0 * x1 - 0.8 * x2)))
    return typed(pd.DataFrame({"won": rng.random(n) < p, "x1": x1, "x2": x2}))


def test_logistic_odds_ratios_and_verifier():
    frame = logistic_table(n=4000)
    out = reg.logistic_regression(frame, "won")[0]
    ratio = {c["name"]: c["odds_ratio"] for c in out["coefficients"]}
    assert ratio["x1"] == pytest.approx(np.exp(1.0), rel=0.2)
    assert ratio["x2"] == pytest.approx(np.exp(-0.8), rel=0.2)
    assert out["in_sample"] and out["classes"] == ["False", "True"]
    assert sum(map(sum, out["confusion_matrix"])) == 4000
    assert verifier.verify_logistic(frame, out)["status"] == "pass"


def test_perfect_separation_and_rare_class_are_refused():
    x = np.arange(40.0)
    with pytest.raises(ValueError, match="separated perfectly"):
        reg.logistic_regression(typed(pd.DataFrame({"t": x > 20, "x": x})), "t")
    rare = logistic_table().assign(won=[True] * 3 + [False] * 397)
    with pytest.raises(ValueError, match="at least 5"):
        reg.logistic_regression(typed(rare), "won")


def test_a_wrong_coefficient_is_caught():
    frame = table()
    out = reg.linear_regression(frame, "y")[0]
    out["coefficients"][1]["coef"] += 0.01
    assert verifier.verify_linear(frame, out)["status"] == "fail"


def test_phrases_route():
    schema = {
        "columns": [
            {"name": "price", "type": "numeric"},
            {"name": "area", "type": "numeric"},
            {"name": "sold", "type": "boolean"},
        ]
    }
    assert route("what factors affect price?", schema) == ("run_regression", {"target": "price"})
    assert route("which columns predict sold", schema) == ("run_regression", {"target": "sold"})
    assert route("run a linear regression of price", schema) == (
        "run_regression",
        {"target": "price"},
    )
    assert route("run a linear regression of sold", schema) is None
    assert route("run a logistic regression for sold", schema) == (
        "run_regression",
        {"target": "sold"},
    )


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite, "STORE", tmp_path / "store")


def ask(frame, question):
    made = client.post(
        "/datasets/upload", files={"file": ("t.csv", frame.to_csv(index=False).encode())}
    )
    session = client.post("/sessions", json={"dataset_id": made.json()["dataset_id"]}).json()[
        "session_id"
    ]
    return client.post(f"/sessions/{session}/message", json={"message": question}).json()


def test_linear_through_the_api(store):
    body = ask(table(), "what factors affect y")
    assert body["tool"] == "run_regression" and body["validation"] == "pass"
    assert body["finding_by_rule"] and "R²" in body["finding"] and "n=300" in body["finding"]
    assert "Durbin-Watson" in body["method_citation"] and "statsmodels" in body["method_citation"]
    assert [c["kind"] for c in body["charts"]] == ["residuals", "qq", "scale_location"]
    assert "sm.OLS" in body["code"]


def test_logistic_through_the_api(store):
    body = ask(logistic_table().astype({"won": str}), "which columns predict won")
    assert body["tool"] == "run_regression" and body["validation"] == "pass"
    assert "in-sample" in body["method_citation"] or "same rows" in body["method_citation"]
    assert "sm.Logit" in body["code"]


def test_logistic_on_columns_of_very_different_size_still_passes_its_check():
    import numpy as np
    import pandas as pd

    from backend.analytics.stats import regression as reg
    from backend.analytics.validation import verifier

    rng = np.random.default_rng(3)
    n = 3000
    units = rng.integers(1, 40, n).astype(float)
    price = rng.uniform(5, 100, n)
    frame = pd.DataFrame(
        {
            "units": units,
            "price": price,
            "revenue": units * price * rng.uniform(0.8, 1.0, n),  # nearly collinear, ~1000x larger
            "returned": rng.random(n) < 1 / (1 + np.exp(-(-2 + 0.0003 * units * price))),
        }
    )
    out, *_ = reg.logistic_regression(frame, "returned", None, frozenset())
    assert verifier.verify_logistic(frame, out)["status"] == "pass"
