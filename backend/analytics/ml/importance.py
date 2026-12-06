"""Which columns a fitted model leans on, by the model's own built-in measure."""

import numpy as np
import pandas as pd

METHODS = {
    "forest": (
        "mean decrease in impurity",
        "how much, averaged over the trees, each column reduces the impurity of the splits it is used in",
    ),
    "xgboost": (
        "gain",
        "the average improvement in the loss brought by the splits on each column",
    ),
    "logistic": (
        "absolute standardised coefficient",
        "the size of each column's coefficient after every column is scaled to mean 0 and standard deviation 1, so that columns on different scales can be compared",
    ),
    "linear": (
        "absolute standardised coefficient",
        "the size of each column's coefficient times the column's standard deviation, so that columns on different scales can be compared",
    ),
}


def family(name: str) -> str:
    return {
        "Random forest": "forest",
        "XGBoost": "xgboost",
        "Logistic regression": "logistic",
        "Linear regression": "linear",
    }[name]


def importances(name: str, model, X_train: pd.DataFrame) -> dict:
    """Scores that add up to 1, largest first, by the model's own measure (the plan's rule: built-in
    importances for trees, absolute coefficients for the linear models)."""
    kind = family(name)
    if kind in ("forest", "xgboost"):
        raw = np.asarray(model.feature_importances_, dtype=float)
    elif kind == "logistic":
        raw = np.abs(model[-1].coef_).mean(axis=0)  # the model is scaled inside its pipeline
    else:
        raw = np.abs(model.coef_) * X_train.std(ddof=0).to_numpy()
    total = raw.sum()
    scores = raw / total if total else raw
    order = np.argsort(-scores, kind="stable")
    method, description = METHODS[kind]
    return {
        "method": method,
        "description": description,
        "items": [{"feature": X_train.columns[i], "value": float(scores[i])} for i in order],
    }
