"""Week 14: problem detection, cross-validation and model choice on tables built to have a known answer."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.analytics.ml import comparator, problem_detector, trainer
from backend.analytics.validation import verifier
from backend.data.schema import typed
from backend.db import sqlite
from backend.main import app
from orchestration.routing import route
from orchestration.tools import ml_tools

client = TestClient(app, base_url="http://localhost")


def table(n=600, seed=0, signal=2.0):
    rng = np.random.default_rng(seed)
    x1, x2 = rng.normal(size=n), rng.normal(size=n)
    won = (signal * x1 + rng.normal(size=n)) > 0
    return typed(
        pd.DataFrame({"won": won, "x1": x1, "x2": x2, "price": 3 * x1 + x2 + rng.normal(size=n)})
    )


def test_problem_types_by_rule():
    f = typed(
        pd.DataFrame(
            {
                "flag": [True, False] * 20,
                "two": ["a", "b"] * 20,
                "three": ["a", "b", "c", "a"] * 10,
                "many": [f"k{i}" for i in range(40)],
                "money": np.linspace(0.5, 99.5, 40),
                "stars": [1, 2, 3, 4] * 10,
                "year": list(range(1980, 2020)),
            }
        )
    )
    assert problem_detector.detect(f, "flag") == "binary"
    assert problem_detector.detect(f, "two") == "binary"
    assert problem_detector.detect(f, "three") == "multiclass"
    assert problem_detector.detect(f, "money") == "regression"
    assert (
        problem_detector.detect(f, "year") == "regression"
    )  # 40 whole values: too many to be classes
    with pytest.raises(ValueError, match="classify stars"):
        problem_detector.detect(f, "stars")  # whole numbers, 4 values: ask
    assert problem_detector.detect(f, "stars", "classification") == "multiclass"
    assert problem_detector.detect(f, "stars", "regression") == "regression"
    with pytest.raises(ValueError, match="at most 10"):
        problem_detector.detect(f, "many")


def test_cross_validation_is_five_stratified_folds_and_repeatable():
    p = comparator.prepare(table(), "won", None, frozenset(), None)
    a = trainer.train_classifier("Random forest", p["X"], p["y"])
    b = trainer.train_classifier("Random forest", p["X"], p["y"])
    assert len(a["fold_scores"]) == 5 and a["fold_scores"] == b["fold_scores"]
    assert a["cv_mean"] == pytest.approx(np.mean(a["fold_scores"]))
    folds = list(trainer.folds("binary").split(p["X"], p["y"]))
    share = p["y"].mean()
    assert all(abs(p["y"][test].mean() - share) < 0.02 for _, test in folds)


def test_comparison_picks_the_best_and_is_verified():
    frame = table()
    p = comparator.prepare(frame, "won", None, frozenset(), None)
    out = {"problem": p["problem"], "target": "won", "predictors": list(p["X"].columns)}
    out.update(
        {k: p[k] for k in ("columns", "classes", "n_used", "n_dropped")}, **comparator.compare(p)
    )
    assert [m["name"] for m in out["models"]] == trainer.CLASSIFIERS
    assert out["best"] == max(out["models"], key=lambda m: m["cv_mean"])["name"]
    assert not out["no_better_than_baseline"] and out["evaluation"]["accuracy"] > 0.7
    verdict = verifier.verify_ml(frame, out)
    assert verdict["status"] == "pass", verdict["discrepancies"]


def test_noise_is_flagged_as_no_better_than_guessing():
    frame = table(signal=0.0, n=400)
    p = comparator.prepare(frame, "won", ["x2"], frozenset(), None)
    assert comparator.compare(p)["no_better_than_baseline"]


def test_regression_uses_rmse_and_the_linear_model_wins_on_a_linear_target():
    frame = table().drop(columns=["won"])
    p = comparator.prepare(frame, "price", None, frozenset(), None)
    out = comparator.compare(p)
    assert p["problem"] == "regression" and out["metric"] == "rmse"
    assert out["best"] == "Linear regression" and out["evaluation"]["rmse"] < out["baseline"]


def test_rare_classes_and_too_many_rows():
    rare = table().assign(won=["a"] * 3 + ["b"] * 597)
    with pytest.raises(ValueError, match="at least 5"):
        comparator.compare(comparator.prepare(typed(rare), "won", None, frozenset(), None))
    big = pd.DataFrame({"x": np.arange(30_000.0), "y": np.arange(30_000) % 2})
    X, y, sampled = trainer.cap(big[["x"]], big["y"].to_numpy(), "binary")
    assert sampled and len(X) == 20_000 and abs(y.mean() - 0.5) < 0.01


def test_a_wrong_cv_score_is_caught():
    frame = table(n=300)
    out = ml_tools._train({"path": _save(frame)}, "won", None, None, None, [])
    assert out["validation"]["status"] == "pass"
    out["models"][0]["fold_scores"][0] += 0.05
    assert verifier.verify_ml(frame, out)["status"] == "fail"


def _save(frame, name="m.parquet"):
    import tempfile
    from pathlib import Path

    path = Path(tempfile.mkdtemp()) / name
    frame.to_parquet(path)
    return str(path)


def test_phrases_route():
    schema = {
        "columns": [
            {"name": "returned", "type": "boolean"},
            {"name": "revenue", "type": "numeric"},
            {"name": "stars", "type": "numeric"},
        ]
    }
    assert route("predict whether an order will be returned", schema) == (
        "compare_models",
        {"target": "returned"},
    )
    assert route("predict revenue", schema) == ("compare_models", {"target": "revenue"})
    assert route("classify stars", schema) == (
        "compare_models",
        {"target": "stars", "task": "classification"},
    )
    assert route("predict stars as a number", schema) == (
        "compare_models",
        {"target": "stars", "task": "regression"},
    )
    assert route("which model predicts revenue best", schema) == (
        "compare_models",
        {"target": "revenue"},
    )
    assert route("what factors predict revenue", schema) == (
        "run_regression",
        {"target": "revenue"},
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


def test_predict_through_the_api(store):
    body = ask(
        table().drop(columns=["price"]).rename(columns={"won": "returned"}),
        "predict whether an order will be returned",
    )
    assert body["tool"] == "compare_models" and body["validation"] == "pass"
    assert (
        "binary classification" in body["method_citation"]
        and "I selected" in body["method_citation"]
    )
    assert "also evaluated; see the comparison table" in body["method_citation"]
    assert [c["kind"] for c in body["charts"]] == ["comparison"]
    assert body["finding_by_rule"] and "n=600" in body["finding"]
