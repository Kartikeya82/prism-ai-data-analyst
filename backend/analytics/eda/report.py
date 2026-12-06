"""The full exploratory report: every EDA tool in turn, on one reading of the data."""

import pandas as pd

from backend.analytics.charts import plotly_charts as charts
from backend.analytics.charts.selector import charts_for
from backend.analytics.eda.categorical import analyse_categorical
from backend.analytics.eda.correlation import correlation_matrix
from backend.analytics.eda.describe import describe_dataset
from backend.analytics.eda.distribution import analyse_distribution
from backend.analytics.eda.outliers import detect_outliers
from backend.analytics.validation import verifier
from backend.data.schema import column_type

LIMIT = 6  # columns of each kind that get their own distribution or counts
HIGH_NULL = 0.5
HIGH_CARDINALITY = 50


def run_full_eda(frame: pd.DataFrame, method: str = "iqr") -> dict:
    """The shape of `EdaReport`, with every section checked and its validation added."""
    kinds = {name: column_type(frame[name]) for name in frame.columns}
    numeric = [name for name, kind in kinds.items() if kind == "numeric"]
    labelled = [name for name, kind in kinds.items() if kind in ("categorical", "boolean")]

    described = describe_dataset(frame)
    found = detect_outliers(frame, method)
    matrix = correlation_matrix(frame) if len(numeric) > 1 else None
    distributions = [_distribution(frame, name) for name in numeric[:LIMIT]]
    counts = [_counts(frame, name) for name in labelled[:LIMIT]]

    report = {
        "schema": {
            "row_count": described["row_count"],
            "column_count": described["column_count"],
            "columns": [
                {"name": name, "type": kinds[name], "null_count": c["null_count"]}
                for name, c in described["columns"].items()
            ],
        },
        "describe": {**described, "validation": verifier.verify_describe(frame, described)},
        "outliers": {
            "columns": found,
            "validation": verifier.verify_outliers(frame, found, method),
        },
        "correlation": matrix and {**matrix, "validation": verifier.verify_matrix(frame, matrix)},
        "distributions": [item for item in distributions if item],
        "categorical": counts,
        "quality": _quality(frame, kinds),
    }
    heatmap = []
    if matrix:
        chart = charts.plot_heatmap(frame, matrix["columns"])
        heatmap = [{**chart, "validation": verifier.verify_chart(frame, chart)}]
    report["charts"] = (
        heatmap
        + [
            c
            for item in report["distributions"]
            for c in charts_for("analyse_distribution", frame, item)
        ]
        + [c for item in counts for c in charts_for("analyse_categorical", frame, item)]
    )
    return report


def _distribution(frame: pd.DataFrame, name: str) -> dict | None:
    try:
        found = analyse_distribution(frame, name)
    except ValueError:  # fewer than four values to describe
        return None
    return {**found, "validation": verifier.verify_distribution(frame, found)}


def _counts(frame: pd.DataFrame, name: str) -> dict:
    found = analyse_categorical(frame, name)
    return {**found, "validation": verifier.verify_categorical(frame, found)}


def _quality(frame: pd.DataFrame, kinds: dict) -> dict:
    # Rows are counted in plain Python; the verifier counts them with pandas.
    seen, duplicates = set(), 0
    for row in frame.astype(object).where(frame.notna(), None).itertuples(index=False, name=None):
        duplicates += row in seen
        seen.add(row)
    found = {
        "duplicate_rows": duplicates,
        "high_null": [n for n in frame.columns if frame[n].isna().mean() > HIGH_NULL],
        "high_cardinality": [
            n
            for n, kind in kinds.items()
            if kind == "categorical" and frame[n].nunique() > HIGH_CARDINALITY
        ],
        "constant": [n for n in frame.columns if frame[n].nunique() == 1],
    }
    return {**found, "validation": verifier.verify_quality(frame, found)}
