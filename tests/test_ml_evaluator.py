"""Week 14: held-out evaluation, with figures worked out by hand."""

import numpy as np
import pandas as pd
import pytest

from backend.analytics.ml import evaluator, trainer
from backend.analytics.validation import verifier


def separable(n=200):
    rng = np.random.default_rng(1)
    y = np.arange(n) % 2
    return pd.DataFrame({"a": y + rng.normal(scale=0.3, size=n), "b": rng.normal(size=n)}), y


def test_confusion_matrix_accuracy_and_split_sizes():
    X, y = separable()
    ev = evaluator.evaluate("Logistic regression", "binary", X, y, ["no", "yes"])
    matrix = np.array(ev["confusion_matrix"])
    assert ev["n_train"] == 160 and ev["n_test"] == 40 and matrix.sum() == 40
    assert abs(ev["accuracy"] - np.trace(matrix) / 40) < 0.001
    assert matrix.sum(axis=1).tolist() == [20, 20]  # the split is stratified
    assert ev["roc_auc"] > 0.9
    for row, i in zip(ev["report"], range(2)):
        hit = matrix[i, i]
        assert row["precision"] == pytest.approx(hit / matrix[:, i].sum())
        assert row["recall"] == pytest.approx(hit / matrix[i].sum())


def test_multiclass_and_regression_figures():
    rng = np.random.default_rng(2)
    y = np.arange(300) % 3
    X = pd.DataFrame({"a": y + rng.normal(scale=0.2, size=300), "b": rng.normal(size=300)})
    ev = evaluator.evaluate("Random forest", "multiclass", X, y, ["p", "q", "r"])
    assert (
        np.array(ev["confusion_matrix"]).shape == (3, 3)
        and ev["accuracy"] > 0.9
        and ev["roc_auc"] > 0.95
    )
    v = rng.normal(size=300)
    X = pd.DataFrame({"v": v})
    ev = evaluator.evaluate("Linear regression", "regression", X, 2 * v + 1, [])
    assert ev["rmse"] < 1e-9 and ev["mae"] < 1e-9 and ev["r2"] == pytest.approx(1.0)


def test_a_mismatched_accuracy_is_caught():
    X, y = separable()
    frame = X.assign(t=np.where(y == 1, "yes", "no"))
    from backend.analytics.ml import comparator
    from backend.data.schema import typed

    frame = typed(frame)
    p = comparator.prepare(frame, "t", None, frozenset(), None)
    out = {"problem": p["problem"], "target": "t", "predictors": list(p["X"].columns)}
    out.update(
        {k: p[k] for k in ("columns", "classes", "n_used", "n_dropped")}, **comparator.compare(p)
    )
    assert verifier.verify_ml(frame, out)["status"] == "pass"
    out["evaluation"]["accuracy"] -= 0.05
    bad = verifier.verify_ml(frame, out)
    assert bad["status"] == "fail" and any(d["value"] == "accuracy" for d in bad["discrepancies"])
