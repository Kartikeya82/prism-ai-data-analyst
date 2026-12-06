"""The checks that decide which test fits: normality of each group and equality of variances."""

import numpy as np
from scipy import special

from backend.analytics.eda.distribution import ALPHA, normality


def normality_by_group(groups: dict[str, np.ndarray]) -> dict[str, dict]:
    """Shapiro-Wilk (D'Agostino-Pearson from 5,000 values) for each group. scipy alone."""
    return {name: normality(values) for name, values in groups.items()}


def levene(groups: list[np.ndarray]) -> dict:
    """Levene's test with deviations from the median (Brown-Forsythe), which holds up when the
    groups are not normal: a one-way ANOVA on |x - group median|."""
    deviations = [np.abs(g - np.median(g)) for g in groups]
    k, n = len(deviations), sum(len(d) for d in deviations)
    grand = np.concatenate(deviations).mean()
    between = sum(len(d) * (d.mean() - grand) ** 2 for d in deviations)
    within = sum(((d - d.mean()) ** 2).sum() for d in deviations)
    if within == 0:  # every deviation is the same: the spreads are identical
        return {"statistic": 0.0, "p_value": 1.0, "equal_variance": True}
    statistic = float((between / (k - 1)) / (within / (n - k)))
    p_value = float(special.fdtrc(k - 1, n - k, statistic))
    return {"statistic": statistic, "p_value": p_value, "equal_variance": bool(p_value >= ALPHA)}
