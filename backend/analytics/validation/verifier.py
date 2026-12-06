"""Independent checks of the EDA figures: pandas and scipy against the numpy that produced them.

Nothing here is shared with the code being checked, including its constants.
"""

import math

import numpy as np
import pandas as pd
from scipy import stats

# Prism's name for each statistic, and the name pandas describe() gives it.
DESCRIBED = {
    "mean": "mean",
    "median": "50%",
    "std": "std",
    "min": "min",
    "max": "max",
    "p25": "25%",
    "p75": "75%",
}


def verify_describe(frame: pd.DataFrame, output: dict) -> dict:
    checks = []
    for name in _numeric(frame):
        column, found = frame[name], output["columns"].get(name, {})
        if found.get("type") != "numeric":
            checks.append((f"{name}.type", found.get("type"), "numeric"))
        described = column.astype(float).describe()
        checks.append((f"{name}.null_count", found.get("null_count"), len(column) - column.count()))
        for ours, theirs in DESCRIBED.items():
            value = float(described[theirs])
            checks.append(
                (f"{name}.{ours}", found.get(ours), value if np.isfinite(value) else None)
            )
    return _verdict(checks)


def verify_outliers(
    frame: pd.DataFrame, found: dict, method: str, columns: list[str] | None = None
) -> dict:
    checks = []
    for name in columns or _numeric(frame):
        positions = _positions(frame[name], method)
        ours = found.get(name, {})
        checks.append((f"{name}.outlier_count", ours.get("outlier_count"), len(positions)))
        checks.append(
            (f"{name}.outlier_indices_sample", ours.get("outlier_indices_sample"), positions[:10])
        )
    return _verdict(checks)


# Ratios such as r and skew can be close to zero, where only an absolute tolerance is meaningful.
RATIO = 1e-9


def verify_correlation(frame: pd.DataFrame, output: dict) -> dict:
    pair = frame[[output["x"], output["y"]]].astype(float)
    pair = pair[np.isfinite(pair).all(axis=1)]
    r = _scipy_r(pair.iloc[:, 0], pair.iloc[:, 1], output["method"])
    return _verdict([("n", output["n"], len(pair)), ("r", output["r"], r, RATIO)])


def verify_matrix(frame: pd.DataFrame, output: dict) -> dict:
    names, method = output["columns"], output["method"]
    values = frame[names].astype(float).replace([np.inf, -np.inf], np.nan)
    listed = {(p["x"], p["y"]): p for p in output["pairs"]}
    checks = []
    for i, x in enumerate(names):
        for j in range(i + 1, len(names)):
            y = names[j]
            pair = values[[x, y]].dropna()
            r = _scipy_r(pair[x], pair[y], method)
            found = listed.get((x, y), {})
            checks.append((f"{x}~{y}.matrix", output["matrix"][i][j], r, RATIO))
            checks.append((f"{x}~{y}.r", found.get("r"), r, RATIO))
            checks.append((f"{x}~{y}.n", found.get("n"), len(pair)))
    return _verdict(checks)


def verify_distribution(frame: pd.DataFrame, output: dict) -> dict:
    values = frame[output["column"]].astype(float).dropna()
    edges = output["edges"]
    counted = [
        int(((values >= low) & ((values < high) | (i == len(edges) - 2) & (values <= high))).sum())
        for i, (low, high) in enumerate(zip(edges, edges[1:]))
    ]
    checks = [
        ("n", output["n"], len(values)),
        ("counts", output["counts"], counted),
        ("total", sum(output["counts"]), len(values)),
        ("skewness", output["skewness"], _finite(values.skew()), RATIO),
        ("kurtosis", output["kurtosis"], _finite(values.kurt()), RATIO),
    ]
    spread = values.min() != values.max()
    if spread:
        checks.append(("lowest edge", edges[0], float(values.min())))
        checks.append(("highest edge", edges[-1], float(values.max())))
    arguments = {
        "normal": lambda: (values, stats.norm, (values.mean(), values.std())),
        "uniform": lambda: (values, stats.uniform, (values.min(), values.max() - values.min())),
        "lognormal": lambda: (
            np.log(values),
            stats.norm,
            (np.log(values).mean(), np.log(values).std()),
        ),
    }
    for name, build in arguments.items():
        applies = spread and (name != "lognormal" or values.min() > 0)
        theirs = None
        if applies:
            sample, family, parameters = build()
            theirs = float(stats.kstest(sample, family(*parameters).cdf).statistic)
        checks.append((f"ks.{name}", output["fit"]["ks"][name], theirs, RATIO))
    return _verdict(checks)


def verify_categorical(frame: pd.DataFrame, output: dict) -> dict:
    present = frame[output["column"]].dropna().astype(str)
    counts = present.value_counts()
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    checks = [
        ("n", output["n"], len(present)),
        ("null_count", output["null_count"], int(frame[output["column"]].isna().sum())),
        ("cardinality", output["cardinality"], int(present.nunique())),
        ("high_cardinality", output["high_cardinality"], bool(present.nunique() > 50)),
        (
            "values",
            [v["value"] for v in output["values"]],
            [k for k, _ in ordered][: len(output["values"])],
        ),
        (
            "other_count",
            output["other_count"],
            len(present) - sum(c for _, c in ordered[: len(output["values"])]),
        ),
    ]
    for item in output["values"]:
        theirs = int(counts.get(item["value"], 0))
        checks.append((f"{item['value']}.count", item["count"], theirs))
        checks.append((f"{item['value']}.percent", item["percent"], 100 * theirs / len(present)))
    return _verdict(checks)


def _scipy_r(x: pd.Series, y: pd.Series, method: str) -> float | None:
    if len(x) < 3 or x.nunique() < 2 or y.nunique() < 2:
        return None
    correlate = stats.pearsonr if method == "pearson" else stats.spearmanr
    return float(correlate(x.to_numpy(), y.to_numpy())[0])


def _finite(value: float) -> float | None:
    return float(value) if np.isfinite(value) else None


def _numeric(frame: pd.DataFrame) -> list[str]:
    return [
        name
        for name in frame.columns
        if pd.api.types.is_numeric_dtype(frame[name])
        and not pd.api.types.is_bool_dtype(frame[name])
        and frame[name].count()
    ]


def _positions(column: pd.Series, method: str) -> list[int]:
    values = column.astype(float)
    if values.nunique() < 2:
        return []
    if method == "zscore":
        scores = stats.zscore(values.to_numpy(), ddof=0, nan_policy="omit")
        outlying = np.abs(scores) > 3
    else:
        described = values.describe()
        reach = 1.5 * (described["75%"] - described["25%"])
        outlying = (values < described["25%"] - reach) | (values > described["75%"] + reach)
    return np.flatnonzero(outlying).tolist()


def _same(ours, theirs, absolute: float = 1e-12) -> bool:
    if isinstance(ours, float) and isinstance(theirs, float):
        return math.isclose(ours, theirs, rel_tol=1e-9, abs_tol=absolute)
    return ours == theirs


def _verdict(checks: list[tuple]) -> dict:
    """The shape of `ValidationResult`, from (name, our value, the verifier's value[, tolerance])."""
    discrepancies = [
        {"value": name, "tool": ours, "verifier": theirs}
        for name, ours, theirs, *tolerance in checks
        if not _same(ours, theirs, *tolerance)
    ]
    status = "fail" if discrepancies else "pass" if checks else "warn"
    return {
        "status": status,
        "checked_values": [check[0] for check in checks],
        "discrepancies": discrepancies,
    }
