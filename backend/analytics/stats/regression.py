"""Linear and logistic regression. Which predictors are used is decided by rules (ml/features.py);
the fit comes from statsmodels (OLS) or scikit-learn (logistic, unpenalised). The verifier refits
with numpy and statsmodels."""

import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.linear_model import LogisticRegression
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.stattools import durbin_watson

from backend.analytics.ml import features as feat
from backend.analytics.stats.hypothesis import _ranks
from backend.data.schema import column_type

VIF_HIGH = 10.0
SEED = 42
MIN_PER_CLASS = 5
PERFECT_COEF = 20.0


def _common(
    frame: pd.DataFrame, target: str, features, derived: frozenset
) -> tuple[dict, list[dict]]:
    columns, excluded = feat.select(frame, target, features, derived)
    d = feat.design(frame, target, columns)
    d["columns"] = columns
    return d, excluded + d["excluded"]


def _summary(d: dict, excluded: list[dict], target: str, n_total: int) -> dict:
    return {
        "target": target,
        "columns": d["columns"],
        "predictors": list(d["X"].columns),
        "n_used": len(d["X"]),
        "n_dropped": d["n_dropped"],
        "dropped_rows_warning": feat.dropped_warning(d["n_dropped"], n_total),
        "dropped_first": d["dropped_first"],
        "excluded": excluded,
    }


def _vif(X: np.ndarray, names: list[str]) -> list[dict]:
    """Variance inflation factor of each predictor: 1 / (1 - R^2) of it on the others."""
    constant = sm.add_constant(X, has_constant="add")
    found = []
    for i, name in enumerate(names, start=1):
        with np.errstate(all="ignore"):
            value = float(variance_inflation_factor(constant, i)) if len(names) > 1 else 1.0
        finite = bool(np.isfinite(value))
        found.append(
            {
                "name": name,
                "vif": value if finite else None,
                "high": (not finite) or value > VIF_HIGH,
            }
        )
    return found


def linear_regression(
    frame: pd.DataFrame, target: str, features=None, derived: frozenset = frozenset()
):
    """(output, X, y, fitted, residuals); the output is the shape of `LinearRegressionOutput`
    without its validation and charts."""
    if target not in frame.columns:
        raise ValueError(f"There is no column named '{target}'.")
    if column_type(frame[target]) != "numeric":
        raise ValueError(
            f"'{target}' is not a numeric column, so it cannot be predicted by linear regression."
        )
    d, excluded = _common(frame, target, features, derived)
    X, y = d["X"], d["y"].to_numpy(dtype=float)
    n, p = X.shape
    if n <= p + 1:
        raise ValueError(f"{n} rows are too few for {p} predictors.")
    if np.ptp(y) == 0:
        raise ValueError(f"'{target}' has the same value in every row used.")
    fit = sm.OLS(y, sm.add_constant(X.to_numpy(), has_constant="add")).fit()
    names = ["const", *X.columns]
    out = {
        "kind": "linear",
        **_summary(d, excluded, target, len(frame)),
        "coefficients": [
            {"name": name, "coef": float(c), "se": float(se), "t": float(t), "p": float(pv)}
            for name, c, se, t, pv in zip(names, fit.params, fit.bse, fit.tvalues, fit.pvalues)
        ],
        "r2": float(fit.rsquared),
        "adj_r2": float(fit.rsquared_adj),
        "durbin_watson": float(durbin_watson(fit.resid)),
        "vif": _vif(X.to_numpy(), list(X.columns)),
    }
    return out, X, y, np.asarray(fit.fittedvalues), np.asarray(fit.resid)


def logistic_regression(
    frame: pd.DataFrame, target: str, features=None, derived: frozenset = frozenset()
):
    """(output, X, y01, probabilities); the output is the shape of `LogisticRegressionOutput`
    without its validation. Accuracy and the other figures are on the rows used to fit: in-sample.
    """
    if target not in frame.columns:
        raise ValueError(f"There is no column named '{target}'.")
    if column_type(frame[target]) not in ("boolean", "categorical"):
        raise ValueError(f"'{target}' is numeric, so use linear regression, or ask to classify it.")
    d, excluded = _common(frame, target, features, derived)
    X = d["X"]
    labels = d["y"].astype(str).to_numpy()
    classes = np.unique(labels)
    if len(classes) != 2:
        raise ValueError(
            f"'{target}' has {len(classes)} values; logistic regression needs exactly 2."
        )
    if column_type(frame[target]) == "boolean":  # "False" sorts before "True"
        classes = np.array(["False", "True"])
    y = (labels == classes[1]).astype(int)
    n, p = X.shape
    if min(y.sum(), n - y.sum()) < MIN_PER_CLASS:
        raise ValueError(
            f"Each class needs at least {MIN_PER_CLASS} rows; the smaller has {int(min(y.sum(), n - y.sum()))}."
        )
    if n <= p + 1:
        raise ValueError(f"{n} rows are too few for {p} predictors.")
    # Fitted on standardised columns, then converted back: the maximum-likelihood coefficients are
    # the same, but columns of very different size (units, prices, totals) no longer stop the
    # solver short of them.
    values = X.to_numpy(dtype=float)
    centre, spread = values.mean(axis=0), values.std(axis=0)
    spread[spread == 0] = 1.0
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        try:
            model = LogisticRegression(C=np.inf, tol=1e-10, max_iter=10000, random_state=SEED).fit(
                (values - centre) / spread, y
            )
        except Warning:
            raise ValueError(
                "The fit did not converge. Scale the numeric columns first, then ask again."
            ) from None
    slopes = model.coef_[0] / spread
    coef = np.concatenate([model.intercept_ - (slopes * centre).sum(), slopes])
    probabilities = model.predict_proba((values - centre) / spread)[:, 1]
    predicted = (probabilities >= 0.5).astype(int)
    if (predicted == y).all() and np.abs(coef).max() > PERFECT_COEF:
        raise ValueError(
            f"The classes of {target} can be separated perfectly, so the coefficients are not meaningful."
        )
    matrix = np.array([[np.sum((y == a) & (predicted == b)) for b in (0, 1)] for a in (0, 1)])
    tn, fp, fn, tp = (int(v) for v in matrix.ravel())
    out = {
        "kind": "logistic",
        **_summary(d, excluded, target, len(frame)),
        "classes": classes.tolist(),
        "coefficients": [
            {"name": name, "coef": float(c), "odds_ratio": float(np.exp(c))}
            for name, c in zip(["const", *X.columns], coef)
        ],
        "accuracy": (tn + tp) / n,
        "roc_auc": _auc(y, probabilities),
        "confusion_matrix": [[tn, fp], [fn, tp]],
        "report": [
            _class_report(classes[0], tn, fp, fn, tn + fp),
            _class_report(classes[1], tp, fn, fp, tp + fn),
        ],
        "in_sample": True,
        "vif": _vif(X.to_numpy(), list(X.columns)),
    }
    return out, X, y, probabilities


def _class_report(name: str, hit: int, miss: int, false_alarm: int, support: int) -> dict:
    precision = hit / (hit + false_alarm) if hit + false_alarm else 0.0
    recall = hit / (hit + miss) if hit + miss else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "class": str(name),
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "support": int(support),
    }


def _auc(y: np.ndarray, scores: np.ndarray) -> float:
    """Area under the ROC curve by the rank formula (the Mann-Whitney U over all pairs)."""
    ranks, _ = _ranks(scores)
    positives = int(y.sum())
    negatives = len(y) - positives
    return float((ranks[y == 1].sum() - positives * (positives + 1) / 2) / (positives * negatives))
