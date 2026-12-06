"""How large a difference is, in words and numbers. Thresholds are the usual conventions."""

import numpy as np


def _magnitude(value: float, cuts: tuple[float, float, float]) -> str:
    size = abs(value)
    for limit, name in zip(cuts, ("negligible", "small", "medium")):
        if size < limit:
            return name
    return "large"


def cohens_d(a: np.ndarray, b: np.ndarray, pooled_variance: float) -> dict:
    d = float((a.mean() - b.mean()) / np.sqrt(pooled_variance))
    return {"name": "Cohen's d", "value": d, "magnitude": _magnitude(d, (0.2, 0.5, 0.8))}


def rank_biserial(u1: float, n1: int, n2: int) -> dict:
    r = float(2 * u1 / (n1 * n2) - 1)
    return {"name": "rank-biserial r", "value": r, "magnitude": _magnitude(r, (0.1, 0.3, 0.5))}


def eta_squared(between: float, total: float) -> dict:
    value = float(between / total)
    return {
        "name": "eta squared",
        "value": value,
        "magnitude": _magnitude(value, (0.01, 0.06, 0.14)),
    }


def epsilon_squared(h: float, n: int) -> dict:
    value = float(h * (n + 1) / (n**2 - 1))
    return {
        "name": "epsilon squared",
        "value": value,
        "magnitude": _magnitude(value, (0.01, 0.06, 0.14)),
    }


def cramers_v(chi2: float, n: int, rows: int, columns: int) -> dict:
    value = float(np.sqrt(chi2 / (n * (min(rows, columns) - 1))))
    return {"name": "Cramér's V", "value": value, "magnitude": _magnitude(value, (0.1, 0.3, 0.5))}
