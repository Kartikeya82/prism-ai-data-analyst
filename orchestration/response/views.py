"""How an analysis is shown: its tables, method citation, code and check note.

All of it is fixed text and code. The model only picks the tool and words the finding.
"""

TESTS = {"shapiro": "Shapiro-Wilk", "dagostino": "D'Agostino-Pearson"}
BADLY_FITTED = "not approximately normally distributed"


def where(source: dict) -> str:
    return (
        f"the table {source['table']} in your SQLite database"
        if "table" in source
        else "your local file"
    )


def _table(columns: list[str], rows: list[list], title: str = "") -> dict:
    return {"title": title, "columns": columns, "rows": rows, "row_count": len(rows)}


def _p(test: dict) -> str:
    if test["p_value"] is None:
        return "could not be tested"
    return "p<0.001" if test["p_value"] < 0.001 else f"p={test['p_value']:.3f}"


def _test_names(tests) -> str:
    return " and ".join(sorted({TESTS[test["test"]] for test in tests}))


def tables(tool: str, output: dict) -> list[dict]:
    """The tables of an analysis, the main one first. Only the main one is shown to the model."""
    if tool == "describe_dataset":
        keys = [
            "type",
            "null_count",
            "unique_count",
            "mean",
            "median",
            "std",
            "min",
            "p25",
            "p75",
            "max",
        ]
        heads = [
            "column",
            "type",
            "missing",
            "distinct",
            "mean",
            "median",
            "std dev",
            "min",
            "25%",
            "75%",
            "max",
        ]
        return [
            _table(heads, [[name, *(c[k] for k in keys)] for name, c in output["columns"].items()])
        ]
    if tool == "detect_outliers":
        rows = [
            [name, c["outlier_count"], ", ".join(map(str, c["outlier_indices_sample"])) or None]
            for name, c in output["columns"].items()
        ]
        return [_table(["column", "outliers", "first row positions (from 0)"], rows)]
    if tool == "compute_correlation":
        row = [output["x"], output["y"], output["method"], output["r"], output["n"]]
        return [_table(["first column", "second column", "method", "r", "rows"], [row])]
    if tool == "compute_correlation_matrix":
        names = output["columns"]
        return [
            _table(
                ["first column", "second column", "r", "rows"],
                [[p["x"], p["y"], p["r"], p["n"]] for p in output["pairs"]],
            ),
            _table(
                ["column", *names],
                [[name, *row] for name, row in zip(names, output["matrix"])],
                "Correlation matrix",
            ),
        ]
    if tool == "analyse_distribution":
        fit = output["fit"]
        rows = [
            ["values", output["n"]],
            ["skewness", output["skewness"]],
            ["excess kurtosis", output["kurtosis"]],
            ["normality test", f"{TESTS[output['normality']['test']]}, {_p(output['normality'])}"],
            ["closest of normal, log-normal and uniform", fit["suggestion"]],
            *[[f"distance from {name}", d] for name, d in fit["ks"].items()],
        ]
        edges = output["edges"]
        bins = [[low, high, n] for low, high, n in zip(edges, edges[1:], output["counts"])]
        return [
            _table(["measure", "value"], rows),
            _table(["from", "to", "count"], bins, "Histogram bins"),
        ]
    rows = [[v["value"], v["count"], v["percent"]] for v in output["values"]]
    if output["other_count"]:
        rows.append(
            [
                f"other ({output['cardinality'] - len(output['values'])} values)",
                output["other_count"],
                100 * output["other_count"] / output["n"],
            ]
        )
    return [_table(["value", "count", "percent"], rows)]


def citation(tool: str, output: dict, source: dict) -> str:
    place = where(source)
    if tool == "describe_dataset":
        return (
            f"I computed statistics for {output['column_count']} columns over "
            f"{output['row_count']:,} rows of {place} with numpy. Quartiles use linear "
            "interpolation; the standard deviation divides by n - 1."
        )
    if tool == "detect_outliers":
        columns = output["columns"]
        method = next((c["method"] for c in columns.values()), "iqr")
        rule = (
            "I used z-scores because you asked for them: values more than 3 standard deviations "
            "from the mean are outliers."
            if method == "zscore"
            else "I used the IQR rule, the default: values more than 1.5 times the interquartile "
            "range below the first quartile or above the third are outliers."
        )
        return f"{rule} Checked {len(columns)} numeric columns of {place}."
    if tool == "compute_correlation":
        method = output["method"].title()
        reason = (
            "both variables are approximately normally distributed"
            if method == "Pearson"
            else f"at least one variable is {BADLY_FITTED}"
        )
        tests = output["normality"]
        figures = ", ".join(f"{name} {_p(test)}" for name, test in tests.items())
        return (
            f"I used {method} correlation because {reason} ({_test_names(tests.values())}: "
            f"{figures}), on {output['n']:,} rows of {place}."
        )
    if tool == "compute_correlation_matrix":
        method, tests = output["method"].title(), output["normality"]
        failed = [name for name, test in tests.items() if not test["normal"]]
        shown = failed or list(tests)
        reason = (
            f"at least one column is {BADLY_FITTED}"
            if failed
            else "every column is approximately normally distributed"
        )
        figures = ", ".join(f"{name} {_p(tests[name])}" for name in shown)
        return (
            f"I used {method} correlation for every pair because {reason} "
            f"({_test_names(tests.values())}: {figures}). Each pair uses the rows of {place} "
            "where both values are present."
        )
    if tool == "analyse_distribution":
        test = output["normality"]
        return (
            f"I counted {output['column']} from {place} into 30 equal-width bins "
            f"(n = {output['n']:,}). Normality: {TESTS[test['test']]} {_p(test)}. The closest fit "
            "is the distribution with the smallest Kolmogorov-Smirnov distance."
        )
    flag = " That is a high number of distinct values." if output["high_cardinality"] else ""
    return (
        f"I counted the values of {output['column']} in {place} (n = {output['n']:,}, "
        f"{output['cardinality']:,} distinct).{flag}"
    )


def overall(output: dict) -> dict:
    """One verdict for an analysis and its charts: the worst of them, with every check listed."""
    verdicts = [output["validation"], *(chart["validation"] for chart in output.get("charts", []))]
    differ = [d for verdict in verdicts for d in verdict["discrepancies"]]
    checked = [name for verdict in verdicts for name in verdict["checked_values"]]
    status = "fail" if differ else "pass" if checked else "warn"
    return {"status": status, "checked_values": checked, "discrepancies": differ}


def note(output: dict) -> str:
    verdict = output["validation"]
    checked, differ = len(verdict["checked_values"]), verdict["discrepancies"]
    if verdict["status"] == "warn":
        return "There were no figures to check."
    if differ:
        names = ", ".join(d["value"] for d in differ[:5])
        return f"{len(differ)} of {checked} figures did not match the independent check: {names}."
    text = f"{checked} checks passed: figures computed with numpy agreed with pandas or scipy."
    if output.get("charts"):
        text += " The values drawn in the charts were checked against the data."
    if "normality" in output:
        text += " The normality test results come from scipy alone and are not cross-checked."
    if "column_count" in output:
        text += " Distinct-value counts are not cross-checked."
    return text


def code(tool: str, output: dict, source: dict) -> str:
    """Python that reproduces the figures, from fixed templates."""
    if "table" in source:
        quoted = '"' + source["table"].replace('"', '""') + '"'
        load = (
            "import sqlite3\n"
            f"df = pd.read_sql_query({'SELECT * FROM ' + quoted!r}, "
            'sqlite3.connect("your_database.db"))'
        )
    else:
        load = 'df = pd.read_csv("your_file.csv")  # the file you loaded'
    lines = ["import numpy as np", "import pandas as pd", "from scipy import stats", "", load, ""]
    if tool == "describe_dataset":
        lines += ["print(df.describe().T)", "print(df.isna().sum())", "print(df.nunique())"]
    elif tool == "detect_outliers":
        method = next((c["method"] for c in output["columns"].values()), "iqr")
        lines.append(f"x = df[{list(output['columns'])!r}].astype(float)")
        if method == "zscore":
            lines.append('outside = np.abs(stats.zscore(x, nan_policy="omit")) > 3')
        else:
            lines += [
                "q1, q3 = x.quantile(0.25), x.quantile(0.75)",
                "outside = (x < q1 - 1.5 * (q3 - q1)) | (x > q3 + 1.5 * (q3 - q1))",
            ]
        lines.append("print(outside.sum())")
    elif tool in ("compute_correlation", "compute_correlation_matrix"):
        names = [output["x"], output["y"]] if tool == "compute_correlation" else output["columns"]
        lines.append(f'print(df[{names!r}].corr(method="{output["method"]}"))')
    elif tool == "analyse_distribution":
        test = "shapiro" if output["normality"]["test"] == "shapiro" else "normaltest"
        lines += [
            f"x = df[{output['column']!r}].dropna()",
            "counts, edges = np.histogram(x, bins=30)",
            "print(counts, x.skew(), x.kurt())",
            f"print(stats.{test}(x))",
        ]
    else:
        lines += [
            f"x = df[{output['column']!r}]",
            "print(x.value_counts().head(10))",
            "print(x.value_counts(normalize=True).head(10) * 100)",
        ]
    return "\n".join(lines)
