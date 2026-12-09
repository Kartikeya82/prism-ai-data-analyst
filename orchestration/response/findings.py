"""The Finding, written by rule from a tool's verified output, so no model call is needed.

Only figures that are in the output are stated. No claim of significance and no cause is given.
"""

import re
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd


def _number(value: float) -> str:
    return f"{value:,.0f}" if abs(value) >= 1000 else f"{value:.3g}"


def _list(names: list[str], limit: int = 3) -> str:
    shown = ", ".join(names[:limit])
    return f"{shown} and {len(names) - limit} more" if len(names) > limit else shown


def _describe(output: dict) -> str:
    return f"{output['row_count']:,} rows and {output['column_count']} columns."


def _outliers(output: dict) -> str:
    found = {n: c for n, c in output["columns"].items() if c["outlier_count"]}
    method = next((c["method"] for c in output["columns"].values()), "iqr")
    rule = "z-score" if method == "zscore" else "IQR"
    if not found:
        return f"No outliers by the {rule} rule in {len(output['columns'])} numeric columns."
    most = max(found, key=lambda n: found[n]["outlier_count"])
    total = sum(c["outlier_count"] for c in found.values())
    return (
        f"{total:,} outliers by the {rule} rule across {len(found)} of "
        f"{len(output['columns'])} numeric columns; most in {most} ({found[most]['outlier_count']:,})."
    )


def _correlation(output: dict) -> str:
    if output["r"] is None:
        return f"{output['x']} and {output['y']} have no correlation to report: one has no spread."
    return (
        f"{output['x']} and {output['y']}: {output['method'].title()} r = {output['r']:.3f} "
        f"over {output['n']:,} rows."
    )


def _matrix(output: dict) -> str:
    pairs = [p for p in output["pairs"] if p["r"] is not None]
    if not pairs:
        return "No pair of numeric columns had a correlation to report."
    top = pairs[0]
    return (
        f"The strongest pair is {top['x']} and {top['y']}: {output['method'].title()} r = "
        f"{top['r']:.3f} over {top['n']:,} rows."
    )


def _distribution(output: dict) -> str:
    skew = output["skewness"]
    shape = "no spread" if skew is None else f"skewness {skew:.2f}"
    best = output["fit"]["suggestion"]
    fit = f"; closest fit: {best}" if best else ""
    return f"{output['column']} (n = {output['n']:,}): {shape}{fit}."


def _categorical(output: dict) -> str:
    values = output["values"]
    if not values:
        return f"{output['column']} has no values."
    top = values[0]
    return (
        f"{output['column']} has {output['cardinality']:,} distinct values over {output['n']:,} "
        f"rows; the most common is {top['value']} ({top['percent']:.1f}%)."
    )


def _full(output: dict) -> str:
    schema = output["schema"]
    parts = [f"Dataset: {schema['row_count']:,} rows, {schema['column_count']} columns"]
    quality = output["quality"]
    parts.append(f"{quality['duplicate_rows']:,} duplicate rows")
    found = {n: c for n, c in output["outliers"]["columns"].items() if c["outlier_count"]}
    if found:
        parts.append(f"outliers in {_list(list(found))}")
    pairs = [p for p in (output["correlation"] or {}).get("pairs", []) if p["r"] is not None]
    if pairs:
        parts.append(
            f"strongest correlation {pairs[0]['x']} and {pairs[0]['y']} (r = {pairs[0]['r']:.2f})"
        )
    return "; ".join(parts) + "."


def _issues_text(issues: dict) -> str:
    columns = issues["columns"]
    gaps = sum(1 for c in columns if c["null_count"])
    text = sum(1 for c in columns if c["suggested_type"])
    return (
        f"{issues['row_count']:,} rows: {issues['duplicate_rows']:,} duplicate rows, "
        f"{gaps} {'column' if gaps == 1 else 'columns'} with missing values, "
        f"{text} text {'column' if text == 1 else 'columns'} that {'is' if text == 1 else 'are'} really numbers or dates."
    )


def _issues(output: dict) -> str:
    return _issues_text(output)


def _hypothesis(output: dict) -> str:
    effect, p = output["effect_size"], output["p_value"]
    shown = "p<0.001" if p < 0.001 else f"p={p:.3f}"
    figures = f"{shown}, {effect['name']}={effect['value']:.2f} ({effect['magnitude']}), n={output['n_total']:,}"
    sig = output["significant"]
    if output["test"] == "chi_squared":
        link = "are associated" if sig else "are not shown to be associated"
        return f"{output['test_name'].capitalize()}: {output['a']} and {output['b']} {link} ({figures})."
    verdict = "differs significantly" if sig else "does not differ significantly"
    return f"{output['test_name']}: {output['value']} {verdict} between {output['group']} groups ({figures})."


def _regression(output: dict) -> str:
    n, target = output["n_used"], output["target"]
    if output["kind"] == "linear":
        strongest = max(
            (c for c in output["coefficients"] if c["name"] != "const"), key=lambda c: abs(c["t"])
        )
        p = "p<0.001" if strongest["p"] < 0.001 else f"p={strongest['p']:.3f}"
        return (
            f"The columns explain {output['r2']:.0%} of the variation in {target} (R²={output['r2']:.2f}, n={n:,}); "
            f"the clearest predictor is {strongest['name']} (coefficient {strongest['coef']:.3g}, {p})."
        )
    return (
        f"The model classifies {target} = {output['classes'][1]} with {output['accuracy']:.1%} accuracy "
        f"and ROC AUC {output['roc_auc']:.2f} on the rows it was fitted on (n={n:,})."
    )


def _ml(output: dict) -> str:
    ev, best = output["evaluation"], output["best"]
    kind = {
        "binary": "binary classification",
        "multiclass": "multiclass classification",
        "regression": "regression",
    }[output["problem"]]
    top = next(m for m in output["models"] if m["name"] == best)
    if output["metric"] == "rmse":
        score = f"CV RMSE {top['cv_mean']:.3g} (std {top['cv_std']:.2g}); on held-out rows RMSE {ev['rmse']:.3g}, MAE {ev['mae']:.3g}"
    else:
        score = f"CV accuracy {top['cv_mean']:.1%} (std {top['cv_std']:.1%}); on held-out rows accuracy {ev['accuracy']:.1%}, ROC AUC {ev['roc_auc']:.2f}"
    warn = " It is no better than guessing." if output["no_better_than_baseline"] else ""
    return (
        f"{kind.capitalize()} of {output['target']}: {best} did best, {score} "
        f"(n={output['n_used']:,}).{warn}{training_note(output)}"
    )


def training_note(output: dict) -> str:
    """What the figures rest on when the table was sampled, and the learning curve label. The
    wording never says a sample is enough: the label is about this model on these columns."""
    found, curve = output.get("memory"), output.get("learning_curve")
    text = ""
    if found and found["loaded"] == "sample":
        text += (
            f" Trained on a stratified sample of {found['sample_size']:,} of {found['original_rows']:,} "
            "rows in the file, drawn because the whole file would not fit in the memory allowed."
        )
    if curve and curve["points"]:
        text += f" Learning curve: {curve['label']}."
    elif curve and found and found["loaded"] == "sample":
        text += f" Learning curve: {curve['label']} ({curve['reason']})"
    return text


def _explain(output: dict) -> str:
    top = [i["feature"] for i in output["shap"]["mean_abs"][:3]]
    ev, best = output["evaluation"], output["best"]
    score = (
        f"RMSE {ev['rmse']:.3g}" if output["metric"] == "rmse" else f"accuracy {ev['accuracy']:.1%}"
    )
    return (
        f"{best} did best ({score} on held-out rows, n={output['n_used']:,}); "
        f"it relies most on {', '.join(top)} (SHAP: what the model uses, not what causes {output['target']})."
    )


def _transform_plan(output: dict) -> str:
    steps = output["steps"]
    if not steps:
        return "Nothing to do: " + (
            output["flagged"][0] if output["flagged"] else "no column fits."
        )
    off = sum(1 for s in steps if not s["default_on"])
    extra = f"; {off} switched off" if off else ""
    left = f" {len(output['flagged'])} columns were left alone." if output["flagged"] else ""
    return f"{len(steps)} steps proposed{extra}.{left} Choose the ones to apply."


def _plan(output: dict) -> str:
    steps = output["steps"]
    if not steps:
        return "No issues found to fix: " + _issues_text(output["issues"])
    off = sum(1 for s in steps if not s["default_on"])
    extra = f"; {off} proposed switched off" if off else ""
    return f"{len(steps)} cleaning steps proposed{extra}. Choose the ones to apply."


def _cluster(output: dict) -> str:
    n = output["n_used"]
    if output["quality"] == "weak":
        return (
            f"No clear groups: the best split, {output['k']} clusters, has a silhouette of "
            f"{output['silhouette']:.2f} over {n:,} rows, so the rows do not separate into real clusters."
        )
    sizes = ", ".join(f"{p['size']:,}" for p in output["profiles"])
    return (
        f"{output['k']} {output['quality']} clusters (silhouette {output['silhouette']:.2f}) "
        f"over {n:,} rows, of {sizes} rows."
    )


WRITERS = {
    "cluster_data": _cluster,
    "detect_issues": _issues,
    "run_hypothesis_test": _hypothesis,
    "run_regression": _regression,
    "compare_models": _ml,
    "explain_model": _explain,
    "train_classifier": _ml,
    "train_regressor": _ml,
    "propose_cleaning_plan": _plan,
    "encode_categorical": _transform_plan,
    "scale_numeric": _transform_plan,
    "create_features": _transform_plan,
    "describe_dataset": _describe,
    "detect_outliers": _outliers,
    "compute_correlation": _correlation,
    "compute_correlation_matrix": _matrix,
    "analyse_distribution": _distribution,
    "analyse_categorical": _categorical,
    "run_full_eda": _full,
}


def _p_value(p: float) -> str:
    return "p<0.001" if p < 0.001 else f"p={p:.3f}"


def _forecast(output: dict) -> str:
    info, ahead = output["series"], output["forecast"]
    first, last = ahead[0], ahead[-1]
    how = "total" if info["how"] == "sum" else "average"
    what = f"{how} {info['value_column']}" if info["aggregated"] else info["value_column"]
    text = (
        f"Forecast of {what} (all rows): about {_number(first['value'])} for the "
        f"{info['frequency']} of {first['date']} (95% range {_number(first['lower'])} to "
        f"{_number(first['upper'])})"
    )
    if len(ahead) > 1:
        text += (
            f", and {_number(last['value'])} for {last['date']} ({_number(last['lower'])} to "
            f"{_number(last['upper'])})"
        )
    text += f", from {info['n_periods']} {info['frequency']}s of data."
    if loaded := info.get("loaded"):
        text += f" Only the {loaded['rows_read']:,} most recent of {loaded['original_rows']:,} rows were read."
    return " ".join([text, *output["warnings"]])


def _series_test(output: dict) -> str:
    info = output["series"]
    effect = {
        "adf": lambda: f"persistence {output['persistence']:.2f}",
        "ljung_box": lambda: f"lag-1 correlation {output['r1']:.2f}",
        "mann_kendall": lambda: (
            f"tau {output['tau']:.2f}, {_number(output['sens_slope'])} per {info['frequency']}"
        ),
    }[output["test"]]()
    return (
        f"{output['verdict'].rstrip('.')} ({_p_value(output['p_value'])}, {effect}, "
        f"n = {output['n']} {info['frequency']}s)."
    )


def _time_series(output: dict) -> str:
    info = output["series"]
    if not info["valid"]:
        return info["reason"]
    return (
        f"{info['value_column']} forms a time series of {info['n_periods']} {info['frequency']}s, "
        f"{info['start']} to {info['end']}, with no gaps."
    )


WRITERS.update(
    forecast_values=_forecast,
    test_stationarity=_series_test,
    test_autocorrelation=_series_test,
    test_trend=_series_test,
    detect_time_series=_time_series,
)


def finding(tool: str, output: dict) -> str | None:
    """The sentence, or None where the model should write it."""
    writer = WRITERS.get(tool)
    return writer(output) if writer else None


CHART_WORDS = re.compile(r"\b(graph|chart|plot|histogram|scatter\w*|pie|donut|visuali[sz]\w*)\b")


def chart_note(question: str, drawn: list[str]) -> str | None:
    """When a chart was asked for: say so if Prism drew a different kind or none at all, so the
    words of the answer never promise a picture that is not there."""
    asked = question.lower()
    if not CHART_WORDS.search(asked):
        return None
    if re.search(r"\b(pie|donut)\b", asked) and drawn:
        return "Prism draws bars, not pie charts."
    if not drawn:
        return (
            "No chart was drawn for this result: Prism charts a number over dates, a number "
            "by label, or two numbers."
        )
    return None


def _plain(value) -> str:
    return str(value).replace("T00:00:00.000", "")


def _long_groups(columns: list[str], rows: list[list]) -> str | None:
    """Dates, a label and a number: the span of dates, and the highest and lowest value with its
    date and label."""
    dates = [row[0] for row in rows]
    values = [row[2] for row in rows]
    if not all(isinstance(d, str) and isinstance(row[1], str) for d, row in zip(dates, rows)):
        return None
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values):
        return None
    when = pd.to_datetime(pd.Series(dates), errors="coerce", format="ISO8601")
    if when.isna().any():
        return None
    high, low = values.index(max(values)), values.index(min(values))
    return (
        f"{columns[2]} by {columns[0]} and {columns[1]}: {len(rows):,} rows from "
        f"{_plain(dates[when.idxmin()])} to {_plain(dates[when.idxmax()])}. "
        f"Highest {_number(values[high])} for {rows[high][1]} on {_plain(dates[high])}, "
        f"lowest {_number(values[low])} for {rows[low][1]} on {_plain(dates[low])}."
    )


def _long_series(
    columns: list[str], rows: list[list], row_count: int, shown_to_model: int
) -> str | None:
    """Dates or labels with one number each, more rows than the model is shown. Written from all the
    rows: highest and lowest, and the span of dates. Nothing is computed that the rows do not hold.
    """
    if len(columns) not in (2, 3) or len(rows) != row_count or len(rows) <= shown_to_model:
        return None
    if len(columns) == 3:
        return _long_groups(columns, rows)
    keys = [row[0] for row in rows]
    values = [row[1] for row in rows]
    if not all(isinstance(k, str) for k in keys) or len(set(keys)) != len(keys):
        return None
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values):
        return None
    high, low = values.index(max(values)), values.index(min(values))
    when = pd.to_datetime(pd.Series(keys), errors="coerce", format="ISO8601")
    if when.notna().all():
        first, last = _plain(keys[when.idxmin()]), _plain(keys[when.idxmax()])
        return (
            f"{columns[1]} by {columns[0]}: {row_count:,} rows from {first} to {last}. "
            f"Highest {_number(values[high])} on {_plain(keys[high])}, "
            f"lowest {_number(values[low])} on {_plain(keys[low])}."
        )
    return (
        f"{columns[1]} by {columns[0]}, {row_count:,} values: highest {_plain(keys[high])} at "
        f"{_number(values[high])}, lowest {_plain(keys[low])} at {_number(values[low])}."
    )


def sql_finding(
    columns: list[str], rows: list[list], row_count: int = 0, shown_to_model: int = 0
) -> str | None:
    """A single value, or a long series the model would only see the start of; any other shape is
    left to the model."""
    if shown_to_model and (long := _long_series(columns, rows, row_count, shown_to_model)):
        return long
    if len(columns) == 1 and len(rows) == 1 and rows[0][0] is not None:
        value = rows[0][0]
        shown = (
            _number(value)
            if isinstance(value, (int, float)) and not isinstance(value, bool)
            else str(value)
        )
        return f"{columns[0]}: {shown}."
    return None


SHARE_NAMES = re.compile(r"pct|percent|share|contribution|ratio|rate", re.IGNORECASE)
# Measures that do not add up across groups, so a total or a share of them means nothing.
NOT_ADDITIVE = re.compile(r"avg|average|mean|median|min|max|std|var|price|score", re.IGNORECASE)
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
GROUPED = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
SCALES = (1, 1e3, 1e6, 1e9)
LABEL_LIMIT = 40


def derived_figures(columns: list[str], rows: list[list], row_count: int) -> dict | None:
    """Figures a person asking "what is each one's share" or "what is the difference" is after, worked
    out here so the model never does arithmetic: the total of a measure, each group's share of it,
    and the gap between the first two groups. Only for a complete result of one label column and
    numbers (at most 20 rows), when the measure is not already a share or a rate."""
    if not rows or row_count != len(rows) or len(rows) > 20 or len(columns) < 2:
        return None
    if not all(isinstance(r[0], str) for r in rows):
        return None
    measure = next(
        (
            i
            for i in range(1, len(columns))
            if not SHARE_NAMES.search(columns[i])
            and not NOT_ADDITIVE.search(columns[i])
            and all(isinstance(r[i], (int, float)) and not isinstance(r[i], bool) for r in rows)
        ),
        None,
    )
    if measure is None:
        return None
    values = [float(r[measure]) for r in rows]
    total = sum(values)
    found: dict = {"measure": columns[measure], "total": round(total, 2)}
    if total > 0 and all(v >= 0 for v in values):
        found["share_percent"] = {
            r[0][:LABEL_LIMIT]: round(100 * v / total, 2) for r, v in zip(rows, values)
        }
    if len(rows) >= 2 and values[1] != 0:
        first, second = rows[0][0][:LABEL_LIMIT], rows[1][0][:LABEL_LIMIT]
        found["gap"] = {
            "between": [first, second],
            "amount": round(values[0] - values[1], 2),
            "percent_of_second": round(100 * (values[0] - values[1]) / abs(values[1]), 2),
        }
    return found


def _allowed(
    columns: list[str], rows: list[list], derived: dict | None, extra: list[float]
) -> list[float]:
    values = list(extra)
    for row in rows:
        for cell in row:
            if isinstance(cell, (int, float)) and not isinstance(cell, bool):
                values.append(float(cell))
            elif isinstance(cell, str):  # a label such as "2024-03" or "Q1"
                values += [
                    float(n.replace(",", ""))
                    for n in NUMBER.findall(cell)
                    if n.replace(",", "").replace(".", "", 1).isdigit()
                ]
    if derived:
        values.append(derived["total"])
        values += list(derived.get("share_percent", {}).values())
        if "gap" in derived:
            values += [derived["gap"]["amount"], derived["gap"]["percent_of_second"]]
    return values


def numbers_supported(
    text: str,
    columns: list[str],
    rows: list[list],
    derived: dict | None,
    question: str,
    counts: list[int],
) -> bool:
    """Every number in the wording is one the result states (or rounds to it), or one the derived
    figures give, or one the question or the row counts give; a thousands comma in the wrong place
    ("182,3811") is a misprint and fails."""
    allowed = _allowed(columns, rows, derived, [float(n) for n in counts])
    asked = [
        float(n.replace(",", ""))
        for n in NUMBER.findall(question)
        if n.replace(",", "").replace(".", "", 1).isdigit()
    ]
    for token in NUMBER.findall(text):
        token = token.rstrip(",.")
        if not token:
            continue
        if not GROUPED.fullmatch(token):
            return False
        value = float(token.replace(",", ""))
        places = len(token.split(".")[1]) if "." in token else 0
        if value in asked or any(
            _rounds_to(x / scale, value, places) for scale in SCALES for x in allowed
        ):
            continue
        return False
    return True


def _rounds_to(x: float, value: float, places: int) -> bool:
    """`x` written to `places` decimals (rounded half up) is `value`."""
    step = Decimal(1).scaleb(-places)
    return Decimal(repr(x)).quantize(step, rounding=ROUND_HALF_UP) == Decimal(repr(value)).quantize(
        step
    )
