"""The known-answer set: about 100 questions on data/demo_orders.csv, each with the tool it should
reach and a check of the answer.

The checks work the answer out again with pandas and scipy straight from the CSV. Where an answer
has no single right figure (a model's accuracy, a forecast, clusters) the check is a stated rule,
written next to it, and is weaker than an exact comparison.

A check is `check(df, response) -> bool`. SQL questions carry `truth(df) -> rows` instead.
"""

import numpy as np
import pandas as pd
from scipy import stats

from benchmarks.questions_sql import sql_questions

NUMERIC = ["units_sold", "unit_price", "revenue", "discount_pct"]


def close(a, b, relative: float = 1e-6) -> bool:
    return a is not None and abs(float(a) - float(b)) <= relative * max(abs(float(b)), 1.0)


def _rows(response: dict) -> list:
    return response["result"]["rows"]


def _measures(response: dict) -> dict:
    """The two-column "measure, value" table most analyses answer with."""
    return {row[0]: row[1] for row in _rows(response)}


def _monthly(df: pd.DataFrame) -> pd.Series:
    return df.groupby(pd.to_datetime(df["order_date"]).dt.to_period("M"))["revenue"].sum()


def describe(df, response) -> bool:
    shown = {row[0]: dict(zip(response["result"]["columns"], row)) for row in _rows(response)}
    return all(
        close(shown[c]["mean"], df[c].mean())
        and close(shown[c]["median"], df[c].median())
        and close(shown[c]["max"], df[c].max())
        and shown[c]["missing"] == df[c].isna().sum()
        for c in NUMERIC
    )


def outliers(column):
    def check(df, response) -> bool:
        q1, q3 = df[column].quantile([0.25, 0.75])
        fence = 1.5 * (q3 - q1)
        expected = int(((df[column] < q1 - fence) | (df[column] > q3 + fence)).sum())
        return {row[0]: row[1] for row in _rows(response)}.get(column) == expected

    return check


def distribution(column):
    def check(df, response) -> bool:
        found = _measures(response)
        values = df[column].dropna()
        skews = (stats.skew(values), values.skew())  # with or without the small-sample correction
        return found["values"] == len(values) and any(
            close(found["skewness"], s, 1e-3) for s in skews
        )

    return check


def counts(column):
    def check(df, response) -> bool:
        truth = {str(k): int(v) for k, v in df[column].value_counts().items()}
        shown = {str(r[0]): r[1] for r in _rows(response)}
        # Past ten values the rest are folded into one last row, so the total must still add up.
        named = {k: v for k, v in shown.items() if k in truth}
        return (
            len(named) == min(len(truth), 10)
            and all(truth[k] == v for k, v in named.items())
            and sum(shown.values()) == sum(truth.values())
        )

    return check


def correlation(x, y):
    def check(df, response) -> bool:
        both = df[[x, y]].dropna()
        row = dict(zip(response["result"]["columns"], _rows(response)[0]))
        # Pearson only if both columns look normal (Prism's rule); either way the figure must match.
        truth = both[x].corr(both[y], method=row["method"])
        normal = all(stats.normaltest(both[c]).pvalue >= 0.05 for c in (x, y))
        return row["method"] == ("pearson" if normal else "spearman") and close(row["r"], truth)

    return check


def matrix(df, response) -> bool:
    table = df[NUMERIC].corr(method="spearman")
    pairs = {(a, b): table.loc[a, b] for i, a in enumerate(NUMERIC) for b in NUMERIC[i + 1 :]}
    best = max(pairs, key=lambda k: abs(pairs[k]))
    a, b, r = _rows(response)[0][:3]
    return {a, b} == set(best) and close(r, pairs[best], 1e-3)


def groups(value, group):
    def check(df, response) -> bool:
        samples = [g[value].dropna() for _, g in df.groupby(group)]
        found = _measures(response)
        if all(stats.normaltest(s).pvalue >= 0.05 for s in samples):
            return False  # the demo file's columns are skewed: a parametric test would be wrong
        if len(samples) == 2:
            truth = stats.mannwhitneyu(*samples).pvalue
        else:
            truth = stats.kruskal(*samples).pvalue
        return close(found["p-value"], truth, 1e-3) if truth > 1e-12 else found["p-value"] < 1e-12

    return check


def association(a, b):
    def check(df, response) -> bool:
        truth = stats.chi2_contingency(pd.crosstab(df[a], df[b])).pvalue
        found = _measures(response)["p-value"]
        return close(found, truth, 1e-3) if truth > 1e-12 else found < 1e-12

    return check


def regression(df, response) -> bool:
    """R squared of an ordinary least squares fit made here, on the same usable columns."""
    columns = ["product_category", "region", "sales_rep", "customer_segment", "returned"]
    rows = df.dropna(subset=["discount_pct"])
    design = pd.get_dummies(rows[columns], columns=columns, drop_first=True).astype(float)
    design = design.assign(**{c: rows[c] for c in ("units_sold", "unit_price", "discount_pct")})
    x = np.column_stack([np.ones(len(rows)), design.to_numpy(float)])
    y = rows["revenue"].to_numpy(float)
    left = y - x @ np.linalg.lstsq(x, y, rcond=None)[0]
    truth = 1 - (left**2).sum() / ((y - y.mean()) ** 2).sum()
    return close(_measures(response)["R-squared"], truth, 0.01)


def classifier(df, response) -> bool:
    """Rule: the best model must beat always guessing the commonest class."""
    usual = 1 - df["returned"].mean()
    table = next(t for t in response["tables"] if t["title"].startswith("Cross-validation"))
    return max(row[1] for row in table["rows"]) > usual + 0.02


def clusters(df, response) -> bool:
    """Rule: the number of clusters kept is the one with the best silhouette among those tried."""
    table = next(t for t in response["tables"] if t["title"] == "Choosing k")
    best = max(table["rows"], key=lambda r: r[1])
    return _measures(response)["clusters (k)"] == best[0]


def forecast(df, response) -> bool:
    """Rule: starts the month after the data ends, within 40% of the last year's average month."""
    months = _monthly(df)
    first, value = _rows(response)[0][:2]
    recent = months.tail(12).mean()
    return str(first).startswith(str(months.index[-1] + 1)) and abs(value - recent) < 0.4 * recent


def trend(df, response) -> bool:
    values = _monthly(df).to_numpy()
    s = sum(
        np.sign(values[j] - values[i])
        for i in range(len(values))
        for j in range(i + 1, len(values))
    )
    return _measures(response)["Mann-Kendall S"] == s


def stationary(df, response) -> bool:
    """Rule: the same verdict at 5% as the augmented Dickey-Fuller test with at most one lag for
    every eight months (Prism's cap: with 24 months, more lags leave too little data to fit)."""
    from statsmodels.tsa.stattools import adfuller

    values = _monthly(df).to_numpy()
    truth = adfuller(values, maxlag=len(values) // 8, autolag="AIC", result_object=False)[1] < 0.05
    return (_measures(response)["p-value"] < 0.05) == truth


def quality(df, response) -> bool:
    missing = {row[0]: row[2] for row in _rows(response)}
    return (
        f"{int(df.duplicated().sum())} duplicate" in response["finding"]
        and missing["discount_pct"] == df["discount_pct"].isna().sum()
    )


def _tool(found: list, question: str, tool: str, check) -> None:
    found.append(
        {
            "id": f"tool-{len(found) + 1:02d}",
            "question": question,
            "kind": "tool",
            "tool": tool,
            "check": check,
        }
    )


def tool_questions() -> list[dict]:
    found: list[dict] = []
    add = lambda *a: _tool(found, *a)  # noqa: E731
    # Fixed wordings: these are answered by rule, with no model call.
    add("describe the dataset", "describe_dataset", describe)
    add("show me the summary statistics", "describe_dataset", describe)
    for column in ("revenue", "units_sold", "unit_price"):
        add(f"outliers in {column}", "detect_outliers", outliers(column))
        add(f"distribution of {column}", "analyse_distribution", distribution(column))
    for column in ("region", "product_category", "customer_segment", "sales_rep", "product_name"):
        add(f"counts of {column}", "analyse_categorical", counts(column))
    for x, y in (
        ("units_sold", "revenue"),
        ("unit_price", "revenue"),
        ("units_sold", "unit_price"),
    ):
        add(f"correlation between {x} and {y}", "compute_correlation", correlation(x, y))
    add("show the correlation matrix", "compute_correlation_matrix", matrix)
    add("which columns are most correlated", "compute_correlation_matrix", matrix)
    for value in ("revenue", "units_sold"):
        for group in ("region", "customer_segment", "returned"):
            add(
                f"is there a difference in {value} between {group}",
                "run_hypothesis_test",
                groups(value, group),
            )
    for a, b in (("region", "returned"), ("customer_segment", "returned")):
        add(f"is {a} associated with {b}", "run_hypothesis_test", association(a, b))
    add("which columns predict revenue", "run_regression", regression)
    add("predict whether an order will be returned", "compare_models", classifier)
    add("cluster the data", "cluster_data", clusters)
    add("forecast revenue for the next 3 months", "forecast_values", forecast)
    add("is there a trend in revenue", "test_trend", trend)
    add("is revenue stationary", "test_stationarity", stationary)
    add("check data quality", "detect_issues", quality)
    # Everyday wordings: no rule matches these, so the model chooses the tool.
    add("give me an overview of every column's statistics", "describe_dataset", describe)
    add("are there any unusual values in revenue", "detect_outliers", outliers("revenue"))
    add("does unit_price have extreme values", "detect_outliers", outliers("unit_price"))
    add("how is revenue spread out", "analyse_distribution", distribution("revenue"))
    add("is units_sold skewed", "analyse_distribution", distribution("units_sold"))
    add("how often does each region appear", "analyse_categorical", counts("region"))
    add(
        "how are units_sold and revenue related",
        "compute_correlation",
        correlation("units_sold", "revenue"),
    )
    add(
        "do unit_price and revenue move together",
        "compute_correlation",
        correlation("unit_price", "revenue"),
    )
    add("which numeric columns move together", "compute_correlation_matrix", matrix)
    add(
        "is revenue significantly different from one region to another",
        "run_hypothesis_test",
        groups("revenue", "region"),
    )
    add(
        "do returned orders have significantly different units_sold",
        "run_hypothesis_test",
        groups("units_sold", "returned"),
    )
    add(
        "is there a relationship between customer_segment and being returned",
        "run_hypothesis_test",
        association("customer_segment", "returned"),
    )
    add("what factors influence revenue", "run_regression", regression)
    add("build me a model that tells which orders get returned", "compare_models", classifier)
    add("group similar orders into segments", "cluster_data", clusters)
    add("are there duplicate rows or gaps I should know about", "detect_issues", quality)
    return found


# Questions Prism must refuse: it cannot answer them from the data, and must not run something else.
REFUSED = [
    "why did sales fall",
    "what if we doubled the unit price",
    "what caused the returns",
    "suppose we stop offering discounts, how much revenue would we make",
    "why are returns higher in the West region",
    "hypothetically, if units sold rose by 10% what happens to revenue",
]


def questions() -> list[dict]:
    refused = [
        {"id": f"refuse-{i:02d}", "question": q, "kind": "refuse", "tool": "refuse"}
        for i, q in enumerate(REFUSED, 1)
    ]
    sql = [{**q, "tool": "run_sql_query"} for q in sql_questions()]
    return sql + tool_questions() + refused
