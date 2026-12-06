"""The fixed model menu and its cross-validation. Classifiers: logistic regression, random forest,
XGBoost, scored by accuracy over 5-fold stratified cross-validation. Regressors: linear regression,
random forest, XGBoost, scored by RMSE over plain 5-fold. Every seed is 42, so a run can be repeated.
"""

import time

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.model_selection import KFold, StratifiedKFold, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier, XGBRegressor

SEED = 42
FOLDS = 5
MAX_ROWS = 20_000
TEST_SHARE = 0.2
MIN_PER_CLASS = 5
CLASSIFIERS = ["Logistic regression", "Random forest", "XGBoost"]
REGRESSORS = ["Linear regression", "Random forest", "XGBoost"]


def make(name: str, problem: str):
    """An unfitted model. Logistic regression is standardised first so that it converges."""
    if problem == "regression":
        return {
            "Linear regression": lambda: LinearRegression(),
            "Random forest": lambda: RandomForestRegressor(100, random_state=SEED, n_jobs=1),
            "XGBoost": lambda: XGBRegressor(random_state=SEED, n_jobs=1, verbosity=0),
        }[name]()
    return {
        "Logistic regression": lambda: make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=2000, random_state=SEED)
        ),
        "Random forest": lambda: RandomForestClassifier(100, random_state=SEED, n_jobs=1),
        "XGBoost": lambda: XGBClassifier(random_state=SEED, n_jobs=1, verbosity=0),
    }[name]()


def folds(problem: str):
    cls = KFold if problem == "regression" else StratifiedKFold
    return cls(FOLDS, shuffle=True, random_state=SEED)


def score(problem: str, truth: np.ndarray, predicted: np.ndarray) -> float:
    """Accuracy for a classifier, RMSE for a regressor. Written out here, not taken from sklearn."""
    if problem == "regression":
        return float(np.sqrt(np.mean((truth - predicted) ** 2)))
    return float(np.mean(truth == predicted))


def check_classes(y: np.ndarray) -> None:
    counts = np.bincount(y)
    if counts.min() < MIN_PER_CLASS:
        raise ValueError(
            f"A class has only {counts.min()} rows; each needs at least {MIN_PER_CLASS} for 5-fold "
            "cross-validation. Group the rare classes first."
        )


def cap(X: pd.DataFrame, y: np.ndarray, problem: str) -> tuple[pd.DataFrame, np.ndarray, bool]:
    """At most MAX_ROWS rows: a random sample, stratified by class for a classifier."""
    if len(X) <= MAX_ROWS:
        return X, y, False
    stratify = None if problem == "regression" else y
    index, _ = train_test_split(
        np.arange(len(X)), train_size=MAX_ROWS, random_state=SEED, stratify=stratify
    )
    index.sort()
    return X.iloc[index], y[index], True


def holdout(X: pd.DataFrame, y: np.ndarray, problem: str):
    """The 80/20 split used to evaluate the chosen model; stratified for a classifier."""
    stratify = None if problem == "regression" else y
    return train_test_split(X, y, test_size=TEST_SHARE, random_state=SEED, stratify=stratify)


def cross_validate(name: str, problem: str, X: pd.DataFrame, y: np.ndarray) -> dict:
    """The model scored on each of the 5 folds, and the time that took."""
    started = time.perf_counter()
    scores = []
    for train, test in folds(problem).split(X, y):
        model = make(name, problem).fit(X.iloc[train], y[train])
        scores.append(score(problem, y[test], model.predict(X.iloc[test])))
    return {
        "name": name,
        "fold_scores": scores,
        "cv_mean": float(np.mean(scores)),
        "cv_std": float(np.std(scores)),
        "train_seconds": time.perf_counter() - started,
    }


def train_classifier(name: str, X: pd.DataFrame, y: np.ndarray) -> dict:
    check_classes(y)
    return cross_validate(name, "binary" if y.max() == 1 else "multiclass", X, y)


def train_regressor(name: str, X: pd.DataFrame, y: np.ndarray) -> dict:
    return cross_validate(name, "regression", X, y)
