"""Week 15: feature importance, on tables where the answer is known by construction."""

import numpy as np
import pandas as pd
import pytest

from backend.analytics.ml import evaluator, importance
from backend.analytics.validation import verifier


def table(n=600, seed=0):
    rng = np.random.default_rng(seed)
    signal, noise = rng.normal(size=n), rng.normal(size=n)
    y = (signal + 0.2 * rng.normal(size=n) > 0).astype(int)
    return pd.DataFrame({"signal": signal * 100, "noise": noise}), y  # unequal scales on purpose


@pytest.mark.parametrize("name", ["Logistic regression", "Random forest", "XGBoost"])
def test_the_informative_column_ranks_first_and_scores_sum_to_one(name):
    X, y = table()
    model, Xtr, *_ = evaluator.fit_holdout(name, "binary", X, y)
    found = importance.importances(name, model, Xtr)
    assert found["items"][0]["feature"] == "signal"
    assert sum(i["value"] for i in found["items"]) == pytest.approx(1.0)
    assert found["method"] and found["description"]


def test_linear_importance_is_scale_free():
    rng = np.random.default_rng(1)
    a, b = rng.normal(size=400), rng.normal(size=400)
    X = pd.DataFrame({"a_in_cm": a * 1000, "b": b})
    y = a + 0.1 * b  # a matters ten times more, whatever the unit
    model, Xtr, *_ = evaluator.fit_holdout("Linear regression", "regression", X, y)
    items = {
        i["feature"]: i["value"]
        for i in importance.importances("Linear regression", model, Xtr)["items"]
    }
    assert items["a_in_cm"] / items["b"] == pytest.approx(10, rel=0.25)


@pytest.mark.parametrize("name", ["Logistic regression", "Random forest", "XGBoost"])
def test_the_second_way_of_computing_agrees(name):
    X, y = table()
    model, Xtr, _, ytr, *_ = evaluator.fit_holdout(name, "binary", X, y)
    ours = np.array(
        [
            i["value"]
            for i in sorted(
                importance.importances(name, model, Xtr)["items"],
                key=lambda i: list(Xtr.columns).index(i["feature"]),
            )
        ]
    )
    theirs = verifier._own_importance(importance.family(name), model, Xtr, ytr)
    assert np.allclose(ours, theirs, atol=1e-5)
