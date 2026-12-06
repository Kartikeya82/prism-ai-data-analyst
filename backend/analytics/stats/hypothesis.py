"""Hypothesis tests. The test is chosen by rules from the column types and the assumption checks,
never by a model. Statistics are computed with numpy and p-values with scipy.special's
distribution functions; the verifier recomputes both with scipy.stats."""

import numpy as np
import pandas as pd
from scipy import special

from backend.analytics.eda.distribution import ALPHA
from backend.analytics.stats import assumptions, effect_size
from backend.data.schema import column_type

MIN_GROUP = 3  # a group with fewer values is left out and reported
MAX_GROUPS = 30
NAMES = {
    "student": "Student t-test",
    "welch": "Welch's t-test",
    "mann_whitney": "Mann-Whitney U test",
    "anova": "one-way ANOVA",
    "kruskal": "Kruskal-Wallis test",
    "chi_squared": "chi-squared test of independence",
}
LABELLED = ("categorical", "boolean")


def _ranks(values: np.ndarray) -> tuple[np.ndarray, float]:
    """Average ranks (ties share their mean rank), and the tie term sum(t^3 - t)."""
    _, inverse, counts = np.unique(values, return_inverse=True, return_counts=True)
    ends = np.cumsum(counts)
    average = ends - (counts - 1) / 2
    return average[inverse], float(np.sum(counts**3 - counts))


def restore_groups(frame: pd.DataFrame, names: list) -> pd.DataFrame:
    """A column that an encoding step replaced by one yes/no column per value (region_East,
    region_West, ...) is put back as one column, when every row has exactly one of them."""
    for name in names:
        if name is None or name in frame.columns:
            continue
        parts = [
            c
            for c in frame.columns
            if c.startswith(f"{name}_") and column_type(frame[c]) == "boolean"
        ]
        flags = frame[parts].fillna(False).astype(int).to_numpy() if parts else None
        if flags is not None and len(parts) >= 2 and (flags.sum(axis=1) == 1).all():
            labels = np.array([c[len(name) + 1 :] for c in parts])
            frame = frame.assign(**{name: labels[flags.argmax(axis=1)]})
    return frame


def run_hypothesis_test(
    frame: pd.DataFrame,
    value: str | None = None,
    group: str | None = None,
    a: str | None = None,
    b: str | None = None,
) -> dict:
    """The shape of `HypothesisOutput`, without its validation and charts."""
    for name in (value, group, a, b):
        if name is not None and name not in frame.columns:
            raise ValueError(f"There is no column named '{name}'.")
    if value and group:
        if column_type(frame[value]) != "numeric":
            raise ValueError(f"'{value}' is not a numeric column.")
        if column_type(frame[group]) not in LABELLED:
            raise ValueError(
                f"'{group}' is not a categorical or yes/no column to compare groups by."
            )
        return _numeric(frame, value, group)
    if a and b:
        for name in (a, b):
            if column_type(frame[name]) not in LABELLED:
                raise ValueError(f"'{name}' is not a categorical or yes/no column.")
        return _chi_squared(frame, a, b)
    raise ValueError("Name a numeric column and a group column, or two categorical columns.")


def _numeric(frame: pd.DataFrame, value: str, group: str) -> dict:
    rows = frame[[value, group]].dropna()
    groups, dropped = {}, []
    for name in sorted(rows[group].astype(str).unique()):
        x = rows.loc[rows[group].astype(str) == name, value].to_numpy(dtype=float)
        x = x[np.isfinite(x)]
        (groups.__setitem__(name, x) if len(x) >= MIN_GROUP else dropped.append(name))
    if len(groups) < 2:
        raise ValueError(
            f"Fewer than two groups of {group} have {MIN_GROUP} or more values of {value}."
        )
    if len(groups) > MAX_GROUPS:
        raise ValueError(f"{group} has {len(groups)} groups; at most {MAX_GROUPS} can be compared.")
    names, arrays = list(groups), list(groups.values())
    normal = assumptions.normality_by_group(groups)
    levene = assumptions.levene(arrays)
    all_normal = all(n["normal"] for n in normal.values())
    if len(arrays) == 2:
        test = (
            "mann_whitney" if not all_normal else "student" if levene["equal_variance"] else "welch"
        )
    else:
        test = "anova" if all_normal and levene["equal_variance"] else "kruskal"
    result = {"two": _two_sample, "multi": _multi}["two" if len(arrays) == 2 else "multi"](
        test, arrays
    )
    n_total = sum(len(x) for x in arrays)
    return {
        "test": test,
        "test_name": NAMES[test],
        **result,
        "n_total": n_total,
        "groups": [
            {"name": n, "n": len(x), "mean": float(x.mean()), "median": float(np.median(x))}
            for n, x in groups.items()
        ],
        "dropped_groups": dropped,
        "assumptions": {"normality": normal, "levene": levene},
        "expected_below_5": None,
        "contingency": None,
        "value": value,
        "group": group,
        "alpha": ALPHA,
        "significant": bool(result["p_value"] < ALPHA),
    }


def _two_sample(test: str, arrays: list[np.ndarray]) -> dict:
    x, y = arrays
    n1, n2 = len(x), len(y)
    v1, v2 = x.var(ddof=1), y.var(ddof=1)
    if test == "mann_whitney":
        ranks, ties = _ranks(np.concatenate([x, y]))
        n = n1 + n2
        u1 = float(ranks[:n1].sum() - n1 * (n1 + 1) / 2)
        sigma = np.sqrt(n1 * n2 / 12 * ((n + 1) - ties / (n * (n - 1))))
        mean_u = n1 * n2 / 2
        if sigma == 0:
            p = 1.0
        else:
            z = (max(u1, n1 * n2 - u1) - mean_u - 0.5) / sigma  # continuity correction
            p = float(min(2 * special.ndtr(-z), 1.0))
        return {
            "statistic": u1,
            "p_value": p,
            "df": None,
            "effect_size": effect_size.rank_biserial(u1, n1, n2),
        }
    if test == "student":
        pooled = ((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2)
        df = float(n1 + n2 - 2)
        denominator = np.sqrt(pooled * (1 / n1 + 1 / n2))
    else:
        pooled = (v1 + v2) / 2
        se1, se2 = v1 / n1, v2 / n2
        denominator = np.sqrt(se1 + se2)
        df = float((se1 + se2) ** 2 / (se1**2 / (n1 - 1) + se2**2 / (n2 - 1)))
    if denominator == 0:
        raise ValueError("Both groups have no spread, so the test cannot be run.")
    t = float((x.mean() - y.mean()) / denominator)
    p = float(min(2 * special.stdtr(df, -abs(t)), 1.0))
    return {
        "statistic": t,
        "p_value": p,
        "df": df,
        "effect_size": effect_size.cohens_d(x, y, pooled),
    }


def _multi(test: str, arrays: list[np.ndarray]) -> dict:
    k, n = len(arrays), sum(len(x) for x in arrays)
    if test == "anova":
        everything = np.concatenate(arrays)
        grand = everything.mean()
        between = float(sum(len(x) * (x.mean() - grand) ** 2 for x in arrays))
        within = float(sum(((x - x.mean()) ** 2).sum() for x in arrays))
        if within == 0:
            raise ValueError("No group has any spread, so the test cannot be run.")
        f = (between / (k - 1)) / (within / (n - k))
        p = float(special.fdtrc(k - 1, n - k, f))
        return {
            "statistic": float(f),
            "p_value": p,
            "df": [k - 1, n - k],
            "effect_size": effect_size.eta_squared(between, between + within),
        }
    ranks, ties = _ranks(np.concatenate(arrays))
    correction = 1 - ties / (n**3 - n)
    if correction == 0:
        raise ValueError("Every value is the same, so the test cannot be run.")
    edges = np.cumsum([0] + [len(x) for x in arrays])
    h = 12 / (n * (n + 1)) * sum(ranks[a:b].sum() ** 2 / (b - a) for a, b in zip(edges, edges[1:]))
    h = float((h - 3 * (n + 1)) / correction)
    return {
        "statistic": h,
        "p_value": float(special.chdtrc(k - 1, h)),
        "df": k - 1,
        "effect_size": effect_size.epsilon_squared(h, n),
    }


def _chi_squared(frame: pd.DataFrame, a: str, b: str) -> dict:
    rows = frame[[a, b]].dropna()
    if a == b:
        raise ValueError("Name two different columns.")
    row_names, r = np.unique(rows[a].astype(str).to_numpy(), return_inverse=True)
    col_names, c = np.unique(rows[b].astype(str).to_numpy(), return_inverse=True)
    if len(row_names) < 2 or len(col_names) < 2:
        raise ValueError("Each column needs at least two different values.")
    if len(row_names) > MAX_GROUPS or len(col_names) > MAX_GROUPS:
        raise ValueError(f"Each column can have at most {MAX_GROUPS} values for this test.")
    observed = np.zeros((len(row_names), len(col_names)), dtype=np.int64)
    np.add.at(observed, (r, c), 1)
    n = int(observed.sum())
    expected = np.outer(observed.sum(axis=1), observed.sum(axis=0)) / n
    chi2 = float(((observed - expected) ** 2 / expected).sum())
    df = (len(row_names) - 1) * (len(col_names) - 1)
    p = float(special.chdtrc(df, chi2))
    return {
        "test": "chi_squared",
        "test_name": NAMES["chi_squared"],
        "statistic": chi2,
        "p_value": p,
        "df": df,
        "effect_size": effect_size.cramers_v(chi2, n, len(row_names), len(col_names)),
        "n_total": n,
        "groups": [],
        "dropped_groups": [],
        "assumptions": None,
        "expected_below_5": int((expected < 5).sum()),
        "contingency": {
            "rows": row_names.tolist(),
            "columns": col_names.tolist(),
            "observed": observed.tolist(),
        },
        "a": a,
        "b": b,
        "alpha": ALPHA,
        "significant": bool(p < ALPHA),
    }
