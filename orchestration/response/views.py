"""How an analysis is shown: its tables, method citation, code and check note.

All of it is fixed text and code. The model only picks the tool and words the finding.
"""

import json

from backend.data import origins
from orchestration.response import meanings

TESTS = {"shapiro": "Shapiro-Wilk", "dagostino": "D'Agostino-Pearson"}
BADLY_FITTED = "not approximately normally distributed"


def where(source: dict) -> str:
    if "table" in source:
        return f"the table {source['table']} in your SQLite database"
    dataset_id = source.get("dataset_id")
    return (dataset_id and origins.describe(dataset_id)) or "your local file"


def _load_line(source: dict) -> str:
    origin = origins.get(source["dataset_id"]) if source.get("dataset_id") else None
    if origin is None:
        return 'df = pd.read_csv("your_file.csv")  # the file you loaded'
    if origin["kind"] == "sheet" and not origin["cleaned"]:
        return f'df = pd.read_excel("your_workbook.xlsx", sheet_name={origin["sheet"]!r})'
    return 'df = pd.read_parquet("your_table.parquet")  # the table Prism saved'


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
    if tool == "run_full_eda":
        return [_table(["section", "item", "value"], _summary(output))]
    if "series" in output:
        return _series_tables(tool, output)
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
    if tool in ("detect_issues", "propose_cleaning_plan"):
        return _cleaning_tables(tool, output)
    if tool in ("encode_categorical", "scale_numeric", "create_features"):
        return [_transform_table(output)]
    if tool == "run_hypothesis_test":
        return _hypothesis_tables(output)
    if tool == "run_regression":
        return _regression_tables(output)
    if tool in ML_TOOLS:
        return _ml_tables(output)
    if tool == "cluster_data":
        return _cluster_tables(output)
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


STEP_NAMES = {
    "drop_duplicates": "remove duplicate rows",
    "drop_column": "drop column",
    "cast_numeric": "convert to numbers",
    "cast_datetime": "convert to dates",
    "impute_median": "fill with the median",
    "impute_mode": "fill with the most frequent value",
    "one_hot": "one-hot encode",
    "label": "label encode",
    "standard": "standardise",
    "minmax": "rescale to 0-1",
    "datetime_parts": "add date parts",
    "log": "add the log",
    "squared": "add the square",
    "interaction": "add the product",
}


def _hypothesis_tables(output: dict) -> list[dict]:
    effect = output["effect_size"]
    df = output["df"]
    rows = [
        ["test", output["test_name"]],
        ["statistic", output["statistic"]],
        [
            "degrees of freedom",
            None if df is None else (" and ".join(map(str, df)) if isinstance(df, list) else df),
        ],
        ["p-value", output["p_value"]],
        [effect["name"], f"{effect['value']:.3f} ({effect['magnitude']})"],
        ["sample size", output["n_total"]],
    ]
    if output["assumptions"]:
        levene = output["assumptions"]["levene"]
        rows.append(
            [
                "equal variances (Levene)",
                f"p={levene['p_value']:.3f}: {'yes' if levene['equal_variance'] else 'no'}",
            ]
        )
    if output["expected_below_5"] is not None:
        rows.append(["expected counts under 5", output["expected_below_5"]])
    tables = [_table(["measure", "value"], rows)]
    if output["groups"]:
        tables.append(
            _table(
                ["group", "n", "mean", "median", "normal (Shapiro-Wilk or D'Agostino)"],
                [
                    [
                        g["name"],
                        g["n"],
                        g["mean"],
                        g["median"],
                        _p(output["assumptions"]["normality"][g["name"]]),
                    ]
                    for g in output["groups"]
                ],
                "Groups",
            )
        )
    else:
        tables.append(
            _table(
                [""] + output["contingency"]["columns"],
                [
                    [name, *row]
                    for name, row in zip(
                        output["contingency"]["rows"], output["contingency"]["observed"]
                    )
                ],
                "Observed counts",
            )
        )
    return tables


def _regression_tables(output: dict) -> list[dict]:
    linear = output["kind"] == "linear"
    if linear:
        facts = [
            ["R-squared", output["r2"]],
            ["adjusted R-squared", output["adj_r2"]],
            ["Durbin-Watson", output["durbin_watson"]],
        ]
        coefficients = _table(
            ["term", "coefficient", "std. error", "t", "p-value"],
            [[c["name"], c["coef"], c["se"], c["t"], c["p"]] for c in output["coefficients"]],
            "Coefficients",
        )
    else:
        facts = [
            ["predicts", f"{output['target']} = {output['classes'][1]}"],
            ["accuracy (on the rows used to fit)", output["accuracy"]],
            ["ROC AUC (on the rows used to fit)", output["roc_auc"]],
        ]
        coefficients = _table(
            ["term", "coefficient", "odds ratio"],
            [[c["name"], c["coef"], c["odds_ratio"]] for c in output["coefficients"]],
            "Coefficients",
        )
    facts = [["kind", "linear regression" if linear else "logistic regression"]] + facts
    facts += [["sample size", output["n_used"]], ["rows left out (gaps)", output["n_dropped"]]]
    tables = [_table(["measure", "value"], facts), coefficients]
    if not linear:
        a, b = output["classes"]
        (tn, fp), (fn, tp) = output["confusion_matrix"]
        tables.append(
            _table(["actual \\ predicted", a, b], [[a, tn, fp], [b, fn, tp]], "Confusion matrix")
        )
        tables.append(
            _table(
                ["class", "precision", "recall", "F1", "rows"],
                [
                    [r["class"], r["precision"], r["recall"], r["f1"], r["support"]]
                    for r in output["report"]
                ],
                "Per class",
            )
        )
    tables.append(
        _table(
            ["predictor", "VIF", "note"],
            [
                [
                    v["name"],
                    v["vif"],
                    "high: it overlaps with other predictors" if v["high"] else "",
                ]
                for v in output["vif"]
            ],
            "Overlap between predictors",
        )
    )
    if output["excluded"]:
        tables.append(
            _table(
                ["column", "left out because"],
                [[e["column"], e["reason"]] for e in output["excluded"]],
                "Left out",
            )
        )
    return tables


def _cluster_tables(output: dict) -> list[dict]:
    columns = output["columns"]
    head = [
        ["clusters (k)", output["k"]],
        ["silhouette score", output["silhouette"]],
        ["separation", output["quality"]],
        ["sample size", output["n_used"]],
        ["rows left out (gaps)", output["n_dropped"]],
        ["rows kept at random (cap 3,000)", output["n_used"] if output["sampled"] else None],
        ["columns used", ", ".join(columns)],
    ]
    tables = [
        _table(["measure", "value"], [row for row in head if row[1] is not None]),
        _table(
            ["cluster", "rows", "share %", *columns],
            [
                [p["cluster"], p["size"], 100 * p["share"], *(p["means"][c] for c in columns)]
                for p in output["profiles"]
            ]
            + [["all rows", output["n_used"], 100.0, *(output["overall"][c] for c in columns)]],
            "Cluster profiles (column means)",
        ),
        _table(
            ["clusters tried", "silhouette", "inertia", ""],
            [
                [s["k"], s["silhouette"], s["inertia"], "chosen" if s["k"] == output["k"] else ""]
                for s in output["scores"]
            ],
            "Choosing k",
        ),
    ]
    if output["excluded"]:
        tables.append(
            _table(
                ["column", "left out because"],
                [[e["column"], e["reason"]] for e in output["excluded"]],
                "Left out",
            )
        )
    return tables


ML_TOOLS = ("compare_models", "train_classifier", "train_regressor", "explain_model")
PROBLEM_NAMES = {
    "binary": "binary classification",
    "multiclass": "multiclass classification",
    "regression": "regression",
}


def _ml_tables(output: dict) -> list[dict]:
    ev, rmse = output["evaluation"], output["metric"] == "rmse"
    head = [
        ["problem type", PROBLEM_NAMES[output["problem"]]],
        ["sample size", output["n_used"]],
        ["rows left out (gaps)", output["n_dropped"]],
        ["rows kept at random (cap 20,000)", output["n_used"] if output["sampled"] else None],
        [f"{'RMSE' if rmse else 'accuracy'} of always guessing", output["baseline"]],
        ["best model", output["best"]],
    ]
    if rmse:
        head += [
            ["RMSE, held-out rows", ev["rmse"]],
            ["MAE, held-out rows", ev["mae"]],
            ["R-squared, held-out rows", ev["r2"]],
        ]
    else:
        head += [
            ["accuracy, held-out rows", ev["accuracy"]],
            ["ROC AUC, held-out rows", ev["roc_auc"]],
        ]
    found, curve = output.get("memory"), output.get("learning_curve")
    if found and found["loaded"] == "sample":
        head.insert(2, ["rows in the file", found["original_rows"]])
        head.insert(3, ["table loaded as", "a stratified sample drawn by DuckDB"])
    if curve:
        head.append(
            [
                "learning curve",
                curve["label"] + (f" ({curve['reason']})" if curve["reason"] else ""),
            ]
        )
    tables = [
        _table(["measure", "value"], [row for row in head if row[1] is not None]),
        _table(
            ["model", f"CV {'RMSE' if rmse else 'accuracy'}", "std", "time (s)", ""],
            [
                [
                    m["name"],
                    m["cv_mean"],
                    m["cv_std"],
                    m["train_seconds"],
                    "best" if m["name"] == output["best"] else "",
                ]
                for m in output["models"]
            ],
            "Cross-validation (5 folds)",
        ),
    ]
    if found and found["class_counts"]:
        counts = found["class_counts"]
        tables.append(
            _table(
                ["class", "rows in the file", "rows trained on"],
                [
                    [name, counts["original"].get(name, 0), counts["sample"][name]]
                    for name in counts["sample"]
                ],
                "Rows of each class",
            )
        )
    if curve and curve["points"]:
        tables.append(
            _table(
                ["sample size", "trained on", f"mean {'RMSE' if rmse else 'accuracy'}", "spread"],
                [[p["sample_size"], p["trained_on"], p["mean"], p["std"]] for p in curve["points"]],
                f"Learning curve ({curve['label']})",
            )
        )
    if not rmse:
        a = output["classes"]
        tables.append(
            _table(
                ["actual \\ predicted", *a],
                [[name, *row] for name, row in zip(a, ev["confusion_matrix"])],
                "Confusion matrix (held-out rows)",
            )
        )
        tables.append(
            _table(
                ["class", "precision", "recall", "F1", "rows"],
                [
                    [r["class"], r["precision"], r["recall"], r["f1"], r["support"]]
                    for r in ev["report"]
                ],
                "Per class (held-out rows)",
            )
        )
    if "importance" in output:
        imp, sh = output["importance"], output["shap"]
        tables.append(
            _table(
                ["column", "importance"],
                [[i["feature"], i["value"]] for i in imp["items"]],
                f"Feature importance ({imp['method']})",
            )
        )
        tables.append(
            _table(
                ["column", "mean |SHAP|"],
                [[i["feature"], i["value"]] for i in sh["mean_abs"]],
                f"Average effect on {sh['output']} (SHAP, {sh['n_rows']} held-out rows)",
            )
        )
    if output["excluded"]:
        tables.append(
            _table(
                ["column", "left out because"],
                [[e["column"], e["reason"]] for e in output["excluded"]],
                "Left out",
            )
        )
    return tables


def _memory_citation(output: dict) -> str:
    """How the table was sampled and what the learning curve compares, in words."""
    found, curve = output.get("memory"), output.get("learning_curve")
    text = ""
    if found and found["loaded"] == "sample":
        text += (
            f" The file has {found['original_rows']:,} rows; one run needs about "
            f"{found['estimate_mb']:,.0f} MB (an estimate) and {found['budget_mb']:,.0f} MB is allowed, "
            f"so DuckDB drew {found['sample_size']:,} rows from the file"
            + (
                " with a quota from each class, in proportion to its size."
                if found["class_counts"]
                else " at random."
            )
        )
    if curve and curve["points"]:
        sizes = ", ".join(f"{p['sample_size']:,}" for p in curve["points"])
        text += (
            f" Learning curve: {curve['model']} refitted on samples of {sizes} rows (each fold trains on "
            "80% of them), always scored on the same held-out folds, and the largest size compared with "
            f"10,000 fold by fold ({curve['label']}). A sample is never called sufficient; the label "
            "describes this model on these columns. The check refitted the smallest size; the other "
            "sizes' scores were checked for arithmetic only."
        )
    elif curve and curve["reason"] and found and found["loaded"] == "sample":
        text += f" No learning curve: {curve['reason']}"
    return text


def _ml_citation(output: dict, place: str) -> str:
    rmse = output["metric"] == "rmse"
    best = next(m for m in output["models"] if m["name"] == output["best"])
    metric = "RMSE" if rmse else "accuracy"
    others = [m["name"] for m in output["models"] if m["name"] != output["best"]]
    text = (
        f"The target {output['target']} in {place} is a {PROBLEM_NAMES[output['problem']]} problem "
        "(decided by rule from its values). "
        f"I selected {output['best']} as the best performer with CV {metric}={best['cv_mean']:.3f} "
        f"(std={best['cv_std']:.3f}, 5-fold{'' if rmse else ' stratified'} cross-validation)."
    )
    if others:
        text += f" {' and '.join(others)} {'was' if len(others) == 1 else 'were'} also evaluated; see the comparison table."
    ev = output["evaluation"]
    text += (
        f" The held-out figures come from a model fitted on {ev['n_train']:,} rows and scored on "
        f"the other {ev['n_test']:,} (a fixed 80/20 split)."
    )
    text += f" n={output['n_used']:,} rows"
    text += f" (a random sample of {output['n_rows']:,})" if output["sampled"] else ""
    text += f"; {output['n_dropped']:,} rows with a gap were left out and nothing was filled in."
    text += _memory_citation(output)
    if output["no_better_than_baseline"]:
        text += (
            " Warning: the best model is no better than always guessing"
            f"{'' if rmse else ' the most common class'} ({output['baseline']:.3f}), so these columns do not predict it."
        )
    if output["dropped_rows_warning"]:
        text += " Warning: " + output["dropped_rows_warning"]
    if "importance" in output:
        imp, sh = output["importance"], output["shap"]
        text += (
            f" Feature importances are computed as {imp['method']}: {imp['description']}."
            f" SHAP values come from shap.{sh['method']} on {sh['n_rows']} held-out rows: each row's values "
            f"add up to the model's output for {sh['output']} minus its average ({sh['base_value']:.3g}). "
            "They describe what the model relies on, not what causes the outcome."
        )
    return text


def _ml_code(output: dict) -> list[str]:
    rmse = output["metric"] == "rmse"
    cols = output["columns"]
    lines = [
        "from sklearn.model_selection import cross_val_score, train_test_split",
        "from sklearn.ensemble import RandomForest" + ("Regressor" if rmse else "Classifier"),
        f"data = df[{[*cols, output['target']]!r}].dropna()",
        f"X = pd.get_dummies(data[{cols!r}], drop_first=True, dtype=float)",
        f"y = data[{output['target']!r}]" + ("" if rmse else ".astype(str)"),
        "model = RandomForest" + ("Regressor" if rmse else "Classifier") + "(100, random_state=42)",
    ]
    lines.append(
        "print(cross_val_score(model, X, y, cv=5, scoring='neg_root_mean_squared_error'))"
        if rmse
        else "print(cross_val_score(model, X, y, cv=5, scoring='accuracy'))  # stratified folds"
    )
    if "importance" in output:
        lines += [
            "import shap",
            "model.fit(X, y)",
            "print(dict(zip(X.columns, model.feature_importances_)))  # or abs coefficients for linear models",
            "shap.summary_plot(shap.TreeExplainer(model).shap_values(X.iloc[:200]), X.iloc[:200])",
        ]
    return lines


WHOLE_TABLE_TOOLS = (
    "run_full_eda",
    "describe_dataset",
    "detect_outliers",
    "compute_correlation_matrix",
)
MODEL_TOOLS = (
    "compare_models",
    "train_classifier",
    "train_regressor",
    "explain_model",
    "run_regression",
)


def rescale_note(
    tool: str, arguments: dict, rescaled: list[str], query: str = ""
) -> tuple[str, str] | None:
    """(short, long) warning when an answer is about a column that an earlier step rescaled, whose
    sums, averages and errors are then not in the original units; None if nothing applies."""
    if not rescaled or tool in (
        "detect_issues",
        "propose_cleaning_plan",
        "encode_categorical",
        "scale_numeric",
        "create_features",
    ):
        return None
    if tool == "run_sql_query":
        involved = [c for c in rescaled if c.lower() in query.lower()]
    elif tool in MODEL_TOOLS:
        target = arguments.get("target")
        named = arguments.get("features")
        involved = [c for c in rescaled if c == target]
        if (
            tool == "run_regression"
        ):  # its coefficients are per standard deviation of each predictor
            involved += [c for c in rescaled if c != target and (not named or c in named)]
    else:
        text = json.dumps(arguments).lower()
        involved = [c for c in rescaled if f'"{c.lower()}"' in text]
        if not involved and tool in WHOLE_TABLE_TOOLS and not arguments.get("columns"):
            involved = list(rescaled)
    if not involved:
        return None
    shown = ", ".join(involved[:4]) + (
        f" and {len(involved) - 4} more" if len(involved) > 4 else ""
    )
    one = len(involved) == 1
    short = (
        f"Note: {shown} {'was' if one else 'were'} rescaled by an earlier step, so "
        f"{'it is' if one else 'they are'} not in the original units."
    )
    long = (
        f"Warning: {shown} {'was' if one else 'were'} standardised or rescaled to 0-1 by an earlier step, "
        f"so sums, averages and errors for {'it' if one else 'them'} are not in the original units, and "
        "regression coefficients are per standard deviation. Ask on the original file for real units."
    )
    return short, long


def _transform_table(output: dict) -> dict:
    if not output["steps"]:
        notes = output["flagged"] or ["Nothing to do on this data."]
        return _table(["note"], [[text] for text in notes])
    return _table(
        ["step", "what", "column", "reason", "proposed"],
        [
            [
                s["id"],
                STEP_NAMES[s["kind"]],
                s["column"],
                s["citation"],
                "on" if s["default_on"] else "off",
            ]
            for s in output["steps"]
        ],
    )


def _cleaning_tables(tool: str, output: dict) -> list[dict]:
    issues = output["issues"] if tool == "propose_cleaning_plan" else output
    columns = _table(
        ["column", "type", "missing", "missing %", "text that is really"],
        [
            [c["column"], c["type"], c["null_count"], c["null_percent"], c["suggested_type"]]
            for c in issues["columns"]
        ],
        "Columns",
    )
    if tool == "detect_issues" or not output["steps"]:
        return [columns]
    steps = _table(
        ["step", "what", "column", "reason", "proposed"],
        [
            [
                s["id"],
                STEP_NAMES[s["kind"]],
                s["column"],
                s["citation"],
                "on" if s["default_on"] else "off",
            ]
            for s in output["steps"]
        ],
    )
    return [steps, columns]


def _hypothesis_code(output: dict) -> list[str]:
    test = output["test"]
    if test == "chi_squared":
        return [
            f"table = pd.crosstab(df[{output['a']!r}], df[{output['b']!r}])",
            "print(stats.chi2_contingency(table, correction=False))",
        ]
    lines = [
        f"groups = [g[{output['value']!r}].dropna() for _, g in df.groupby({output['group']!r})]",
        "print(stats.levene(*groups, center='median'))",
    ]
    call = {
        "student": "stats.ttest_ind(*groups, equal_var=True)",
        "welch": "stats.ttest_ind(*groups, equal_var=False)",
        "mann_whitney": "stats.mannwhitneyu(*groups, method='asymptotic')",
        "anova": "stats.f_oneway(*groups)",
        "kruskal": "stats.kruskal(*groups)",
    }[test]
    return lines + [f"print({call})"]


def cleaning_code(steps: list[dict]) -> str:
    """pandas that does what the steps did, from fixed templates, in the order they ran."""
    lines = [
        "import numpy as np",
        "import pandas as pd",
        "",
        'df = pd.read_csv("your_file.csv")  # the file you loaded',
    ]
    for s in steps:
        kind, c, p = s["kind"], repr(s["column"]), s["parameters"]
        if kind == "drop_duplicates":
            lines.append("df = df.drop_duplicates().reset_index(drop=True)")
        elif kind == "drop_column":
            lines.append(f"df = df.drop(columns=[{c}])")
        elif kind == "cast_numeric":
            lines.append(f'df[{c}] = pd.to_numeric(df[{c}], errors="coerce")')
        elif kind == "cast_datetime":
            lines.append(f'df[{c}] = pd.to_datetime(df[{c}], format="mixed", errors="coerce")')
        elif kind == "impute_median":
            lines.append(f"df[{c}] = df[{c}].fillna(df[{c}].median())  # {p['value']:.6g}")
        elif kind == "impute_mode":
            lines.append(f"df[{c}] = df[{c}].fillna({p['value']!r})")
        elif kind == "one_hot":
            lines.append(f"df = pd.get_dummies(df, columns=[{c}], dtype=int)")
        elif kind == "label":
            lines.append(f'df[{c}] = df[{c}].astype("category").cat.codes')
        elif kind == "standard":
            lines.append(f"df[{c}] = (df[{c}] - df[{c}].mean()) / df[{c}].std(ddof=0)")
        elif kind == "minmax":
            lines.append(f"df[{c}] = (df[{c}] - df[{c}].min()) / (df[{c}].max() - df[{c}].min())")
        elif kind == "datetime_parts":
            name = s["column"]
            lines += [
                f"df[{c}] = pd.to_datetime(df[{c}])",
                f'df["{name}_year"], df["{name}_month"], df["{name}_day"] = df[{c}].dt.year, df[{c}].dt.month, df[{c}].dt.day',
                f'df["{name}_day_of_week"] = df[{c}].dt.dayofweek  # Monday = 0',
                f'df["{name}_is_weekend"] = (df["{name}_day_of_week"] >= 5).astype(int)',
            ]
        elif kind == "log":
            lines.append(f'df["{s["column"]}_log"] = np.log(df[{c}])')
        elif kind == "squared":
            lines.append(f"df[{p['new_column']!r}] = df[{c}] ** 2")
        else:
            lines.append(f"df[{p['new_column']!r}] = df[{c}] * df[{p['other']!r}]")
    return "\n".join(lines)


def _summary(report: dict) -> list[list]:
    """What the model is shown of a full report: a short list of facts, built by code."""
    schema, quality = report["schema"], report["quality"]
    rows = [
        ["data", "rows", schema["row_count"]],
        ["data", "columns", schema["column_count"]],
        ["data", "duplicate rows", quality["duplicate_rows"]],
        ["data", "columns over 50% missing", ", ".join(quality["high_null"]) or "none"],
    ]
    for item in report["distributions"]:
        name = item["column"]
        rows += [
            [name, "skewness", item["skewness"]],
            [name, "outliers", report["outliers"]["columns"][name]["outlier_count"]],
        ]
    for pair in (report["correlation"] or {"pairs": []})["pairs"][:5]:
        rows.append(["correlation", f"{pair['x']} and {pair['y']}", pair["r"]])
    return rows[:50]


def sections(report: dict) -> list[dict]:
    """The report as titled sections, each with its tables, charts and verdict."""

    def verdict(*parts) -> str:
        found = overall({"parts": list(parts)})
        return found["status"]

    def group(*kinds) -> list[dict]:
        return [c for c in report["charts"] if c["kind"] in kinds]

    def drawn(charts: list[dict]) -> list[dict]:
        return [{key: c[key] for key in ("kind", "title", "figure")} for c in charts]

    schema, quality = report["schema"], report["quality"]
    facts = [
        ["rows", schema["row_count"]],
        ["columns", schema["column_count"]],
        ["duplicate rows", quality["duplicate_rows"]],
        ["columns over 50% missing", ", ".join(quality["high_null"]) or "none"],
        [
            "text columns with over 50 distinct values",
            ", ".join(quality["high_cardinality"]) or "none",
        ],
        ["columns with one value", ", ".join(quality["constant"]) or "none"],
    ]
    columns = [[c["name"], c["type"], c["null_count"]] for c in schema["columns"]]
    result = [
        {
            "title": "Data quality",
            "meaning": meanings.quality(report),
            "status": verdict(quality),
            "tables": [
                _table(["check", "result"], facts),
                _table(["column", "type", "missing"], columns, "Columns"),
            ],
            "charts": [],
        },
        {
            "title": "Descriptive statistics",
            "meaning": meanings.describe(report),
            "status": verdict(report["describe"]),
            "tables": tables("describe_dataset", report["describe"]),
            "charts": [],
        },
        {
            "title": "Outliers",
            "meaning": meanings.outliers(report),
            "status": verdict(report["outliers"]),
            "tables": tables("detect_outliers", report["outliers"]),
            "charts": [],
        },
    ]
    if report["correlation"]:
        result.append(
            {
                "title": "Correlation",
                "meaning": meanings.correlation(report),
                "status": verdict(report["correlation"], group("heatmap")),
                "tables": tables("compute_correlation_matrix", report["correlation"]),
                "charts": drawn(group("heatmap")),
            }
        )
    if report["distributions"]:
        result.append(
            {
                "title": "Distributions",
                "meaning": meanings.distributions(report),
                "status": verdict(report["distributions"], group("histogram", "box")),
                "tables": [
                    {**tables("analyse_distribution", item)[0], "title": item["column"]}
                    for item in report["distributions"]
                ],
                "charts": drawn(group("histogram", "box")),
            }
        )
    if report["categorical"]:
        result.append(
            {
                "title": "Categorical columns",
                "meaning": meanings.categorical(report),
                "status": verdict(report["categorical"], group("bar")),
                "tables": [
                    {**tables("analyse_categorical", item)[0], "title": item["column"]}
                    for item in report["categorical"]
                ],
                "charts": drawn(group("bar")),
            }
        )
    return result


def _regression_citation(output: dict, place: str) -> str:
    linear = output["kind"] == "linear"
    n, target = output["n_used"], output["target"]
    head = (
        f"I fitted an ordinary least squares regression (statsmodels) of {target} on "
        f"{len(output['predictors'])} predictors from {place}, n={n:,}. "
        if linear
        else f"I fitted an unpenalised logistic regression (scikit-learn) predicting "
        f"{target} = {output['classes'][1]} from {len(output['predictors'])} predictors in {place}, "
        f"n={n:,}. "
    )
    text = head + "Rows with a gap in any used column were left out"
    text += f" ({output['n_dropped']:,}); nothing was filled in. "
    if output["dropped_first"]:
        text += (
            "Each text column became 0/1 columns, the first level left as the baseline ("
            + ", ".join(output["dropped_first"][:4])
            + "). "
        )
    if linear:
        dw = output["durbin_watson"]
        reading = (
            "close to 2, so no sign that neighbouring residuals are related"
            if 1.5 <= dw <= 2.5
            else "away from 2, so neighbouring residuals look related, which makes the p-values less reliable"
        )
        text += f"R-squared {output['r2']:.3f}. Durbin-Watson {dw:.2f}: {reading}. "
    else:
        text += (
            f"Accuracy {output['accuracy']:.1%} and ROC AUC {output['roc_auc']:.3f} are measured on the "
            "same rows the model was fitted on, so they are optimistic: they are not a test on new data. "
        )
    high = [v["name"] for v in output["vif"] if v["high"]]
    if high:
        text += (
            "Warning: "
            + ", ".join(high[:4])
            + " overlap strongly with other predictors (VIF above 10), so their separate coefficients are unstable. "
        )
    if output["dropped_rows_warning"]:
        text += "Warning: " + output["dropped_rows_warning"] + " "
    if output["excluded"]:
        text += f"{len(output['excluded'])} columns were left out; see the table. "
    return text.strip() + " An association in these figures is not a cause."


def _regression_code(output: dict) -> list[str]:
    columns = output["columns"]
    lines = [
        "import statsmodels.api as sm",
        f"data = df[{[*columns, output['target']]!r}].dropna()",
        f"X = pd.get_dummies(data[{columns!r}], drop_first=True, dtype=float)",
        f"y = data[{output['target']!r}]",
    ]
    if output["kind"] == "linear":
        lines += ["fit = sm.OLS(y, sm.add_constant(X)).fit()", "print(fit.summary())"]
    else:
        lines += [
            f"y = (y.astype(str) == {output['classes'][1]!r}).astype(int)",
            "fit = sm.Logit(y, sm.add_constant(X)).fit()",
            "print(fit.summary())",
        ]
    return lines


def _cluster_citation(output: dict, place: str) -> str:
    text = (
        f"I grouped the rows of {place} with k-means on {len(output['columns'])} numeric columns "
        f"({', '.join(output['columns'])}), each standardised to mean 0 and standard deviation 1. "
        f"I tried {output['scores'][0]['k']} to {output['scores'][-1]['k']} clusters and chose "
        f"k={output['k']}, the highest silhouette score ({output['silhouette']:.3f}: "
        f"{output['quality']} separation; 0.7 or more is strong, 0.5 or more reasonable, less is weak). "
        f"n={output['n_used']:,} rows"
    )
    text += f" (a random sample of {output['n_rows']:,})" if output["sampled"] else ""
    text += f"; {output['n_dropped']:,} rows with a gap were left out and nothing was filled in."
    text += (
        " Silhouette, inertia, sizes and profiles were recomputed with pandas and scipy, and every "
        "row was checked to sit at its nearest cluster centre (k-means, seed 42)."
    )
    if output["quality"] == "weak":
        text += " Warning: the rows do not separate into real groups, so treat these clusters as arbitrary."
    if output["dropped_rows_warning"]:
        text += " Warning: " + output["dropped_rows_warning"]
    return text


def _hypothesis_citation(output: dict, place: str) -> str:
    test, effect = output["test"], output["effect_size"]
    p = _p({"p_value": output["p_value"]})
    verdict = (
        "statistically significant" if output["significant"] else "not statistically significant"
    )
    result = (
        f" The result is {verdict} at the 0.05 level ({p}): {effect['name']}={effect['value']:.2f} "
        f"({effect['magnitude']}), n={output['n_total']:,}"
    )
    if output["groups"]:
        shown = ", ".join(f"{g['name']} {g['n']:,}" for g in output["groups"][:4])
        result += f" ({shown}{', ...' if len(output['groups']) > 4 else ''})"
    result += "."
    if test == "chi_squared":
        text = (
            f"I used a chi-squared test of independence on {output['a']} and {output['b']} in {place}, "
            "without a continuity correction."
        )
        if output["expected_below_5"]:
            text += (
                f" Warning: {output['expected_below_5']} expected counts are below 5; "
                "the p-value may be unreliable."
            )
        return text + result
    normal = output["assumptions"]["normality"]
    levene = output["assumptions"]["levene"]
    figures = ", ".join(f"{name} {_p(t)}" for name, t in normal.items())
    passed = all(t["normal"] for t in normal.values())
    lev = f"Levene's test found {'equal' if levene['equal_variance'] else 'unequal'} variances (p={levene['p_value']:.3f})"
    why = {
        "student": f"every group passed {_test_names(normal.values())} ({figures}) and {lev}",
        "welch": f"{lev}, so I used Welch's t-test rather than the Student t-test; every group passed {_test_names(normal.values())} ({figures})",
        "mann_whitney": f"at least one group is {BADLY_FITTED} ({_test_names(normal.values())}: {figures})",
        "anova": f"every group passed {_test_names(normal.values())} ({figures}) and {lev}",
        "kruskal": (
            f"at least one group is {BADLY_FITTED} ({_test_names(normal.values())}: {figures})"
            if not passed
            else f"{lev}"
        ),
    }[test]
    text = f"I used {output['test_name']} on {output['value']} by {output['group']} in {place} because {why}."
    if output["dropped_groups"]:
        text += f" Left out for having fewer than 3 values: {', '.join(output['dropped_groups'])}."
    return text + result


def _minmax(output: dict) -> bool:
    return any(s["kind"] == "minmax" for s in output["steps"])


def citation(tool: str, output: dict, source: dict) -> str:
    place = where(source)
    if "series" in output:
        return _series_citation(tool, output, place)
    if tool == "run_full_eda":
        method = next((c["method"] for c in output["outliers"]["columns"].values()), "iqr")
        text = (
            f"I ran every analysis tool in turn on {place}, each with the method it uses on its "
            f"own: statistics, outliers ({'z-scores, as you asked' if method == 'zscore' else 'IQR, the default'}), "
            "correlation, distributions of the first 6 numeric columns and counts of the first 6 "
            "categorical ones. Each figure was recomputed with pandas or scipy."
        )
        if output.get("correlation"):
            text += " " + citation("compute_correlation_matrix", output["correlation"], source)
        return text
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
    if tool == "detect_issues":
        return (
            f"I counted duplicate rows and missing values in {place} and checked which text "
            "columns are at least 95% numbers or dates. Counts were recomputed with pandas."
        )
    if tool == "run_hypothesis_test":
        return _hypothesis_citation(output, place)
    if tool == "run_regression":
        return _regression_citation(output, place)
    if tool in ML_TOOLS:
        return _ml_citation(output, place)
    if tool == "cluster_data":
        return _cluster_citation(output, place)
    if tool == "encode_categorical":
        return (
            f"I applied fixed rules to the text columns of {place}: up to 10 distinct values become "
            "one column each, more become numbered codes in alphabetical order. Columns with gaps are "
            "left for cleaning first. Nothing changes until you approve steps."
        )
    if tool == "scale_numeric":
        method = (
            "rescaled to 0-1 (min-max)"
            if _minmax(output)
            else "standardised to mean 0 and standard deviation 1"
        )
        return (
            f"I proposed that every numeric column of {place} is {method}. Identifier-like columns are "
            "switched off, columns with gaps are left for cleaning first. Nothing changes until you approve steps."
        )
    if tool == "create_features":
        return (
            f"I applied fixed rules to {place}: date parts for date columns, and a log for each "
            "right-skewed column whose values are all above 0, unless you named the columns. "
            "Nothing changes until you approve steps."
        )
    if tool == "propose_cleaning_plan":
        return (
            f"I applied fixed rules to the problems found in {place}: duplicates are removed; a "
            "column over 50% missing is dropped (off until you switch it on); text that is at least "
            "95% numbers or dates is converted; gaps get the median for numbers and the most "
            "frequent value otherwise. Nothing changes until you approve steps."
        )
    flag = " That is a high number of distinct values." if output["high_cardinality"] else ""
    return (
        f"I counted the values of {output['column']} in {place} (n = {output['n']:,}, "
        f"{output['cardinality']:,} distinct).{flag}"
    )


def _verdicts(value):
    """Every verdict inside an analysis: its own, its charts' and each section's."""
    if isinstance(value, dict):
        if "checked_values" in value:
            yield value
        for item in value.values():
            yield from _verdicts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _verdicts(item)


def overall(output: dict) -> dict:
    """One verdict for an analysis and its charts: the worst of them, with every check listed."""
    verdicts = list(_verdicts(output))
    differ = [d for verdict in verdicts for d in verdict["discrepancies"]]
    checked = [name for verdict in verdicts for name in verdict["checked_values"]]
    status = "fail" if differ else "pass" if checked else "warn"
    return {"status": status, "checked_values": checked, "discrepancies": differ}


ADDED = {"sum": "adding up", "mean": "averaging"}


def _plural(n: int, word: str) -> str:
    return f"{n:,} {word}{'s' if n != 1 else ''}"


def _amount(value: float) -> str:
    return f"{value:,.0f}" if abs(value) >= 1000 else f"{value:.4g}"


def _p_text(p: float) -> str:
    return "p<0.001" if p < 0.001 else f"p={p:.3f}"


def _series_tables(tool: str, output: dict) -> list[dict]:
    info = output["series"]
    word = info["frequency"]
    if tool == "forecast_values":
        main = _table(
            [word, "forecast", "95% range from", "95% range to"],
            [[r["date"], r["value"], r["lower"], r["upper"]] for r in output["forecast"]],
        )
        tested = output["backtest"]
        if not tested:
            return [main]
        rows = [
            [f"{word}s held back", tested["holdout"]],
            ["average error of this method", tested["mae"]],
            ["average error of repeating earlier values", tested["naive_mae"]],
            ["average error in percent", tested["mape"]],
        ]
        return [main, _table(["measure", "value"], rows, "Test on held-back data")]
    if tool == "test_stationarity":
        rows = [
            ["ADF statistic", output["statistic"]],
            ["p-value", output["p_value"]],
            ["persistence (1 = random walk)", output["persistence"]],
            ["lags", output["lags"]],
            ["5% critical value", output["critical_values"]["5%"]],
            [f"{word}s", output["n"]],
        ]
    elif tool == "test_autocorrelation":
        rows = [
            ["Ljung-Box Q", output["statistic"]],
            ["p-value", output["p_value"]],
            ["correlation with the previous value", output["r1"]],
            ["lags tested", output["lags"]],
            [f"{word}s", output["n"]],
        ]
    elif tool == "test_trend":
        rows = [
            ["Mann-Kendall S", output["s"]],
            ["p-value", output["p_value"]],
            ["Kendall's tau", output["tau"]],
            [f"change per {word} (Sen's slope)", output["sens_slope"]],
            ["direction", output["direction"]],
            [f"{word}s", output["n"]],
        ]
    else:
        rows = [
            ["period", word],
            [f"{word}s", info["n_periods"]],
            ["from", info["start"]],
            ["to", info["end"]],
            [f"missing {word}s", info["gap_count"]],
            ["rows without a date or value", info["rows_missing"]],
            ["usable as a time series", "yes" if info["valid"] else info["reason"]],
        ]
    return [_table(["measure", "value"], rows)]


def _series_made(info: dict, place: str) -> str:
    word = info["frequency"]
    text = f"I took {info['value_column']} by {word} ({info['date_column']}) from {place}"
    if info["aggregated"]:
        text += f", {ADDED[info['how']]} the rows of each {word}"
    text += f": {_plural(info['n_periods'], word)}."
    if info["partial_left_out"]:
        text += f" Only partly covered, so left out: {', '.join(info['partial_left_out'])}."
    if info["rows_missing"]:
        text += f" {_plural(info['rows_missing'], 'row')} without a date or value were skipped."
    if info.get("loaded"):
        text += " " + recent_note(info["loaded"])
    return text


def recent_note(loaded: dict) -> str:
    """Said whenever only the latest rows of a file were read for a series."""
    return (
        f"The file has {loaded['original_rows']:,} rows; only the {loaded['rows_read']:,} most recent "
        f"were read, because the date and value columns of the whole file would not fit in the "
        f"memory allowed (about {loaded['estimate_mb']:,.0f} MB, an estimate, against "
        f"{loaded['budget_mb']:,.0f} MB)."
    )


def _series_citation(tool: str, output: dict, place: str) -> str:
    info = output["series"]
    text, word = _series_made(info, place), info["frequency"]
    if tool == "forecast_values":
        if output["method"] == "holt_winters":
            season = f" and a season of {info['season_length']}" if output["seasonal"] else ""
            method = f"Holt-Winters smoothing with a damped trend{season}"
        else:
            p, d, q = output["order"]
            method = f"ARIMA({p},{d},{q}), the orders with the lowest AIC,"
        text += f" I used {method} because {output['why']}. The range shown is 95%."
        if tested := output["backtest"]:
            text += (
                f" On the last {_plural(tested['holdout'], word)}, held back, its average error "
                f"was {_amount(tested['mae'])} against {_amount(tested['naive_mae'])} for repeating "
                "earlier values."
            )
        return text
    if tool == "test_stationarity":
        return (
            f"{text} I ran the augmented Dickey-Fuller test with {output['lags']} lags, chosen "
            f"by AIC: statistic {output['statistic']:.3f}, {_p_text(output['p_value'])}, "
            f"persistence {output['persistence']:.2f}, n = {output['n']:,}."
            + (" With fewer than 50 points this test is weak." if output["n"] < 50 else "")
        )
    if tool == "test_autocorrelation":
        return (
            f"{text} I ran the Ljung-Box test over {output['lags']} lags: Q "
            f"{output['statistic']:.2f}, {_p_text(output['p_value'])}, correlation with the "
            f"previous value {output['r1']:.2f}, n = {output['n']:,}."
        )
    if tool == "test_trend":
        return (
            f"{text} I ran the Mann-Kendall test: Kendall's tau {output['tau']:.2f}, "
            f"{_p_text(output['p_value'])}, Sen's slope {_amount(output['sens_slope'])} per {word}, "
            f"n = {output['n']:,}. It assumes each value is independent of the one before; if "
            "they are not, it is too confident."
        )
    return text


def _series_note(output: dict, checked: int) -> str:
    text = (
        f"{checked} checks passed: the series was rebuilt row by row, the figures were computed "
        "a second way and the chart was checked against them."
    )
    if "forecast" in output:
        text += (
            " The forecast was repeated from the fitted settings. The 95% range and the fitted "
            "settings come from statsmodels alone and are not cross-checked."
        )
    elif output.get("test") == "adf":
        text += " The lag choice and the p-value table come from statsmodels alone."
    return text


def _series_code(tool: str, output: dict) -> list[str]:
    info = output["series"]
    rule = {"M": "MS", "Q": "QS", "Y": "YS"}.get(info["code"], info["code"])
    lines = [
        f"dates = pd.to_datetime(df[{info['date_column']!r}])",
        f"y = df.set_index(dates)[{info['value_column']!r}].resample({rule!r}).{info['how']}()",
    ]
    if info["partial_left_out"]:
        lines.append(f"# Left out as only partly covered: {', '.join(info['partial_left_out'])}")
        lines.append(f"y = y.loc[{info['start']!r}:{info['end']!r}]")
    if tool == "forecast_values" and output["method"] == "holt_winters":
        season = info["season_length"] if output["seasonal"] else None
        lines += [
            "from statsmodels.tsa.exponential_smoothing.ets import ETSModel",
            'model = ETSModel(y, error="add", trend="add", damped_trend=True,',
            f"    seasonal={'add' if season else None!r}, seasonal_periods={season},",
            f"    initialization_method={'heuristic' if season else 'estimated'!r}).fit()",
            f"ahead = model.get_prediction(start=len(y), end=len(y) + {output['periods'] - 1})",
            "print(ahead.summary_frame(alpha=0.05))",
        ]
    elif tool == "forecast_values":
        p, d, q = output["order"]
        trend = "c" if d == 0 else "t"
        lines += [
            "from statsmodels.tsa.arima.model import ARIMA",
            f'model = ARIMA(y, order=({p}, {d}, {q}), trend="{trend}").fit()',
            f"ahead = model.get_forecast({output['periods']})",
            "print(ahead.predicted_mean, ahead.conf_int(alpha=0.05))",
        ]
    elif tool == "test_stationarity":
        lines += [
            "from statsmodels.tsa.stattools import adfuller",
            'print(adfuller(y, autolag="AIC"))',
        ]
    elif tool == "test_autocorrelation":
        lines += [
            "from statsmodels.stats.diagnostic import acorr_ljungbox",
            f"print(acorr_ljungbox(y, lags=[{output['lags']}]))",
        ]
    elif tool == "test_trend":
        lines += [
            "print(stats.kendalltau(range(len(y)), y))",
            "print(stats.theilslopes(y))",
        ]
    else:
        lines.append("print(y)")
    return lines


def combine_code(origin: dict) -> str:
    """pandas that builds the same table from the files."""
    if origin["kind"] == "join":
        return "\n".join(
            [
                "import pandas as pd",
                "",
                f"left = pd.read_csv({origin['left']!r})  # your first file",
                f"right = pd.read_csv({origin['right']!r})  # your second file",
                f"left_key, right_key = {origin['key']!r}, {origin['right_key']!r}",
                "# Rows with an empty key match nothing.",
                "df = left.dropna(subset=[left_key]).merge(",
                f"    right.dropna(subset=[right_key]), how={origin['mode']!r},",
                "    left_on=left_key, right_on=right_key,",
                ")",
                *(
                    ["df = pd.concat([df, left[left[left_key].isna()]])"]
                    if origin["mode"] != "inner"
                    else []
                ),
                *(
                    ["df = pd.concat([df, right[right[right_key].isna()]])"]
                    if origin["mode"] == "outer"
                    else []
                ),
            ]
        )
    return "\n".join(
        [
            "import pandas as pd",
            "",
            f"files = {origin['files']!r}  # your files",
            "parts = [pd.read_csv(name).assign(source_file=name) for name in files]",
            f'df = pd.concat(parts, ignore_index=True, join={"inner" if origin["on_mismatch"] == "drop" else "outer"!r})',
        ]
    )


def note(output: dict) -> str:
    verdict = output["validation"]
    checked, differ = len(verdict["checked_values"]), verdict["discrepancies"]
    if verdict["status"] == "warn":
        return "There were no figures to check."
    if differ:
        names = ", ".join(d["value"] for d in differ[:5])
        return f"{len(differ)} of {checked} figures did not match the independent check: {names}."
    if "series" in output:
        return _series_note(output, checked)
    text = f"{checked} checks passed: figures computed with numpy agreed with pandas or scipy."
    if output.get("charts"):
        text += " The values drawn in the charts were checked against the data."
    if "duplicate_rows" in output or "issues" in output:
        text += " How many values a conversion could not read comes from pandas alone and is not cross-checked."
    if (
        "assumptions" in output
        or "normality" in output
        or output.get("correlation")
        or output.get("distributions")
    ):
        text += " The normality tests were derived again from their published formulas, which catches a computing error, not the limits of the approximation."
    if "models" in output:
        text += " The cross-validation folds of the first model were replayed with a separate loop, and the held-out figures were derived again from a refit with pandas, scikit-learn and ranks."
    elif "predictors" in output:
        text += " The fit comes from statsmodels or scikit-learn; the check refitted it with numpy and statsmodels."
    if "distributions" in output:
        text += " Each section's checks are listed on the page."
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
        load = _load_line(source)
    lines = ["import numpy as np", "import pandas as pd", "from scipy import stats", "", load, ""]
    if "series" in output:
        return "\n".join(lines + _series_code(tool, output))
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
    elif tool == "run_full_eda":
        lines += [
            "print(df.describe(include='all').T)",
            "print(df.isna().sum(), df.duplicated().sum())",
            "num = df.select_dtypes('number')",
            'print(num.corr(method="spearman"))',
            "print(num.skew(), num.kurt())",
            "for column in df.select_dtypes('object'):",
            "    print(df[column].value_counts().head(10))",
        ]
    elif tool == "run_hypothesis_test":
        lines += _hypothesis_code(output)
    elif tool == "run_regression":
        lines += _regression_code(output)
    elif tool in ML_TOOLS:
        lines += _ml_code(output)
    elif tool == "cluster_data":
        lines += [
            "from sklearn.cluster import KMeans",
            "from sklearn.metrics import silhouette_score",
            f"X = df[{output['columns']!r}].dropna().astype(float)",
            "Z = (X - X.mean()) / X.std(ddof=0)",
            "for k in range(2, 9):",
            "    labels = KMeans(k, n_init=10, random_state=42).fit_predict(Z)",
            "    print(k, silhouette_score(Z, labels))",
            f"X['cluster'] = KMeans({output['k']}, n_init=10, random_state=42).fit_predict(Z)",
            "print(X.groupby('cluster').mean())",
        ]
    elif tool in ("encode_categorical", "scale_numeric", "create_features"):
        lines += ["print(df.dtypes)", "print(df.nunique())", "print(df.describe().T)"]
    elif tool == "detect_issues":
        lines += ["print(df.duplicated().sum())", "print(df.isna().sum())", "print(df.dtypes)"]
    elif tool == "propose_cleaning_plan":
        lines += [
            "print(df.duplicated().sum())",
            "print(df.isna().mean() * 100)",
            "for column in df.select_dtypes('object'):",
            '    print(column, pd.to_numeric(df[column], errors="coerce").notna().mean())',
        ]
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
