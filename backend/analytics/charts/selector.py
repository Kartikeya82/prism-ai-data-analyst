"""Which charts go with which analysis. A fixed rule: no model chooses a chart."""

import pandas as pd

from backend.analytics.charts import plotly_charts as charts
from backend.analytics.validation import verifier


def charts_for(tool: str, frame: pd.DataFrame, output: dict) -> list[dict]:
    """The charts for one analysis, each checked against the data it draws."""
    made = []
    if tool == "analyse_distribution":
        column = output["column"]
        made = [charts.plot_histogram(frame, column), charts.plot_boxplot(frame, column)]
    elif tool == "compute_correlation":
        made = [charts.plot_scatter(frame, output["x"], output["y"])]
    elif tool == "compute_correlation_matrix":
        made = [charts.plot_heatmap(frame, output["columns"])]
        strongest = output["pairs"][0]
        if strongest["r"] is not None:
            made.append(charts.plot_scatter(frame, strongest["x"], strongest["y"]))
    elif tool == "run_hypothesis_test":
        made = (
            [charts.plot_contingency(frame, output["a"], output["b"])]
            if output["test"] == "chi_squared"
            else [charts.plot_boxplot(frame, output["value"], group_by=output["group"])]
        )
    elif tool == "analyse_categorical":
        made = [charts.plot_bar(frame, output["column"])]
    return [{**chart, "validation": verifier.verify_chart(frame, chart)} for chart in made]
