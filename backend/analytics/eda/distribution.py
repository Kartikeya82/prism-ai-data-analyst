"""One numeric column: histogram, shape, normality and the closest of three distributions."""

import math

import numpy as np
import pandas as pd
from scipy import stats

from backend.analytics.eda.describe import numbers
from backend.data.schema import column_type

BINS = 30
ALPHA = 0.05
SHAPIRO_BELOW = 5000


def numeric_column(frame: pd.DataFrame, name: str) -> pd.Series:
    if name not in frame.columns:
        raise ValueError(f"There is no column named '{name}'.")
    if column_type(frame[name]) != "numeric":
        raise ValueError(f"'{name}' is not a numeric column.")
    return frame[name]


def normality(values: np.ndarray) -> dict:
    """The shape of `NormalityResult`. The verifier derives it again from the published formulas."""
    # Shapiro-Wilk's p-value is unreliable from about 5,000 values, and with that many it rejects
    # trivial departures; D'Agostino-Pearson, built from skew and kurtosis, is used from there.
    name = "shapiro" if len(values) < SHAPIRO_BELOW else "dagostino"
    result = {"test": name, "statistic": None, "p_value": None, "n": len(values), "normal": False}
    if len(values) < 3 or values.min() == values.max():
        return result
    statistic, p_value = (stats.shapiro if name == "shapiro" else stats.normaltest)(values)
    result.update(statistic=float(statistic), p_value=float(p_value), normal=bool(p_value >= ALPHA))
    return result


def analyse_distribution(frame: pd.DataFrame, column: str) -> dict:
    """The shape of `DistributionOutput`, without its validation."""
    values = numbers(numeric_column(frame, column).dropna())
    if len(values) < 4 or not np.isfinite(values).all():
        raise ValueError(f"'{column}' needs at least 4 finite values.")
    counts, edges = np.histogram(values, bins=BINS)
    skewness, kurtosis = _shape(values)
    return {
        "column": column,
        "n": len(values),
        "edges": edges.tolist(),
        "counts": counts.tolist(),
        "skewness": skewness,
        "kurtosis": kurtosis,
        "normality": normality(values),
        "fit": _fit(values),
    }


def _shape(values: np.ndarray) -> tuple[float | None, float | None]:
    """Skewness and excess kurtosis, corrected for sample size as pandas corrects them."""
    if values.min() == values.max():
        return None, None  # no spread, so no shape
    n = len(values)
    centred = values - values.mean()
    m2, m3, m4 = (float(np.mean(centred**power)) for power in (2, 3, 4))
    skewness = math.sqrt(n * (n - 1)) / (n - 2) * m3 / m2**1.5
    kurtosis = ((n + 1) * (m4 / m2**2 - 3) + 6) * (n - 1) / ((n - 2) * (n - 3))
    return skewness, kurtosis


def _fit(values: np.ndarray) -> dict:
    """The distribution with the smallest Kolmogorov-Smirnov distance from the values."""
    ordered = np.sort(values)
    ks = {"normal": None, "lognormal": None, "uniform": None}
    if ordered[0] != ordered[-1]:
        ks["normal"] = _distance(_normal_cdf(ordered))
        ks["uniform"] = _distance((ordered - ordered[0]) / (ordered[-1] - ordered[0]))
        if ordered[0] > 0:
            ks["lognormal"] = _distance(_normal_cdf(np.log(ordered)))
    found = {name: distance for name, distance in ks.items() if distance is not None}
    return {"suggestion": min(found, key=found.get) if found else None, "ks": ks}


def _normal_cdf(ordered: np.ndarray) -> np.ndarray:
    z = (ordered - ordered.mean()) / (ordered.std(ddof=1) * math.sqrt(2))
    return 0.5 * (1 + np.vectorize(math.erf)(z))


def _distance(cdf: np.ndarray) -> float:
    n = len(cdf)
    above = np.arange(1, n + 1) / n - cdf
    below = cdf - np.arange(n) / n
    return float(max(above.max(), below.max()))
