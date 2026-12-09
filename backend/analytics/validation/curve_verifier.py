"""Checks a learning curve (learning_curve.py) with other code.

Recomputed from the fold scores with numpy and scipy: each point's mean and spread, the paired gain,
its 95% interval and the label. The scores of the smallest size are recomputed by fitting the same
folds again and scoring them with scikit-learn's own metrics. The scores at the other sizes are
checked only for arithmetic: they are not fitted again (that would double the time).
"""

import numpy as np
from scipy import stats
from sklearn import metrics

from backend.analytics.ml import learning_curve as lc
from backend.analytics.ml import trainer
from backend.analytics.validation.verifier import _verdict


def verify_learning_curve(X, y: np.ndarray, problem: str, found: dict) -> dict:
    """A ValidationResult for one learning curve; nothing to check when no curve was drawn."""
    if not found["points"]:
        return {"status": "pass", "checked_values": [], "discrepancies": []}
    checks = []
    for point in found["points"]:
        folds = np.asarray(point["fold_scores"], dtype=float)
        size = point["sample_size"]
        checks += [
            (f"curve.{size}.mean", point["mean"], float(folds.sum() / len(folds)), 1e-12),
            (
                f"curve.{size}.std",
                point["std"],
                float(np.sqrt(((folds - folds.mean()) ** 2).mean())),
                1e-12,
            ),
        ]
    first, last = found["points"][0], found["points"][-1]
    ten = next(p for p in found["points"] if p["sample_size"] == lc.SIZES[-1])
    before, after = np.asarray(ten["fold_scores"]), np.asarray(last["fold_scores"])
    gain = before - after if problem == "regression" else after - before
    spread = stats.sem(gain)
    # scipy returns nan for an interval with no spread (every fold gained the same); it is a point
    low, high = (
        (gain.mean(), gain.mean())
        if spread == 0
        else stats.t.interval(0.95, len(gain) - 1, loc=gain.mean(), scale=spread)
    )
    said = found["compared"]
    checks += [
        ("curve.gain", said["mean_gain"], float(gain.mean()), 1e-12),
        ("curve.low", said["low"], float(low), 1e-9),
        ("curve.high", said["high"], float(high), 1e-9),
    ]
    threshold = 0.01 * before.mean() if problem == "regression" else lc.THRESHOLD_ACCURACY
    inside = -threshold < low and high < threshold
    expected = lc.SAME if inside else lc.MORE if low > 0 else lc.UNSURE
    checks.append(("curve.label", found["label"], expected))
    # The smallest size, fitted again: same folds, same rows, scored by scikit-learn.
    classes = 0 if problem == "regression" else int(y.max()) + 1
    replayed = []
    for train, test in trainer.folds(problem).split(X, y):
        rows = lc.training_rows(train, y, first["trained_on"], problem)
        model = trainer.make(found["model"], problem).fit(X.iloc[rows], y[rows])
        guess = model.predict(X.iloc[test])
        replayed.append(
            float(metrics.root_mean_squared_error(y[test], guess))
            if problem == "regression"
            else float(metrics.accuracy_score(y[test], guess))
        )
    for i, (ours, theirs) in enumerate(zip(first["fold_scores"], replayed)):
        checks.append((f"curve.{first['sample_size']}.fold{i + 1}", float(ours), theirs, 1e-9))
    return _verdict(checks)
