"""Runs the whole menu, picks the best by cross-validation score and evaluates it on held-out rows."""

import numpy as np
import pandas as pd

from backend.analytics.ml import evaluator
from backend.analytics.ml import features as feat
from backend.analytics.ml import problem_detector, trainer

BASELINE_MARGIN = 0.01


def prepare(
    frame: pd.DataFrame, target: str, features, derived: frozenset, task: str | None
) -> dict:
    """The problem, the numeric table and the encoded target, with the rows and columns that were
    left out. The cap on rows is applied last and stated."""
    problem = problem_detector.detect(frame, target, task)
    columns, excluded = feat.select(frame, target, features, derived)
    d = feat.design(frame, target, columns)
    X, labels = d["X"], d["y"]
    if problem == "regression":
        y, classes = labels.to_numpy(dtype=float), []
    else:
        text = labels.astype(str).to_numpy()
        classes = sorted(np.unique(text).tolist())
        y = np.searchsorted(classes, text)
    n_used = len(X)
    if len(X) <= len(X.columns) + 1:
        raise ValueError(f"{len(X)} rows are too few for {len(X.columns)} predictors.")
    X, y, sampled = trainer.cap(X, y, problem)
    return {
        "problem": problem,
        "columns": columns,
        "X": X,
        "y": y,
        "classes": classes,
        "n_rows": n_used,
        "n_used": len(X),
        "sampled": sampled,
        "n_dropped": d["n_dropped"],
        "dropped_first": d["dropped_first"],
        "dropped_rows_warning": feat.dropped_warning(d["n_dropped"], len(frame)),
        "excluded": excluded + d["excluded"],
    }


def baseline(problem: str, y: np.ndarray) -> float:
    """What guessing the most common class (accuracy) or the mean (RMSE) scores."""
    if problem == "regression":
        return float(np.sqrt(np.mean((y - y.mean()) ** 2)))
    return float(np.bincount(y).max() / len(y))


def compare(prepared: dict, models: list[str] | None = None) -> dict:
    problem, X, y = prepared["problem"], prepared["X"], prepared["y"]
    menu = trainer.REGRESSORS if problem == "regression" else trainer.CLASSIFIERS
    names = models or menu
    if problem != "regression":
        trainer.check_classes(y)
    results = [trainer.cross_validate(name, problem, X, y) for name in names]
    lower_is_better = problem == "regression"
    best = (min if lower_is_better else max)(results, key=lambda r: r["cv_mean"])
    floor = baseline(problem, y)
    useless = (
        best["cv_mean"] >= floor if lower_is_better else best["cv_mean"] <= floor + BASELINE_MARGIN
    )
    return {
        "metric": "rmse" if lower_is_better else "accuracy",
        "models": results,
        "best": best["name"],
        "baseline": floor,
        "no_better_than_baseline": bool(useless),
        "evaluation": evaluator.evaluate(best["name"], problem, X, y, prepared["classes"]),
    }
