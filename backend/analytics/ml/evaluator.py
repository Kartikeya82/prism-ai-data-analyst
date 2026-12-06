"""A fitted model scored on rows it never saw: the 20 % held out by trainer.holdout."""

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from backend.analytics.ml import trainer


def _class_report(truth: np.ndarray, predicted: np.ndarray, classes: list[str]) -> list[dict]:
    report = []
    for i, name in enumerate(classes):
        hit = int(np.sum((truth == i) & (predicted == i)))
        said = int(np.sum(predicted == i))
        actual = int(np.sum(truth == i))
        precision = hit / said if said else 0.0
        recall = hit / actual if actual else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        report.append(
            {"class": name, "precision": precision, "recall": recall, "f1": f1, "support": actual}
        )
    return report


def fit_holdout(name: str, problem: str, X: pd.DataFrame, y: np.ndarray):
    """The fixed 80/20 split, the model fitted on the 80 % and its predictions on the 20 %."""
    X_train, X_test, y_train, y_test = trainer.holdout(X, y, problem)
    model = trainer.make(name, problem).fit(X_train, y_train)
    return model, X_train, X_test, y_train, y_test, model.predict(X_test)


def evaluate(name: str, problem: str, X: pd.DataFrame, y: np.ndarray, classes: list[str]) -> dict:
    """Fits `name` on 80 % of the rows and scores it on the other 20 %. For a classifier: confusion
    matrix, accuracy (re-derived from the matrix; they must agree within 0.001), ROC AUC and
    precision, recall and F1 per class. For a regressor: RMSE, MAE and R-squared."""
    model, X_train, X_test, y_train, y_test, predicted = fit_holdout(name, problem, X, y)
    base = {"model": name, "n_train": len(y_train), "n_test": len(y_test)}
    if problem == "regression":
        residual = y_test - predicted
        total = float(np.sum((y_test - y_test.mean()) ** 2))
        return {
            **base,
            "rmse": float(np.sqrt(np.mean(residual**2))),
            "mae": float(np.mean(np.abs(residual))),
            "r2": 1 - float(np.sum(residual**2)) / total if total else 0.0,
        }
    k = len(classes)
    matrix = np.zeros((k, k), dtype=int)
    for actual, said in zip(y_test, predicted):
        matrix[actual, said] += 1
    accuracy = float(np.trace(matrix) / matrix.sum())
    if abs(accuracy - float(np.mean(y_test == predicted))) > 0.001:
        raise AssertionError("accuracy does not match the confusion matrix")
    probabilities = model.predict_proba(X_test)
    auc = (
        roc_auc_score(y_test, probabilities[:, 1])
        if k == 2
        else roc_auc_score(
            y_test, probabilities, multi_class="ovr", average="macro", labels=list(range(k))
        )
    )
    return {
        **base,
        "confusion_matrix": matrix.tolist(),
        "accuracy": accuracy,
        "roc_auc": float(auc),
        "report": _class_report(y_test, predicted, classes),
    }
