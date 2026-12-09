"""Checks a classifier trained on Spark. Independent of MLlib: the arithmetic is redone with numpy,
and scikit-learn fits the same kind of model on a sample of the file with its own held-out split.
The two held-out accuracies must agree within TOLERANCE; this is a different engine and a smaller
table, so it is a sanity check on the result, not a replay."""

import numpy as np
import pandas as pd

from backend.analytics.ml import comparator, trainer
from backend.analytics.validation.verifier import _verdict

TOLERANCE = 0.03


def verify_spark_classifier(sample: pd.DataFrame, output: dict) -> dict:
    ev = output["evaluation"]
    matrix = np.array(ev["confusion_matrix"])
    checks = [("n_test", ev["n_test"], int(matrix.sum()))]
    for item in output["models"]:
        scores, name = item["fold_scores"], item["name"]
        checks += [
            (f"{name}.cv_mean", item["cv_mean"], float(np.mean(scores)), 1e-12),
            (f"{name}.cv_std", item["cv_std"], float(np.std(scores)), 1e-12),
            (f"{name}.folds", len(scores), 5),
        ]
    best = max(output["models"], key=lambda m: m["cv_mean"])
    checks += [
        ("best_model", output["best"], best["name"]),
        ("accuracy", ev["accuracy"], float(np.trace(matrix) / matrix.sum()), 1e-12),
        ("support", [r["support"] for r in ev["report"]], matrix.sum(axis=1).tolist()),
    ]
    prepared = comparator.prepare(
        sample, output["target"], output["predictors"], frozenset(), "classification"
    )
    X, y, problem = prepared["X"], prepared["y"], prepared["problem"]
    if prepared["classes"] == output["classes"]:
        X_train, X_test, y_train, y_test = trainer.holdout(X, y, problem)
        model = trainer.make(output["best"], problem).fit(X_train, y_train)
        theirs = float((model.predict(X_test) == y_test).mean())
        checks += [
            ("holdout_accuracy_vs_scikit-learn", ev["accuracy"], theirs, TOLERANCE),
            ("baseline_vs_sample", output["baseline"], comparator.baseline(problem, y), 0.02),
        ]
    else:  # the sample missed a rare class: the classes themselves are checked instead
        checks.append(
            ("classes_in_sample", set(prepared["classes"]) <= set(output["classes"]), True)
        )
    return _verdict(checks)
