"""SHAP values of the chosen model on held-out rows: TreeExplainer for the forest and XGBoost,
LinearExplainer for the linear models. Each row's values add up to the model's own output minus the
average output; the verifier checks that."""

import numpy as np
import pandas as pd
import shap

from backend.analytics.ml import importance

SAMPLE = 200
BACKGROUND = 100  # rows of training data the linear explainer averages over


def sample(X: pd.DataFrame) -> pd.DataFrame:
    """Every k-th row, so that the same data gives the same figure."""
    return X.iloc[:: max(1, int(np.ceil(len(X) / SAMPLE)))]


def _stack(values) -> np.ndarray:
    """(rows, columns, outputs), whatever shape the library returned."""
    if isinstance(values, list):
        values = np.stack(values, axis=-1)
    values = np.asarray(values, dtype=float)
    return values[:, :, None] if values.ndim == 2 else values


def raw_output(name: str, problem: str, model, X: pd.DataFrame) -> np.ndarray:
    """What the SHAP values add up to, (rows, outputs): the class probability for the forest, the
    log-odds for XGBoost and logistic regression, the prediction for a regressor."""
    kind = importance.family(name)
    if problem == "regression":
        out = model.predict(X)
    elif kind == "forest":
        out = model.predict_proba(X)
    elif kind == "xgboost":
        out = model.predict(X, output_margin=True)
    else:
        out = model.decision_function(X)
    out = np.asarray(out, dtype=float)
    return out[:, None] if out.ndim == 1 else out


def _binary_output(out: np.ndarray, name: str, problem: str, k: int) -> np.ndarray:
    """A binary classifier's second class: the forest gives both probabilities, the rest one number."""
    if problem != "regression" and k == 2 and out.shape[1] == 2:
        return out[:, 1:]
    return out


def explain(
    name: str, problem: str, model, X_train: pd.DataFrame, X_sample: pd.DataFrame, k: int
) -> dict:
    """{values (rows, columns, outputs), base (outputs), output (rows, outputs)} for the sample."""
    kind = importance.family(name)
    if kind in ("forest", "xgboost"):
        explainer = shap.TreeExplainer(model)
        values = _stack(explainer.shap_values(X_sample, check_additivity=False))
        base = np.atleast_1d(np.asarray(explainer.expected_value, dtype=float))
    else:
        inner = model[-1] if kind == "logistic" else model
        scale = (
            (lambda X: model[0].transform(X)) if kind == "logistic" else (lambda X: X.to_numpy())
        )
        background = scale(X_train)[:: max(1, int(np.ceil(len(X_train) / BACKGROUND)))]
        explainer = shap.LinearExplainer(inner, background)
        values = _stack(explainer.shap_values(scale(X_sample)))
        base = np.atleast_1d(np.asarray(explainer.expected_value, dtype=float))
    out = raw_output(name, problem, model, X_sample)
    if problem != "regression" and k == 2 and values.shape[2] == 2:
        values, base = values[:, :, 1:], base[-1:]
    out = _binary_output(out, name, problem, k)
    return {"values": values, "base": base, "output": out}
