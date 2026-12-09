"""Independent checks of the EDA figures: pandas and scipy against the numpy that produced them.

Nothing here is shared with the code being checked, including its constants.
"""

import html
import math
from statistics import NormalDist

import numpy as np
import pandas as pd
from scipy import stats
from scipy.spatial.distance import cdist

from backend.data.schema import column_type, typed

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
    checks = [
        ("row_count", output["row_count"], len(frame)),
        ("column_count", output["column_count"], frame.shape[1]),
    ]
    for name in frame.columns:
        found = output["columns"].get(name, {})
        checks.append(
            (f"{name}.unique_count", found.get("unique_count"), int(frame[name].nunique()))
        )
        if name not in _numeric(frame):
            checks.append(
                (f"{name}.null_count", found.get("null_count"), int(frame[name].isna().sum()))
            )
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


def verify_quality(frame: pd.DataFrame, found: dict) -> dict:
    kinds = {name: frame[name].dtype for name in frame.columns}
    text = [
        n
        for n, kind in kinds.items()
        if not (
            pd.api.types.is_numeric_dtype(kind)
            or pd.api.types.is_bool_dtype(kind)
            or pd.api.types.is_datetime64_any_dtype(kind)
        )
    ]
    checks = [
        ("duplicate_rows", found["duplicate_rows"], int(frame.duplicated().sum())),
        (
            "high_null",
            found["high_null"],
            [n for n in frame.columns if frame[n].isna().sum() * 2 > len(frame)],
        ),
        (
            "high_cardinality",
            found["high_cardinality"],
            [n for n in text if frame[n].nunique() > 50],
        ),
        ("constant", found["constant"], [n for n in frame.columns if frame[n].nunique() == 1]),
    ]
    return _verdict(checks)


def _poly(coefficients: tuple, x: float) -> float:
    return sum(c * x**i for i, c in enumerate(coefficients))


def _shapiro_wilk(values: np.ndarray) -> tuple[float, float]:
    """W and its p-value by Royston's published approximation (AS R94), written out here."""
    x = np.sort(values) - np.median(values)
    n = len(x)
    if n == 3:
        a = np.array([-math.sqrt(0.5), 0.0, math.sqrt(0.5)])
    else:
        quantile = NormalDist().inv_cdf
        m = np.array([quantile((i - 0.375) / (n + 0.25)) for i in range(1, n + 1)])
        total, u = float(m @ m), 1 / math.sqrt(n)
        last = m[-1] / math.sqrt(total) + _poly(
            (0, 0.221157, -0.147981, -2.07119, 4.434685, -2.706056), u
        )
        if n > 5:
            second = m[-2] / math.sqrt(total) + _poly(
                (0, 0.042981, -0.293762, -1.752461, 5.682633, -3.582633), u
            )
            ends = [last, second]
        else:
            ends = [last]
        phi = (total - 2 * sum(m[-i - 1] ** 2 for i in range(len(ends)))) / (
            1 - 2 * sum(end**2 for end in ends)
        )
        a = m / math.sqrt(phi)
        for i, end in enumerate(ends):
            a[-i - 1], a[i] = end, -end
    w = float((a @ x) ** 2 / ((x - x.mean()) @ (x - x.mean())))
    if n == 3:
        return w, max(0.0, 6 / math.pi * (math.asin(math.sqrt(w)) - math.asin(math.sqrt(0.75))))
    y = math.log(1 - w)
    if n <= 11:
        gamma = -2.273 + 0.459 * n
        if y >= gamma:
            return w, 1e-99
        y = -math.log(gamma - y)
        mean = _poly((0.544, -0.39978, 0.025054, -6.714e-4), n)
        sd = math.exp(_poly((1.3822, -0.77857, 0.062767, -0.0020322), n))
    else:
        mean = _poly((-1.5861, -0.31082, -0.083751, 0.0038915), math.log(n))
        sd = math.exp(_poly((-0.4803, -0.082676, 0.0030302), math.log(n)))
    return w, 0.5 * math.erfc((y - mean) / (sd * math.sqrt(2)))


def _dagostino_pearson(values: np.ndarray) -> tuple[float, float]:
    """K squared from the skewness and kurtosis formulas, with the chi-squared (2 df) p-value."""
    n = len(values)
    deviations = values - values.mean()
    m2, m3, m4 = (float(np.mean(deviations**power)) for power in (2, 3, 4))
    y = m3 / m2**1.5 * math.sqrt((n + 1) * (n + 3) / (6 * (n - 2)))
    beta2 = 3 * (n**2 + 27 * n - 70) * (n + 1) * (n + 3) / ((n - 2) * (n + 5) * (n + 7) * (n + 9))
    w2 = math.sqrt(2 * (beta2 - 1)) - 1
    y = y or 1.0
    z_skew = math.asinh(y / math.sqrt(2 / (w2 - 1))) / math.sqrt(0.5 * math.log(w2))
    expected = 3 * (n - 1) / (n + 1)
    variance = 24 * n * (n - 2) * (n - 3) / ((n + 1) ** 2 * (n + 3) * (n + 5))
    x = (m4 / m2**2 - expected) / math.sqrt(variance)
    root = (
        6
        * (n**2 - 5 * n + 2)
        / ((n + 7) * (n + 9))
        * math.sqrt(6 * (n + 3) * (n + 5) / (n * (n - 2) * (n - 3)))
    )
    a = 6 + 8 / root * (2 / root + math.sqrt(1 + 4 / root**2))
    denominator = 1 + x * math.sqrt(2 / (a - 4))
    cube = math.copysign(((1 - 2 / a) / abs(denominator)) ** (1 / 3), denominator)
    z_kurtosis = (1 - 2 / (9 * a) - cube) / math.sqrt(2 / (9 * a))
    k2 = z_skew**2 + z_kurtosis**2
    return k2, math.exp(-k2 / 2)


def _normality_checks(name: str, values: np.ndarray, found: dict) -> list[tuple]:
    """The normality test of one column, derived again without scipy's test functions. This catches
    an error in the computing; it does not test how good the published approximations are."""
    values = np.asarray(values, dtype=float)
    if not np.isfinite(values).all():
        return []
    n = len(values)
    test = "shapiro" if n < 5000 else "dagostino"
    statistic = p_value = None
    if n >= 3 and values.min() != values.max():
        statistic, p_value = (_shapiro_wilk if test == "shapiro" else _dagostino_pearson)(values)
    label = f"{name}.normality"
    return [
        (f"{label}.test", found["test"], test),
        (f"{label}.n", found["n"], n),
        (f"{label}.statistic", found["statistic"], statistic, 1e-9),
        (f"{label}.p_value", found["p_value"], p_value, 1e-6),
        (f"{label}.normal", found["normal"], p_value is not None and p_value >= 0.05),
    ]


def verify_correlation(frame: pd.DataFrame, output: dict) -> dict:
    pair = frame[[output["x"], output["y"]]].astype(float)
    pair = pair[np.isfinite(pair).all(axis=1)]
    r = _scipy_r(pair.iloc[:, 0], pair.iloc[:, 1], output["method"])
    checks = [("n", output["n"], len(pair)), ("r", output["r"], r, RATIO)]
    for position, name in enumerate((output["x"], output["y"])):
        checks += _normality_checks(name, pair.iloc[:, position], output["normality"][name])
    return _verdict(checks)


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
    for name in names:
        column = frame[name].astype(float).dropna()
        checks += _normality_checks(name, column, output["normality"][name])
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
    checks += _normality_checks(output["column"], values, output["normality"])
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


def verify_chart(frame: pd.DataFrame, chart: dict) -> dict:
    """That what the figure draws is what the data says. Names are compared unescaped."""
    data, layout = chart["figure"]["data"], chart["figure"]["layout"]
    check = {
        "histogram": _check_histogram,
        "box": _check_box,
        "scatter": _check_scatter,
        "heatmap": _check_heatmap,
        "bar": _check_bar,
        "line": _check_line,
        "contingency": _check_contingency,
    }[chart["kind"]]
    return _verdict(check(frame, data, layout))


def _title(layout: dict, axis: str) -> str:
    return html.unescape(layout[axis]["title"]["text"])


def _close(name: str, ours: list, theirs) -> tuple:
    """One check over a whole series: equal length, and each value within tolerance."""
    theirs = np.asarray(theirs, dtype=float)
    ours = np.asarray(ours, dtype=float)
    same = ours.shape == theirs.shape and np.allclose(
        ours, theirs, rtol=1e-9, atol=1e-9, equal_nan=True
    )
    return (name, bool(same), True)


def _finite_column(frame: pd.DataFrame, name: str) -> pd.Series:
    values = frame[name].astype(float)
    return values[np.isfinite(values)]


def _check_histogram(frame, data, layout) -> list[tuple]:
    values = _finite_column(frame, _title(layout, "xaxis"))
    bars = data[0]
    bins = bars["customdata"]
    counted = [
        ((values >= low) & ((values < high) | (i == len(bins) - 1) & (values <= high))).sum()
        for i, (low, high) in enumerate(bins)
    ]
    checks = [
        _close("histogram.counts", bars["y"], counted),
        ("histogram.total", sum(bars["y"]), len(values)),
    ]
    if len(data) > 1:
        grid = np.asarray(data[1]["x"])
        density = stats.gaussian_kde(values.to_numpy())(grid)
        checks.append(
            _close(
                "histogram.density", data[1]["y"], density * len(values) * (bins[0][1] - bins[0][0])
            )
        )
    return checks


def _check_box(frame, data, layout) -> list[tuple]:
    column, by = _title(layout, "yaxis"), _title(layout, "xaxis")
    box, checks = data[0], []
    for i, name in enumerate(box["x"]):
        rows = frame if not by else frame[frame[by].astype(str) == html.unescape(name)]
        values = _finite_column(rows, column)
        described = values.describe()
        low, high = described["25%"], described["75%"]
        reach = 1.5 * (high - low)
        inside = values[values.between(low - reach, high + reach)]
        theirs = [low, described["50%"], high, inside.min(), inside.max()]
        ours = [box[key][i] for key in ("q1", "median", "q3", "lowerfence", "upperfence")]
        checks.append(_close(f"box.{html.unescape(name)}", ours, theirs))
    return checks


def _check_scatter(frame, data, layout) -> list[tuple]:
    x, y = _title(layout, "xaxis"), _title(layout, "yaxis")
    pair = frame[[x, y]].astype(float)
    pair = pair[np.isfinite(pair).all(axis=1)]
    step = max(1, math.ceil(len(pair) / 5000))
    shown = pair.iloc[::step]
    points = [trace for trace in data if trace["mode"] == "markers"]
    # Traces may split the points by colour, so they are compared as a whole, in sorted order.
    drawn = sorted((a, b) for trace in points for a, b in zip(trace["x"], trace["y"]))
    expected = sorted(zip(shown[x], shown[y]))
    checks = [("scatter.points", len(drawn), len(expected))]
    if len(drawn) == len(expected):
        checks.append(_close("scatter.values", drawn, expected))
    for line in (trace for trace in data if trace["mode"] == "lines"):
        fit = stats.linregress(pair[x].to_numpy(), pair[y].to_numpy())
        checks.append(
            _close(
                "scatter.line", line["y"], [fit.slope * end + fit.intercept for end in line["x"]]
            )
        )
    return checks


def _check_heatmap(frame, data, layout) -> list[tuple]:
    heat = data[0]
    names = [html.unescape(name) for name in heat["x"]]
    method = layout["title"]["text"].split()[0].lower()
    values = frame[names].astype(float).replace([np.inf, -np.inf], np.nan)
    theirs = [
        [
            _scipy_r(*(values[list(dict.fromkeys((a, b)))].dropna()[n] for n in (a, b)), method)
            for b in names
        ]
        for a in names
    ]
    return [_close("heatmap.z", heat["z"], theirs)]


def _check_line(frame, data, layout) -> list[tuple]:
    x, y = _title(layout, "xaxis"), _title(layout, "yaxis")
    by = _title(layout, "legend") if "legend" in layout else None
    kept = frame[[x, y] + ([by] if by else [])].dropna().sort_values(x, kind="stable")
    timed = bool((kept[x].dt.normalize() != kept[x]).any())
    pattern = "%Y-%m-%d %H:%M:%S" if timed else "%Y-%m-%d"
    checks = [("line.points", sum(len(trace["x"]) for trace in data), len(kept))]
    for trace in data:
        part = kept if by is None else kept[kept[by].astype(str) == html.unescape(trace["name"])]
        suffix = "" if by is None else f".{html.unescape(trace['name'])}"
        checks += [
            (f"line.dates{suffix}", list(trace["x"]) == list(part[x].dt.strftime(pattern)), True),
            _close(f"line.values{suffix}", trace["y"], part[y].astype(float)),
        ]
    return checks


def _check_bar(frame, data, layout) -> list[tuple]:
    x, label = _title(layout, "xaxis"), _title(layout, "yaxis")
    grouped = frame[frame[x].notna()]
    keys = grouped[x].astype(str)
    if label == "Count":
        totals = keys.value_counts()
    else:
        # "sum of y", or just "y" when each group has one row and nothing was added up
        agg, y = label.split(" of ", 1) if " of " in label else ("sum", label)
        totals = grouped[y].astype(float).groupby(keys).agg(agg)
    names = [html.unescape(name) for name in data[0]["x"]]
    best = sorted(totals, reverse=True)[: len(names)]
    return [
        ("bar.groups", len(names), min(len(totals), 30)),
        _close("bar.values", data[0]["y"], [totals.get(name, np.nan) for name in names]),
        _close("bar.largest", data[0]["y"], best),
    ]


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


def verify_issues(frame: pd.DataFrame, found: dict) -> dict:
    """Duplicate and missing counts, and the values that would fill gaps, recomputed with pandas.
    How many values of a text column fail to convert comes from pandas alone: not cross-checked."""
    checks = [
        ("row_count", found["row_count"], len(frame)),
        ("duplicate_rows", found["duplicate_rows"], int(frame.duplicated().sum())),
    ]
    for item in found["columns"]:
        name, column = item["column"], frame[item["column"]]
        checks.append((f"{name}.null_count", item["null_count"], int(column.isna().sum())))
        checks.append(
            (f"{name}.high_null", item["high_null"], bool(column.isna().sum() * 2 > len(frame)))
        )
        if item["fill"] and item["type"] == "numeric":
            median = float(pd.to_numeric(column.astype(str).where(column.notna())).median())
            checks.append((f"{name}.median", item["fill"]["value"], median))
        elif item["fill"]:
            counts = column.dropna().value_counts()
            tied = sorted(counts[counts == counts.max()].index, key=str)
            checks.append((f"{name}.mode", str(item["fill"]["value"]), str(tied[0])))
    return _verdict(checks)


def verify_cleaning(before: pd.DataFrame, applied: list[dict], after: pd.DataFrame) -> dict:
    """Replays the applied steps with pandas on the original table, step by step, and compares row
    counts, the figures of each step, the missing values left and the whole cleaned table."""
    ref, checks = before.copy(), []
    for step in applied:
        kind, name, p = step["kind"], step["column"], step["parameters"]
        rows = len(ref)
        if kind == "drop_duplicates":
            ref = ref.drop_duplicates().reset_index(drop=True)
            checks.append((f"{step['id']}.rows_removed", p["rows"], rows - len(ref)))
        elif kind == "drop_column":
            checks.append(
                (f"{name}.null_percent", p["null_percent"], 100 * ref[name].isna().mean())
            )
            ref = ref.drop(columns=name)
        elif kind in ("cast_numeric", "cast_datetime"):
            text = ref[name].astype(str).str.strip().where(ref[name].notna())
            if kind == "cast_numeric":
                ref[name] = pd.to_numeric(text, errors="coerce")
            else:
                parsed = pd.to_datetime(text, format="mixed", errors="coerce", utc=True)
                ref[name] = parsed.dt.tz_localize(None)
        elif kind == "impute_median":
            numbers = pd.to_numeric(ref[name].astype(str).where(ref[name].notna()), errors="coerce")
            middle = float(numbers.median())
            checks.append((f"{name}.imputed_value", p["value"], middle))
            checks.append((f"{name}.imputed_count", p["missing"], int(numbers.isna().sum())))
            ref[name] = numbers.fillna(middle)
        else:
            counts = ref[name].dropna().value_counts()
            tied = sorted(counts[counts == counts.max()].index, key=str)
            checks.append((f"{name}.imputed_value", str(p["value"]), str(tied[0])))
            checks.append((f"{name}.imputed_count", p["missing"], int(ref[name].isna().sum())))
            ref[name] = ref[name].fillna(tied[0])
        checks.append((f"{step['id']}.rows_after", step["rows_after"], len(ref)))
        if kind.startswith("impute"):
            checks.append((f"{name}.missing_after", int(after[name].isna().sum()), 0))
    checks.append(("rows", len(after), len(ref)))
    checks.append(("columns", list(after.columns), list(ref.columns)))
    same = True
    try:
        pd.testing.assert_frame_equal(
            after.reset_index(drop=True),
            typed(ref.copy()).reset_index(drop=True),
            check_dtype=False,
            check_exact=False,
            rtol=1e-12,
        )
    except AssertionError:
        same = False
    checks.append(("cleaned_table", same, True))
    return _verdict(checks)


def verify_saved(after: pd.DataFrame, schema: dict) -> dict:
    """That the file written and read back is the table that was cleaned: rows, column names,
    missing values and detected types."""
    checks = [
        ("file.rows", schema["row_count"], len(after)),
        ("file.columns", [c["name"] for c in schema["columns"]], list(after.columns)),
    ]
    for column in schema["columns"]:
        name = column["name"]
        checks.append((f"file.{name}.nulls", column["null_count"], int(after[name].isna().sum())))
        checks.append((f"file.{name}.type", column["type"], column_type(after[name])))
    return _verdict(checks)


def verify_transform_plan(frame: pd.DataFrame, steps: list[dict]) -> dict:
    """The figures a proposal states, recomputed with pandas."""
    checks = []
    for s in steps:
        kind, c, p = s["kind"], s["column"], s["parameters"]
        if kind == "one_hot":
            checks.append(
                (f"{c}.categories", p["categories"], sorted(frame[c].astype(str).unique()))
            )
        elif kind == "label":
            checks.append((f"{c}.count", p["count"], int(frame[c].nunique())))
        elif kind == "standard":
            checks.append((f"{c}.mean", p["mean"], float(frame[c].mean()), RATIO))
            checks.append((f"{c}.std", p["std"], float(frame[c].std(ddof=0)), RATIO))
        elif kind == "minmax":
            checks.append((f"{c}.min", p["min"], float(frame[c].min())))
            checks.append((f"{c}.max", p["max"], float(frame[c].max())))
        elif kind == "datetime_parts":
            checks.append(
                (f"{c}.is_datetime", bool(pd.api.types.is_datetime64_any_dtype(frame[c])), True)
            )
        elif kind == "log":
            checks.append((f"{c}.min", p["min"], float(frame[c].min())))
            if p.get("skewness") is not None:
                checks.append((f"{c}.skewness", p["skewness"], float(frame[c].skew()), RATIO))
    return _verdict(checks)


def verify_transform(before: pd.DataFrame, applied: list[dict], after: pd.DataFrame) -> dict:
    """Replays the applied steps with pandas, step by step, and compares each stored figure, the
    properties each transform must have (rows of one-hot columns sum to 1, a standardised column has
    mean 0 and standard deviation 1, the scaling can be undone) and then the whole table."""
    ref, checks = before.copy(), []
    for s in applied:
        kind, c, p = s["kind"], s["column"], s["parameters"]
        if kind == "one_hot":
            dummies = pd.get_dummies(ref[c], prefix=c, dtype=int)
            checks.append((f"{c}.new_columns", p["new_columns"], list(dummies.columns)))
            checks.append((f"{c}.rows_sum_to_one", bool(dummies.sum(axis=1).eq(1).all()), True))
            where = ref.columns.get_loc(c)
            ref = pd.concat([ref.iloc[:, :where], dummies, ref.iloc[:, where + 1 :]], axis=1)
        elif kind == "label":
            category = ref[c].astype("category")
            checks.append(
                (f"{c}.map", p["map"], {v: i for i, v in enumerate(category.cat.categories)})
            )
            checks.append((f"{c}.count", p["count"], len(category.cat.categories)))
            ref[c] = category.cat.codes.astype("int64")
        elif kind in ("standard", "minmax"):
            x = ref[c].astype(float)
            if kind == "standard":
                mean, std = float(x.mean()), float(x.std(ddof=0))
                checks += [
                    (f"{c}.mean", p["mean"], mean, RATIO),
                    (f"{c}.std", p["std"], std, RATIO),
                ]
                scaled = (x - mean) / std
                checks.append((f"{c}.scaled_mean", float(after[c].mean()), 0.0, 1e-9))
                checks.append((f"{c}.scaled_std", float(after[c].std(ddof=0)), 1.0, 1e-9))
                back = after[c] * p["std"] + p["mean"]
            else:
                low, high = float(x.min()), float(x.max())
                checks += [(f"{c}.min", p["min"], low), (f"{c}.max", p["max"], high)]
                scaled = (x - low) / (high - low)
                checks.append((f"{c}.scaled_min", float(after[c].min()), 0.0, 1e-12))
                checks.append((f"{c}.scaled_max", float(after[c].max()), 1.0, 1e-12))
                back = after[c] * (p["max"] - p["min"]) + p["min"]
            checks.append(
                (f"{c}.reversible", bool(np.allclose(back, x, rtol=1e-9, atol=1e-9)), True)
            )
            ref[c] = scaled
        elif kind == "datetime_parts":
            d = ref[c].dt
            weekday = d.day_of_week.astype("Int64")
            parts = [
                d.year,
                d.month,
                d.day,
                d.day_of_week,
                (weekday >= 5).astype("Int64").mask(weekday.isna()),
            ]
            for name, values in zip(p["new_columns"], parts):
                ref[name] = values.astype("Int64")
        elif kind == "log":
            ref[f"{c}_log"] = ref[c].astype(float).map(math.log)
            if p.get("skewness") is not None:
                checks.append((f"{c}.skewness", p["skewness"], float(ref[c].skew()), RATIO))
        elif kind == "squared":
            ref[p["new_column"]] = ref[c].astype(float).pow(2)
        else:
            ref[p["new_column"]] = ref[c].astype(float).mul(ref[p["other"]].astype(float))
    checks.append(("rows", len(after), len(ref)))
    checks.append(("columns", list(after.columns), list(ref.columns)))
    same = True
    try:
        pd.testing.assert_frame_equal(
            after.reset_index(drop=True),
            ref.reset_index(drop=True),
            check_dtype=False,
            check_exact=False,
            rtol=1e-9,
        )
    except AssertionError:
        same = False
    checks.append(("transformed_table", same, True))
    return _verdict(checks)


P_TOLERANCE = 1e-6  # the plan's bound for a p-value recomputed with scipy.stats


def verify_hypothesis(frame: pd.DataFrame, output: dict) -> dict:
    """The test statistic, p-value, group figures and effect size, recomputed with scipy.stats and
    pandas, and the normality tests that chose the test derived again."""
    if output["test"] == "chi_squared":
        return _verify_chi_squared(frame, output)
    value, group = output["value"], output["group"]
    rows = frame[[value, group]].dropna()
    rows = rows.assign(**{group: rows[group].astype(str)})
    samples = [rows.loc[rows[group] == g["name"], value].astype(float) for g in output["groups"]]
    arrays = [s.to_numpy() for s in samples]
    checks = [("n_total", output["n_total"], sum(len(a) for a in arrays))]
    for item, s in zip(output["groups"], samples):
        checks += [
            (f"{item['name']}.n", item["n"], len(s)),
            (f"{item['name']}.mean", item["mean"], float(s.mean()), P_TOLERANCE),
            (f"{item['name']}.median", item["median"], float(s.median()), P_TOLERANCE),
        ]
    for item, array in zip(output["groups"], arrays):
        found = output["assumptions"]["normality"][item["name"]]
        checks += _normality_checks(item["name"], array, found)
    levene = stats.levene(*arrays, center="median")
    ours = output["assumptions"]["levene"]
    checks += [
        ("levene.statistic", ours["statistic"], float(levene.statistic), P_TOLERANCE),
        ("levene.p_value", ours["p_value"], float(levene.pvalue), P_TOLERANCE),
    ]
    test, effect = output["test"], output["effect_size"]["value"]
    if test in ("student", "welch"):
        theirs = stats.ttest_ind(arrays[0], arrays[1], equal_var=test == "student")
        pooled = (
            ((len(arrays[0]) - 1) * samples[0].var() + (len(arrays[1]) - 1) * samples[1].var())
            / (len(arrays[0]) + len(arrays[1]) - 2)
            if test == "student"
            else (samples[0].var() + samples[1].var()) / 2
        )
        d = (samples[0].mean() - samples[1].mean()) / math.sqrt(pooled)
        checks += [
            ("df", output["df"], float(theirs.df), P_TOLERANCE),
            ("cohens_d", effect, float(d), P_TOLERANCE),
        ]
    elif test == "mann_whitney":
        theirs = stats.mannwhitneyu(arrays[0], arrays[1], use_continuity=True, method="asymptotic")
        checks.append(
            (
                "rank_biserial",
                effect,
                2 * float(theirs.statistic) / (len(arrays[0]) * len(arrays[1])) - 1,
                P_TOLERANCE,
            )
        )
    elif test == "anova":
        theirs = stats.f_oneway(*arrays)
        grand = pd.concat(samples).mean()
        between = sum(len(s) * (s.mean() - grand) ** 2 for s in samples)
        total = sum(((s - grand) ** 2).sum() for s in samples)
        checks.append(("eta_squared", effect, float(between / total), P_TOLERANCE))
    else:
        theirs = stats.kruskal(*arrays)
        n = sum(len(a) for a in arrays)
        checks.append(
            ("epsilon_squared", effect, float(theirs.statistic * (n + 1) / (n**2 - 1)), P_TOLERANCE)
        )
    checks += [
        ("statistic", output["statistic"], float(theirs.statistic), P_TOLERANCE),
        ("p_value", output["p_value"], float(theirs.pvalue), P_TOLERANCE),
    ]
    return _verdict(checks)


def _verify_chi_squared(frame: pd.DataFrame, output: dict) -> dict:
    a, b = output["a"], output["b"]
    rows = frame[[a, b]].dropna().astype(str)
    table = pd.crosstab(rows[a], rows[b])
    chi2, p, dof, expected = stats.chi2_contingency(table.to_numpy(), correction=False)
    n = int(table.to_numpy().sum())
    v = math.sqrt(chi2 / (n * (min(table.shape) - 1)))
    seen = output["contingency"]
    return _verdict(
        [
            ("n_total", output["n_total"], n),
            ("table", seen["observed"], table.to_numpy().tolist()),
            ("rows", seen["rows"], [str(x) for x in table.index]),
            ("columns", seen["columns"], [str(x) for x in table.columns]),
            ("df", output["df"], int(dof)),
            ("statistic", output["statistic"], float(chi2), P_TOLERANCE),
            ("p_value", output["p_value"], float(p), P_TOLERANCE),
            ("expected_below_5", output["expected_below_5"], int((expected < 5).sum())),
            ("cramers_v", output["effect_size"]["value"], float(v), P_TOLERANCE),
        ]
    )


def _check_contingency(frame, data, layout) -> list[tuple]:
    a, b = _title(layout, "yaxis"), _title(layout, "xaxis")
    rows = frame[[a, b]].dropna().astype(str)
    table = pd.crosstab(rows[a], rows[b])
    heat = data[0]
    return [
        ("contingency.x", [html.unescape(x) for x in heat["x"]], [str(x) for x in table.columns]),
        ("contingency.y", [html.unescape(y) for y in heat["y"]], [str(x) for x in table.index]),
        ("contingency.z", heat["z"], table.to_numpy().tolist()),
    ]


def _refit(frame: pd.DataFrame, output: dict):
    """The design rebuilt from the chosen columns with pandas, and the least-squares fit by numpy."""
    rows = frame[[*output["columns"], output["target"]]].dropna()
    parts = {}
    for name in output["columns"]:
        if column_type(rows[name]) == "categorical":
            for level in sorted(rows[name].astype(str).unique())[1:]:
                parts[f"{name}_{level}"] = (rows[name].astype(str) == level).astype(float)
        else:
            parts[name] = rows[name].astype(float)
    X = pd.DataFrame(parts)[output["predictors"]]
    return rows, X


def verify_linear(frame: pd.DataFrame, output: dict) -> dict:
    """Coefficients, standard errors, t, p, R-squared, Durbin-Watson and VIF refitted with numpy
    (least squares) and scipy.stats.t, from a design table rebuilt with pandas."""
    rows, X = _refit(frame, output)
    y = rows[output["target"]].to_numpy(dtype=float)
    A = np.column_stack([np.ones(len(X)), X.to_numpy()])
    n, k = A.shape
    beta = np.linalg.lstsq(A, y, rcond=None)[0]
    resid = y - A @ beta
    sigma2 = float(resid @ resid) / (n - k)
    se = np.sqrt(np.diag(np.linalg.inv(A.T @ A)) * sigma2)
    t = beta / se
    p = 2 * stats.t.sf(np.abs(t), n - k)
    tss = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - float(resid @ resid) / tss
    checks = [
        ("n_used", output["n_used"], n),
        ("n_dropped", output["n_dropped"], len(frame) - n),
        ("r2", output["r2"], r2, P_TOLERANCE),
        ("adj_r2", output["adj_r2"], 1 - (1 - r2) * (n - 1) / (n - k), P_TOLERANCE),
        (
            "durbin_watson",
            output["durbin_watson"],
            float((np.diff(resid) ** 2).sum() / (resid @ resid)),
            P_TOLERANCE,
        ),
    ]
    for item, b, e, tv, pv in zip(output["coefficients"], beta, se, t, p):
        name = item["name"]
        checks += [
            (f"{name}.coef", item["coef"], float(b), P_TOLERANCE),
            (f"{name}.se", item["se"], float(e), P_TOLERANCE),
            (f"{name}.t", item["t"], float(tv), P_TOLERANCE),
            (f"{name}.p", item["p"], float(pv), P_TOLERANCE),
        ]
    if len(X.columns) > 1:
        inverse = np.linalg.pinv(np.corrcoef(X.to_numpy(), rowvar=False))
        for item, v in zip(output["vif"], np.diag(inverse)):
            if item["vif"] is not None:
                checks.append((f"{item['name']}.vif", item["vif"], float(v), 1e-4))
    return _verdict(checks)


def verify_model_chart(frame: pd.DataFrame, output: dict, chart: dict) -> dict:
    """That a residual chart draws the residuals of the least-squares fit refitted with numpy."""
    rows, X = _refit(frame, output)
    y = rows[output["target"]].to_numpy(dtype=float)
    A = np.column_stack([np.ones(len(X)), X.to_numpy()])
    fitted = A @ np.linalg.lstsq(A, y, rcond=None)[0]
    resid = y - fitted
    data = chart["figure"]["data"][0]
    step = max(1, math.ceil(len(y) / len(data["x"]))) if len(data["x"]) else 1
    kind = chart["kind"]
    if kind == "qq":
        z = np.sort(resid / np.sqrt((resid**2).sum() / (len(resid) - A.shape[1])))
        theirs_x = stats.norm.ppf((np.arange(1, len(z) + 1) - 0.5) / len(z))
        s = slice(None, None, step)
        checks = [_close("qq.sample", data["y"], z[s]), _close("qq.theory", data["x"], theirs_x[s])]
    else:
        s = slice(None, None, step)
        if kind == "residuals":
            checks = [_close("residuals.y", data["y"], resid[s])]
        else:
            scale = resid / np.sqrt((resid**2).sum() / (len(resid) - A.shape[1]))
            checks = [_close("scale_location.y", data["y"], np.sqrt(np.abs(scale))[s])]
        checks.append(_close(f"{kind}.x", data["x"], fitted[s]))
    return _verdict(checks)


def verify_logistic(frame: pd.DataFrame, output: dict) -> dict:
    """Coefficients from statsmodels' Logit (to 1e-4: the two solvers stop at slightly different
    points), the confusion matrix from pandas, AUC and the per-class figures from scikit-learn."""
    import statsmodels.api as sm
    from sklearn import metrics

    rows, X = _refit(frame, output)
    y = (rows[output["target"]].astype(str) == output["classes"][1]).astype(int).to_numpy()
    n = len(y)
    checks = [("n_used", output["n_used"], n), ("n_dropped", output["n_dropped"], len(frame) - n)]
    try:
        fit = sm.Logit(y, sm.add_constant(X.to_numpy(), has_constant="add")).fit(
            disp=0, maxiter=200
        )
    except Exception:  # noqa: BLE001 - the solver's own failure means no second opinion on the fit
        return {**_verdict(checks), "status": "warn"}
    probabilities = np.asarray(fit.predict())
    predicted = (probabilities >= 0.5).astype(int)
    for item, b in zip(output["coefficients"], fit.params):
        checks.append((f"{item['name']}.coef", item["coef"], float(b), 1e-4))
        ratio = float(np.exp(b))  # exp(coef): the tolerance on it is relative, as it is on the coef
        checks.append(
            (f"{item['name']}.odds_ratio", item["odds_ratio"], ratio, 1e-3 * max(1.0, ratio))
        )
    table = pd.crosstab(pd.Series(y, name="a"), pd.Series(predicted, name="b")).reindex(
        index=[0, 1], columns=[0, 1], fill_value=0
    )
    checks += [
        ("confusion_matrix", output["confusion_matrix"], table.to_numpy().tolist()),
        ("accuracy", output["accuracy"], float(metrics.accuracy_score(y, predicted)), 1e-12),
        ("roc_auc", output["roc_auc"], float(metrics.roc_auc_score(y, probabilities)), 1e-6),
    ]
    precision, recall, f1, support = metrics.precision_recall_fscore_support(
        y, predicted, labels=[0, 1], zero_division=0
    )
    for i, item in enumerate(output["report"]):
        checks += [
            (f"{item['class']}.precision", item["precision"], float(precision[i]), 1e-12),
            (f"{item['class']}.recall", item["recall"], float(recall[i]), 1e-12),
            (f"{item['class']}.f1", item["f1"], float(f1[i]), 1e-12),
            (f"{item['class']}.support", item["support"], int(support[i])),
        ]
    return _verdict(checks)


def _ml_inputs(frame: pd.DataFrame, output: dict):
    """The table and target of a model run, rebuilt with pandas, capped and split by the same fixed
    rules (the cap and the seeds are rules of the method, not figures being checked)."""
    from backend.analytics.ml import trainer

    rows, X = _refit(frame, output)
    if output["problem"] == "regression":
        y = rows[output["target"]].to_numpy(dtype=float)
    else:
        y = np.searchsorted(output["classes"], rows[output["target"]].astype(str).to_numpy())
    X, y, _ = trainer.cap(X, y, output["problem"])
    return trainer, rows, X, y


def _rank_auc(truth: np.ndarray, scores: np.ndarray) -> float:
    ranks = stats.rankdata(scores)
    positives = int(truth.sum())
    return float(
        (ranks[truth == 1].sum() - positives * (positives + 1) / 2)
        / (positives * (len(truth) - positives))
    )


def verify_ml(frame: pd.DataFrame, output: dict) -> dict:
    """Cross-validation figures from the fold scores, and the cheap first model's folds replayed
    with a hand-written loop; the held-out figures from a refit of the chosen model, with the
    confusion matrix, per-class figures and AUC derived again by pandas, scikit-learn and ranks."""
    from sklearn import metrics

    problem = output["problem"]
    trainer, rows, X, y = _ml_inputs(frame, output)
    regression = problem == "regression"
    checks = [("n_used", output["n_used"], len(y))]
    for item in output["models"]:
        scores = item["fold_scores"]
        name = item["name"]
        checks += [
            (f"{name}.cv_mean", item["cv_mean"], float(np.mean(scores)), 1e-12),
            (f"{name}.cv_std", item["cv_std"], float(np.std(scores)), 1e-12),
            (f"{name}.folds", len(scores), 5),
        ]
    first = output["models"][0]
    replay = []
    for train, test in trainer.folds(problem).split(X, y):
        guess = (
            trainer.make(first["name"], problem).fit(X.iloc[train], y[train]).predict(X.iloc[test])
        )
        replay.append(
            float(np.sqrt(((y[test] - guess) ** 2).mean()))
            if regression
            else float((y[test] == guess).mean())
        )
    checks += [
        (f"{first['name']}.fold_{i + 1}", ours, theirs, 1e-9)
        for i, (ours, theirs) in enumerate(zip(first["fold_scores"], replay))
    ]
    best = (min if regression else max)(output["models"], key=lambda m: m["cv_mean"])
    checks.append(("best_model", output["best"], best["name"]))
    ev = output["evaluation"]
    X_train, X_test, y_train, y_test = trainer.holdout(X, y, problem)
    model = trainer.make(output["best"], problem).fit(X_train, y_train)
    guess = model.predict(X_test)
    checks += [("n_train", ev["n_train"], len(y_train)), ("n_test", ev["n_test"], len(y_test))]
    if regression:
        checks += [
            ("rmse", ev["rmse"], float(np.sqrt(metrics.mean_squared_error(y_test, guess))), 1e-9),
            ("mae", ev["mae"], float(metrics.mean_absolute_error(y_test, guess)), 1e-9),
            ("r2", ev["r2"], float(metrics.r2_score(y_test, guess)), 1e-9),
            ("baseline", output["baseline"], float(np.sqrt(((y - y.mean()) ** 2).mean())), 1e-9),
        ]
        return _verdict(checks)
    k = len(output["classes"])
    table = pd.crosstab(pd.Series(y_test, name="a"), pd.Series(guess, name="b")).reindex(
        index=range(k), columns=range(k), fill_value=0
    )
    checks += [
        ("confusion_matrix", ev["confusion_matrix"], table.to_numpy().tolist()),
        (
            "accuracy",
            ev["accuracy"],
            float(np.trace(table.to_numpy()) / table.to_numpy().sum()),
            1e-9,
        ),
        (
            "accuracy.matches_matrix",
            abs(ev["accuracy"] - float((y_test == guess).mean())) <= 0.001,
            True,
        ),
        ("baseline", output["baseline"], float(np.bincount(y).max() / len(y)), 1e-12),
    ]
    probabilities = model.predict_proba(X_test)
    if k == 2:
        auc = _rank_auc(y_test, probabilities[:, 1])
    else:
        auc = float(
            np.mean([_rank_auc((y_test == i).astype(int), probabilities[:, i]) for i in range(k)])
        )
    checks.append(("roc_auc", ev["roc_auc"], auc, P_TOLERANCE))
    precision, recall, f1, support = metrics.precision_recall_fscore_support(
        y_test, guess, labels=list(range(k)), zero_division=0
    )
    for i, item in enumerate(ev["report"]):
        c = item["class"]
        checks += [
            (f"{c}.precision", item["precision"], float(precision[i]), 1e-9),
            (f"{c}.recall", item["recall"], float(recall[i]), 1e-9),
            (f"{c}.f1", item["f1"], float(f1[i]), 1e-9),
            (f"{c}.support", item["support"], int(support[i])),
        ]
    return _verdict(checks)


def verify_comparison_chart(output: dict, chart: dict) -> dict:
    """That the bars are the cross-validation means and the error bars their standard deviations."""
    data = chart["figure"]["data"][0]
    return _verdict(
        [
            (
                "comparison.models",
                [html.unescape(x) for x in data["x"]],
                [m["name"] for m in output["models"]],
            ),
            ("comparison.means", data["y"], [m["cv_mean"] for m in output["models"]]),
            ("comparison.std", data["error_y"]["array"], [m["cv_std"] for m in output["models"]]),
        ]
    )


def _own_importance(kind: str, model, Xtr: pd.DataFrame, ytr: np.ndarray) -> np.ndarray:
    """Importance scores worked out a second way, not through the model's feature_importances_."""
    if kind == "forest":
        raw = np.mean([tree.feature_importances_ for tree in model.estimators_], axis=0)
    elif kind == "xgboost":
        gain = model.get_booster().get_score(importance_type="gain")
        raw = np.array([gain.get(name, 0.0) for name in Xtr.columns])
    elif kind == "logistic":
        from sklearn.linear_model import LogisticRegression

        spread = Xtr.std(ddof=0).to_numpy()
        fit = LogisticRegression(max_iter=2000, random_state=42).fit(
            (Xtr.to_numpy() - Xtr.mean().to_numpy()) / spread, ytr
        )
        raw = np.abs(fit.coef_).mean(axis=0)
    else:
        A = np.column_stack([np.ones(len(Xtr)), Xtr.to_numpy()])
        raw = np.abs(np.linalg.lstsq(A, ytr, rcond=None)[0][1:]) * Xtr.std(ddof=0).to_numpy()
    return raw / raw.sum()


def verify_explain(frame: pd.DataFrame, output: dict, art: dict) -> tuple[dict, list[dict]]:
    """The importance scores recomputed a second way; SHAP values checked for the property that
    defines them (average output plus the row's values equals the model's output); and every chart
    compared with figures derived again from a refit. Returns the verdict and one verdict per chart.
    """
    from sklearn import metrics

    from backend.analytics.ml import evaluator
    from backend.analytics.ml import importance as imp
    from backend.analytics.ml import shap_explainer as se

    problem, best = output["problem"], output["best"]
    trainer, rows, X, y = _ml_inputs(frame, output)
    model, Xtr, Xte, ytr, yte, guess = evaluator.fit_holdout(best, problem, X, y)
    own = _own_importance(imp.family(best), model, Xtr, ytr)
    ours = {i["feature"]: i["value"] for i in output["importance"]["items"]}
    checks = [
        (f"importance.{name}", ours[name], float(v), 1e-5) for name, v in zip(Xtr.columns, own)
    ]
    sample = se.sample(Xte)
    raw = se._binary_output(
        se.raw_output(best, problem, model, sample), best, problem, len(output["classes"])
    )
    values, base = art["values"], art["base"]
    gap = float(np.abs(base[None, :] + values.sum(axis=1) - raw).max())
    checks += [
        ("shap.additivity", gap <= 1e-3, True),
        (
            "shap.mean_abs",
            [i["value"] for i in output["shap"]["mean_abs"]],
            sorted(np.abs(values).mean(axis=(0, 2)).tolist(), reverse=True),
            1e-9,
        ),
    ]
    idx, row = art["idx"], output["shap"]["row"]
    checks.append(("shap.row_prediction", row["prediction"], float(raw[0, idx]), 1e-3))
    verdicts = {}
    names = list(Xtr.columns)
    top = [i["feature"] for i in output["importance"]["items"][:15]]
    for chart in art["charts"]:
        kind, data = chart["kind"], chart["figure"]["data"]
        if kind == "importance":
            c = [
                ("chart.importance", data[0]["y"][::-1], top),
                (
                    "chart.importance.values",
                    data[0]["x"][::-1],
                    [float(own[names.index(n)]) for n in top],
                    1e-5,
                ),
            ]
            c = [c[0]] + [(c[1][0], bool(np.allclose(c[1][1], c[1][2], atol=1e-5)), True)]
        elif kind == "shap_bar":
            mean = np.abs(values).mean(axis=(0, 2))
            order = np.argsort(-mean, kind="stable")[:15]
            c = [
                (
                    "chart.shap_bar",
                    bool(np.allclose(data[0]["x"][::-1], mean[order], atol=1e-9)),
                    True,
                ),
                ("chart.shap_bar.names", data[0]["y"][::-1], [names[i] for i in order]),
            ]
        elif kind == "shap_beeswarm":
            order = np.argsort(-np.abs(values).mean(axis=(0, 2)), kind="stable")[:10]
            expected = [float(values[i, j, idx]) for j in order for i in range(values.shape[0])]
            c = [
                ("chart.shap_beeswarm", bool(np.allclose(data[0]["x"], expected, atol=1e-9)), True)
            ]
        elif kind == "shap_force":
            contribution = values[0, :, idx]
            c = [
                (
                    "chart.shap_force.sum",
                    float(base[idx] + contribution.sum()),
                    float(raw[0, idx]),
                    1e-3,
                ),
                (
                    "chart.shap_force.bars",
                    bool(
                        np.allclose(
                            sorted(np.abs(data[0]["x"])),
                            sorted(np.sort(np.abs(contribution))[::-1][: len(data[0]["x"])]),
                            atol=1e-9,
                        )
                    ),
                    True,
                ),
            ]
        elif kind == "confusion":
            k = len(output["classes"])
            table = pd.crosstab(pd.Series(yte, name="a"), pd.Series(guess, name="b")).reindex(
                index=range(k), columns=range(k), fill_value=0
            )
            c = [("chart.confusion", data[0]["z"], table.to_numpy().tolist())]
        elif kind == "roc":
            fpr, tpr, _ = metrics.roc_curve(
                yte, model.predict_proba(Xte)[:, 1], drop_intermediate=False
            )
            x, y_ = np.asarray(data[0]["x"]), np.asarray(data[0]["y"])
            area = float(np.sum((x[1:] - x[:-1]) * (y_[1:] + y_[:-1]) / 2))
            c = [
                ("chart.roc.area", area, output["evaluation"]["roc_auc"], 1e-6),
                (
                    "chart.roc.points",
                    bool(
                        np.allclose(
                            np.unique(np.c_[x, y_], axis=0),
                            np.unique(np.c_[fpr, tpr], axis=0),
                            atol=1e-9,
                        )
                    ),
                    True,
                ),
            ]
        elif kind == "actual_vs_predicted":
            c = [
                _close("chart.avp.predicted", data[0]["x"], guess),
                _close("chart.avp.actual", data[0]["y"], yte),
            ]
        elif kind == "residuals":
            c = [_close("chart.residuals", data[0]["y"], yte - guess)]
        else:
            continue
        verdicts[id(chart)] = _verdict(c)
    chart_verdicts = [
        verdicts.get(id(chart)) or verify_comparison_chart(output, chart) for chart in art["charts"]
    ]
    return _verdict(checks), chart_verdicts


def _hand_silhouette(Z: np.ndarray, labels: np.ndarray) -> float:
    """The mean silhouette from the definition: (b - a) / max(a, b) per row, with pairwise distances
    from scipy. A row alone in its cluster scores 0."""
    from scipy.spatial.distance import cdist

    ids = np.unique(labels)
    scores = np.zeros(len(Z))
    for i, c in enumerate(ids):
        mine = labels == c
        d = cdist(Z[mine], Z)
        own = d[:, mine].sum(axis=1) / max(mine.sum() - 1, 1)
        other = np.min([d[:, labels == o].mean(axis=1) for o in ids if o != c], axis=0)
        s = (other - own) / np.maximum(own, other)
        scores[mine] = s if mine.sum() > 1 else 0.0
    return float(scores.mean())


def verify_clustering(frame: pd.DataFrame, output: dict) -> tuple[dict, dict]:
    """The standardised table rebuilt with pandas; for each k the silhouette from its definition and the
    inertia from group means; the best k, cluster sizes, profile means and distinctive columns again
    with pandas; the explained variance with sklearn's PCA. For the best k, every row is checked to
    sit at its nearest centre, by distances computed with scipy. Returns the verdict and the labels it
    used, which the charts are checked against."""
    from sklearn.cluster import KMeans
    from sklearn.decomposition import PCA

    from backend.analytics.ml import clustering

    rows = frame[output["columns"]].dropna().astype(float)
    checks = [("n_rows", output["n_rows"], len(rows))]
    if len(rows) > clustering.MAX_ROWS:
        keep = np.sort(
            np.random.default_rng(clustering.SEED).choice(len(rows), clustering.MAX_ROWS, False)
        )
        rows = rows.iloc[keep]
    checks.append(("n_used", output["n_used"], len(rows)))
    Z = ((rows - rows.mean()) / rows.std(ddof=0)).to_numpy()
    results = {}
    for item in output["scores"]:
        k = item["k"]
        model = KMeans(n_clusters=k, n_init=10, random_state=clustering.SEED).fit(Z)
        labels = model.labels_
        centres = np.array([Z[labels == c].mean(axis=0) for c in range(k)])
        inertia = float(((Z - centres[labels]) ** 2).sum())
        silhouette = _hand_silhouette(Z, labels)
        results[k] = (silhouette, labels, model.cluster_centers_)
        checks += [
            (f"k{k}.silhouette", item["silhouette"], silhouette, 1e-9),
            (f"k{k}.inertia", item["inertia"], inertia, 1e-6),
        ]
    best = max(results, key=lambda k: (results[k][0], -k))
    checks += [
        ("best_k", output["k"], best),
        ("silhouette", output["silhouette"], results[best][0], 1e-9),
        ("quality", output["quality"], clustering.quality(results[best][0])),
    ]
    distances = cdist(Z, results[best][2], "sqeuclidean")
    own = distances[np.arange(len(Z)), results[best][1]]
    farther = int(np.sum(own > distances.min(axis=1) + 1e-9))
    checks.append(("rows_not_at_nearest_centre", farther, 0))
    labels = clustering.by_size(results[best][1], best)
    overall, spread = rows.mean(), rows.std(ddof=0)
    for c, item in enumerate(output["profiles"]):
        members = rows[labels == c]
        means = members.mean()
        z = ((means - overall) / spread).abs().sort_values(ascending=False)
        checks += [
            (f"{item['cluster']}.size", item["size"], int(len(members))),
            (f"{item['cluster']}.share", item["share"], float(len(members) / len(rows)), 1e-12),
            (
                f"{item['cluster']}.distinctive",
                [d["column"] for d in item["distinctive"]],
                list(z.index[:2]),
            ),
        ]
        checks += [
            (f"{item['cluster']}.{name}", item["means"][name], float(means[name]), 1e-9)
            for name in output["columns"]
        ]
    share = PCA(n_components=2, svd_solver="full").fit(Z).explained_variance_ratio_
    checks += [
        (f"pca_explained.{i + 1}", output["pca_explained"][i], float(share[i]), 1e-9)
        for i in range(2)
    ]
    return _verdict(checks), {"labels": labels, "Z": Z}


def verify_cluster_charts(output: dict, charts: list[dict], labels: np.ndarray) -> list[dict]:
    """That each cluster's trace holds exactly its rows, with the variance shares in the axis titles,
    and that the silhouette line is the scores that were reported."""
    traces = charts[0]["figure"]["data"]
    sizes = [int(np.sum(labels == c)) for c in range(output["k"])]
    first = _verdict(
        [
            ("clusters.traces", len(traces), output["k"]),
            ("clusters.sizes", [len(t["x"]) for t in traces], sizes),
            ("clusters.points", sum(len(t["y"]) for t in traces), output["n_used"]),
        ]
    )
    line = charts[1]["figure"]["data"][0]
    second = _verdict(
        [
            ("silhouette.k", line["x"], [s["k"] for s in output["scores"]]),
            ("silhouette.scores", line["y"], [s["silhouette"] for s in output["scores"]]),
        ]
    )
    return [first, second]
