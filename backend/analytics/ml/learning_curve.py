"""A learning curve for the best model: does it score better with more rows?

The same 5 folds are used at every size, so the held-out rows are the same and the scores can be
paired. A point is a sample size: each fold trains on 80% of that many rows (the rest of the fold is
held out) and is scored on the fold's own held-out rows, whatever the size. Sizes are 5,000, 10,000 and
the whole sample (at most 20,000). The label compares the largest size with 10,000, fold by fold:

- "No measurable gain past 10k": the whole 95% interval of the gain lies within the threshold;
- "Still improving": the interval lies above zero (and is not within the threshold);
- "Inconclusive": anything else, or a curve that cannot be drawn (the reason is given).

The threshold is 0.005 of accuracy, or 1% of the RMSE at 10,000. The curve is never read as proof
that a sample is enough; it is evidence about this model on these columns.
"""

import numpy as np
from scipy import stats
from sklearn.model_selection import train_test_split

from backend.analytics.ml import trainer

SIZES = (5_000, 10_000)
MIN_ROWS = 10_000
THRESHOLD_ACCURACY = 0.005
THRESHOLD_RMSE_SHARE = 0.01
SAME, MORE, UNSURE = "No measurable gain past 10k", "Still improving", "Inconclusive"
LABELS = (SAME, MORE, UNSURE)
TRAIN_SHARE = 0.8


def sizes_for(n: int) -> list[int]:
    """5,000 and 10,000 where the sample has them, then the whole sample (at most 20,000)."""
    return sorted({*(s for s in SIZES if s <= n), min(n, trainer.MAX_ROWS)})


def _skipped(name: str, problem: str, reason: str) -> dict:
    return {
        "model": name,
        "metric": "rmse" if problem == "regression" else "accuracy",
        "points": [],
        "compared": None,
        "label": UNSURE,
        "reason": reason,
    }


def _enough(y: np.ndarray, classes: int) -> bool:
    return len(y) > 0 and np.bincount(y, minlength=classes).min() >= trainer.MIN_PER_CLASS


def training_rows(train: np.ndarray, y: np.ndarray, rows: int, problem: str) -> np.ndarray | None:
    """`rows` of the fold's training rows (all of them if it has no more), stratified for a
    classifier; None if the draw is not possible."""
    if rows >= len(train):
        return train
    try:
        return train_test_split(
            train,
            train_size=rows,
            random_state=trainer.SEED,
            stratify=None if problem == "regression" else y[train],
        )[0]
    except ValueError:
        return None


def curve(name: str, problem: str, X, y: np.ndarray) -> dict:
    """The best model's scores at each sample size, and the label."""
    n = len(X)
    if n < MIN_ROWS:
        return _skipped(
            name, problem, f"The sample has {n:,} rows; a curve needs at least {MIN_ROWS:,}."
        )
    sizes = sizes_for(n)
    if sizes[-1] <= SIZES[-1]:
        return _skipped(
            name,
            problem,
            f"The sample has no more than {SIZES[-1]:,} rows, so there is nothing past 10k.",
        )
    classes = 0 if problem == "regression" else int(y.max()) + 1
    scores: dict[int, list[float]] = {s: [] for s in sizes}
    for train, test in trainer.folds(problem).split(X, y):
        if classes and not _enough(y[test], classes):
            return _skipped(name, problem, "A class has too few rows in a held-out fold.")
        for size in sizes:
            rows = training_rows(train, y, int(round(TRAIN_SHARE * size)), problem)
            if rows is None or (classes and not _enough(y[rows], classes)):
                return _skipped(
                    name, problem, f"A class has too few rows in the {size:,}-row sample."
                )
            model = trainer.make(name, problem).fit(X.iloc[rows], y[rows])
            scores[size].append(trainer.score(problem, y[test], model.predict(X.iloc[test])))
    return summarise(name, problem, sizes, scores)


def summarise(name: str, problem: str, sizes: list[int], scores: dict[int, list[float]]) -> dict:
    """The points, the paired gain from 10,000 rows to the largest size, and the label."""
    lower_is_better = problem == "regression"
    points = [
        {
            "sample_size": s,
            "trained_on": int(round(TRAIN_SHARE * s)),
            "mean": float(np.mean(scores[s])),
            "std": float(np.std(scores[s])),
            "fold_scores": [float(v) for v in scores[s]],
        }
        for s in sizes
    ]
    before, after = np.array(scores[SIZES[-1]]), np.array(scores[sizes[-1]])
    gain = before - after if lower_is_better else after - before  # positive: better with more rows
    threshold = (
        THRESHOLD_RMSE_SHARE * float(np.mean(before)) if lower_is_better else THRESHOLD_ACCURACY
    )
    mean = float(np.mean(gain))
    half = float(stats.t.ppf(0.975, len(gain) - 1) * np.std(gain, ddof=1) / np.sqrt(len(gain)))
    low, high = mean - half, mean + half
    label = SAME if -threshold < low and high < threshold else MORE if low > 0 else UNSURE
    return {
        "model": name,
        "metric": "rmse" if lower_is_better else "accuracy",
        "points": points,
        "compared": {
            "from": SIZES[-1],
            "to": sizes[-1],
            "mean_gain": mean,
            "low": low,
            "high": high,
            "threshold": threshold,
        },
        "label": label,
        "reason": None,
    }
