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


MAX_LINE_POINTS = 5000
MAX_BARS = 30
MAX_LINES = 8
MIN_SCATTER = 10


def _lines_by_group(frame: pd.DataFrame, when: str, group: str, value: str) -> dict | None:
    """Dates, a label and a number: one line for each label, if there are few and each date appears
    once for each label."""
    if not frame[group].map(lambda v: isinstance(v, str)).all():
        return None
    if not frame[when].map(lambda v: isinstance(v, str)).all():
        return None
    if not frame[value].map(_is_number).all():
        return None
    dates = pd.to_datetime(frame[when], errors="coerce", format="ISO8601")
    if dates.isna().any() or frame[group].nunique() > MAX_LINES or len(frame) > MAX_LINE_POINTS:
        return None
    frame[when] = dates
    if frame.duplicated([when, group]).any():
        return None
    return charts.plot_line(frame, when, value, by=group)


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def sql_charts(columns: list[str], rows: list[list], row_count: int) -> list[dict]:
    """A chart for a query result, by a fixed rule: dates and a number draw a line, labels and a
    number draw bars. Nothing is drawn for any other shape, or when the rows are not the whole
    result."""
    if len(rows) < 2 or len(rows) != row_count or len(set(columns)) != len(columns):
        return []
    frame = pd.DataFrame(rows, columns=columns)
    x = columns[0]
    if len(columns) == 3 and (grouped := _lines_by_group(frame, *columns)):
        return [{**grouped, "validation": verifier.verify_chart(frame, grouped)}]
    y = next((c for c in columns[1:] if frame[c].map(_is_number).all()), None)
    if y is None:
        return []
    if _is_number(rows[0][0]) and frame[x].map(_is_number).all() and columns[1] == y:
        if len(frame) < MIN_SCATTER:
            return []
        scatter = charts.plot_scatter(frame, x, y)
        return [{**scatter, "validation": verifier.verify_chart(frame, scatter)}]
    texts = frame[x].map(lambda value: isinstance(value, str)).all()
    when = pd.to_datetime(frame[x], errors="coerce", format="ISO8601") if texts else None
    if when is not None and when.notna().all() and when.is_unique:
        if len(frame) > MAX_LINE_POINTS:
            return []
        frame[x] = when
        made = [charts.plot_line(frame, x, y)]
    elif texts and frame[x].is_unique and len(frame) <= MAX_BARS:
        made = [charts.plot_bar(frame, x, y, agg="sum")]
    else:
        return []
    return [{**chart, "validation": verifier.verify_chart(frame, chart)} for chart in made]
