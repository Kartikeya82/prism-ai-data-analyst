"""The three time series tests: stationarity (augmented Dickey-Fuller), autocorrelation
(Ljung-Box) and trend (Mann-Kendall with Sen's slope)."""

import math

import numpy as np
from scipy import stats
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.tsa.stattools import acf, adfuller

ALPHA = 0.05


def most_lags(n: int) -> int:
    """Schwert's rule, but never more than one lag for every eight points: on short series the
    default leaves too little data to fit."""
    return min(int(12 * (n / 100) ** 0.25), n // 8)


def adf(y: np.ndarray) -> dict:
    statistic, p, critical, store = adfuller(
        y, maxlag=most_lags(len(y)), autolag="AIC", regresults=True, result_object=False
    )
    return {
        "statistic": float(statistic),
        "p_value": float(p),
        "lags": int(store.usedlag),
        "n": len(y),
        "critical_values": {k: float(v) for k, v in critical.items()},
        # 1 means a random walk, 0 means no memory of the previous level.
        "persistence": float(1 + store.resols.params[0]),
        "stationary": bool(p < ALPHA),
    }


def ljung_box(y: np.ndarray, season: int | None) -> dict:
    lags = max(1, min(2 * season if season and len(y) >= 10 * season else 10, len(y) // 5))
    found = acorr_ljungbox(y, lags=[lags])
    correlations = acf(y, nlags=lags, fft=False)[1:]
    p = float(found["lb_pvalue"].iloc[0])
    return {
        "statistic": float(found["lb_stat"].iloc[0]),
        "p_value": p,
        "lags": lags,
        "n": len(y),
        "acf": [float(r) for r in correlations],
        "r1": float(correlations[0]),
        "autocorrelated": bool(p < ALPHA),
    }


def mann_kendall(y: np.ndarray) -> dict:
    n = len(y)
    s = int(sum(np.sign(y[i + 1 :] - y[i]).sum() for i in range(n - 1)))
    ties = np.unique(y, return_counts=True)[1]
    variance = (n * (n - 1) * (2 * n + 5) - sum(t * (t - 1) * (2 * t + 5) for t in ties)) / 18
    z = (s - np.sign(s)) / math.sqrt(variance) if variance > 0 else 0.0
    p = float(2 * stats.norm.sf(abs(z)))
    pairs = n * (n - 1) / 2
    tied = sum(t * (t - 1) / 2 for t in ties)
    slopes = np.concatenate([(y[i + 1 :] - y[i]) / np.arange(1, n - i) for i in range(n - 1)])
    significant = bool(p < ALPHA)
    return {
        "s": s,
        "z": float(z),
        "p_value": p,
        "tau": float(s / math.sqrt(pairs * (pairs - tied))),
        "sens_slope": float(np.median(slopes)),
        "n": n,
        "significant": significant,
        "direction": ("rising" if s > 0 else "falling") if significant else "none",
    }
